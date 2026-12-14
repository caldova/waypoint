# Reset the Ch2-1 demo for a fresh take: close the demo app, reset Waypoint, check Efe's app, relaunch.
param(
    [string]$Kit  = "$env:USERPROFILE\GHCP-Demo-Kit\v2.2\x64",
    [string]$Pack = (Join-Path $PSScriptRoot "toronto-ch2-1-v2")
)

Get-Process github -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -like "$Kit\*" } |
    ForEach-Object { Stop-Process -Id $_.Id -Force }
Start-Sleep -Seconds 2

try {
    $r = Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/demo/reset -TimeoutSec 10
    "Waypoint reset (generation $($r.generation), now $($r.now))"
} catch {
    Write-Warning "Waypoint isn't running. Start it: cd `$env:USERPROFILE\.copilot\copilot-worktrees\caldova_waypoint\sethjuarez-probable-happiness; pwsh demo/run-demo.ps1"
}

try {
    Invoke-WebRequest http://localhost:5179 -TimeoutSec 8 -UseBasicParsing | Out-Null
    "Efe's app OK on :5179"
} catch {
    Write-Warning "Efe's app isn't running. Start it from Efe's supplier-rate-check folder: npx vite --port 5179 --strictPort"
}

Start-Process -FilePath "$Kit\github.exe" -ArgumentList "--demo", "`"$Pack`""
"Demo app relaunched. Reload any Waypoint tab."
