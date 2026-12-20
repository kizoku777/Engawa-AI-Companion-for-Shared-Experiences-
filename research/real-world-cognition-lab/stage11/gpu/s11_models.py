"""Stage-11 model wrappers (YAMNet TFLite, AST, CLAP, PANNs, Stage-9 student, Silero VAD, SenseVoice ASR).
All models are public OSS downloads; wrappers only run inference (no teacher fine-tuning except small probes)."""
from __future__ import annotations

import gc
import math
import time
from pathlib import Path

import numpy as np

import s11_common as C

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
except Exception:  # pragma: no cover
    torch = None
    nn = None
    F = None


def _device():
    return "cuda" if torch is not None and torch.cuda.is_available() else "cpu"


def _resample_to(x: np.ndarray, sr_out: int, sr_in: int = C.SR) -> np.ndarray:
    if sr_out == sr_in:
        return x.astype(np.float32)
    try:
        from scipy.signal import resample_poly
        from math import gcd
        g = gcd(sr_out, sr_in)
        return resample_poly(x.astype(np.float32), sr_out // g, sr_in // g).astype(np.float32)
    except Exception:
        n = int(round(len(x) * sr_out / sr_in))
        return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


# ---------------------------------------------------------------------------
# YAMNet TFLite (MediaPipe) - baseline
# ---------------------------------------------------------------------------
class YamNetTFLite:
    WIN = 15600  # 0.975 s at 16 kHz

    def __init__(self, path=None, num_threads: int = 4):
        path = Path(path or (C.MODELS / "yamnet.tflite"))
        from ai_edge_litert.interpreter import Interpreter
        self.interp = Interpreter(model_path=str(path), num_threads=num_threads)
        self.interp.allocate_tensors()
        self.inp = self.interp.get_input_details()[0]
        self.outs = self.interp.get_output_details()
        self.info = {
            "input_shape": [int(v) for v in self.inp["shape"]],
            "outputs": [{"name": o["name"], "shape": [int(v) for v in o["shape"]], "dtype": str(o["dtype"])} for o in self.outs],
            "bytes": path.stat().st_size,
        }
        self.score_idx = None
        self.emb_idx = None
        for i, o in enumerate(self.outs):
            shp = [int(v) for v in o["shape"]]
            last = shp[-1] if shp else 0
            if last == 521 and self.score_idx is None:
                self.score_idx = i
            elif last == 1024 and self.emb_idx is None:
                self.emb_idx = i
        if self.score_idx is None:
            # fallback: second output or largest >100
            self.score_idx = min(len(self.outs) - 1, 1)

    def _call(self, win: np.ndarray):
        exp_shape = tuple(int(v) for v in self.inp["shape"])
        x = win.astype(np.float32).reshape(exp_shape)
        self.interp.set_tensor(self.inp["index"], x)
        self.interp.invoke()
        scores = self.interp.get_tensor(self.outs[self.score_idx]["index"]).reshape(-1).astype(np.float32)
        emb = None
        if self.emb_idx is not None:
            emb = self.interp.get_tensor(self.outs[self.emb_idx]["index"]).reshape(-1).astype(np.float32)
        return scores, emb

    def frame_windows(self, wav: np.ndarray, hop_s: float = 0.48):
        """Slide 15,600-sample window at hop_s within the clip.
        Returns window center times (s), stacked scores (T,521), embeddings (T,1024) if available.
        """
        w = np.asarray(wav, dtype=np.float32)
        if len(w) <= self.WIN:
            starts = [0]
            x = np.pad(w, (0, self.WIN - len(w)))
        else:
            hop = max(1, int(round(hop_s * C.SR)))
            starts = list(range(0, len(w) - self.WIN + 1, hop))
            if starts[-1] + self.WIN < len(w):
                starts.append(len(w) - self.WIN)
            x = w
        sc, em = [], []
        for st in starts:
            s, e = self._call(x[st:st + self.WIN])
            sc.append(s)
            if e is not None:
                em.append(e)
        times = np.array(starts, dtype=np.float32) / C.SR + (self.WIN / 2.0) / C.SR
        return times, np.stack(sc, 0), (np.stack(em, 0) if em else None)

    def clip_feature(self, wav: np.ndarray, hop_s: float = 0.48, pool: str = "mean"):
        _, sc, _ = self.frame_windows(wav, hop_s=hop_s)
        if pool == "max":
            return sc.max(0)
        return sc.mean(0)


# ---------------------------------------------------------------------------
# AST (HF) - frozen embedding teacher
# ---------------------------------------------------------------------------
class AstEmbedder:
    NAME = "MIT/ast-finetuned-audioset-10-10-0.4593"

    def __init__(self):
        from transformers import ASTFeatureExtractor, ASTModel
        self.device = _device()
        self.fe = ASTFeatureExtractor.from_pretrained(self.NAME)
        self.model = ASTModel.from_pretrained(self.NAME).to(self.device).eval()
        self.params = int(sum(p.numel() for p in self.model.parameters()))

    @torch.no_grad()
    def embed(self, wavs_5s: list, batch: int = 16) -> np.ndarray:
        out = []
        for i in range(0, len(wavs_5s), batch):
            arrs = [np.pad(np.asarray(w, dtype=np.float32), (0, max(0, 102400 - len(w))))[:102400] for w in wavs_5s[i:i + batch]]
            inp = self.fe(arrs, sampling_rate=C.SR, return_tensors="pt", padding=True)
            inp = {k: v.to(self.device) for k, v in inp.items()}
            o = self.model(**inp)
            f = o.pooler_output if getattr(o, "pooler_output", None) is not None else o.last_hidden_state.mean(1)
            out.append(f.float().cpu().numpy())
        return np.concatenate(out, 0).astype(np.float32)


# ---------------------------------------------------------------------------
# CLAP (HF) - zero-shot & embedding teacher
# ---------------------------------------------------------------------------
class ClapEmbedder:
    def __init__(self, name: str | None = None):
        from transformers import AutoProcessor
        try:
            from transformers import ClapModel
        except Exception:
            ClapModel = None
        self.device = _device()
        cands = [name] if name else ["laion/larger_clap_general", "laion/clap-htsat-unfused"]
        self.name = None
        last_err = None
        for nm in cands:
            try:
                self.proc = AutoProcessor.from_pretrained(nm)
                self.model = ClapModel.from_pretrained(nm).to(self.device).eval()
                self.name = nm
                break
            except Exception as e:
                last_err = e
        if self.name is None:
            raise RuntimeError(f"CLAP load failed: {last_err!r}")
        self.params = int(sum(p.numel() for p in self.model.parameters()))
        self.scale = float(self.model.logit_scale_a.exp().detach().cpu()) if hasattr(self.model, "logit_scale_a") else 10.0

    @torch.no_grad()
    def embed(self, wavs_5s: list, batch: int = 16) -> np.ndarray:
        out = []
        for i in range(0, len(wavs_5s), batch):
            arrs = [_resample_to(np.asarray(w, dtype=np.float32), 48000) for w in wavs_5s[i:i + batch]]
            inp = self.proc(audio=arrs, sampling_rate=48000, return_tensors="pt", padding=True)
            inp = {k: v.to(self.device) for k, v in inp.items()}
            f = self.model.get_audio_features(**inp)
            f = f.pooler_output if getattr(f, "pooler_output", None) is not None else (f if torch.is_tensor(f) else f.last_hidden_state.mean(1))
            f = F.normalize(f.float(), dim=-1)
            out.append(f.cpu().numpy())
        return np.concatenate(out, 0).astype(np.float32)

    @torch.no_grad()
    def text_embed(self, prompts: list, batch: int = 32) -> np.ndarray:
        out = []
        for i in range(0, len(prompts), batch):
            inp = self.proc(text=prompts[i:i + batch], return_tensors="pt", padding=True, truncation=True)
            inp = {k: v.to(self.device) for k, v in inp.items()}
            f = self.model.get_text_features(**inp)
            f = f.pooler_output if getattr(f, "pooler_output", None) is not None else (f if torch.is_tensor(f) else f.last_hidden_state.mean(1))
            f = F.normalize(f.float(), dim=-1)
            out.append(f.cpu().numpy())
        return np.concatenate(out, 0).astype(np.float32)


# ---------------------------------------------------------------------------
# PANNs (Cnn14 / DecisionLevelMax) - frozen teacher with framewise output
# ---------------------------------------------------------------------------
class PannsCnn14:
    def __init__(self, panns_dir: Path | None = None, ckpt: Path | None = None):
        import sys
        panns_dir = Path(panns_dir or (C.AUDIO / "panns_repo" / "pytorch"))
        ckpt = Path(ckpt or (C.MODELS / "panns_cnn14.pth"))
        if str(panns_dir) not in sys.path:
            sys.path.insert(0, str(panns_dir))
        import models as panns_models  # type: ignore
        self.device = _device()
        self.framewise_ok = False
        try:
            m = panns_models.Cnn14_DecisionLevelMax(sample_rate=32000, window_size=1024, hop_size=320, mel_bins=64, fmin=50, fmax=14000, classes_num=527)
            ck = torch.load(str(ckpt), map_location="cpu", weights_only=False)
            sd = ck["model"] if isinstance(ck, dict) and "model" in ck else ck
            missing, unexpected = m.load_state_dict(sd, strict=False)
            m = m.to(self.device).eval()
            self.model = m
            self.framewise_ok = True
            self.load_note = {"mode": "DecisionLevelMax", "missing": len(missing), "unexpected": len(unexpected)}
        except Exception as e:
            m = panns_models.Cnn14(sample_rate=32000, window_size=1024, hop_size=320, mel_bins=64, fmin=50, fmax=14000, classes_num=527)
            ck = torch.load(str(ckpt), map_location="cpu", weights_only=False)
            sd = ck["model"] if isinstance(ck, dict) and "model" in ck else ck
            m.load_state_dict(sd, strict=False)
            m = m.to(self.device).eval()
            self.model = m
            self.load_note = {"mode": "Cnn14_sliding_fallback", "err": repr(e)[:200]}
        self.params = int(sum(p.numel() for p in self.model.parameters()))

    @torch.no_grad()
    def infer(self, wav16: np.ndarray) -> dict:
        w32 = _resample_to(np.asarray(wav16, dtype=np.float32), 32000)
        x = torch.from_numpy(w32).float().unsqueeze(0).to(self.device)
        o = self.model(x)
        res = {"clipwise": o["clipwise_output"].squeeze(0).float().cpu().numpy()}
        if "framewise_output" in o:
            res["framewise"] = o["framewise_output"].squeeze(0).float().cpu().numpy()
        if "embedding" in o:
            res["embedding"] = o["embedding"].squeeze(0).float().cpu().numpy()
        return res

    @torch.no_grad()
    def infer_batch_fixed(self, wavs16: list, batch: int = 8) -> list:
        """Fixed-length clips (5s or 10s) using DecisionLevelMax to keep temporal alignment simple; pad to 10s."""
        outs = []
        for i in range(0, len(wavs16), batch):
            sub = wavs16[i:i + batch]
            arrs = [_resample_to(np.asarray(w, dtype=np.float32), 32000) for w in sub]
            L = max(len(a) for a in arrs)
            # pad to multiple of 3200 (0.1s) for consistent frame counts
            n = int(math.ceil(L / 3200.0) * 3200)
            x = np.zeros((len(arrs), n), dtype=np.float32)
            for j, a in enumerate(arrs):
                x[j, :len(a)] = a
            o = self.model(torch.from_numpy(x).to(self.device))
            cw = o["clipwise_output"].float().cpu().numpy()
            fw = o.get("framewise_output")
            emb = o.get("embedding")
            fw = fw.float().cpu().numpy() if fw is not None else None
            emb = emb.float().cpu().numpy() if emb is not None else None
            for j in range(len(arrs)):
                d = {"clipwise": cw[j]}
                if fw is not None:
                    d["framewise"] = fw[j]
                    d["dur_s"] = len(arrs[j]) / C.SR
                    d["padded_s"] = n / 32000.0
                if emb is not None:
                    d["embedding"] = emb[j]
                outs.append(d)
        return outs


class LogMel5s(nn.Module):
    """5 s 16 kHz waveform batch -> standardized log-mel (B,1,64,501)."""

    def __init__(self):
        super().__init__()
        import torchaudio
        self.mel = torchaudio.transforms.MelSpectrogram(
            sample_rate=C.SR, n_fft=512, hop_length=160, n_mels=64, f_min=40, f_max=8000)

    def forward(self, wav_batch):
        # wav_batch: (B, 80000)
        m = self.mel(wav_batch)
        m = torch.log(m + 1e-5)
        m = (m - m.mean(dim=(1, 2), keepdim=True)) / (m.std(dim=(1, 2), keepdim=True) + 1e-5)
        return m.unsqueeze(1)


class TinyTCNStudent(nn.Module):
    """Lightweight CNN+TCN student for 5 s log-mel -> 125 frames x 50 classes (+ optional KD).

    ~0.26M params (fp32 ~1.0 MB; dynamic INT8 < 0.5 MB target).
    """

    def __init__(self, n_classes=50, ch=112):
        super().__init__()

        def block(i, o, pool):
            return nn.Sequential(
                nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
                nn.MaxPool2d(pool))

        self.enc = nn.Sequential(
            block(1, 16, (2, 2)),      # 32 x 250
            block(16, 32, (2, 2)),     # 16 x 125
            block(32, 64, (2, 1)),     # 8 x 125
            block(64, ch, (2, 1)),     # 4 x 125
        )
        self.proj = nn.Conv1d(ch, ch, 1)
        self.t1 = nn.Conv1d(ch, ch, 3, padding=1)
        self.t2 = nn.Conv1d(ch, ch, 3, padding=2, dilation=2)
        self.t3 = nn.Conv1d(ch, ch, 3, padding=4, dilation=4)
        self.b1 = nn.BatchNorm1d(ch)
        self.b2 = nn.BatchNorm1d(ch)
        self.b3 = nn.BatchNorm1d(ch)
        self.head = nn.Linear(ch, n_classes)

    @property
    def n_params(self):
        return int(sum(p.numel() for p in self.parameters()))

    def forward(self, mel):
        x = self.enc(mel)                 # (B,ch,4,125)
        x = x.mean(dim=2)                 # (B,ch,125)
        x = F.relu(self.proj(x))
        h = F.gelu(self.b1(self.t1(x))); x = x + h
        h = F.gelu(self.b2(self.t2(x))); x = x + h
        h = F.gelu(self.b3(self.t3(x))); x = x + h
        return self.head(x.transpose(1, 2))  # (B,125,50)


# ---------------------------------------------------------------------------
# Stage-9 Conformer-lite student (existing weights; evaluated, not retrained)
# ---------------------------------------------------------------------------
if torch is not None:
    class ConformerLite(nn.Module):
        def __init__(self, n_classes=250, d=128, n_heads=4, layers=2, ffn=256, drop=0.1, out_frames=125):
            super().__init__()
            def cbr(i, o):
                return nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(inplace=True))
            self.c1 = cbr(1, 24); self.c2 = cbr(24, 48); self.c3 = cbr(48, 96); self.c4 = cbr(96, 128)
            self.drop = nn.Dropout(0.2)
            self.proj = nn.Linear(128, d)
            self.pos = nn.Parameter(torch.zeros(1, out_frames, d))
            self.blocks = nn.ModuleList([nn.ModuleDict({
                "n1": nn.LayerNorm(d), "attn": nn.MultiheadAttention(d, n_heads, batch_first=True, dropout=drop), "d1": nn.Dropout(drop),
                "n2": nn.LayerNorm(d), "pw1": nn.Conv1d(d, 2 * d, 1), "dw": nn.Conv1d(d, d, 15, padding=7, groups=d),
                "bn": nn.BatchNorm1d(d), "pw2": nn.Conv1d(d, d, 1), "d2": nn.Dropout(drop),
                "n3": nn.LayerNorm(d), "ff": nn.Sequential(nn.Linear(d, ffn), nn.SiLU(), nn.Dropout(drop), nn.Linear(ffn, d)),
                "d3": nn.Dropout(drop)}) for _ in range(layers)])
            self.norm = nn.LayerNorm(d)
            self.head = nn.Linear(d, n_classes)

        def forward(self, x, return_feat=False):
            x = F.max_pool2d(self.c1(x), (2, 2)); x = F.max_pool2d(self.c2(x), (2, 2))
            x = F.max_pool2d(self.c3(x), (2, 1)); x = F.max_pool2d(self.c4(x), (2, 1))
            x = self.drop(x.mean(dim=2)).permute(0, 2, 1)
            x = self.proj(x) + self.pos[:, :x.shape[1], :]
            for blk in self.blocks:
                h = blk["n1"](x); a, _ = blk["attn"](h, h, h, need_weights=False); x = x + blk["d1"](a)
                h = blk["n2"](x); h = h.transpose(1, 2); h = blk["pw1"](h); h = F.glu(h, dim=1)
                h = blk["dw"](h); h = blk["bn"](h); h = F.silu(h); h = blk["pw2"](h); x = x + blk["d2"](h.transpose(1, 2))
                x = x + blk["d3"](blk["ff"](blk["n3"](x)))
            h = self.norm(x); lg = self.head(h)
            return (lg, h) if return_feat else lg
else:  # pragma: no cover
    class ConformerLite:  # type: ignore
        pass


class StudentS9:
    def __init__(self, ckpt_path=None):
        import torchaudio
        self.device = _device()
        self.mel_tf = torchaudio.transforms.MelSpectrogram(
            sample_rate=C.SR, n_fft=512, hop_length=160, n_mels=64, f_min=40, f_max=8000).to(self.device)
        ck = torch.load(str(ckpt_path or (C.INPUTS / "s9_audio_student_improved.pt")), map_location="cpu", weights_only=False)
        self.model = ConformerLite(ck.get("n_classes", 250)).to(self.device).eval()
        self.model.load_state_dict(ck["state_dict"])
        self.n_params = int(sum(p.numel() for p in self.model.parameters()))
        self.meta = {k: ck.get(k) for k in ("n_classes", "esc_classes", "step", "n_params") if k in ck}

    @torch.no_grad()
    def _feat(self, wav_batch: np.ndarray):
        x = torch.from_numpy(np.asarray(wav_batch, dtype=np.float32)).to(self.device)
        m = self.mel_tf(x)
        m = torch.log(m + 1e-5)
        m = (m - m.mean(dim=(1, 2), keepdim=True)) / (m.std(dim=(1, 2), keepdim=True) + 1e-5)
        return m.unsqueeze(1)

    @torch.no_grad()
    def logits_windows(self, wavs: list, batch: int = 32) -> np.ndarray:
        """wavs: list of 80,000-sample (5s) arrays. Returns sigmoid probs (N,125,250)."""
        out = []
        for i in range(0, len(wavs), batch):
            sub = []
            for w in wavs[i:i + batch]:
                w = np.asarray(w, dtype=np.float32)
                if len(w) < 80000:
                    w = np.pad(w, (0, 80000 - len(w)))
                sub.append(w[:80000])
            lg = self.model(self._feat(np.stack(sub, 0)))
            out.append(torch.sigmoid(lg).float().cpu().numpy())
        return np.concatenate(out, 0).astype(np.float32)


# ---------------------------------------------------------------------------
# Silero VAD v5 (pip package, ONNX backend where available)
# ---------------------------------------------------------------------------
class SileroVAD:
    def __init__(self, use_onnx: bool = True):
        from silero_vad import load_silero_vad
        self.model = load_silero_vad(onnx=use_onnx)
        self.use_onnx = use_onnx
        self.info = {"name": "silero-vad v5", "onnx": use_onnx, "onnx_bytes": int((C.MODELS / "silero_vad.onnx").stat().st_size) if (C.MODELS / "silero_vad.onnx").exists() else None}

    def frame_probs(self, wav: np.ndarray, chunk: int = 512) -> np.ndarray:
        """Per-32ms speech probabilities with carried state."""
        w = np.asarray(wav, dtype=np.float32)
        try:
            self.model.reset_states()
        except Exception:
            pass
        probs = []
        n = int(math.ceil(len(w) / chunk))
        for i in range(n):
            c = w[i * chunk:(i + 1) * chunk]
            if len(c) < chunk:
                c = np.pad(c, (0, chunk - len(c)))
            p = self.model(torch.from_numpy(c).float(), C.SR)
            try:
                p = float(p.item())
            except Exception:
                p = float(np.asarray(p).reshape(-1)[0])
            probs.append(p)
        return np.array(probs, dtype=np.float32)

    def segments(self, wav: np.ndarray, threshold: float = 0.5, min_speech_duration_ms: int = 200,
                 min_silence_duration_ms: int = 250, speech_pad_ms: int = 60) -> list:
        from silero_vad import get_speech_timestamps
        try:
            self.model.reset_states()
        except Exception:
            pass
        ts = get_speech_timestamps(torch.from_numpy(np.asarray(wav, dtype=np.float32)), self.model,
                                   sampling_rate=C.SR, threshold=threshold,
                                   min_speech_duration_ms=min_speech_duration_ms,
                                   min_silence_duration_ms=min_silence_duration_ms,
                                   speech_pad_ms=speech_pad_ms, return_seconds=True)
        return [(float(t["start"]), float(t["end"])) for t in ts]


# ---------------------------------------------------------------------------
# SenseVoiceSmall int8 via sherpa-onnx (ASR coexistence)
# ---------------------------------------------------------------------------
class SenseVoiceASR:
    def __init__(self, language: str = "auto"):
        import sherpa_onnx
        self.language = language
        self.rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(C.MODELS / "sensevoice_model.int8.onnx"),
            tokens=str(C.MODELS / "sensevoice_tokens.txt"),
            num_threads=2, language=language, use_itn=True)

    def decode(self, wav16: np.ndarray):
        t0 = time.perf_counter()
        s = self.rec.create_stream()
        s.accept_waveform(C.SR, np.asarray(wav16, dtype=np.float32))
        self.rec.decode_stream(s)
        ms = (time.perf_counter() - t0) * 1000.0
        res = s.result
        return {"text": (res.text or "").strip(), "emotion": getattr(res, "emotion", "") or "",
                "event": getattr(res, "event", "") or "", "ms": round(ms, 1)}


# ---------------------------------------------------------------------------
# Tiny linear probe on frozen features (torch; works on CPU/GPU)
# ---------------------------------------------------------------------------
class LinearProbe(nn.Module):
    def __init__(self, dim: int, n_classes: int, hidden: int = 0):
        super().__init__()
        if hidden > 0:
            self.net = nn.Sequential(nn.Linear(dim, hidden), nn.ReLU(), nn.Linear(hidden, n_classes))
        else:
            self.net = nn.Linear(dim, n_classes)
        self.dim, self.n_classes, self.hidden = dim, n_classes, hidden

    def forward(self, x):
        return self.net(x)


def train_probe(X: np.ndarray, Y: np.ndarray, n_classes: int, hidden: int = 0, epochs: int = 60,
                lr: float = 3e-3, wd: float = 1e-3, batch: int = 256, seed: int = 0, verbose=None) -> tuple:
    """Train multi-label linear probe (BCE) on features X (N,D), Y (N,C) or indexed labels (N,)."""
    C.seed_all(seed)
    dev = _device()
    X = np.asarray(X, dtype=np.float32)
    if Y.ndim == 1:
        Yoh = np.zeros((len(Y), n_classes), dtype=np.float32)
        Yoh[np.arange(len(Y)), Y.astype(int)] = 1.0
        Y = Yoh
    Y = np.asarray(Y, dtype=np.float32)
    mu = X.mean(0, keepdims=True)
    sd = X.std(0, keepdims=True) + 1e-5
    Xn = (X - mu) / sd
    model = LinearProbe(X.shape[1], n_classes, hidden).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=wd)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    Xt = torch.from_numpy(Xn).to(dev)
    Yt = torch.from_numpy(Y).to(dev)
    rng = np.random.RandomState(seed)
    for ep in range(epochs):
        perm = torch.from_numpy(rng.permutation(len(Xn))).to(dev)
        model.train()
        tot = 0.0
        for i in range(0, len(perm), batch):
            idx = perm[i:i + batch]
            opt.zero_grad()
            loss = F.binary_cross_entropy_with_logits(model(Xt[idx]), Yt[idx])
            loss.backward()
            opt.step()
            tot += float(loss.item()) * len(idx)
        sched.step()
        if verbose and (ep + 1) % 20 == 0:
            verbose(f"probe ep{ep+1} loss {tot/len(Xn):.4f}")
    model.eval()
    return model, {"mu": mu.astype(np.float32), "sd": sd.astype(np.float32), "dim": int(X.shape[1]),
                   "n_classes": int(n_classes), "hidden": int(hidden), "epochs": int(epochs)}


@torch.no_grad()
def probe_predict(model, norm: dict, X: np.ndarray, batch: int = 4096, return_logits: bool = False) -> np.ndarray:
    dev = _device()
    Xn = (np.asarray(X, dtype=np.float32) - norm["mu"]) / norm["sd"]
    out = []
    for i in range(0, len(Xn), batch):
        xb = torch.from_numpy(Xn[i:i + batch]).to(dev)
        lg = model(xb)
        out.append((lg if return_logits else torch.sigmoid(lg)).float().cpu().numpy())
    return np.concatenate(out, 0).astype(np.float32)


def save_probe(path, model, norm):
    if torch is None:
        return
    sd = {k: v.detach().cpu() for k, v in model.state_dict().items()}
    np.savez(path, norm_mu=norm["mu"], norm_sd=norm["sd"], dim=norm["dim"], n_classes=norm["n_classes"],
             hidden=norm["hidden"], **{f"w_{k}": v.numpy() for k, v in sd.items()})


def load_probe(path):
    z = np.load(path)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model = LinearProbe(int(z["dim"]), int(z["n_classes"]), int(z["hidden"]))
    sd = {k[2:]: torch.from_numpy(z[k]) for k in z.files if k.startswith("w_")}
    model.load_state_dict(sd)
    model.to(dev).eval()
    norm = {"mu": z["norm_mu"], "sd": z["norm_sd"], "dim": int(z["dim"]), "n_classes": int(z["n_classes"]), "hidden": int(z["hidden"])}
    return model, norm
