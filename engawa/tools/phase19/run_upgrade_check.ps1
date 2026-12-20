# Phase 19: Windows/PowerShell port of ci/check-upgrade.sh for the dedicated Phase 19 Android 15 AVD.
# Disposable keys are generated under %TEMP%\opencode\phase19-upgrade-lab, used only for this check and deleted.
# Never commit keys; never point this at a physical device or another owner's emulator.
param(
    [string]$Serial = "emulator-5598",
    [string]$OldApk = "$env:TEMP\opencode\engawa-upgrade\Engawa-0.5.1-preview.apk",
    [string]$OldTestApk = "$env:TEMP\opencode\engawa-upgrade\old051\engawa\app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk",
    [string]$NewApk = "$PSScriptRoot\..\..\app\build\outputs\apk\debug\app-debug.apk",
    [string]$NewTestApk = "$PSScriptRoot\..\..\app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk"
)
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = New-Object System.Text.UTF8Encoding($false)

$sdk = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } else { Join-Path $env:LOCALAPPDATA "Android\Sdk" }
$adb = Join-Path $sdk "platform-tools\adb.exe"
$signer = Join-Path $sdk "build-tools\35.0.0\apksigner.bat"
$keytool = Join-Path $env:JAVA_HOME "bin\keytool.exe"
if (-not (Test-Path $keytool)) { $keytool = "keytool" }
$pkg = "dev.muse.plus"
$runner = "dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner"
$pinned = "09940282e8784df164e707b978ab6786fe6b62c86dd5de5bed3366c80e2e8879"

function Say([string]$line) { Write-Output $line }
function Fail([string]$line) { Write-Output "::error::$line"; exit 1 }
function Adb([string[]]$adbArgs) { & $adb -s $Serial @adbArgs }
function Instrument([string]$cls, [string]$stage = "") {
    $a = @("shell", "am", "instrument", "-w", "-e", "class", $cls)
    if ($stage) { $a += @("-e", "upgradeStage", $stage) }
    $a += $runner
    $out = (& $adb -s $Serial @a 2>&1 | Out-String)
    $out = $out -replace "`r", ""
    $lines = $out -split "`n" | Where-Object { $_ -ne "" }
    $lines | Select-Object -Last 40 | ForEach-Object { Say $_ }
    if ($out -notmatch "(?m)^OK \(1 test\)") { Fail "$cls failed" }
}
function DoneMarker([string]$stage) {
    & $adb -s $Serial shell run-as $pkg test -f "files/upgrade-051/done-$stage" | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "stage $stage did not run (skipped?)" }
}
function ExpectRejected([string]$apk, [string]$label) {
    $o = Join-Path $lab "install-out.txt"; $e = Join-Path $lab "install-err.txt"
    $p = Start-Process -FilePath $adb -ArgumentList @("-s", $Serial, "install", "-r", $apk) -NoNewWindow -Wait -PassThru `
        -RedirectStandardOutput $o -RedirectStandardError $e
    $out = ((Get-Content -Raw -ErrorAction SilentlyContinue $o) + " " + (Get-Content -Raw -ErrorAction SilentlyContinue $e)) -replace "\s+", " "
    if ($p.ExitCode -eq 0) { Fail "An APK with another key replaced the installed app ($label)" }
    if ($out -notmatch "INSTALL_FAILED_UPDATE_INCOMPATIBLE") { Fail $out.Trim() }
    Say "rejected as expected ($label): $($out.Trim())"
}
function Key([string]$name, [string]$lab) {
    $chars = "abcdef0123456789"; $pass = -join (1..48 | ForEach-Object { $chars[(Get-Random -Maximum $chars.Length)] })
    & $keytool -genkeypair -storetype PKCS12 -keystore (Join-Path $lab "$name.p12") -storepass $pass -alias check `
        -keyalg RSA -keysize 3072 -validity 2 -dname "CN=Engawa upgrade check (disposable)" 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "keytool failed for $name" }
    [System.IO.File]::WriteAllText((Join-Path $lab "$name.pass"), "$pass`n")
}
function Sign([string]$name, [string]$inputApk, [string]$outputApk, [string]$lab) {
    & $signer sign --ks (Join-Path $lab "$name.p12") --ks-key-alias check --ks-pass "file:$(Join-Path $lab "$name.pass")" --out $outputApk $inputApk 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $outputApk)) { Fail "apksigner failed for $outputApk" }
}
function SendFile([string]$local, [string]$remote, [string]$lab) {
    $tmp = Join-Path $lab ("push-" + [System.IO.Path]::GetFileName($local))
    Copy-Item $local $tmp -Force
    & $adb -s $Serial push $tmp "/data/local/tmp/p19-upgrade-push.json" | Out-Null
    & $adb -s $Serial shell "run-as $pkg mkdir -p files/upgrade-051" | Out-Null
    & $adb -s $Serial shell "run-as $pkg cp /data/local/tmp/p19-upgrade-push.json $remote" | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "could not place $remote" }
    & $adb -s $Serial shell "rm -f /data/local/tmp/p19-upgrade-push.json" | Out-Null
}
function PullFile([string]$remote, [string]$local, [string]$lab) {
    $tmp = Join-Path $lab ([System.IO.Path]::GetFileName($local))
    $bytes = & $adb -s $Serial exec-out run-as $pkg cat $remote
    if ($LASTEXITCODE -ne 0) { Fail "could not pull $remote" }
    # exec-out through PowerShell captures lines; re-join with LF (JSON/DB snapshots used by the test are text).
    $text = ($bytes -join "`n") + "`n"
    [System.IO.File]::WriteAllText($local, $text, (New-Object System.Text.UTF8Encoding($false)))
}

if ((& $adb -s $Serial shell getprop ro.kernel.qemu).Trim() -ne "1" -and (& $adb -s $Serial shell getprop ro.boot.qemu).Trim() -ne "1") { Fail "not an emulator: $Serial" }
if (-not (Test-Path $OldApk)) { Fail "missing old APK: $OldApk" }
if (-not (Test-Path $OldTestApk)) { Fail "missing old test APK: $OldTestApk" }
if (-not (Test-Path $NewApk)) { Fail "missing new APK: $NewApk" }
if (-not (Test-Path $NewTestApk)) { Fail "missing new test APK: $NewTestApk" }
$oldHash = (Get-FileHash $OldApk -Algorithm SHA256).Hash.ToLower()
if ($oldHash -ne $pinned) { Fail "0.5.1-preview APK checksum mismatch ($oldHash)" }
Say "started=$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') serial=$Serial old_sha256=$oldHash"

$lab = Join-Path $env:TEMP "opencode\phase19-upgrade-lab"
if (Test-Path $lab) { Remove-Item $lab -Recurse -Force }
New-Item -ItemType Directory -Force -Path $lab | Out-Null
try {
    Key "check" $lab; Key "other" $lab
    Sign "check" $OldApk (Join-Path $lab "old.apk") $lab
    Sign "check" $OldTestApk (Join-Path $lab "old-test.apk") $lab
    Sign "check" $NewApk (Join-Path $lab "new.apk") $lab
    Sign "check" $NewTestApk (Join-Path $lab "new-test.apk") $lab
    Sign "other" $NewApk (Join-Path $lab "other.apk") $lab
    Say "signed disposable check/other APKs in temp lab (keys are temporary, never committed)"

    # 1. Published 0.5.1 (CI debug key) cannot be updated by a build with another key.
    # Remove both app and instrumentation packages first so an existing differently-signed test APK
    # from the regular device regression cannot block the old test APK install.
    & $adb -s $Serial uninstall $pkg 2>&1 | Out-Null
    & $adb -s $Serial uninstall "$pkg.test" 2>&1 | Out-Null
    & $adb -s $Serial install $OldApk 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "could not install published 0.5.1-preview" }
    ExpectRejected (Join-Path $lab "new.apk") "published 0.5.1-preview -> 0.6 check-signed"
    & $adb -s $Serial uninstall $pkg 2>&1 | Out-Null

    # 2. 0.5.1 (check-signed copy) writes its own data with user-granted permissions.
    & $adb -s $Serial install (Join-Path $lab "old.apk") 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "could not install check-signed 0.5.1" }
    & $adb -s $Serial install -r -t (Join-Path $lab "old-test.apk") 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "could not install old test APK" }
    & $adb -s $Serial shell pm grant $pkg android.permission.RECORD_AUDIO | Out-Null
    & $adb -s $Serial shell pm grant $pkg android.permission.POST_NOTIFICATIONS | Out-Null
    & $adb -s $Serial shell appops set $pkg SYSTEM_ALERT_WINDOW allow | Out-Null
    & $adb -s $Serial shell settings put secure enabled_accessibility_services "$pkg/$pkg.ScreenAccess" | Out-Null
    & $adb -s $Serial shell settings put secure accessibility_enabled 1 | Out-Null
    Instrument "dev.muse.plus.SeedFrom051#seedAsA051User"
    foreach ($f in @("export.json", "entries.json", "narrative.json", "prefs.json")) {
        PullFile "files/upgrade-051/$f" (Join-Path $lab $f) $lab
    }
    $memories = (Get-Content -Raw -Encoding UTF8 (Join-Path $lab "export.json") | ConvertFrom-Json).Count
    Say "0.5.1 seed exported $memories memories"

    # 3. Another key still cannot replace it, and the data is untouched.
    ExpectRejected (Join-Path $lab "other.apk") "other-key 0.6 while 0.5.1 data present"
    & $adb -s $Serial shell run-as $pkg test -f databases/muse.db | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "0.5.1 database missing after rejected install" }
    Say "0.5.1 data/DB stayed in place after rejected other-key install"

    # 4. Same key: update in place, then the 0.6 checks.
    & $adb -s $Serial install -r (Join-Path $lab "new.apk") 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "same-key in-place update failed" }
    $ver = (& $adb -s $Serial shell dumpsys package $pkg | Out-String)
    if ($ver -notmatch "versionName=0\.6\.0-dev") { Fail "versionName is not 0.6.0-dev after update" }
    & $adb -s $Serial install -r -t (Join-Path $lab "new-test.apk") 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "could not install new test APK" }
    Instrument "dev.muse.plus.UpgradeFrom051Test#updatedOver051" "updated"
    DoneMarker "updated"
    Say "same-key in-place update 0.5.1-preview -> 0.6.0-dev (check-signed): updatedOver051 passed"

    # 5. Force stop: a new process reads the persona state back unchanged.
    & $adb -s $Serial shell am force-stop $pkg | Out-Null
    Start-Sleep -Seconds 1
    $pidText = (& $adb -s $Serial shell pidof $pkg | Out-String).Trim()
    if ($pidText) { Fail "package still running after force-stop pid=$pidText" }
    Instrument "dev.muse.plus.UpgradeFrom051Test#restartedAfterForceStop" "restarted"
    DoneMarker "restarted"
    Say "force-stop + restartedAfterForceStop passed"

    # 6. Fresh install + import of the 0.5.1 JSON export (path when old key differs).
    & $adb -s $Serial uninstall $pkg 2>&1 | Out-Null
    & $adb -s $Serial install (Join-Path $lab "new.apk") 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "fresh install of new APK failed" }
    SendFile (Join-Path $lab "export.json") "files/upgrade-051/export.json" $lab
    Instrument "dev.muse.plus.UpgradeFrom051Test#reinstalledAndImported051Export" "reinstalled"
    DoneMarker "reinstalled"
    Say "fresh 0.6 install + 0.5.1 JSON import: all $memories memories restored without duplicates"

    Say "UPGRADE_CHECK_PASS"
    Say "finished=$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
} finally {
    if (Test-Path $lab) { Remove-Item $lab -Recurse -Force -ErrorAction SilentlyContinue }
}
