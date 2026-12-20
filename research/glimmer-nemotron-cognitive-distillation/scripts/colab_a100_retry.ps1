param(
  [int]$MaxAttempts = 3,
  [int]$IntervalSeconds = 1200,
  [string]$SessionName = "engawa-glimmer-pilot",
  [string]$LogPath = "$PSScriptRoot\..\logs\a100_retry.log"
)

$ErrorActionPreference = "Continue"
$logDir = Split-Path -Parent $LogPath
if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }

function Write-Log([string]$msg) {
  $line = "[{0}] {1}" -f (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ"), $msg
  Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8
  Write-Output $line
}

for ($attempt = 1; $attempt -le $MaxAttempts; $attempt++) {
  Write-Log "attempt=$attempt/$MaxAttempts gpu=A100 session=$SessionName start"
  $output = & wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc new --gpu A100 -s $SessionName 2>&1 | Out-String
  $code = $LASTEXITCODE
  $flat = ($output -replace "\r?\n", " ").Trim()
  if ($flat.Length -gt 500) { $flat = $flat.Substring(0, 500) }
  Write-Log "attempt=$attempt exit=$code output=$flat"
  if ($code -eq 0) {
    $usage = & wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc usage 2>&1 | Out-String
    Write-Log ("SUCCESS_A100_ALLOCATED usage=" + (($usage -replace "\r?\n", " ").Trim()))
    exit 0
  }
  if ($attempt -lt $MaxAttempts) {
    Write-Log "attempt=$attempt failed; sleeping ${IntervalSeconds}s before retry"
    Start-Sleep -Seconds $IntervalSeconds
  }
}
Write-Log "EXHAUSTED attempts=$MaxAttempts; no A100 session allocated; active sessions unchanged"
exit 2
