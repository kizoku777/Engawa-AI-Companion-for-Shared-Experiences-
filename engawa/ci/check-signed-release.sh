#!/usr/bin/env bash
# Disposable Android 15 emulator only. No signing material or Gradle on this runner.
set -euo pipefail
: "${SIGNED_APK_DIR:?}"
[[ "${ANDROID_SERIAL:-}" == emulator-5556 && "${GITHUB_ACTIONS:-}" == true ]]
pkg=dev.muse.plus
tools="$ANDROID_HOME/build-tools/35.0.0"
code=$(awk '$1=="versionCode" {print $2; exit}' app/build.gradle)
version=$(sed -n "s/^ *versionName '\(.*\)'$/\1/p" app/build.gradle)
apk="$SIGNED_APK_DIR/Engawa-${version}-${GITHUB_SHA:0:7}.apk"
pin=$(<ci/release-signing-cert.sha256)
[[ "$pin" =~ ^[a-f0-9]{64}$ ]]
verify_cert() {
  local cert
  cert=$("$tools/apksigner" verify --print-certs "$1" | sed -n 's/^Signer #[0-9]* certificate SHA-256 digest: //p')
  [[ "$cert" == "$pin" ]] || { echo '::error::Wrong release certificate'; exit 1; }
}
verify_cert "$apk"
(cd "$SIGNED_APK_DIR" && sha256sum -c "$(basename "$apk").sha256")
"$tools/zipalign" -c 4 "$apk"
"$tools/aapt" dump badging "$apk" > "$RUNNER_TEMP/badging.txt"
grep -F "package: name='$pkg' versionCode='$code' versionName='$version'" "$RUNNER_TEMP/badging.txt"
if grep -q '^application-debuggable' "$RUNNER_TEMP/badging.txt"; then exit 1; fi

launch() {
  local output
  adb shell am force-stop "$pkg"
  output=$(adb shell am start -W -n "$pkg/.MainActivity" | tr -d '\r')
  echo "$output"
  grep -Fq 'Status: ok' <<<"$output"
  # Detect failures after the first draw as well as immediate launcher errors.
  sleep 4
  adb shell pidof "$pkg"
  adb shell dumpsys activity activities > "$RUNNER_TEMP/activities.txt"
  grep -E '(topResumedActivity|mResumedActivity|ResumedActivity).*dev[.]muse[.]plus/[.]MainActivity' "$RUNNER_TEMP/activities.txt"
}
if [[ "$code" == 7 ]]; then
  # Old public release has an unrelated ephemeral signer. Never advise users to overwrite it.
  old="$RUNNER_TEMP/old-public.apk"
  curl --proto '=https' --retry 3 -fsSL -o "$old" \
    'https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/download/v0.6.0-preview/Engawa-0.6.0-preview.apk'
  echo "0b2bc64e7016eb9f5fc8fcf63b550d82ae046b86b34c4966332ef1915b4b6ee9  $old" | sha256sum -c -
  adb install "$old"
  if output=$(adb install -r "$apk" 2>&1); then echo '::error::Unexpected upgrade of public v0.6'; exit 1; fi
  grep -F INSTALL_FAILED_UPDATE_INCOMPATIBLE <<<"$output"
  adb uninstall "$pkg"
fi
prior="$RUNNER_TEMP/previous/Engawa-0.6.0-dev-9d452c9.apk"
if [[ -f "$prior" && "$code" == 7 ]]; then
  # This CI build has versionCode 6 and the pinned signer. It was never the public v0.6 release.
  echo "fef9d9d46ed2f8c528e55d1c8d2848a9843c23670a4202263484885019e85379  $prior" | sha256sum -c -
  verify_cert "$prior"
  adb install "$prior"
  adb shell dumpsys package "$pkg" | grep -F 'versionCode=6 '
  launch
  adb install -r "$apk"
  adb shell dumpsys package "$pkg" | grep -F "versionCode=$code "
  launch
  echo "PASS pinned v6 CI build -> signed versionCode $code via adb install -r"
  adb uninstall "$pkg"
else
  echo "No retained versionCode 6 CI input. Skipping the cross-version probe."
fi
adb install "$apk"
launch
adb install -r "$apk"
launch
echo 'PASS clean install, launch and same-version reinstallation of signed public APK'
