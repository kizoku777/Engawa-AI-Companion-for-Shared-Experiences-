# Android向け独立推論試作（製品未統合）

このディレクトリは `research/gpu-emotional-expression-policy` の研究用・独立試作です。`engawa/` 配下の製品コード、Antigravity worktree、`PsdTachieDrawable` の描画曲線には触れていません。

## 構成

| ファイル | 役割 |
|---|---|
| `src/dev/muse/research/emotionpolicy/PolicyInput.java` | Androidで取得可能な実行時入力（ラベル・教師専用情報なし） |
| `src/dev/muse/research/emotionpolicy/PolicyDecision.java` | 18プリセット/既存モーションに限定した出力契約 |
| `src/dev/muse/research/emotionpolicy/FeatureConstants.java` | `features.py` から自動生成した同一キーワード・語彙（`scripts/generate_java_constants.py`） |
| `src/dev/muse/research/emotionpolicy/EmotionPolicyRuntime.java` | EPM1 int8 MLPの純Java推論（ネットワーク・Androidフレームワーク非依存） |
| `src/dev/muse/research/emotionpolicy/EmotionPolicyCli.java` | 研究用TSV CLI（Python/Javaパリティ・JVMホスト遅延計測用） |
| `src/dev/muse/research/emotionpolicy/EmotionPolicyRuntimeTest.java` | 依存なしの契約テスト |

## コンパイル・テスト（デスクトップJVM 17）

```powershell
javac -encoding UTF-8 -d results/java_classes android/src/dev/muse/research/emotionpolicy/*.java
java -cp results/java_classes dev.muse.research.emotionpolicy.EmotionPolicyRuntimeTest models/weak_all/mlp_100kb
python scripts/verify_java_parity.py models/weak_all/mlp_100kb
```

`models/.../mlp_*/` には以下が必要です:
- `model.bin`（EPM1 int8重み）
- `runtime.txt`（次元・クラス順・特徴量名）
- `meta.json`（学習履歴・サイズ・SHA-256）

## モデルの読み込み（Android統合時）

```java
// 研究用イメージ。製品への接続はAntigravity統合ハンドオフ参照。
EmotionPolicyRuntime rt = EmotionPolicyRuntime.load(
        assets.open("emotion_policy/runtime.txt"),
        assets.open("emotion_policy/model.bin"));
PolicyInput in = new PolicyInput();
in.activity = activity;
in.userUtterance = userUtterance;
in.characterUtterance = characterUtterance;
// Engawa既存の Mood/Occ/Continuity/Bond/AdaptiveProfile の値を設定（無ければ既定値）
PolicyDecision d = rt.predict(in);
// d.preset は既存18プリセットのみ。d.gesture は既存motion。
// 安全ガード（duplicate/contested/低確信/distress/勉強・読書静観/認識訂正）は
// Antigravityの SpeechGestureConsistencyGuard / TemporalExpressionController を優先する。
```

## 安全境界

- `EmotionPolicyRuntime` は **18プリセットと対応motion以外を返さない**（`FeatureConstants` に固定）。
- 追加API呼び出し・ネットワークアクセスなし。
- 画像・PSD/WebPデータを含まない。
- プライバシー・同意・削除・拒否・予算の決定論的ゲートを置き換えない。学習モデルはこれらを判断・迂回しない。
- Method F（ルール＋小型モデル）では、安全条件では既存ルール/`PsdEmotionExpressionAdapter`側を優先し、非ガード時のみ本ランタイムの出力を使う。
- 実機Android（ARM64）でのレイテンシ・メモリ・発熱は**未計測**。下記はデスクトップJVMホスト計測。

## 検証結果

`scripts/verify_java_parity.py` が `test_ood` 200場面でPython参照実装と比較し、`results/java_parity_*.json` に一致率・最大差・JVMホストのp50/p95/p99を保存します。実測値は [`../ANDROID_RUNTIME_REPORT.md`](../ANDROID_RUNTIME_REPORT.md) を参照。
