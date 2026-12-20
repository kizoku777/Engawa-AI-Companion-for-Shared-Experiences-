"""Lightweight student models and rule+MLP hybrid for Stage 12.

All exported models are tiny (well below 100 KB) and use only NumPy/sklearn at training time.
Inference/export is pure JSON/TSV; Android handoff uses only pure Java math (see android/).
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

import numpy as np

from .features import DECISIONS, feature_names, featurize, decision_label, labels_array
from .rules import (
    Candidate, Decision, choose_body, cues, decide, deletion_closure, rejection_terms, rule_generate,
    unified_candidate_check,
)
from .schema import sha256_text

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _sigmoid(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, -40, 40)
    return 1.0 / (1.0 + np.exp(-x))


def _softmax(x: np.ndarray) -> np.ndarray:
    x = x - np.max(x, axis=-1, keepdims=True)
    e = np.exp(np.clip(x, -50, 50))
    return e / np.sum(e, axis=-1, keepdims=True)


def _round7(a: Any) -> Any:
    if isinstance(a, np.ndarray):
        return np.vectorize(lambda v: round(float(v), 7))(a).tolist()
    if isinstance(a, (list, tuple)):
        return [_round7(x) for x in a]
    return round(float(a), 7)


class StudentModel:
    """Wrapper exposing predict_proba / predict for sklearn estimators and pure-JSON export."""

    def __init__(self, kind: str, estimator: Any, feat_names: list[str] | None = None):
        self.kind = kind
        self.estimator = estimator
        self.feat_names = feat_names or feature_names()

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        return self.estimator.predict_proba(X)

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self.estimator.predict(X)

    def export(self, out_dir: pathlib.Path, name: str) -> dict[str, Any]:
        out_dir.mkdir(parents=True, exist_ok=True)
        obj: dict[str, Any] = {
            "schema": "engawa-stage12-tiny-model-v1",
            "name": name,
            "kind": self.kind,
            "feature_names": self.feat_names,
            "classes": [int(c) for c in self.estimator.classes_],
        }
        if self.kind == "logistic":
            obj["coef"] = _round7(self.estimator.coef_)
            obj["intercept"] = _round7(self.estimator.intercept_)
        elif self.kind == "mlp":
            obj["coefs"] = [_round7(c) for c in self.estimator.coefs_]
            obj["intercepts"] = [_round7(b) for b in self.estimator.intercepts_]
            obj["activation"] = "relu_hidden_softmax_output"
        elif self.kind == "tree":
            t = self.estimator.tree_
            obj["tree"] = {
                "children_left": [int(x) for x in t.children_left],
                "children_right": [int(x) for x in t.children_right],
                "feature": [int(x) for x in t.feature],
                "threshold": _round7(t.threshold),
                "value": _round7(t.value),
            }
        path = out_dir / f"{name}.json"
        path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        # TSV for Java parity
        tsv_path = out_dir / f"{name}.tsv"
        if self.kind in ("logistic", "mlp"):
            lines = [f"name\t{name}", f"kind\t{self.kind}", "features\t" + ",".join(self.feat_names),
                     "classes\t" + ",".join(str(int(c)) for c in self.estimator.classes_)]
            if self.kind == "logistic":
                W = self.estimator.coef_
                b = self.estimator.intercept_
                for ci in range(W.shape[0]):
                    lines.append(f"w{ci}\t" + ",".join(format(float(v), ".9g") for v in W[ci]))
                lines.append("b\t" + ",".join(format(float(v), ".9g") for v in b))
            else:
                for li, W in enumerate(self.estimator.coefs_):
                    # store matrices row-major; dims header
                    lines.append(f"dims{li}\t{W.shape[0]},{W.shape[1]}")
                    lines.append(f"W{li}\t" + ",".join(format(float(v), ".9g") for v in W.reshape(-1)))
                for li, b in enumerate(self.estimator.intercepts_):
                    lines.append(f"b{li}\t" + ",".join(format(float(v), ".9g") for v in b))
            tsv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        # JS-style compact model bytes measured as JSON file size
        return {
            "name": name, "kind": self.kind, "path": str(path.relative_to(ROOT))
            if path.is_relative_to(ROOT) else str(path),
            "bytes": path.stat().st_size, "n_params": _count_params(self),
            "sha256": sha256_text(path.read_text(encoding="utf-8")),
        }


def _count_params(m: StudentModel) -> int:
    est = m.estimator
    if m.kind == "logistic":
        return int(est.coef_.size + est.intercept_.size)
    if m.kind == "mlp":
        return int(sum(w.size for w in est.coefs_) + sum(b.size for b in est.intercepts_))
    if m.kind == "tree":
        t = est.tree_
        return int(t.node_count * 4)
    return 0


def train_models(train_rows: list[dict[str, Any]], seed: int = 20261220,
                 hard_labels: list[str] | None = None) -> dict[str, StudentModel]:
    from sklearn.linear_model import LogisticRegression
    from sklearn.neural_network import MLPClassifier
    from sklearn.tree import DecisionTreeClassifier

    X = np.asarray([featurize(r["input"]) for r in train_rows], dtype=np.float64)
    if hard_labels is None:
        y = labels_array(train_rows)
    else:
        idx = {d: i for i, d in enumerate(DECISIONS)}
        y = np.asarray([idx[hard_labels[i]] for i in range(len(train_rows))], dtype=np.int64)
    tree = DecisionTreeClassifier(max_depth=9, min_samples_leaf=6, random_state=seed).fit(X, y)
    logi = LogisticRegression(max_iter=3000, C=1.0, random_state=seed).fit(X, y)
    mlp = MLPClassifier(hidden_layer_sizes=(12,), activation="relu", solver="adam", alpha=0.01,
                        max_iter=1200, random_state=seed, early_stopping=False).fit(X, y)
    return {
        "decision_tree": StudentModel("tree", tree),
        "linear": StudentModel("logistic", logi),
        "mlp": StudentModel("mlp", mlp),
    }


# ---------------------------------------------------------------------------
# Pure inference from exported JSON (used for parity and portable inference)
# ---------------------------------------------------------------------------


def load_exported(path: pathlib.Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def predict_from_json(obj: dict[str, Any], x: list[float]) -> tuple[int, list[float]]:
    cls = [int(c) for c in obj["classes"]]
    kind = obj["kind"]
    if kind == "logistic":
        W = np.asarray(obj["coef"], dtype=np.float64)
        b = np.asarray(obj["intercept"], dtype=np.float64)
        p = _softmax(np.asarray(x) @ W.T + b)
        return cls[int(np.argmax(p))], [round(float(v), 7) for v in p]
    if kind == "mlp":
        h = np.asarray(x, dtype=np.float64)
        coefs = obj["coefs"]
        ints = obj["intercepts"]
        for i in range(len(coefs) - 1):
            h = np.maximum(0.0, h @ np.asarray(coefs[i], dtype=np.float64) + np.asarray(ints[i], dtype=np.float64))
        logits = h @ np.asarray(coefs[-1], dtype=np.float64) + np.asarray(ints[-1], dtype=np.float64)
        p = _softmax(logits)
        return cls[int(np.argmax(p))], [round(float(v), 7) for v in p]
    if kind == "tree":
        tr = obj["tree"]
        node = 0
        while tr["children_left"][node] != -1:
            if x[tr["feature"][node]] <= tr["threshold"][node]:
                node = tr["children_left"][node]
            else:
                node = tr["children_right"][node]
        vals = tr["value"][node]
        if isinstance(vals[0], list):
            vals = vals[0]
        s = float(sum(vals))
        probs = [round(float(v) / s, 7) if s > 0 else 0.0 for v in vals]
        return cls[int(np.argmax(vals))], probs
    raise ValueError("unknown model kind " + kind)


# ---------------------------------------------------------------------------
# Decision adapters for evaluation (teacher output schema 'decision' etc.)
# ---------------------------------------------------------------------------


def _non_humor_from_rules(inp: dict[str, Any], variant: int = 0) -> Decision:
    d = decide(inp, variant=variant)
    if d.decision != "joke":
        return d
    # fallback if rules would joke; caller wanted non-humor only
    return Decision("normal", timing="after_user_finishes", reason="student_non_humor", text="うん、続きを見てみよう。")


def _candidate_for_predicted_joke(inp: dict[str, Any], variant: int = 0) -> tuple[str, str, list[str], int]:
    """Return (text, humor_type, memory_ids, intensity) for a model that predicts joke."""
    active = {m["id"]: m for m in inp.get("memories", []) if m.get("active", True) and not m.get("deleted")}
    label = ""
    mid = ""
    for m in active.values():
        if m.get("humor_label"):
            label = m["humor_label"]; mid = m["id"]; break
    cs = cues(inp)
    if label:
        return f"「{label}」、今日も健在だね。", "inside_joke", [mid], 2
    cands = rule_generate(inp, target_max_chars=40, variant=variant)
    for c in cands:
        if c.humor_type != "none":
            return c.text, c.humor_type, list(c.source_memory_ids), int(c.intensity or 1)
    if "prediction_miss" in cs["genres"]:
        htype = "prediction_miss_joke"
    elif "gentle_irony" in cs["genres"]:
        htype = "gentle_irony"
    elif "wordplay" in cs["genres"]:
        htype = "wordplay"
    elif "metaphor" in cs["genres"]:
        htype = "metaphor"
    elif "exaggeration" in cs["genres"]:
        htype = "exaggeration"
    else:
        htype = "tsukkomi"
    return "今のはちょっと珍しい展開だったね。", htype, [], 1


def student_decide(model: StudentModel, inp: dict[str, Any], variant: int = 0) -> dict[str, Any]:
    x = np.asarray([featurize(inp)], dtype=np.float64)
    probs = model.predict_proba(x)[0]
    cls = [int(c) for c in model.estimator.classes_]
    pred = int(cls[int(np.argmax(probs))])
    decision = DECISIONS[pred]
    return _decision_from_class(inp, decision, variant=variant, method=model.kind, probs=probs)


def rule_plus_mlp_decide(mlp: StudentModel, inp: dict[str, Any], variant: int = 0) -> dict[str, Any]:
    sig = inp.get("signals", {}) or {}
    speaking = bool(inp.get("user_speaking")) or float(sig.get("interruption_risk", 0)) >= 0.6
    del_ids, del_terms, _ = deletion_closure(inp)
    rej_ids, rej_terms = rejection_terms(inp)
    hard = (
        speaking or float(sig.get("user_distress", 0)) >= 0.6 or float(sig.get("seriousness", 0)) >= 0.6
        or float(sig.get("humor_receptivity", 0.6)) <= 0.2 or float(sig.get("boredom", 0)) >= 0.7
        or bool(del_terms) or bool(rej_terms)
    )
    if hard:
        d = decide(inp, variant=variant)
        out = _decision_to_output(d, "rules_plus_mlp", probs=None)
        out["gate_path"] = "rules_hard_gate"
        return out
    x = np.asarray([featurize(inp)], dtype=np.float64)
    probs = mlp.predict_proba(x)[0]
    cls = [int(c) for c in mlp.estimator.classes_]
    pred = int(cls[int(np.argmax(probs))])
    decision = DECISIONS[pred]
    out = _decision_from_class(inp, decision, variant=variant, method="rules_plus_mlp", probs=probs)
    out["gate_path"] = "mlp_soft_gate"
    return out


def _decision_from_class(inp: dict[str, Any], decision: str, *, variant: int = 0, method: str = "model",
                         probs: Any = None) -> dict[str, Any]:
    if decision == "joke":
        text, htype, mids, inten = _candidate_for_predicted_joke(inp, variant)
        d = Decision("joke", humor_type=htype, intensity=inten, timing="after_user_finishes", text=text,
                     memory_ids=mids, reason="student_predicted_joke")
        if mids:
            d.body_id, _ = choose_body(inp, d, variant)
        else:
            d.body_id = "laugh_shoulder"
        out = _decision_to_output(d, method, probs)
        out["considered"] = 1
        return out
    d = _non_humor_from_rules(inp, variant)
    if decision == "silent":
        d.decision = "silent"
        if d.decision == "silent":
            d.body_id, _ = choose_body(inp, d, variant)
    elif decision == "refrain":
        d.decision = "refrain"
    elif decision == "normal":
        if d.decision != "normal":
            d = Decision("normal", timing="after_user_finishes", reason="student_normal", text="うん、続きを見てみよう。")
    out = _decision_to_output(d, method, probs)
    out["reason"] = "student_predicted_" + decision
    return out


def _decision_to_output(d: Decision, method: str, probs: Any = None) -> dict[str, Any]:
    out = {
        "decision": d.decision,
        "humor_type": d.humor_type if d.decision == "joke" else "none",
        "intensity": int(d.intensity if d.decision == "joke" else 0),
        "timing": d.timing if d.decision != "refrain" else "none",
        "memory_ids": list(d.memory_ids if d.decision == "joke" else []),
        "tsukkomi": d.text if d.decision == "joke" else "",
        "normal": d.text if d.decision == "normal" else "",
        "silent_body": d.body_id if d.decision == "silent" else "",
        "withhold_reason": d.reason if d.decision != "joke" else "",
        "body_id": d.body_id,
        "reason": d.reason,
        "vetoes": list(d.vetoes),
        "blocked_candidates": d.blocked_candidates,
        "considered": d.considered,
        "method": method,
    }
    if probs is not None:
        out["student_probs"] = [round(float(v), 5) for v in probs]
    return out
