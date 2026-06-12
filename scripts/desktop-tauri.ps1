$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$DesktopDir = Join-Path $Root "apps\desktop"

. "$PSScriptRoot\dev-env.ps1"

$DesktopBin = Join-Path $DesktopDir "node_modules\.bin"
$RootBin = Join-Path $Root "node_modules\.bin"
foreach ($BinDir in @($DesktopBin, $RootBin)) {
  if (Test-Path $BinDir) {
    $env:Path = "$BinDir;$env:Path"
  }
}

Set-Location $DesktopDir
$TauriCli = Join-Path $DesktopDir "node_modules\@tauri-apps\cli\tauri.js"
if (-not (Test-Path $TauriCli)) {
  throw "Tauri CLI is not installed. Run pnpm install from $Root."
}

if ($args.Count -gt 0 -and $args[0] -eq "build" -and $env:SHADOWTWIN_SKIP_WORKER_BUNDLE -ne "1") {
  & "$PSScriptRoot\build-worker-sidecar.ps1"
}

$Node = Get-Command node -ErrorAction Stop
& $Node.Source $TauriCli @args
exit $LASTEXITCODE
