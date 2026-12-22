# 性能・負荷レポート（Performance Report）

## 1. 実測値（ホスト環境・自動計測）

| 環境 / 実装 | 1判定あたり平均処理時間 | 60fps予算（16.67 ms）比 | 追加API呼び出し | 備考 |
|---|---:|---:|---:|---|
| Python 3.15 (`A_simple_label`, `eval n=160`) | 2.47 µs | 0.01% | 0 | 単純辞書参照 |
| Python 3.15 (`B_intensity_fsm`, `eval n=160`) | 2.45 µs | 0.01% | 0 | 強度閾値 |
| Python 3.15 (`C_context_occ`, `eval n=160`) | 3.22 µs | 0.02% | 0 | OCC・活動分岐 |
| Python 3.15 (`D_consistency_guard`, `eval n=160`) | 9.43 µs | 0.06% | 0 | 正規表現整合性ガード |
| Python 3.15 (`E_lite_no_memory_persona`, `eval n=160`) | 11.66 µs | 0.07% | 0 | 重複抑止＋反復回避 |
| Python 3.15 (`E_full_integrated`, `eval n=160`) | 7.07 µs | 0.04% | 0 | 全統合 |
| **Java 17 JVM (`PsdEmotionExpressionAdapter`, `eval n=160`)** | **79.94 µs** | **0.48%** | **0** | `PsdEmotionExpressionAdapterTest` 実測値（初回regexウォームアップ・`reset()` 込みのコールド平均） |

## 2. メモリ・リソース見積もり

- **新規クラス追加サイズ**: 3クラス計 ~16 KB（バイトコード）。
- **追加実行時メモリ**:
  - `BodyEvidenceGate` 上限 64エントリ（30s TTL）→ 数 KB。
  - コンパイル済み正規表現 `Pattern` 14個 → 数十 KB。
  - **画像・WebP・PSDの追加メモリ消費: ゼロ**（既存 `PsdTachieDrawable` の 28 MB LRU キャッシュをそのまま再利用）。
- **GPU負荷**: 増加なし（画像・動画生成ゼロ）。
- **ネットワーク / 有料APIコスト**: 増加ゼロ。

## 3. 未計測事項（明記）

- **Android実機（ARM64）上でのCPU/バッテリー長時間計測は未実施**。ホストJVMでの `79.94 µs`（ウォームアップ込み）は十分軽量だが、実機での `expressionUpdate` ループ負荷計測は今後の受入試験項目とする。
