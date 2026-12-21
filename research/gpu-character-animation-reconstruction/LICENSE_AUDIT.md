# LICENSE_AUDIT — モデル・外部技術・キャラクター素材の権利監査

更新: 2026-12-21  
モデル重み・外部モデルファイルは一切ダウンロード・コミットしていない（本ブランチの成果物はテキスト・CPU生成PNG/MP4のみ）。

## 1. GPUモデル候補

| モデル/配布元 | ライセンス（公式API/README確認） | gated | 製品利用上の注意 |
| --- | --- | --- | --- |
| `Qwen/Qwen-Image-Edit-2511` | Apache-2.0 | false | 研究・比較利用可。モデルカード・帰属表示・特許条項等を確認 |
| `black-forest-labs/FLUX.1-Kontext-dev` | `flux-1-dev-non-commercial-license`（other） | **auto（要同意）** | **非商用限定**。商用製品利用不可。利用前にライセンス全文と同意を確認。未取得・未実行 |
| `stabilityai/stable-diffusion-xl-base-1.0` | CreativeML OpenRAIL++-M | false | 利用制限・禁止用途あり。配布時にライセンス同梱 |
| ControlNet (`lllyasviel/ControlNet`) | Apache-2.0（GitHub API確認） | — | 条件確認のうえ研究利用 |
| IP-Adapter (`tencent-ailab/IP-Adapter`) | Apache-2.0（GitHub API確認） | — | 同上 |
| `facebook/sam2.1-hiera-large` / `facebookresearch/sam2` | Apache-2.0（HF API / GitHub API確認） | false | セグメンテーション研究利用可 |
| `Wan-AI/Wan2.2-TI2V-5B` / `Wan-Video/Wan2.2` | Apache-2.0（HF API / GitHub License.txt確認） | false | 動画生成研究利用可。モデルカード条件を確認 |

## 2. 外部アニメーション技術

| 技術 | ライセンス | 製品導入判断 |
| --- | --- | --- |
| Inochi2D / Inochi Creator | BSD-2-Clause | 方式参考は可。直接採用は別承認・ライセンス通知同梱 |
| Rive Android | MIT | 方式参考は可。直接採用は別承認 |
| Godot | MIT | 方式参考は可。直接採用しない |
| Live2D Cubism | プロプライエタリ（SDK契約） | 契約・オーナー承認が必要 |
| Spine | プロプライエタリ（Esoteric Software） | ライセンス購入・承認が必要 |

## 3. キャラクター素材

- `engawa/app/src/main/assets/characters/itako/` は既存パック。`LICENSE.md` によれば「東北イタコ」「東北三姉妹」のキャラクター権利は株式会社SSS LLCに帰属し、Engawaは非公式・非商用・無料二次創作アプリ。公式素材・公式立ち絵・第三者の二次創作イラストは不使用。既存素材は2026-12-12に開発用AIエージェント/開発者が新規制作した二次創作イラストと記載。
- 本ブランチでは既存素材を**無改変・無削除**で参照し、参照ボードと比較動画に利用した。新規キャラクターは制作していない。
- 本ブランチのコード/ドキュメントのライセンスはリポジトリの既存条件に従う。キャラクター権利はソースコードライセンスと別。

## 4. 有料API・GPU・追加課金

- 有料生成API、追加課金、外部GPU購入は未使用（0回・0円）。
- Colab GPUは利用可能条件（CU上限・30CU予備残高・既存セッション非干渉）を満たす場合のみ。今回は接続不能のため未使用（0.00 CU）。

## 5. 結論

研究段階で利用可能な候補は Qwen-Image-Edit-2511（Apache-2.0）、SDXL+ControlNet+IP-Adapter（複合ライセンス）、SAM2（Apache-2.0）、Wan2.2（Apache-2.0）。FLUX.1-Kontext-devは非商用・gatedのため製品利用候補から除外し、研究比較でも条件確認後のみとする。既存キャラクター素材の権利条件を遵守し、公式素材や無権利素材を持ち込まない。
