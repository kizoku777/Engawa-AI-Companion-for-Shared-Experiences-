# 署名と APK の受け渡し

更新 2026-12-29 · v0.7.0-preview（versionCode 7）

> **公開 v0.6.0-preview 以前を利用中の方へ**　証明書が異なるため、上書きインストールできません。アンインストールでアプリ内のデータが消えます。先に記憶を書き出し、失いたくないデータが残る場合は旧版を削除しないでください。

## v0.7.0-preview の確認方法

[公開プレビュー](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.7.0-preview) の APK と同名の `.sha256` を同じディレクトリに置きます。Android SDK の build-tools 35.0.0 で証明書を確認できます。

```sh
sha256sum -c Engawa-0.7.0-preview.apk.sha256
apksigner verify --verbose --print-certs Engawa-0.7.0-preview.apk
```

公開証明書の SHA-256 は `4008192751742ddbe4dab86bd88e9f70737e180da28d39160bf737aef8292dab` です。APK ファイルの SHA-256 はビルドにより変わります。公開証明書は、アプリ ID `dev.muse.plus` を引き継ぐ今後の更新のために固定します。ファイルや署名が一致しない場合はインストールを中止してください。

## 方針

- v0.7.0-preview 以降の公開用 release APK は、Engawa 専用の**継続署名鍵**（PKCS12、RSA 4096 bit、alias `engawa`）で署名します。同じアプリ ID・署名鍵で versionCode を上げた版へは、アンインストールせずに上書き更新できます。
- 秘密鍵とパスワードは、GitHub の Actions Secrets（`ENGAWA_KEYSTORE_B64`、`ENGAWA_KEYSTORE_PASSWORD`）と、オーナーが管理するオフラインのバックアップにだけ置きます。リポジトリ、Artifact、ログには入れません。
- 署名は `Engawa APK` ワークフローの `release-signed-apk` ジョブで行います。このジョブは署名用スクリプトだけを取得し、Gradle（プロジェクトのビルドコード）を実行しません。鍵は一時ファイルに書き出して apksigner に渡し、終了時に削除します。
- 公開してよい証明書の SHA-256 を `engawa/ci/release-signing-cert.sha256` に記録済みです。固定値が欠落・不正な場合や登録した鍵と異なる場合は署名ジョブが失敗します。
- 署名方式は APK Signature Scheme v2 と v3（minSdk 34）。v3 は将来の鍵の切り替え（ローテーション）にも対応しています。

## 旧版の署名鍵は使えるか

以下は旧公開 APK の署名です。v0.6.0-preview は 2026-12-29 に公開 APK を取得して `apksigner verify --print-certs` で再確認しました。ファイルの SHA-256 は `0b2bc64e7016eb9f5fc8fcf63b550d82ae046b86b34c4966332ef1915b4b6ee9` です。

| 版 | 証明書 DN | 証明書 SHA-256 |
| --- | --- | --- |
| v0.3.1-preview | CN=Android Debug | `35b08c9eb583d876358264524e8b8acff22bd6f292e375c2cda5455d5b4c8a9e` |
| v0.4.0-preview | CN=Android Debug | `2276b4c39cc31f82e177b00971f391eb7f88de1e4b84446defa89bd46934b0c2` |
| v0.5.0-preview | CN=Android Debug | `afe3721caa64812ed288294e7935155f68f8ca4d0f2607012e3b15f2d8a7455a` |
| v0.5.1-preview | CN=Android Debug | `dc1a4163cd10a497770e199913ca455bfc3357463599406a5d89f8affe0143c6` |
| v0.6.0-preview | C=US, O=Android, CN=Android Debug | `377452817c191a776a57d413c77dd1c6f47ad0537d88a644f0b3bfb8ca712a97` |

## 旧公開版からの移行

1. 旧版の「設定 → 記憶の管理・バックアップ（JSON）→ JSON 書き出し」で、アプリ専用領域の外に保存します。個人情報が含まれ得るため、ファイルは公開しないでください。
2. 書き出したファイルが開けること、内容とサイズを確認します。公開 v0.6 の書き出しは記憶最大1万件です。v0.7 の取り込みは1ファイル4,000,000バイト以下、1万件以下です。全データの移行を保証するものではありません。
3. 下記のデータが消えても支障がない場合だけ旧版をアンインストールし、署名確認済みの APK をインストールします。
4. 同じ設定画面で JSON を取り込み、内容を確認します。必要に応じて接続先・API キー・権限を設定します。機密情報のマスキングにより取り込み時に本文が変わる場合があります。

## JSON で引き継げるものと制限

0.5.1 以降の「設定 → 記憶の管理・バックアップ → JSON 書き出し」で書き出せるのは、記憶（長期・学習・共同体験・目標・未解決の疑問・要約）だけです。無効化した記憶、AI の推測と確信度、更新日時は保たれます。

次のものは JSON に含まれず、アンインストールすると消えます。

- 会話の履歴
- 作品ごとの物語記憶と関係性
- 共同体験の日記
- キャラクターの生活・気分の状態
- 設定（送信許可、予算上限など）
- 登録した API キー
- API の使用量の累計

再インストール後に、設定と API キーは登録し直してください。

## 継続署名鍵（登録済み）

オーナー向けの初回手順を記録します。**Engawa 本体では再生成・上書きしないでください。** GitHub Actions で署名した APK の証明書と固定値は照合済みです。Actions Secrets はバックアップを取り出す機能を提供していません。オフライン保管の有無は CI から確認できないため、オーナーが既存の保管物と復旧手順を確認してください。秘密鍵やパスワードをチャット、Issue、ログ、リポジトリへ添付しないでください。

1. 自分のパソコン（JDK の `keytool` が使えるもの）で、Git の作業ディレクトリの外で実行します。

   ```bash
   bash engawa/ci/new-signing-key.sh ~/engawa-signing
   ```

2. GitHub のリポジトリで Settings → Secrets and variables → Actions → New repository secret を開き、次の2つを登録します。
   - `ENGAWA_KEYSTORE_B64`：`engawa-release.p12.base64` の中身
   - `ENGAWA_KEYSTORE_PASSWORD`：`engawa-release.password` の中身
3. `engawa-release.p12` と `engawa-release.password` を、2か所以上のオフラインの場所（暗号化した USB メモリとパスワード管理ソフトなど）に保管します。**失うと、それ以降の版で上書き更新ができなくなります。**
4. 表示された証明書の SHA-256（公開してよい値）を `engawa/ci/release-signing-cert.sha256` に記録してコミットします。
5. 次の push から、`release-signed-apk` ジョブが継続署名の APK を作ります。

## APK のダウンロード（GitHub Actions の Artifact）

1. リポジトリの Actions → 「Engawa APK」→ 対象の実行を開きます（GitHub へのログインが必要です）。
2. 実行の概要（Summary）に、APK のファイル名、サイズ、SHA-256、署名証明書の SHA-256 が表示されます。
3. 下部の Artifacts から次のいずれかを取得します。
   - `Engawa-<版>-<コミット>`：継続署名の APK。上書き更新できます（保存期間 90 日）。
   - `Engawa-<版>-<コミット>-debug`：この実行だけの一時デバッグ鍵で署名した APK。次の版への上書き更新はできません（保存期間 14 日）。
4. ZIP を展開すると、APK、`.sha256`、`SIGNING-CERT.txt`、`ASSET_LICENSE.md`、`THIRD_PARTY_NOTICES.md` が入っています。`sha256sum -c Engawa-….apk.sha256` で照合してから端末に入れてください。

Artifact の作成だけでは GitHub Release は公開されません。公開時は検証済み APK を再署名せずリリースに添付します。キャラクター素材は、公開済みのプレビュー版と同じく非商用・無料配布の条件で同梱しています（`RIGHTS_AND_DISTRIBUTION.md`、`ASSET_LICENSE.md`）。

## 更新の検証（GitHub Actions、Android 15 エミュレーター）

`signed-install` は署名済み release APK を別ジョブで検証します。新規導入、起動、再インストールのほか、versionCode 7 では旧公開 v0.6 の上書きが拒否されることを確かめます。保持期限内は同じ継続鍵の CI 用ビルド `9d452c9`（versionCode 6、一般配布していないもの）からの上書きも確認します。実行ログに `PASS pinned v6 CI build` がある場合だけ、異なる版の継続鍵試験を実施済みと数えます。この試験では更新後の起動を確認します。記憶復元の試験とは別です。


[候補版 8ba0e80 の実行記録](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/52442271089/job/162230199999) では、旧公開版の上書き拒否、同じ継続鍵での versionCode 6 → 7 の更新と起動、新規インストールと再インストールを Android 15 エミュレーターで確認しました。

`upgrade-from-051` ジョブ（`ci/prepare-upgrade.sh`、`ci/check-upgrade.sh`）が、公開中の 0.5.1-preview APK（SHA-256 `09940282…2e8879` を照合）を使って次を確認します。署名には、その場で作って破棄する試験用の鍵を使います。

1. 公開中の 0.5.1（CI のデバッグ鍵）に、別の鍵の現行版は上書きできないこと。
2. 0.5.1 自身のコードで記憶・設定・物語記憶・日記・生活状態・予算の使用額を書き、JSON を書き出すこと。0.5.1 のソースに書き込み用の試験 `ci/upgrade/SeedFrom051.java` だけを加えて実行します。
3. 同じ鍵での上書き更新と、更新直後にデータが1バイトも変わらないこと。初回起動では、内蔵 Qwen から「端末内のみ」への移行と、モデル削除の確認ダイアログが表示されることを確認します。確認するまでファイルは消えません。権限・送信許可・予算上限・今月の使用額の引き継ぎ、上限 0 での停止、端末内のみで AI を試行しないこと、v3 人格状態の保存も確認します。
4. 強制停止の後、新しいプロセスで人格状態・生活・気分が同じ値で読み戻されること。
5. アンインストールと新規インストールの後、0.5.1 の JSON を取り込むと全件が戻り、2回取り込んでも重複しないこと。
