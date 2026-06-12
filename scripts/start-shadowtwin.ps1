$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

. "$PSScriptRoot\dev-env.ps1"

$TempDir = Join-Path $Root ".tmp"
New-Item -ItemType Directory -Path $TempDir -Force | Out-Null
$WorkerLog = Join-Path $TempDir "worker-dev.log"

function Stop-ShadowTwinPort {
  param([int[]]$Ports)

  $connections = Get-NetTCPConnection -LocalPort $Ports -ErrorAction SilentlyContinue
  $processIds = $connections | Select-Object -ExpandProperty OwningProcess -Unique
  foreach ($processId in $processIds) {
    if (-not $processId) { continue }
    $orphanedChildren = Get-CimInstance Win32_Process -Filter "ParentProcessId = $processId" -ErrorAction SilentlyContinue
    foreach ($child in $orphanedChildren) {
      $childCommand = [string]$child.CommandLine
      if ($childCommand -match "uvicorn|shadowtwin_worker|multiprocessing\.spawn") {
        Stop-Process -Id $child.ProcessId -Force -ErrorAction SilentlyContinue
      }
    }

    $process = Get-CimInstance Win32_Process -Filter "ProcessId = $processId" -ErrorAction SilentlyContinue
    if (-not $process) { continue }
    $command = [string]$process.CommandLine
    if ($command -match [regex]::Escape($Root) -or $command -match "shadowtwin_worker|vite|uvicorn") {
      Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
    }
  }
}

Stop-ShadowTwinPort -Ports @(1420, 4173, 8765)

$worker = Start-Process -FilePath "powershell" `
  -ArgumentList "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", "cd '$Root'; . '$PSScriptRoot\dev-env.ps1'; pnpm run dev:worker *>&1 | Tee-Object -FilePath '$WorkerLog'" `
  -WindowStyle Hidden `
  -PassThru

try {
  $ready = $false
  for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Milliseconds 700
    try {
      $health = Invoke-RestMethod -Uri "http://127.0.0.1:8765/health" -TimeoutSec 2
      if ($health.ok) {
        $ready = $true
        break
      }
    } catch {
      if ($worker.HasExited) {
        throw "Worker exited early. See $WorkerLog"
      }
    }
  }

  if (-not $ready) {
    throw "Worker did not become ready. See $WorkerLog"
  }

  pnpm run tauri:dev
} finally {
  if ($worker -and -not $worker.HasExited) {
    Stop-Process -Id $worker.Id -Force -ErrorAction SilentlyContinue
  }
  Stop-ShadowTwinPort -Ports @(8765)
}
