param()

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $ProjectRoot ".runtime\eventflow-pids.json"

if (-not (Test-Path -LiteralPath $PidFile)) {
    Write-Host "No EventFlow PID file found."
    exit 0
}

$services = Get-Content -Raw -Encoding UTF8 $PidFile | ConvertFrom-Json
foreach ($service in $services) {
    $process = Get-Process -Id $service.pid -ErrorAction SilentlyContinue
    if ($process) {
        Stop-Process -Id $service.pid -Force
        Write-Host "Stopped $($service.name) ($($service.pid))"
    }
}
Remove-Item -LiteralPath $PidFile -Force
