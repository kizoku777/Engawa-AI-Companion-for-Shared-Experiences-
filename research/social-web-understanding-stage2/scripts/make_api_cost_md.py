"""Generate API_COST_REPORT.md from results/api_cost_real.json (0 paid API calls)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def main():
    d = json.loads((RES / "api_cost_real.json").read_text(encoding="utf-8"))
    obs = d["observed_real_screen_policy"]
    sc = {r["scenario"]: r for r in d["scenarios"]}
    a = d["assumptions"]
    pr = a["prices_usd_per_mtok"]
    rows = [
        ("E 実画面リプレイ換算（観測ポリシー）", "E_real_replay_policy (scaled to 60h)"),
        ("上限 120 回/時（30 秒に 1 回以下）", "cap_120ph_1_per_30s"),
        ("240 回/時（15 秒に 1 回）", "cap_240ph_1_per_15s"),
        ("ストレス 600 回/時（6 秒に 1 回）", "stress_600ph_1_per_6s"),
        ("デモ 10 秒ごと送信 360 回/時（画像 50%）", "naive_360ph_every_10s"),
    ]
    lines = [
        "# API コスト・DeepSeek 相談ポリシーレポート（Stage 2）", "",
        f"- **実 DeepSeek API 呼び出し: 0 回**。以下は公開価格（2026-12-20 取得の公式 `pricing.md` / `vision.md`）・為替・トークン上限からの計算ベース見積もりで、請求実績ではない。実 API 利用は事前に別途承認が必要。",
        f"- 予算前提: 1 日 2 時間 × 30 日 = **60 時間/月**、月額 **500 円以内**。画像・テキスト入力・出力・キャッシュなし・ピーク時間料金で計算。",
        f"- 価格出典: {d['pricing_source']}。為替 1 USD = **{a['fx_jpy_per_usd']} JPY**（{a['fx_source']}）。",
        f"  - `deepseek-flash`: 入力 ${pr['deepseek-flash']['in_off']}/${pr['deepseek-flash']['in_peak']}/M（off-peak/peak）、出力 ${pr['deepseek-flash']['out_off']}/${pr['deepseek-flash']['out_peak']}/M。**Vision 対応**。",
        f"  - `deepseek-v4-pro`: 入力 ${pr['deepseek-v4-pro']['in_off']}/${pr['deepseek-v4-pro']['in_peak']}/M、出力 ${pr['deepseek-v4-pro']['out_off']}/${pr['deepseek-v4-pro']['out_peak']}/M。公式価格表で **Vision 非対応**のため画像相談に不採用。",
        f"  - Vision: {a['image_token_note']}",
        f"- トークン仮定: 相談 1 回あたりテキスト入力 {a['text_input_tokens_per_consult']} tokens、出力 {a['output_tokens_per_consult']} tokens、画像 1 枚 {a['image_tokens_per_image']} tokens。キャッシュヒットなし保守側。", "",
        "## 1. 実画面タイムライン上の相談ポリシー E（シミュレーション）",
        "`scripts/real_experience_replay.py` は端末内 C（言語別 OCR＋AX/タイトル/URL ルール、重複・注入・出典ゲート）の出力から、DeepSeek 相談を 5 区分で決定論的にシミュレーションする（送信なし）:", "",
        "1. 端末のみ（送信なし） / 2. テキストのみ送信 / 3. 画像 1 枚＋テキスト / 4. 複数画像＋テキスト / 5. 送信せず静観", "",
        f"- 実画面 4 本（X 15 分・YouTube 15 分・Web 15 分・未知サイト 10 分、合計 **55 分**、実画面の静止画を並べたシミュレーションタイムライン）における実測:",
        f"  - 相談判断 **{obs['consultations']} 回**（{obs['calls_per_hour']:.2f} 回/時）: テキストのみ {obs['text_consults']} 回、画像 1 枚＋テキスト {obs['image_consults']} 回、複数画像 0 回、静観（再訪）16 回。",
        f"  - 内訳: X 0・YouTube 0・Web 5（テキスト）・未知サイト 13（テキスト）。C の AX/タイトル/URL ルールで出典が取れるようになったため、今回の観測では画像相談は 0 回。",
        f"  - ポリシー推定トークン {obs['policy_token_estimate']:,} / 55 分 → 60 時間換算 **{obs['scale_to_60h']:.2f} 倍**。", "",
        "| シナリオ（60 時間/月換算） | 相談/時 | 画像相談数 | 入力トークン/月 | 出力トークン/月 | Flash peak 円 | Flash off-peak 円 | 500 円以内（peak） |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for label, key in rows:
        r = sc[key]
        lines.append(f"| {label} | {r['calls_per_hour']:.2f} | {r['image_calls']:,} | {r['input_tokens']:,} | {r['output_tokens']:,} | **{r['jpy_peak']:,.1f} 円** | {r['jpy_off']:,.1f} 円 | {'**可**' if r['within_500_flash_peak'] else '**不可（peak）**'} |")
    lines += [
        "", f"（正確な数値は `results/api_cost_real.json`。上限 120 回/時は 500 円以内だが、240 回/時は peak {sc['cap_240ph_1_per_15s']['jpy_peak']:,.1f} 円で超過。）", "",
        "## 2. 前回（Stage 1）323.6 円 vs 高負荷 976.8 円との差の分析",
        "- 前回 E の 323.6 円は 40 分プレイでモック呼び出しを**フレーム処理ごとに計上**した影響で 792 回/時相当（528 calls/40 min、入力約 40,332 tokens）になっていた。同じ研究のストレステスト（600 回/時・大きめトークン）は 976.8 円で 500 円を超過。",
        f"- 今回の実画面ポリシーでは、端末内 C が「出典なし／カテゴリ other／OCR なし」または画像が重要な場合に限定し、**{obs['calls_per_hour']:.2f} 回/時**へ抑制。観測ベースの Flash peak 換算は **{sc['E_real_replay_policy (scaled to 60h)']['jpy_peak']:.1f} 円/月**（前回 323.6 円の約 1/7、Stage 1 高負荷 976.8 円の約 1/22）。呼び出し回数は Stage 1 相当 792 回/時から約 40 倍削減。",
        f"- ただし上限を上げるほどコストは線形に増える。**240 回/時（15 秒ごと）で peak {sc['cap_240ph_1_per_15s']['jpy_peak']:,.1f} 円**、600 回/時で {sc['stress_600ph_1_per_6s']['jpy_peak']:,.1f} 円、画像 50% のデモ 360 回/時で {sc['naive_360ph_every_10s']['jpy_peak']:,.1f} 円と 500 円を超過するため、実装時の相談抑制（レート・重要度ゲート・画像はテキストへダウングレード・送信しない選択）が必須。",
        "- ピーク/オフピーク差は 2 倍（ピーク: 01–04 / 06–10 UTC、月〜金、中国祝日除く）。オフピーク前提に依存しない。", "",
        "## 3. 実装時の予算ガード（案・未実装）",
        f"- モデルは **deepseek-flash 固定**（V4-Pro は Vision 非対応かつ高価格のため不採用）。",
        f"- ハード上限: **{d['recommended_guard']['max_calls_per_hour']} 回/時**以下、画像入力比率 ≤{int(d['recommended_guard']['max_image_share']*100)}%、画像は重要時 1 枚まで（複数画像送信は原則禁止）、テキスト入力 ≤{d['recommended_guard']['max_text_input_tokens']} tokens、出力 ≤{d['recommended_guard']['max_output_tokens']} tokens。",
        f"- 月額ハードキャップ **{d['recommended_guard']['monthly_hard_cap_jpy']} 円**（80% = {d['recommended_guard']['warn_threshold_jpy']} 円で警告、100% で送信停止）、日次ソフトキャップ {d['recommended_guard']['daily_soft_cap_jpy']} 円。",
        "- 過負荷・バックプレッシャー時: 画像相談をテキストのみ→端末のみ→静観の順にダウングレード。raw 動画・音声・全フレーム・スクロール画像・認証情報は送信しない（既存 `PrivacySanitizer`/`RuntimeBudget` を想定）。",
        "- 画像/入力の送信前に本文確認ダイアログ、送信回数・トークン・概算費用のみ記録。API キーは端末に置かない。", "",
        "## 4. 未検証・制約",
        "- 実 DeepSeek API の品質・遅延・課金・キャッシュ・レート制限は未検証。公開 Qwen3-VL-2B/4B の結果は DeepSeek の代理にならない（別モデル・別価格）。",
        "- 画像トークン数は入力画像サイズ依存の近似。小画像でも 1024 程度になり得るが、上限保守側で見積もった。",
        f"- E の相談判断はルールベースのシミュレーションであり、実会話での「相談すべきか」の妥当性は人間評価未実施。{obs['calls_per_hour']:.2f} 回/時は実 55 分の静止画タイムライン由来で、live 60 時間の分布ではない。",
        "- 価格・為替は 2026-12-20 時点。改定・為替変動で変わり得る。", "",
    ]
    (ROOT / "API_COST_REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print("wrote API_COST_REPORT.md")


if __name__ == "__main__":
    main()
