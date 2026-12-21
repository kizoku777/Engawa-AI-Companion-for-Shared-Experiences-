# CU_USAGE — Colab GPU利用・予算記録

更新: 2026-12-21 23:45 JST
**総使用CU: 0.00（GPUセッション割当失敗・セッション未作成・消費なし）**

## 1. ライブ確認結果（2026-12-21 23:06〜23:45 JST）

認証済みColab CLIはWSL Ubuntu内の `/home/sou/.local/bin/colab --auth adc`（google-colab-cli 0.8.1、ADC認証）。
以前の「Colab CLIなし」という記録は誤りだったため、本記録で訂正する。

| 確認項目 | コマンド | 結果 |
| --- | --- | --- |
| CU残高・レート・割当 | `wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc usage` | **Current balance: 271.46 CU** / Usage rate: 0.00/hr / Active assignments: 0 |
| 稼働中セッション | `... sessions` | `[colab] No active sessions found on server.`（他担当セッションなし） |
| A100割当 | `... new -s engawa-itako-gpu --gpu A100` | HTTP 503（容量不足） |
| L4割当 | `... new -s engawa-itako-gpu --gpu L4` | HTTP 503（容量不足） |
| ローカルGPU | `nvidia-smi` | NVIDIA GPUなし（AMD Radeon 760M 2GBのみ、CUDA不可） |
| GPUセッション名（予定） | `engawa-itako-gpu` | **作成されず**（残存セッションなし） |

## 2. GPU割当試行ログ（すべて失敗、CU消費0）

| 時刻 (JST) | GPU | コマンド | 結果 |
| --- | --- | --- | --- |
| 23:10 | A100 | `colab --auth adc new -s engawa-itako-gpu --gpu A100` | HTTP 503 while allocating A100 |
| 23:13 | L4 | `colab --auth adc new -s engawa-itako-gpu --gpu L4` | HTTP 503 while allocating L4 |
| 23:17–23:24 | L4 ×2 | 45秒間隔の有界リトライ（2回、1回約3.5分） | 2回ともHTTP 503 |
| 23:29–23:37 | L4 ×2 | 30秒間隔（2回） | 2回ともHTTP 503 |
| 23:41 | A100 | 最終試行 | HTTP 503 |
| 23:45 | L4 | 最終試行 | HTTP 503 |

- 試行回数: A100 2回 / L4 7回（35分程度）。無限再試行・T4フォールバック・H100/G4等の未承認GPU・有料API・外部GPU購入は行っていない。
- 23:45 JST 再確認: `Current balance: 271.46 compute units` / `Usage rate: 0.00/hr` / `Active assignments: 0` / `No active sessions found on server.`
- 自分のGPUセッションは一度も作成されていないため、停止対象・停止作業なし。他担当セッションへの干渉なし。

## 3. 利用上限と遵守状況

- 初期pilot上限: 3 CU — **使用0.00 CU**（未開始）
- 総上限: 15 CU（提案値、オーナー承認なしで超過禁止）— **使用0.00 CU**
- 最低予備残高: 30 CU維持 — 残高271.46 CUのまま不変（予備比 +241.46 CU）
- 大型モデル同時常駐: なし（モデル未ダウンロード・未ロード）
- 教師モデル蒸留: 未実施（step-distillation LoRAも未使用）

## 4. 判断と次回再開時

A100/L4はいずれもColabバックエンドの容量不足（HTTP 503）で割当できなかった。指示「GPUを取得できない場合は状態保存して停止する。CPUによる代替研究を大量に行わない」に従い、**GPU生成は実行せず状態を保存して停止**した。CPUでは代替生成・代替研究を行っていない。GPU実行用スクリプト一式は `scripts/gpu/` に準備済み（実GPUでは未実行）。

次回再開時:
1. `wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc usage` と `sessions` を再確認（残高≥30+予算、他セッションなし）。
2. `colab --auth adc new -s engawa-itako-gpu --gpu A100`（優先）または `--gpu L4` を1回試行。503なら時間を置いて有界リトライ（例: 2〜3回まで）。取得できなければ再度状態保存して停止。
3. 取得後は `scripts/gpu/README.md` の順序で実行し、実使用CU・セッションID・停止確認を本ファイルへ追記する。
