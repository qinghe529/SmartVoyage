param(
    [string]$Python = $env:EVENTFLOW_PYTHON
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PackageRoot = Split-Path -Parent $ProjectRoot
$RuntimeDir = Join-Path $ProjectRoot ".runtime"
$LogDir = Join-Path $ProjectRoot "logs"
New-Item -ItemType Directory -Force -Path $RuntimeDir, $LogDir | Out-Null

if (-not $Python) {
    $Python = (Get-Command python -ErrorAction Stop).Source
}
if (-not (Test-Path -LiteralPath $Python)) {
    throw "Python executable not found: $Python"
}

$services = @(
    @{ Name = "ticket-mcp";  Module = "SmartVoyage.mcp_server.mcp_ticket_server" },
    @{ Name = "weather-mcp"; Module = "SmartVoyage.mcp_server.mcp_weather_server" },
    @{ Name = "order-mcp";   Module = "SmartVoyage.mcp_server.mcp_order_server" },
    @{ Name = "ticket-agent";  Module = "SmartVoyage.a2a_server.ticket_server" },
    @{ Name = "weather-agent"; Module = "SmartVoyage.a2a_server.weather_server" },
    @{ Name = "order-agent";   Module = "SmartVoyage.a2a_server.order_server" }
)

$started = @()
foreach ($service in $services) {
    $stdout = Join-Path $LogDir "$($service.Name).out.log"
    $stderr = Join-Path $LogDir "$($service.Name).err.log"
    $process = Start-Process `
        -FilePath $Python `
        -ArgumentList @("-m", $service.Module) `
        -WorkingDirectory $PackageRoot `
        -WindowStyle Hidden `
        -RedirectStandardOutput $stdout `
        -RedirectStandardError $stderr `
        -PassThru
    $started += [pscustomobject]@{
        name = $service.Name
        pid = $process.Id
        stdout = $stdout
        stderr = $stderr
    }
    Start-Sleep -Milliseconds 700
    if ($process.HasExited) {
        throw "$($service.Name) exited early. Check $stderr"
    }
}

$webOut = Join-Path $LogDir "streamlit.out.log"
$webErr = Join-Path $LogDir "streamlit.err.log"
$web = Start-Process `
    -FilePath $Python `
    -ArgumentList @(
        "-m", "streamlit", "run", "SmartVoyage/app.py",
        "--server.address", "127.0.0.1",
        "--server.port", "8501",
        "--server.headless", "true"
    ) `
    -WorkingDirectory $PackageRoot `
    -WindowStyle Hidden `
    -RedirectStandardOutput $webOut `
    -RedirectStandardError $webErr `
    -PassThru
$started += [pscustomobject]@{
    name = "streamlit"
    pid = $web.Id
    stdout = $webOut
    stderr = $webErr
}

$started | ConvertTo-Json | Set-Content -Encoding UTF8 (Join-Path $RuntimeDir "eventflow-pids.json")
Start-Sleep -Seconds 2
Write-Host "EventFlow started."
Write-Host "Web: http://127.0.0.1:8501"
Write-Host "Logs: $LogDir"
