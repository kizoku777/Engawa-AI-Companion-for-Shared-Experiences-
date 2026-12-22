#!/usr/bin/env python3
"""Generate Phase 1 audit and license reports from collected metadata."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def hms(sec: int) -> str:
    m, s = divmod(int(sec), 60)
    return f"{m}m{s:02d}s"


def main() -> None:
    audit = json.loads((RESULTS / "channel_audit.json").read_text(encoding="utf-8"))
    pilot = audit["pilot"]
    lines = []
    lines.append("# VIDEO_SOURCE_AUDIT — Stage A6 (さくよう / @sakuyou)")
    lines.append("")
    lines.append("- 監査日: 2026-12-23 JST")
    lines.append("- 対象: 公開 YouTube チャンネル `https://www.youtube.com/@sakuyou`（channel_id `UCmUZv71jJwIqer1aTEbJFmg`）")
    lines.append("- 調査手段: yt-dlp OSS による公開メタデータ列挙のみ（動画・音声本体、非公開/会員限定コンテンツの取得・回避は行わない）。")
    lines.append("- メタデータ生データ: `stage_a6/data/raw_meta/channel_videos.json`, `channel_playlists.json`, `channel_shorts.json`, `members_only_ids.json`。集計は `stage_a6/results/channel_audit.json`。")
    lines.append("")
    lines.append("## 1. チャンネル規模（公開メタデータ集計）")
    lines.append("")
    lines.append("| 区分 | 本数 | 総時間 | 備考 |")
    lines.append("|---|---:|---:|---|")
    lines.append(f"| チャンネル Videos タブ列挙 | 1,018 | 303.64 h | `availability=subscriber_only` を含む |")
    lines.append(f"| **公開視聴可能**（`subscriber_only` を除外） | **{audit['public_videos']}** | **{audit['public_hours']} h** | 本研究の母集団 |")
    lines.append(f"| メンバー限定（`subscriber_only`） | {audit['subscriber_only_videos']} | {audit['subscriber_only_hours']} h | 公開データから除外。取得試行・回避なし |")
    lines.append(f"| 公開の総集編候補（タイトルに総集編/まとめ等） | {audit['public_compilation_candidates']} | {audit['public_compilation_hours']} h | 個別動画との重複のため学習から除外 |")
    lines.append(f"| 公開・非総集編 | {audit['public_non_compilation_videos']} | {audit['public_non_compilation_hours']} h | 個別エピソード候補 |")
    lines.append(f"| Shorts タブ列挙 | 215 | — | 母集団外（縦型クリップ） |")
    lines.append(f"| プレイリスト | {audit['public_playlists']} | — | シリーズ/ゲーム別のグループ情報として利用 |")
    lines.append("")
    lines.append(f"- 公開動画の長さ: 中央値 {audit['public_duration_median_min']} 分、平均 {audit['public_duration_mean_min']} 分。")
    lines.append("- 重複タイトル: 3 グループ・6 本を検出（同名別アップロードの可能性）。学習時は動画 ID とタイトル正規化の両方で重複を除外する。")
    lines.append("- 主なゲーム/シリーズ（公開動画タイトルの括弧トークン上位）: " + ", ".join(f"{k}({v})" for k, v in audit["top_public_bracket_tokens"][:18]))
    lines.append("- ジャンル傾向: 経営・シミュレーション、サバイバル、探索、ストラテジー、パズル、アクション、日常/生活シミュレーション。")
    lines.append("- 話者構成: チャンネル説明は「ぼすちゃんと茜ちゃん」。公開動画のタグには `紲星あかり` / `琴葉茜` / `ボイロ実況` が含まれる。")
    lines.append("  - 2022 年以降の多くの動画では、字幕が緑フィル / ピンク（マゼンタ）フィルの 2 色に分かれ、発話者交代と一致する（パイロット抽出で実測）。")
    lines.append("  - 2021 年の一部動画は白文字＋黒縁取りの字幕で色分けがない（パイロットで白字幕スタイルを検出）。")
    lines.append("")
    lines.append("## 2. パイロット 20 本（公開・非総集編・7ジャンル）")
    lines.append("")
    lines.append(f"合計 {len(pilot['videos'])} 本 / {pilot['total_duration_hours']} 時間。会員限定 (subscriber_only)・総集編・Shorts は除外。")
    lines.append("")
    lines.append("| # | 動画ID | 時間 | ジャンル | サブジャンル | タイトル |")
    lines.append("|---:|---|---:|---|---|---|")
    for i, v in enumerate(pilot["videos"], 1):
        lines.append(f"| {i} | `{v['id']}` | {hms(v['duration_sec'])} | {v['genre']} | {v['subgenre']} | {v['title']} |")
    lines.append("")
    lines.append("### 選定基準")
    lines.append("- 公開動画のみ。2 人以上の掛け合いが豊富な動画を優先し、1 人実況・古い字幕スタイルも比較対象として含める。")
    lines.append("- 経営シミュレーション / サバイバル / 探索 / アクション / 戦略 / パズル / 日常・生活シミュレーションを網羅。")
    lines.append("- 各動画は異なるゲームタイトル（20 タイトル）とし、後段の未知ゲーム評価でゲーム/シリーズ単位の分割を可能にする。")
    lines.append("- 総集編候補 59 本（公開分）は個別動画の再編集・重複を含むため学習・評価対象から除外し、重複検出は動画 ID + タイトル正規化 + 音声/字幕類似で行う。")
    lines.append("")
    lines.append("## 3. 処理前の推定と実測（Phase 2 で更新）")
    lines.append("- パイロット 20 本の実処理時間・OCR 件数・字幕抽出精度・話者識別精度・CU 消費は `VIDEO_PROCESSING_REPORT.md` と `results/pilot_processing_metrics.json` に実測値を記載する。")
    lines.append("- 初期のローカル実測では 1 本 10 分動画の字幕変化検出は約 10〜15 秒、OCR は変化行のみ（約 100〜250 行）に対して PaddleOCR 日本語 CPU で行う。")
    lines.append("")
    lines.append("## 4. 制約・注意")
    lines.append("- メタデータは 2026-12-23 時点の公開情報。公開状態・タイトルは将来変化しうる。")
    lines.append("- 動画本数・時間はチャンネル Videos タブの列挙に基づく。非公開・削除済み・メンバー限定は含めない（`subscriber_only` は除外）。")
    lines.append("- 字幕は VOICEROID 等の音声を人間が編集したものではなく、動画編集者が画面に表示したテロップを対象とする。音声の全文字起こしは標準としない。")
    lines.append("")
    (ROOT / "VIDEO_SOURCE_AUDIT.md").write_text("\n".join(lines), encoding="utf-8")

    lic = f"""# LICENSE_AUDIT — Stage A6

- 監査日: 2026-12-23 JST
- 対象: さくよう（`https://www.youtube.com/@sakuyou`）の公開実況動画を教師データとした研究。

## 1. 利用根拠（ユーザー申告）
- 本研究指示において、対象チャンネルの動画は「二次利用可能。GPU、AI による学習の許可済み」と明記されている（ユーザー提供条件）。
- 本研究はこの申告に基づき、研究目的の範囲で公開動画をローカル/Colab 上で解析・学習に利用する。
- チャンネル固有の権利・利用規約・各ゲームの利用規約は別途確認が必要であり、本監査は法律意見ではない。

## 2. 権利保護対象への配慮
- **元動画・音声・字幕の生データは GitHub に保存・公開しない。** 動画・音声ファイルと抽出字幕 JSONL はリポジトリ外のローカルキャッシュ（例: `%TEMP%/opencode/a6/media`, `extract_full`）にのみ置き、`.gitignore` と保存スクリプトでリポジトリへ入れない。
- GitHub へ保存するのは、再現用コード、集計統計、評価指標、学習済み軽量モデル/アダプタ（権利上問題のない範囲）、研究レポート、短い匿名化された分析例に限る。
- 学習データセットは元動画の台詞を大量に検索・再生する用途に使わない。Phase 7 の軽量モデルは応答/品質判定器としてのみ利用し、元動画の台詞検索 DB は成果物に含めない。
- 元動画の台詞の暗記・再現率を評価指標として測定し、高い再現が懸念される場合は採用しない。

## 3. キャラクター・素材・OSS
- 立ち絵・BGM・効果音など動画内の第三者素材は動画から分離・再配布しない。字幕抽出と画面イベントの統計解析に限定する。
- 研究で利用する OSS（yt-dlp, FFmpeg, PaddleOCR/PaddlePaddle, OpenCV, PyTorch, Transformers, ONNX Runtime 等）は各ライセンスに従う。ライセンス詳細は `LICENSE_AUDIT.md` に追記する。
- 追加学習するモデルのベース（例: Qwen3 系 Apache-2.0 等）はライセンスを確認し、モデルカードに明記する。有料 API は使用しない（$0 / 0 calls）。

## 4. 個人情報・安全
- 公開動画の字幕・画面には個人情報が含まれないことを前提とするが、抽出テキストは外部送信せず、レポートでは必要に応じて短い例のみ掲載する。
- プロンプトインジェクション・不適切発言は学習データ選別で除外/隔離し、失敗事例は匿名化して報告する。
- 公開・配布・main へのマージは行わない（研究ブランチのみ）。
"""
    (ROOT / "LICENSE_AUDIT.md").write_text(lic, encoding="utf-8")
    print("wrote VIDEO_SOURCE_AUDIT.md and LICENSE_AUDIT.md")


if __name__ == "__main__":
    main()
