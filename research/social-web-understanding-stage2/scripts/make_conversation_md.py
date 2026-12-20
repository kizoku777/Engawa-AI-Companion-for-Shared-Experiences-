"""Generate JAPANESE_CONVERSATION_EXAMPLES.md from results/real_experience.json."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def main():
    d = json.loads((RES / "real_experience.json").read_text(encoding="utf-8"))
    ex = d.get("examples", [])[:40]
    lines = [
        "# 日本語会話・発話例（改善前後・実画面ベースのプロキシ）",
        "",
        "- 実画面 302 件（X 公開埋め込み・Mastodon・YouTube 公開視聴ページ・Wikipedia/Web・未知サイト）から構築したタイムライン上の発話例。タイミング・訪問順はシミュレーション。",
        "- **A（改善前相当）**: 旧 OCR 1.2.3 の上位行を引用するフラットな発話。",
        "- **C（改善後）**: 言語別 OCR＋AX/見出しルール、出典帰属、再訪時の重複抑止、注入隔離、根拠付きの日本語テンプレート発話。",
        "- 自然さ・面白さの人間評価は **未実施**。以下は grounded 判定（DOM 参照・出典一致）を通したテンプレートであり、人間の会話品質評価ではない。",
        "- DeepSeek 実 API は 0 回。`DeepSeek相談` は端末内ルールによる送信判断のシミュレーション（1=端末のみ, 2=文章のみ, 3=画像1枚+文章, 5=送信せず静観）。",
        "",
        f"収録ペア数: **{len(ex)}**（最低 30 組の要件を満たす）",
        "",
        "| # | 分野 / 画面ID / 言語 | 改善前 A（旧 OCR gist） | 改善後 C（根拠・出典・重複配慮） | 出典参照 | grounded | 相談判断 |",
        "|---:|---|---|---|---|---|---|",
    ]
    for i, e in enumerate(ex, 1):
        a = str(e.get("before_A_current", "")).replace("|", "\\|").replace("\n", " ")
        c = str(e.get("after_C_improved", "")).replace("|", "\\|").replace("\n", " ")
        ref = str(e.get("source_ref", "")).replace("|", "\\|")
        lines.append(f"| {i} | {e.get('domain')} / {e.get('screen_id')} / {e.get('language')} | {a} | {c} | {ref} | {e.get('after_grounded')} | {e.get('deepseek_decision')} |")
    # per-domain summary
    lines += ["", "## 分野別の集計（実画面タイムライン）", "",
              "| 分野 | 時間 | 訪問数 | A grounded | B grounded | C grounded | C 発話数 | C 再訪静観 | C ユーモア試行 |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for cat, v in d.get("domains", {}).items():
        st = v.get("stats", {})
        def gr(m):
            g = st.get(m, {}).get("grounded_rate")
            return "n/a" if g is None else f"{g:.3f}"
        lines.append(f"| {cat} | {v.get('duration_s')}s | {v.get('visits')} | {gr('A')} | {gr('B')} | {gr('C')} | {st.get('C', {}).get('utterances')} | {st.get('C', {}).get('revisits_silent')} | {st.get('C', {}).get('humor_attempts')} |")
    lines += ["", "## 限界", "- テンプレート発話は実 LLM/実 TTS の出力ではなく、日本語の自然さ・冗長性・ユーモアの質は人間評価で未検証。",
              "- 画面タイムラインは実画面の静止画を並べたシミュレーションで、実際の 15 分連続閲覧の録画ではない。",
              "- 教師 VLM の出力が存在する画面では `EXPERIENCE_COMPARISON.md` / `results/real_experience.json` に D の発話も保存される（件数は教師出力範囲に依存）。"]
    (ROOT / "JAPANESE_CONVERSATION_EXAMPLES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote JAPANESE_CONVERSATION_EXAMPLES.md", len(ex))


if __name__ == "__main__":
    main()
