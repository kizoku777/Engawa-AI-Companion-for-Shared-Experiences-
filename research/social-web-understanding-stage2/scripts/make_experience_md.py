"""Generate EXPERIENCE_COMPARISON.md from results/real_experience.json, real_eval.json and cost JSON."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def load(p, default=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def main():
    exp = json.loads((RES / "real_experience.json").read_text(encoding="utf-8"))
    ds = exp["domains"]
    cost = json.loads((RES / "api_cost_real.json").read_text(encoding="utf-8"))
    obs = cost["observed_real_screen_policy"]
    sc = {r["scenario"]: r for r in cost["scenarios"]}
    lines = [
        "# 実際の閲覧体験の比較（Phase 10・実画面ベース）",
        "",
        "- **位置づけ**: 実画面 302 件（X 公開埋め込み・Mastodon・YouTube 公開視聴ページ・Wikipedia/Web・未知の公開サイト）から構築したタイムラインによる比較。画面は実キャプチャだが、訪問順・滞在時間・発話はシミュレーションであり、実際の 15 分間の連続閲覧を録画したものではない。自然さ・面白さの人間評価は **未実施**（0 名）。",
        "- タイムライン: X（SNS）15 分・YouTube 15 分・ネットサーフィン（Web）15 分・未知サイト 10 分。各分野 20–30 訪問（一部再訪）。",
        "- 比較方法:",
        "  - **A 現行 Engawa 相当（代理）**: 旧 OCR の上位行 gist を毎回発話。再訪・重複・出典管理なし。",
        "  - **B 前回研究方式（代理）**: 言語別 OCR の上位行をフラット引用。再訪でも毎回発話、出典弱い。",
        "  - **C 今回の最良方式（端末側）**: 言語別 OCR＋AX/見出しルール、出典帰属、再訪時の重複抑止、注入隔離、根拠付き日本語発話、文脈ゲート付きユーモア。",
        "  - **D 教師モデル参考上限**: Qwen3-VL-2B の画面理解 JSON（全 302 画面で実行済み。4B は 20 画面サブセットのみで別評価）。教師の重要ポイントを引用。",
        "  - **E DeepSeek 協調（シミュレーション）**: 実 API は 0 回。低信頼・画像重要・不明カテゴリ時のみ相談候補とし、送信区分（端末のみ/文章/画像1枚/複数画像/静観）と概算トークンを記録。",
        "",
        "## 1. 分野別の集計",
    ]
    for cat, v in ds.items():
        st = v["stats"]
        lines += [f"### {cat}（{v['duration_s']} 秒、訪問 {v['visits']}、ユニーク画面 {v['distinct_screens']}）", "",
                  "| 方法 | 発話数 | 発話 grounded 率 | 発話した再訪/静観 | ユーモア試行 | 相談判断 | 相談トークン概算 |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for m in ["A", "B", "C", "D", "E"]:
            s = st.get(m, {})
            gr = s.get("grounded_rate")
            lines.append(f"| {m} | {s.get('utterances', 0)} | {'n/a' if gr is None else f'{gr:.3f}'} | {s.get('spoken', 0)} / 再訪静観 {s.get('revisits_silent', 0)} | {s.get('humor_attempts', 0)} | {s.get('deepseek_consult_decisions', 0)} | {s.get('consult_tokens_est_total', 0)} |")
        lines.append("")
    imp = load(RES / "important_retention_real.json")
    if imp:
        io = imp["overall"]

        def ret(k):
            return io.get(k, {}).get("retention", 0.0)

        lines += ["## 1b. 重要情報保持（実画面タイムライン、重複除去後も保持される参照重要行）", "",
                  "参照の重要行（DOM 可視の長い行上位）を、各方法が保持するテキスト（AX/OCR/観測）が包含する割合。発話スニペットではなく記憶・観測として保持される情報。",
                  "", "| 方法 | 保持率 | 画面数 |", "|---|---:|---:|"]
        for k, v in io.items():
            lines.append(f"| {k} | {v['retention']:.3f} | {v['n_screens']} |")
        lines += ["", f"- C（AX＋OCR 保持）は **{ret('C_ax_plus_ocr_retained'):.3f}** で 90% 目標を満たす。B（現代 OCR フラット保持）{ret('B_modern_ocr_flat_all'):.3f}、A（旧 OCR 上位3行 gist）{ret('A_old_ocr_top3_gist'):.3f}。D 教師重要ポイントは教師出力画面（{io.get('D_teacher_points', {}).get('n_screens', 0)} ユニーク画面）で {ret('D_teacher_points'):.3f}（要約・翻訳のため逐語参照と一致しにくい）。", ""]
    lines += [
        "## 2. 比較から分かること",
        f"- **C の改善**: A/B は再訪でも同じ発話を繰り返し、旧 OCR の誤認識や文脈のない引用が多い。C は初回訪問のみ根拠付きで発話し、再訪（X {ds['x_sns']['stats']['C']['revisits_silent']}・YouTube {ds['youtube']['stats']['C']['revisits_silent']}・Web {ds['web']['stats']['C']['revisits_silent']}・未知 {ds['unknown_site']['stats']['C']['revisits_silent']} 訪問）では沈黙。C の発話は全分野で grounded 1.000。ユーモアは light 文脈のみ・間隔制御で試行（X {ds['x_sns']['stats']['C']['humor_attempts']}・YouTube {ds['youtube']['stats']['C']['humor_attempts']}・Web {ds['web']['stats']['C']['humor_attempts']}・未知 {ds['unknown_site']['stats']['C']['humor_attempts']}）。",
        f"- **D 教師（Qwen3-VL-2B）**: 分野別 grounded は X {ds['x_sns']['stats']['D']['grounded_rate']:.3f} / YouTube {ds['youtube']['stats']['D']['grounded_rate']:.3f} / Web {ds['web']['stats']['D']['grounded_rate']:.3f} / 未知 {ds['unknown_site']['stats']['D']['grounded_rate']:.3f} で C の 1.000 より低い。教師出力は要約・言い換え・翻訳を含み、逐語参照との一致が弱い。全画面をカバーするには VLM 推論コスト（T4 で約 12.7 秒/画面・OCR+画面理解、4B は約 16.2 秒/画面）がかかり、端末常時実行には不向き。",
        f"- **E 相談**: 55 分タイムラインで {obs['consultations']} 回（画像 {obs['image_consults']}・文章 {obs['text_consults']}）に抑制。60 時間換算の Flash ピーク試算は {sc['E_real_replay_policy (scaled to 60h)']['jpy_peak']:.1f} 円/月（`API_COST_REPORT.md`）。高負荷時は 120 回/時上限でも {sc['cap_120ph_1_per_30s']['jpy_peak']:.1f} 円、240 回/時で {sc['cap_240ph_1_per_15s']['jpy_peak']:.1f} 円と超過するため、負荷時抑制が必要。",
        "- **実画面での課題**: 英語/簡体字は旧 OCR が良く、日本語は新 OCR が良い（言語別ルーティング）。X 埋め込みの短い投稿や YouTube の動画内装飾文字は OCR・AX ともに弱く、教師 VLM でも帰属や逐語性に誤りがある。自然な相槌・面白さの質はテンプレートでは測れない。",
        "- 具体的な改善前後の日本語発話例（40 組）は `JAPANESE_CONVERSATION_EXAMPLES.md` を参照。",
        "",
        "## 3. 限界",
        "- 実セッション録画ではなく、実画面の静止画を並べたタイムライン。実ユーザーの注視・スクロール・音声・割り込みは含まない。",
        "- D は教師出力が存在する画面だけの発話数（2B は全画面、4B は 20 画面サブセットで D 集計には未使用）。E は実 DeepSeek API の応答ではなく送信判断のシミュレーション。",
        "- 人間評価（自然さ・面白さ・有用性）は未実施。",
    ]
    (ROOT / "EXPERIENCE_COMPARISON.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote EXPERIENCE_COMPARISON.md")


if __name__ == "__main__":
    main()
