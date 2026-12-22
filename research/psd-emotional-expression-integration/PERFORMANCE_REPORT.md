# 性能・負荷レポート（Performance Report）

## 1. 実測値（ホスト環境・自動計測）

| 環境 / 実装 | 1判定あたり平均処理時間 | 60fps予算（16.67 ms）比 | 追加API呼び出し | 備考 |
|---|---:|---:|---:|---|
| Python 3.15 (`A_simple_label`, V1 `eval n=160`) | 2.47 µs | 0.01% | 0 | 単純辞書参照 |
| Python 3.15 (`B_intensity_fsm`, V1 `eval n=160`) | 2.45 µs | 0.01% | 0 | 強度閾値 |
| Python 3.15 (`C_context_occ`, V1 `eval n=160`) | 3.22 µs | 0.02% | 0 | OCC・活動分岐 |
| Python 3.15 (`D_consistency_guard`, V1 `eval n=160`) | 9.43 µs | 0.06% | 0 | 正規表現整合性ガード |
| Python 3.15 (`E_lite`, V1 `eval n=160`) | 6.98 µs | 0.04% | 0 | 重複抑止＋反復回避 |
| Python 3.15 (`E_full`, V1 `eval n=160`) | 8.45 µs | 0.05% | 0 | 全統合 |
| **Java 17 JVM (`PsdEmotionExpressionAdapter`, V2 `n=320`)** | **78.96 µs** | **0.47%** | **0** | `PsdEmotionExpressionAdapterTest` 実測値（初回regexウォームアップ・`reset()` 込み） |

## 2. メモリ・リソース見積もり

- **新規クラス追加サイズ**: 4クラス（`SpeechGestureConsistencyGuard`, `TemporalExpressionController`, `PsdEmotionExpressionAdapter`, `PsdEmotionDiagnostics`）。
- **追加実行時メモリ**:
  - `BodyEvidenceGate` 上限 64エントリ（30s TTL）→ 数 KB。
  - `PsdEmotionDiagnostics` メモリ内リングバッファ上限 **40件**（AI発話要約48文字以内・ユーザー発言/PII非保存・永続化ゼロ）→ 数 KB。
  - **画像・WebP・PSDの追加メモリ消費: ゼロ**。
- **GPU負荷 / 有料APIコスト**: 増加ゼロ。

## 3. 未計測事項（明記）

- **物理Android実機（ARM64）での長時間CPU・バッテリー計測は未実施**。
