<#
.SYNOPSIS
  Start Waypoint offline (in-memory store, Annterra bundle, pinned business clock, no network).

.DESCRIPTION
  Starts the API on 127.0.0.1:8000 and the web app on 127.0.0.1:5173, both in the foreground of
  this window. Ctrl+C stops both. Reset between rehearsals with:  pwsh demo/reset-demo.ps1

  Every cloud setting is blanked for the child processes; the API refuses to start in demo mode if
  any cloud setting, hosted-environment variable or non-loopback bind is present.
#>
[CmdletBinding()]
param(
  [int]$ApiPort = 8000,
  [int]$WebPort = 5173,
  [string]$LogDir = (Join-Path ([IO.Path]::GetTempPath()) "waypoint-offline")
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$apiDir = Join-Path $repo "apps\waypoint\api"
$webDir = Join-Path $repo "apps\waypoint\web"
$bindHost = "127.0.0.1"

function Test-PortFree([int]$Port) {
  $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
  try { $listener.Start(); return $true } catch { return $false } finally { $listener.Stop() }
}

function Wait-Http([string]$Url, [int]$TimeoutSeconds, [System.Diagnostics.Process]$Process) {
  $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
  while ((Get-Date) -lt $deadline) {
    if ($Process.HasExited) { return $false }
    try {
      $null = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
      return $true
    } catch { Start-Sleep -Milliseconds 500 }
  }
  return $false
}

function Stop-Tree([System.Diagnostics.Process]$Process) {
  if ($Process -and -not $Process.HasExited) {
    & taskkill.exe /PID $Process.Id /T /F *> $null
  }
}

foreach ($port in $ApiPort, $WebPort) {
  if (-not (Test-PortFree $port)) {
    throw "Port $port is already in use. Stop whatever is listening there and try again."
  }
}

if (-not (Test-Path (Join-Path $webDir "node_modules"))) {
  Write-Host "Installing web dependencies (one time)..."
  Push-Location $webDir
  try { npm ci --no-audit --no-fund | Out-Host } finally { Pop-Location }
}

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$apiLog = Join-Path $LogDir "api.log"
$webLog = Join-Path $LogDir "web.log"

# Blank every cloud setting so a stray .env or shell variable can't reach Azure.
$cloudSettings = @(
  "APP_DATABASE_CONNECTION", "APP_DATABASE_BOOTSTRAP_CONNECTION",
  "APP_ONELAKE_WORKSPACE", "APP_ONELAKE_LAKEHOUSE",
  "APP_FOUNDRY_ENDPOINT", "APP_AZURE_OPENAI_ENDPOINT",
  "APP_LEDGERFIELD_SEED_URI", "APP_LEDGERFIELD_SEED_PATH", "APP_STORAGE_CONNECTION"
)
foreach ($name in $cloudSettings) { Set-Item -Path "env:$name" -Value "" }
Get-ChildItem env: | Where-Object { $_.Name -like "OTEL_*" -or $_.Name -like "APPLICATIONINSIGHTS_*" -or $_.Name -like "ASPIRE_*" } |
  ForEach-Object { Remove-Item -Path "env:$($_.Name)" }

$env:APP_DEMO_MODE = "true"
$env:APP_DEMO_BIND_HOST = $bindHost
$env:APP_LOCAL_AUTH_ENABLED = "true"
$env:APP_MSAL_BEARER_VALIDATION_ENABLED = "false"
$env:APP_API_KEY_AUTH_ENABLED = "false"
$env:WAYPOINT_MSAL_ENABLED = "false"
$env:WAYPOINT_LOCAL_BUNDLE = "1"
$env:WAYPOINT_LOCAL_USER_EMAIL = "efe@caldova.com"
$env:WAYPOINT_LOCAL_USER_NAME = "Efe Abugo"
$env:API_ENDPOINT_HTTP = "http://${bindHost}:$ApiPort"

$api = $null
$web = $null
try {
  Write-Host "Starting API on http://${bindHost}:$ApiPort (log: $apiLog)"
  $api = Start-Process -FilePath "uv" -WorkingDirectory $apiDir -NoNewWindow -PassThru `
    -RedirectStandardOutput $apiLog -RedirectStandardError "$apiLog.err" `
    -ArgumentList @("run", "--frozen", "uvicorn", "app.main:app", "--host", $bindHost, "--port", "$ApiPort", "--workers", "1")
  if (-not (Wait-Http "http://${bindHost}:$ApiPort/api/demo/status" 90 $api)) {
    Get-Content "$apiLog.err" -Tail 40 -ErrorAction SilentlyContinue | Out-Host
    throw "The API did not start. See $apiLog.err"
  }

  Write-Host "Starting web on http://${bindHost}:$WebPort (log: $webLog)"
  $web = Start-Process -FilePath "npm.cmd" -WorkingDirectory $webDir -NoNewWindow -PassThru `
    -RedirectStandardOutput $webLog -RedirectStandardError "$webLog.err" `
    -ArgumentList @("run", "dev", "--", "--host", $bindHost, "--port", "$WebPort", "--strictPort")
  if (-not (Wait-Http "http://${bindHost}:$WebPort/" 120 $web)) {
    Get-Content "$webLog.err", $webLog -Tail 40 -ErrorAction SilentlyContinue | Out-Host
    throw "The web app did not start. See $webLog"
  }

  $status = Invoke-RestMethod "http://${bindHost}:$ApiPort/api/demo/status"
  Write-Host ""
  Write-Host "Waypoint is ready (offline):  http://${bindHost}:$WebPort/" -ForegroundColor Green
  Write-Host "  signed in as  : $($status.identity.email)"
  $toronto = [System.TimeZoneInfo]::FindSystemTimeZoneById("Eastern Standard Time")
  $businessNow = [System.TimeZoneInfo]::ConvertTime([DateTimeOffset]$status.now, $toronto)
  Write-Host "  business date : $($businessNow.ToString('yyyy-MM-dd HH:mm')) America/Toronto"
  Write-Host "  manifest      : sha256 $($status.manifest_sha256)"
  Write-Host "  reset         : pwsh demo/reset-demo.ps1"
  Write-Host "  stop          : Ctrl+C"
  Write-Host ""

  while (-not $api.HasExited -and -not $web.HasExited) { Start-Sleep -Seconds 1 }
  if ($api.HasExited) { Write-Warning "The API exited. See $apiLog.err" }
  if ($web.HasExited) { Write-Warning "The web app exited. See $webLog" }
}
finally {
  Stop-Tree $web
  Stop-Tree $api
}
