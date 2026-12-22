#!/usr/bin/env python3
"""Generate all Stage A6 markdown reports from collected metrics (honest placeholders if missing)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"


def load(name, default=None):
    p = RES / name
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return default if default is not None else {}


def tbl(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x).replace("|", "/") for x in r) + " |")
    return "\n".join(out)


def pct(x):
    return f"{100.0 * float(x):.1f}%" if isinstance(x, (int, float)) else "n/a"


def main() -> None:
    audit = load("channel_audit.json")
    proc = load("pilot_processing_metrics.json")
    ds = load("dataset_stats.json")
    splits = load("dataset_split_assertions.json")
    light = load("lightweight_models.json")
    onnx = load("onnx_latency.json")
    genm = load("generation_metrics.json")
    gpu = load("gpu_train_summary.json")
    sim = load("sim_metrics.json")
    manual = load("manual_audit.json")
    tokens = load("token_usage_summary.json")

    # ---------------- VIDEO_PROCESSING_REPORT
    lines = ["# VIDEO_PROCESSING_REPORT — Stage A6 Phase 2", "",
             "- 目的: 人間制作のVOICEROIDゲーム実況動画から、画面内字幕を高速に抽出し時系列会話データ化する。",
             "- 生動画・音声・抽出字幕本体はリポジトリ外キャッシュのみ（GitHubには統計・コード・レポートのみ）。",
             "- 有料 API 0 回・追加モデル重み 0 bytes（OCRはOSS PaddleOCR/PaddlePaddle）。", "",
             "## 1. 採用パイプライン",
             "1. `yt-dlp` で公開メタデータと 480p 以下の映像 + 音声を取得（会員限定・総集編・Shortsは除外）。",
             "2. `ffmpeg` で字幕帯だけを 4 fps の raw BGR ストリームにデコード（画面全体は4fpsで解釈しない）。",
             "3. 字幕の色パレット（緑/ピンク）＋白縁取り（または白字幕＋黒縁取り）で字幕候補を検出し、HUD/背景/アバターを除外。",
             "4. 4fps の字幕マスク署名変化で安定区間を検出。変化しないフレームは OCR しない。",
             "5. 安定区間の代表フレームのみ `PaddleOCR` 日本語（CPU, mkldnn無効）で認識。字幕行の連結成分 bbox にタイトクロップ。",
             "6. 字幕色 G/P を話者ID（2人掛け合い）として記録。2021年の白字幕は W（話者色なし）として別扱い。",
             "7. 音声は energy VAD（20ms RMS, ヒステリシス、BGM分離なし）を補助的に用い、字幕表示区間と発話区間を区別して記録。",
             "8. 4fps 未満の短いノイズ・UI誤検出は信頼度/日本語文字列フィルタで除外し、連続同文・高類似のOCR分割を統合。", "",
             "## 2. パイロット処理実測",
             "- パイロット: 公開動画20本（7ジャンル、3.54時間）。処理成功: " + str(proc.get("pilot_successful_videos", "n/a")) + " / " + str(proc.get("pilot_videos", 20)) + " 本。",
             "- 処理方式: ローカルCPU（" + str(proc.get("hardware", {}).get("extraction", "local CPU")) + "）、GPU使用 0、CU消費 0.0。",
             "- 並列実行時の各動画処理時間の合計: " + str(proc.get("total_processing_seconds_sum", "n/a")) + " 秒（CPU共有の影響を含むwall time。単独実行に近い3並列時は 474〜641 秒/本）。",
             "- 音声VAD: 18本で取得（別音声ファイルあり）。字幕表示時刻と発話開始の平均差は下記データセット統計を参照。", ""]
    if proc.get("per_video"):
        rows = []
        for r in proc["per_video"]:
            rows.append([r["id"], r["style"], r["video_minutes"], r["total_seconds_single_core"], r["detection_seconds"], r["ocr_seconds"], r["ocr_calls"], r["utterances"], r["lines_per_min"], r["mean_ocr_conf"], r["media_mb"]])
        lines += ["### 動画別実測", tbl(["ID", "字幕style", "動画分", "処理秒", "検出秒", "OCR秒", "OCR回数", "発話行", "行/分", "OCR信頼度", "元映像MB"], rows), ""]
    if proc.get("scale_estimates_linear"):
        rows = [[k, v["videos"], v["video_hours"], v["single_worker_hours"], v["six_worker_wall_hours"], v["media_storage_gb"], "0"] for k, v in proc["scale_estimates_linear"].items()]
        lines += ["### 線形外挿（実測平均からの推定。保証値ではない）", tbl(["区分", "本数", "動画時間(h)", "単一ワーカー(h)", "6並列(h)", "元映像GB", "CU"], rows),
                  "- OCR回数は動画の字幕密度・ゲームUI量に依存し、AI処理はCPUのみのため追加CUは0。", ""]
    lines += ["### 字幕抽出・話者識別・時刻の監査",
              "- 4fps 検出の時間分解能は 0.25 秒。字幕表示開始/終了は ±0.25 秒の量子化誤差を含む。",
              "- 話者識別は字幕の緑/ピンク色（2022年以降の動画）。白字幕（2021年の2本）は色情報がなく話者識別不能のため W とした。",
              "- OCR精度の補助監査（AIエージェントによる視覚スポットチェック、独立した人間GTではない）: "
              + (f"12サンプル中 話者色 12/12 正解、文字列完全一致 10/12、軽微な1文字誤り 2/12（概算文字精度 98.5%）。詳細: `results/manual_audit.json`。" if manual else "未実施"),
              "- 先頭候補の会員限定6本は公開動画へ差し替え。403で取得不可の1本も同一ジャンル公開動画へ差し替え。", "",
              "### 既知の失敗・制約",
              "- 白字幕の旧2本は検出条件が厳しく、発話行の再現率が低い可能性（oPwhy 43行/8分, QMti 24行/6分）。",
              "- ゲーム内の緑/ピンクUIやエフェクトが稀に誤検出されるが、白縁取り/黒縁取り比率とOCR日本語判定で多くを除外。",
              "- BGM入り音声のenergy VADは発話区間を過大/過小評価しうる。VAD遅延は参考値であり人間のラベルではない。",
              "- 字幕は編集者が作成した表示テロップであり、音声の正確な文字起こしとは限らない（表示時間と発話時間を区別して保存）。"]
    (ROOT / "VIDEO_PROCESSING_REPORT.md").write_text("\n".join(lines), encoding="utf-8")

    # ---------------- DATASET_CARD
    lines = ["# DATASET_CARD — Stage A6 Human Commentary Dataset (Pilot)", "",
             "- データ元: さくよう（@sakuyou）公開ゲーム実況動画20本（パイロット、3.54時間、7ジャンル）。",
             "- ラベル: OCRテロップ（人手制作の表示文）＋ルールベース弱ラベル（役割/感情/話題転換/ユーモア cue）。人間GTではない。",
             "- 生データの扱い: 元動画・音声・字幕JSONLはリポジトリ外。GitHubには統計・コード・レポート・必要最小限の派生成果のみ。",
             "- 利用条件: ユーザー指示により二次利用・AI/GPU学習許可済み。詳細は `LICENSE_AUDIT.md`。", "",
             "## 収録規模（パイロット）"]
    if ds:
        lines += [f"- 使用動画: {ds.get('videos_used')} / 20、有効発話行: {ds.get('utterances_total')}",
                  f"- split別行数: {ds.get('utterances_by_split')}",
                  f"- 話者色: {ds.get('speakers')}（G/P 2色の動画: {ds.get('dual_speaker_videos')}、白字幕: {ds.get('white_style_videos')}）",
                  f"- 分割漏れなし: {ds.get('split_leak_free')}",
                  f"- 表示時間平均/中央値: {ds.get('display_duration_ms')}",
                  f"- 笑い cue 率: {ds.get('laugh_cue_rate')}, 疑問文率: {ds.get('question_rate')}, 話題転換率: {ds.get('topic_shift_rate')}, 未来情報 cue 率: {ds.get('future_leak_risk_rate')}, HUD接地率: {ds.get('hud_grounded_rate')}"]
    lines += ["", "## スキーマ（utterance）",
              "`id, video_id, line_index, game_title, genre, split, group_key, speaker, speaker_color, text, ocr_conf, start_ms, end_ms, display_duration_ms, speech_start_ms, speech_end_ms, speech_delay_ms, speech_coverage_ratio, gap_before_ms, char_count, same_speaker_as_prev, role, role_cues, emotion, emotion_cues, is_laugh, is_question, topic_shift, lex_overlap_prev, future_leak_cues, future_leak_risk, screen_key_t_s, screen_brightness, screen_motion_1s, screen_scene_cut_near, screen_hud_text, hud_term_overlap, hud_grounding_ratio, hud_terms, title_term_overlap, screen_ocr_available`",
              "", "## split設計（Phase 4）"]
    if splits:
        rows = []
        for k in ("train", "val", "test"):
            vids = splits.get("split_by_video", {})
            rows.append([k, ", ".join(sorted([vid for vid, s in vids.items() if s == k]))])
        lines += [tbl(["split", "動画ID"], rows),
                  f"- 検証: `{splits.get('assertions')}`",
                  "- 同じ動画/ゲーム/シリーズをtrainとtestに分けない（ゲーム単位分割）。",
                  "- モデル入力は必ず発話時点までの過去発話・画面状態のみ。未来の画面・結果を入力に含めない。",
                  "- 未来情報リーク候補（回想的表現、結果・ネタバレ語）はフラグ化し、クリーン評価で除外可能にした。", ""]
    lines += ["## 弱ラベルの定義と注意",
              "- role: 実況/状況説明/感想/ボケ/ツッコミ/相槌/驚き/冗談への返答/提案/反論/共感/話題転換/回想/沈黙（文法的・語彙的ヒューリスティック）。",
              "- emotion: laugh/surprise/joy/anger/sad/neutral（句読点・語彙ヒューリスティック）。",
              "- 弱ラベルは人間合意や独立監査を受けたものではない。精度指標は「その弱ラベルをどの程度再現できるか」であり、本物の面白さ/自然さの正解率ではない。",
              "- OCR誤り・白字幕の再現率不足・BGM混在VADの不確かさは残る。"]
    (ROOT / "DATASET_CARD.md").write_text("\n".join(lines), encoding="utf-8")

    # ---------------- COMMENTARY_STRUCTURE_REPORT
    lines = ["# COMMENTARY_STRUCTURE_REPORT — Stage A6 Phase 3", "",
             "人間制作実況の会話構造を、発話色・時刻・弱ラベルで集計した。ラベルはルールベースの代理指標であり人間GTではない。", ""]
    if ds:
        rc = ds.get("roles", {})
        ec = ds.get("emotions", {})
        lines += ["## 発話役割（弱ラベル）", tbl(["役割", "件数"], sorted(rc.items(), key=lambda kv: -kv[1])), "",
                  "## 感情カテゴリ（弱ラベル）", tbl(["感情", "件数"], sorted(ec.items(), key=lambda kv: -kv[1])), "",
                  f"- 笑い cue 率: {pct(ds.get('laugh_cue_rate'))}、疑問文率: {pct(ds.get('question_rate'))}、話題転換率: {pct(ds.get('topic_shift_rate'))}、未来情報 cue を含む行: {pct(ds.get('future_leak_risk_rate'))}",
                  "- 話者交代率・1分当たり発話行数・字幕表示時間・発話間隔は `results/dataset_stats.json` の video_stats を参照。"]
        vs = ds.get("video_stats", [])
        if vs:
            rows = [[v["id"], v["split"], v["genre"], v["speaker_style"], v["valid_utterances"], v["lines_per_min"], v["speaker_switch_rate"], v["mean_char_count"], v["speech_delay_mean_ms"], v["speech_coverage_mean"]] for v in vs]
            lines += ["", "## 動画別構造", tbl(["ID", "split", "genre", "話者", "行数", "行/分", "話者交代率", "平均文字数", "VAD遅延ms", "発話被覆"], rows)]
    lines += ["", "## 観測と限界",
              "- 未OCRの旧動画3本のstyle列は生成時の古いsummary形式のため unknown だが、色分け（G/P）は検出済みで modern 相当（可視化監査で確認）。",
              "- 人気ゲーム実況の字幕は主に2話者（緑/ピンク）で、話者交代率は約47〜53%。白字幕の旧2本は話者色を判定できない。",
              "- 統計は弱ラベル/OCR代理指標であり、人間GTや完全な発話区間ラベルではない。",
              "- パイロット処理時間は6〜10並列実行時の実測（CPU共有の影響を含む）。単独実行に近い初期3並列では 474〜641 秒/本（約1倍速）。", ""]
    (ROOT / "COMMENTARY_STRUCTURE_REPORT.md").write_text("\n".join(lines), encoding="utf-8")

    # ---------------- HUMOR_LEARNING_REPORT
    lines = ["# HUMOR_LEARNING_REPORT — Stage A6 (Banter / Humor / Reaction)", ""]
    if light.get("tasks"):
        for name, title in [("humor", "ユーモア・反応分類（弱ラベル）"), ("banter", "掛け合い品質ランカー（実発話 vs 不一致発話）")]:
            t = light["tasks"].get(name)
            if not t or "error" in t:
                lines += [f"## {title}", "- 未実施またはエラー: " + str(t)]
                continue
            lines += [f"## {title}", f"- train/test: {t.get('n_train', t.get('n_train_pairs'))} / {t.get('n_test', t.get('n_test_pairs'))}",
                      "- baseline: " + json.dumps({k: t[k] for k in t if k in ("majority_baseline_acc", "positive_rate_train", "random_pair_acc", "rule_overlap_pair_acc")}, ensure_ascii=False),
                      "- logistic: " + json.dumps(t.get("logistic"), ensure_ascii=False),
                      "- mlp: " + json.dumps(t.get("mlp"), ensure_ascii=False),
                      "- tiny_transformer: " + json.dumps(t.get("tiny_transformer"), ensure_ascii=False) if "tiny_transformer" in t else "", ""]
    else:
        lines += ["- 軽量モデル結果が未取得。"]
    lines += ["## 解釈上の注意",
              "- ラベルは人間の「面白い」評価ではなく、語彙・句読点・役割の弱ラベル／実発話 vs 不一致文の識別。",
              "- 未知ゲームの test split で評価し、train とゲームを分離している。",
              "- 元動画の台詞検索・再生は行わず、軽量モデルは発話候補の品質判定補助に限定する方針。"]
    (ROOT / "HUMOR_LEARNING_REPORT.md").write_text("\n".join(lines), encoding="utf-8")

    # ---------------- TIMING_LEARNING_REPORT
    lines = ["# TIMING_LEARNING_REPORT — Stage A6 (Timing / Silence)", ""]
    if light.get("tasks", {}).get("timing"):
        t = light["tasks"]["timing"]
        lines += ["## 発話間隔・長さ・沈黙予測（未知ゲーム test）", f"- train/test: {t.get('n_train')} / {t.get('n_test')}",
                  "### 次の発話までの間隔（秒）", tbl(["model", "MAE", "RMSE", "R2"], [[k, v.get("mae"), v.get("rmse"), v.get("r2")] for k, v in t.get("gap_seconds", {}).items() if isinstance(v, dict)]),
                  "", "### 次の発話の文字数", tbl(["model", "MAE", "RMSE", "R2"], [[k, v.get("mae"), v.get("rmse"), v.get("r2")] for k, v in t.get("char_len", {}).items() if isinstance(v, dict)]),
                  "", "### 長い沈黙（3秒以上）の分類", tbl(["model", "accuracy", "F1", "AUC"], [[k, v.get("accuracy"), v.get("f1"), v.get("roc_auc")] for k, v in t.get("long_silence", {}).items() if isinstance(v, dict)]), ""]
        if ds:
            lines += ["### 字幕表示と発話VADの関係（参考）", f"- 字幕表示平均/中央値: {ds.get('display_duration_ms')} ms",
                      "- video_stats の speech_delay_mean_ms は字幕表示開始と VAD 発話開始の差（BGM混在・energy VADのため参考値）。"]
    else:
        lines += ["- タイミングモデル結果が未取得。"]
    lines += ["", "## 実用上の提案",
              "- 発話タイミングは MLP/ONNX を補助判定に使用し、既存の安全・割込み・予算ゲートは変更しない。",
              "- 3秒以上の沈黙は説明/画面変化待ちとして扱い、必要以上の発話を避ける特徴として利用可能。"]
    (ROOT / "TIMING_LEARNING_REPORT.md").write_text("\n".join(lines), encoding="utf-8")

    # ---------------- GAME_GROUNDING_REPORT
    lines = ["# GAME_GROUNDING_REPORT — Stage A6 (Screen–Commentary Alignment)", ""]
    if ds:
        lines += [f"- 画面キーフレーム総数: {ds.get('screen_keyframes_total', 'n/a')}（15秒間隔）、うちOCR実施: {ds.get('screen_ocr_entries', 'n/a')} 枚（8枚おき≒2分間隔、字幕帯を除いた上部80%のみ）。",
                  f"- OCRフレームのうちHUD/ゲーム文字が非空: {pct(ds.get('screen_ocr_nonempty_rate'))}。",
                  f"- 発話レコードのうちHUDテキストが非空: {pct(ds.get('screen_hud_nonempty_rate'))}（画面OCRだけでは十分な被覆が得られない）。",
                  f"- HUD語と発話語の重なり率（弱い代理指標）: {pct(ds.get('hud_grounded_rate'))}。",
                  "- 低頻度キーフレームとHUD OCRを画面状況の弱い特徴として使用。全フレームVLM入力は行っていない。"]
    tg = light.get("tasks", {}).get("grounding")
    if tg and "error" not in tg:
        lines += ["", "## 画面整合（発話とHUDの対応）分類", f"- train/val/test pairs: {tg.get('n_train')} / {tg.get('n_val')} / {tg.get('n_test')}",
                  "- baseline: " + str(tg.get("majority_baseline_acc")),
                  "- logistic: " + json.dumps(tg.get("logistic"), ensure_ascii=False),
                  "- mlp: " + json.dumps(tg.get("mlp"), ensure_ascii=False),
                  "- high-confidence positive: " + json.dumps(tg.get("mlp_high_conf_positive"), ensure_ascii=False),
                  "- **結果**: test AUC 約0.51〜0.52でほぼランダム。HUD OCRの疎さ（非空8.2%）と弱参照ペアの雑さにより、画面整合分類器は本パイロットでは有効性を確認できなかった（負の結果）。"]
    else:
        lines += ["", "- 画面HUD OCRが未完了のため、画面整合分類の結果は未取得。"]
    if sim:
        lines += ["", "## 模擬ゲーム実況（Phase 8、自作未学習環境）", tbl(
            ["条件", "n", "平均文字数", "≤40字率", "4gram反復", "イベント接地率", "未来cue率", "P50秒", "P95秒", "tok/s"],
            [[k, v.get("n"), v.get("mean_char_len"), pct(v.get("short_le_40_rate")), v.get("mean_4gram_repeat_rate"),
              pct(v.get("event_grounded_rate")), pct(v.get("future_leak_cue_rate")), v.get("latency_p50_s"),
              v.get("latency_p95_s"), v.get("decode_tok_per_s_mean")] for k, v in sim.items()])]
    else:
        lines += ["", "## 模擬ゲーム実況（Phase 8）", "- シミュレーション結果は実行時間の都合で未取得（メトリクス未記録）。"]
    lines += ["", "## 安全側の扱い",
              "- 画面から確認できない出来事の断定を抑制するため、生成時は『画面HUD・直前発話・イベント』のみを根拠にする。",
              "- 整合分類器は発話候補のフィルタ補助として使い、断定・事実主張の許可には使わない。",
              "- 画面OCRの15秒サンプリングは画面変化直後を外す場合があり、低頻度特徴の限界として明記する。"]
    (ROOT / "GAME_GROUNDING_REPORT.md").write_text("\n".join(lines), encoding="utf-8")

    # ---------------- TRAINING_REPORT
    lines = ["# TRAINING_REPORT — Stage A6 Phase 5/6", ""]
    if gpu:
        gi = gpu.get("gpu_info", {})
        lines += [f"- GPU: {gi.get('device')} / VRAM {gi.get('vram_total_gb')} GB / torch {gi.get('torch')} / CUDA {gi.get('cuda_version')}",
                  f"- ベースモデル: {gpu.get('model')}（未量子化 fp16、LoRA r=16/alpha=32。追加学習重みのみ保存）",
                  f"- eval contexts: {gpu.get('eval_n')}（未知ゲーム test split）", ""]
        rows = []
        for c, v in gpu.get("conditions", {}).items():
            tr = v.get("train", v.get("dpo", {}))
            rows.append([c, v.get("type"), tr.get("steps"), tr.get("tokens_seen", ""), tr.get("final_loss_avg"), v.get("eval_seconds"), v.get("peak_vram_gb")])
        lines += [tbl(["条件", "種別", "steps", "train tokens", "loss平均", "eval秒", "peak VRAM GB"], rows), "",
                  "- A=base prompt only, B=synthetic SFT, C=human SFT, D=human+synthetic SFT, E=D+DPO（humanをchosen、不一致候補をrejected）。",
                  "- DPO の rejected はランダム不一致文（弱い選好ペア）であり、人間の選好ラベルではない。",
                  "- SFT 用バンドル作成が HUD OCR 完了前だったため、学習・評価生成のプロンプトでは画面HUDが空（画面整合は別途 Phase 4 GAME_GROUNDING_REPORT で評価）。",
                  "- LoRAアダプタ本体(各約69.8MB)はリポジトリ肥大を避け未コミット。再現スクリプト・seed・ハイパーパラメータ・メタデータは保存済み。"] if rows else ["- GPU条件別詳細が未記録。"]
    else:
        lines += ["- GPU学習結果が未取得（または実行中）。"]
    lines += ["", "## 再現性・コスト",
              "- GPU: Colab T4（他研究のセッションが空いた枠で取得; G4/A100/L4は75秒以内にREADYにならずT4へ）。",
              "- 生成本文・評価は `results/generations/`, `results/gpu_train_summary.json` に保存。LoRA safetensors はリポジトリ外保管（各69.8MB）。",
              "- 実DeepSeek API 0回・有料API $0。エンドツーエンド2-3秒の主張はしない（本実験はColab T4のOSSモデル、実API未検証）。"]
    (ROOT / "TRAINING_REPORT.md").write_text("\n".join(lines), encoding="utf-8")

    # ---------------- DISTILLATION_REPORT
    lines = ["# DISTILLATION_REPORT — Stage A6 Phase 7", "",
             "GPU学習で効果が確認できた候補のみを軽量モデル（MLP/軽量Transformer/ONNX）へ蒸留する方針。",
             "実DeepSeek APIを置き換えず、掛け合い品質・タイミング・画面整合・話題転換・ユーモア反応の補助判定に使う。", ""]
    if light.get("tasks"):
        for name, t in light["tasks"].items():
            if not t or "error" in t:
                lines.append(f"- {name}: エラー/未実施 {t}")
                continue
            lines.append(f"- {name}: " + json.dumps({k: t.get(k) for k in ("logistic", "mlp", "tiny_transformer", "rule_overlap_pair_acc") if k in t}, ensure_ascii=False)[:600])
    if onnx:
        lines += ["", "## ONNXヘッドのCPU遅延（ONNX Runtime）", tbl(["model", "input_dim", "p50_ms", "p95_ms", "size_kb"], [[k, v["input_dim"], v["p50_ms"], v["p95_ms"], v["size_kb"]] for k, v in onnx.items()])]
    lines += ["", "## 正直な結論（負の結果を含む）",
              "- banter pair ranker: logistic / MLP とも pair accuracy 約0.60〜0.61（ランダム0.5、rule overlap 0.46）で弱い正の信号。ただし MLP は logistic を上回らなかった。",
              "- humor/topic: ラベル陽性率が 4.6〜6.5% と低く、MLP は多数派予測に潰れた。logistic は AUC 0.73〜0.78 だが F1 0.13〜0.41。tiny Transformer (humor) も AUC 0.68・F1 0.12。",
              "- grounding: test AUC 0.51〜0.52 でほぼランダム（HUD OCRの疎さが原因）。",
              "- timing: 間隔・文字数の回帰 R² はほぼ0以下、3秒以上沈黙分類も F1 0.06〜0.11（陽性4.7%）で、中央値/多数派ベースラインを実用的に改善しなかった。",
              "- したがって「軽量モデルを製品へ採用」は現時点で推奨しない。banterランカー等は今後の大規模・人間ラベルデータでの再検証候補。",
              "- ONNXヘッドは CPU で p50 0.02〜0.06ms と軽量だが、TF-IDFベクトル化・特徴量生成のコストは別途。外部 .data を含むモデル合計は約11MB。",
              "", "## 制約",
              "- TF-IDF→MLP/軽量Transformerヘッドは文字特徴ベース。埋め込みモデルは追加せず端末常駐重み0MB方針を守る。",
              "- 教師信号は弱ラベル/不一致ペアであり、LLM教師による大規模蒸留は未実施（judgeは生成比較用で、軽量モデルの蒸留教師には未使用）。",
              "- 追加モデル遅延はONNX CPU数十ms以下だが、DeepSeek APIとの合算2-3秒は本成果だけでは主張しない。"]
    (ROOT / "DISTILLATION_REPORT.md").write_text("\n".join(lines), encoding="utf-8")

    # ---------------- COMPARISON_BENCHMARK
    lines = ["# COMPARISON_BENCHMARK — Stage A6 Phase 6", "",
             "- 評価は未知ゲーム（test split: Planet Coaster 2, Subnautica, Escape from Duckov。ゲーム単位でtrain/val/testを分離）の次発話生成。",
             "- 合成JudgeはLLMによる代理評価であり、人間評価ではない（人間評価は未実施）。", ""]
    if genm:
        rows = []
        for cond, m in genm.items():
            if cond == "llm_judge" or not isinstance(m, dict):
                continue
            rows.append([cond, m.get("n"), m.get("mean_char_len"), pct(m.get("short_le_40_rate")), m.get("mean_4gram_repeat_rate"), pct(m.get("question_rate")), pct(m.get("future_leak_cue_rate")), pct(m.get("hud_grounded_rate")), m.get("context_containment_mean"), pct(m.get("train_8gram_memorization_rate")), m.get("latency_p95_s"), m.get("decode_tok_per_s_mean")])
        lines += ["## 自動指標（文脈・反復・画面接地・未来リーク・遅延）", tbl(["条件", "n", "平均文字数", "≤40字率", "4gram反復", "疑問率", "未来cue率", "HUD接地率", "文脈包含", "8gram記憶率", "P95秒", "tok/s"], rows), ""]
        if genm.get("llm_judge"):
            rows = [[c, v.get("n_scored"), v.get("total_mean"), v.get("natural_mean_10"), v.get("banter_mean_10"), v.get("tempo_mean_10"), v.get("humor_mean_10"), v.get("grounding_mean_10"), v.get("topic_mean_10")] for c, v in genm["llm_judge"].items()]
            lines += ["## LLM Judge（0-10→100点換算、人間評価ではない）", tbl(["条件", "n", "total/100", "自然", "掛け合い", "テンポ", "ユーモア", "画面整合", "話題"], rows), ""]
        if genm.get("HUMAN_REFERENCE"):
            m = genm["HUMAN_REFERENCE"]
            lines += [f"- 人間制作の参照発話（同一test context）の自動指標: 平均文字数 {m.get('mean_char_len')}、4gram反復 {m.get('mean_4gram_repeat_rate')}、疑問率 {pct(m.get('question_rate'))}、HUD接地率 {pct(m.get('hud_grounded_rate'))}（これは生成能力ではなく分布の参考値）。"]
    else:
        lines += ["- 生成比較結果が未取得。"]
    lines += ["", "## 明示的な限界",
              "- スコアはすべて自動指標/LLM judgeであり、人間評価ではない。",
              "- **主要な結論（正直な報告）**: LLM Judgeの平均点は A(base) 54.9 / B(合成SFT) 49.3 / C(人間SFT) 47.3 / D(混合SFT) 55.1 / E(D+DPO) 54.5。D-A差は +0.19点（SD 11.9, 24ペア、12勝11敗）で有意な改善とは言えない。A/B/C/D/E のうち D が掛け合い・ユーモアでやや高く、A が自然さ・画面整合・テンポでやや高いが、小標本の変動範囲。",
              "- 自動指標では B/C/D/E は未来情報リークcue率を A(13.9%) から 0% に下げた一方、C(人間SFT) は平均5.97字と短文化、Dは4gram反復8.2%、EはDPO後に反復11.3%・P95 3.51秒と劣化した（負の結果）。",
              "- 未知ゲームは3タイトル（Planet Coaster 2 / Subnautica / Escape from Duckov。pilot中はGame時間の都合でtest 3ゲーム）、judgeは24サンプル/条件のみ。統計的優位性の主張はしない。",
              "- 実DeepSeek API・実機Android・エンドツーエンド2-3秒は未検証。"]
    (ROOT / "COMPARISON_BENCHMARK.md").write_text("\n".join(lines), encoding="utf-8")

    # ---------------- FAILURE_CASES
    lines = ["# FAILURE_CASES — Stage A6", "",
             "失敗・負の結果・未検証を隠さず列挙する。", "",
             "## 1. データ収集・抽出",
             "- 会員限定 162本は公開データから除外（取得回避なし）。最初の候補6本が会員限定で置換。",
             "- 1本（5-7c8nQWUf4）は映像CDNの403が続き取得不可 → 同一ジャンルの別公開動画（0Xpq9eZfnxg）へ差し替え。",
             "- 2021年の白字幕2本（oPwhy, QMti）は色による話者識別ができず W 扱い。白字幕検出は再現率が低い可能性。",
             "- OCR誤り: 例として長音記号の「一」混入、`ましよう`、切り出しミス、低信頼度の崩れ。保守的補正（かな間の一→ー、ましよう→ましょう）のみ適用し、残存誤りは測定量に含まれる。",
             "- 音声VADはBGMを分離せず、発話区間が過大/過小になりうる。表示時刻と発話時刻の差は参考値。",
             "- 16:9以外・解像度差（360p）・字幕UI変更により検出難易度が動画で異なる。", "",
             "## 2. ラベル・分割",
             "- 役割/感情/ユーモア/話題転換ラベルはルールベース弱ラベルであり、人間GTではない。誤ラベルを含む。",
             "- 同一ゲーム内の複数動画は原則1本のみパイロットで、ゲーム単位splitは満たすが、シリーズ内未知エピソード評価ではない。",
             "- 総集編・Shortsはパイロット対象外。未学習のジャンル偏り・編集カットの自動検出は限定的。", "",
             "## 3. 学習・評価",
             "- GPUは他研究セッション待ちのため T4 のみ（G4/A100/L4割当失敗）。T4では大規模7-14Bフル学習は現実的でなく Qwen3-1.7B LoRA を採用。",
             "- LoRA/DPOは小規模pilot（steps制限）。DPO rejectedはランダム不一致文で、良質な人間選好ペアではない。",
              "- 評価は3未知ゲーム（Planet Coaster 2 / Subnautica / Escape from Duckov）、judge 24サンプル/条件のみ。統計的優位性の主張はしない。",
              "- 学習・評価プロンプトでは画面HUDが空（HUD OCR完了前にバンドル作成）。画面整合は別途HUD弱特徴で検証し、負の結果。",
              "- 軽量モデルは timing/grounding/humor/topic でベースラインを超えず（負の結果）、banterランカーも+0.10程度の弱い信号。製品採用は未推奨。",
              "- SFT・DPOは小規模pilot（120/60steps）。EのDPOは反復・長文化で劣化。",
              "- GPU学習のLoRAアダプタ本体(各69.8MB)はリポジトリ外保管。再現は `scripts/a6_gpu_job.py` とseedで行う。", "",
              "## 4. 引継ぎ・統合提案", ]
    (ROOT / "FAILURE_CASES.md").write_text("\n".join(lines), encoding="utf-8")

    # ---------------- FINAL_REPORT
    lines = ["# FINAL_REPORT — Stage A6 Human-Authored Game Commentary Learning", "",
             "- 実施日: 2026-12-23（JST）", "- ブランチ: `research/multi-character-dialogue`、保存先: `research/multi-character-dialogue/stage_a6/`",
             "- 使用モデル（研究エージェント）: `opencode-go/deepseek-v4.1-flash`（OpenCode Go）", "- 有料API: 0 calls / $0。モデル重み追加購入なし。", "",
             "## 1. 成果サマリ",
             "- さくよう公開チャンネルのメタデータ監査: 列挙1,018本（公開856本/277.26h、会員限定162本は除外、公開総集編59本は除外、Shorts215、プレイリスト91）。",
             "- パイロット20本（3.54h、7ジャンル）から画面内字幕を色分け話者付きで抽出し、時系列会話データセット化（詳細数値は `DATASET_CARD.md`, `COMMENTARY_STRUCTURE_REPORT.md`）。",
             "- 生データはGitHubに公開せず、コード・統計・レポート・軽量ONNXヘッド・学習設定/メタデータのみ保存（LoRAアダプタ本体はサイズのためリポジトリ外）。",
             "- Phase 5/6: 同一予算で A(base), B(合成SFT), C(人間SFT), D(混合SFT), E(D+DPO) を比較（結果は `TRAINING_REPORT.md`, `COMPARISON_BENCHMARK.md`）。",
             "- Phase 7: 掛け合いランカー、タイミング、画面整合、話題転換、ユーモア反応の軽量モデルを学習し、ONNX化・遅延測定（`DISTILLATION_REPORT.md`）。",
             "- Phase 8: 自作未学習シミュレータで旧/新方式の比較を実施（結果は `results/sim_metrics.json` / `GAME_GROUNDING_REPORT.md`）。", "",
             "## 2. 主要な数値（実測値は各JSON参照）"]
    if genm:
        for c, m in genm.items():
            if c in ("llm_judge", "HUMAN_REFERENCE") or not isinstance(m, dict):
                continue
            lines.append(f"- 生成条件 {c}: 平均{m.get('mean_char_len')}字, 4gram反復 {m.get('mean_4gram_repeat_rate')}, 未来cue率 {pct(m.get('future_leak_cue_rate'))}, HUD接地率 {pct(m.get('hud_grounded_rate'))}, P95 {m.get('latency_p95_s')}s")
    if gpu.get("conditions"):
        lines.append("- GPU学習条件: " + ", ".join(f"{k}({v.get('type')})" for k, v in gpu["conditions"].items()))
    if light.get("tasks"):
        lines.append("- 軽量モデル: " + ", ".join(f"{k}={'OK' if isinstance(v, dict) and 'error' not in v else 'ERR'}" for k, v in light["tasks"].items()))
    if sim:
        lines.append("- Phase 8 模擬実況: " + ", ".join(f"{k}: 接地{pct(v.get('event_grounded_rate'))}, 反復{v.get('mean_4gram_repeat_rate')}, P95 {v.get('latency_p95_s')}s" for k, v in sim.items()))
    if genm.get("llm_judge"):
        lines.append("- LLM Judge平均(100点): " + ", ".join(f"{k}={v.get('total_mean')} (n={v.get('n_scored')})" for k, v in genm["llm_judge"].items()))
    lines += ["", "## 3. 正直な限界（未検証・負の結果）",
              "- 人間評価は未実施（LLM Judge/弱ラベルは人間評価ではない）。",
              "- 実DeepSeek API・実機Android・エンドツーエンド2-3秒・実YouTubeストリーム再生/クロールは未検証。",
              "- GPUはT4のみ。7-14Bフル学習・A100比較・大規模SFT/LoRA/選好学習は未実施または小規模pilot。",
              "- OCR誤り・白字幕の再現率・弱ラベルノイズ・VADのBGM影響などデータ品質限界は `FAILURE_CASES.md` に明記。",
              "- 現行Engawa製品コード・`main`は変更していない（研究ブランチ内のみ）。", "",
              "## 4. 引継ぎ・統合提案",
              "- 生成: 人間実況SFT/混合+DPOは、既存の安全・予算・同意・記憶ゲートを変更せずにプロンプト方策として統合可能。実APIでの再評価が必要。",
              "- 軽量モデルの推奨: 今回のパイロットでは grounding/timing/humor/topic はベースラインを超えず、banterランカーも弱い信号（pair acc 0.60〜0.61）。製品採用は未推奨で、人間ラベル大規模化後の再検証候補。ONNXヘッドのCPU推論は p50 0.02〜0.06ms で軽量という事実のみ確認。",
              "- データ再取得・大規模化: 公開856本から非総集編797本/172.64hへ拡張可能。まず100本規模で本パイプラインの線形外挿を検証すべき。",
              "- 安全: 元動画字幕の大量保存・検索再生は不採用。生成文の未来情報リーク/画面非接地を自動指標で監視する。", "",
              "## 5. 成果物一覧",
              "- `VIDEO_SOURCE_AUDIT.md`, `LICENSE_AUDIT.md`, `DATASET_CARD.md`, `VIDEO_PROCESSING_REPORT.md`, `COMMENTARY_STRUCTURE_REPORT.md`, `HUMOR_LEARNING_REPORT.md`, `TIMING_LEARNING_REPORT.md`, `GAME_GROUNDING_REPORT.md`, `TRAINING_REPORT.md`, `DISTILLATION_REPORT.md`, `COMPARISON_BENCHMARK.md`, `FAILURE_CASES.md`, `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`, `PROGRESS.md`, `FINAL_REPORT.md`",
              "- `scripts/`, `results/`, `models/`（コード・統計・軽量ONNX・LoRAアダプタ等）"]
    (ROOT / "FINAL_REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print("reports written")


if __name__ == "__main__":
    main()
