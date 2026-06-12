param(
  [switch]$CpuOnly
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$WorkerDir = Join-Path $Root "services\python-worker"
$TauriDir = Join-Path $Root "apps\desktop\src-tauri"
$BinaryDir = Join-Path $TauriDir "binaries"

. "$PSScriptRoot\dev-env.ps1"

function Invoke-Checked {
  param(
    [string]$FilePath,
    [string[]]$Arguments
  )

  & $FilePath @Arguments
  if ($LASTEXITCODE -ne 0) {
    throw "$FilePath exited with code $LASTEXITCODE"
  }
}

$rustInfo = & rustc -Vv
$hostLine = $rustInfo | Select-String "host:" | Select-Object -First 1
if (-not $hostLine) {
  throw "Could not determine Rust target triple from rustc -Vv."
}
$targetTriple = $hostLine.Line.Split(" ", [System.StringSplitOptions]::RemoveEmptyEntries)[1]
$extension = if ($IsWindows -or $env:OS -eq "Windows_NT") { ".exe" } else { "" }

$syncArgs = @("--directory", $WorkerDir, "sync", "--extra", "dev", "--extra", "audio", "--extra", "package")
if (-not $CpuOnly) {
  $syncArgs += @("--extra", "gpu")
}
Invoke-Checked "uv" $syncArgs

$distDir = Join-Path $WorkerDir "dist"
$workDir = Join-Path $WorkerDir "build\pyinstaller"
$entryPoint = Join-Path $WorkerDir "src\shadowtwin_worker\worker_main.py"

$pyinstallerArgs = @(
  "--noconfirm",
  "--clean",
  "--onefile",
  "--name", "shadowtwin-worker",
  "--distpath", $distDir,
  "--workpath", $workDir,
  "--collect-data", "shadowtwin_worker",
  "--collect-all", "uvicorn",
  "--collect-all", "ctranslate2",
  "--collect-all", "faster_whisper",
  "--collect-all", "sounddevice",
  "--collect-all", "soundcard",
  "--exclude-module", "torch",
  "--exclude-module", "torchaudio",
  "--exclude-module", "torchvision",
  "--exclude-module", "tensorflow",
  "--hidden-import", "uvicorn.logging",
  "--hidden-import", "uvicorn.loops.auto",
  "--hidden-import", "uvicorn.protocols.http.auto",
  "--hidden-import", "uvicorn.protocols.websockets.auto",
  "--hidden-import", "uvicorn.lifespan.on"
)

if (-not $CpuOnly) {
  $pyinstallerArgs += @("--collect-all", "nvidia")
}

$pyinstallerArgs += $entryPoint
$runArgs = @("--directory", $WorkerDir, "run", "pyinstaller") + $pyinstallerArgs
Invoke-Checked "uv" $runArgs

New-Item -ItemType Directory -Force -Path $BinaryDir | Out-Null
$builtExe = Join-Path $distDir "shadowtwin-worker$extension"
if (-not (Test-Path $builtExe)) {
  throw "Worker sidecar was not created: $builtExe"
}

$targetExe = Join-Path $BinaryDir "shadowtwin-worker-$targetTriple$extension"
Copy-Item -LiteralPath $builtExe -Destination $targetExe -Force
Write-Host "ShadowTwin worker sidecar ready: $targetExe"
