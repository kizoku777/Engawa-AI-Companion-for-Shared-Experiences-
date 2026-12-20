param(
    [string]$AppBuild = "engawa/app/build",
    [string]$OutDir = "engawa/quality/t3-parallel/agent3"
)

# Offline QA summarizer: aggregates Gradle JVM test XML and Android lint XML.
# Does not run Gradle and does not modify app sources.
$ErrorActionPreference = "Stop"

$testDir = Join-Path $AppBuild "test-results/testDebugUnitTest"
$lintXml = Join-Path $AppBuild "reports/lint-results-debug.xml"
if (-not (Test-Path $testDir)) { throw "test results not found: $testDir" }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$xmls = Get-ChildItem $testDir -Filter "TEST-*.xml"
$tests = 0; $failures = 0; $errors = 0; $skipped = 0
$failed = @()
foreach ($x in $xmls) {
    [xml]$doc = Get-Content $x.FullName -Encoding UTF8
    $s = $doc.testsuite
    $tests += [int]$s.tests; $failures += [int]$s.failures
    $errors += [int]$s.errors; $skipped += [int]$s.skipped
    if ([int]$s.failures -gt 0 -or [int]$s.errors -gt 0) { $failed += $s.name }
}
$jvm = [ordered]@{
    suites = $xmls.Count; tests = $tests; failures = $failures; errors = $errors; skipped = $skipped
    failedSuites = $failed
}
$jvmPath = Join-Path $OutDir "jvm-summary.generated.json"
$jvm | ConvertTo-Json -Depth 4 | Set-Content -Path $jvmPath -Encoding UTF8
Write-Output "JVM: $($xmls.Count) suites / $tests tests / $failures failed / $errors errors / $skipped skipped"

if (Test-Path $lintXml) {
    [xml]$lint = Get-Content $lintXml -Encoding UTF8
    $issues = @($lint.issues.issue)
    $errCount = @($issues | Where-Object { $_.severity -eq "Error" -or $_.severity -eq "Fatal" }).Count
    $warnCount = @($issues | Where-Object { $_.severity -eq "Warning" }).Count
    Write-Output "lint: $errCount errors, $warnCount warnings"
} else {
    Write-Output "lint xml not found: $lintXml"
}
