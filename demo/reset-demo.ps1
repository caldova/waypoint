<#
.SYNOPSIS
  Reset offline Waypoint to its seeded state (same ids, same timestamps, business clock re-pinned).

.DESCRIPTION
  Cancels any in-flight replayed run, rebuilds the in-memory store from the Annterra bundle and
  re-anchors the business clock. Safe to run any number of times while demo/run-demo.ps1 is up.
#>
[CmdletBinding()]
param([int]$ApiPort = 8000)

$ErrorActionPreference = "Stop"
$status = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$ApiPort/api/demo/reset"
$c = $status.counts
Write-Host "Reset done. Business date $($status.now); manifest sha256 $($status.manifest_sha256)"
Write-Host "  invoices $($c.invoices), agent runs $($c.agent_runs), cases $($c.cases), drafts $($c.drafts)"
Write-Host "Reload the browser tab to pick up the reset."
