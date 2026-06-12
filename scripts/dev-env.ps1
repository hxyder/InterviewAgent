$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$env:RUSTUP_HOME = Join-Path $root ".tools\rustup"
$env:CARGO_HOME = Join-Path $root ".tools\cargo"
$env:UV_CACHE_DIR = Join-Path $root ".cache\uv"
$env:UV_PYTHON_INSTALL_DIR = Join-Path $root ".tools\uv-python"
$env:PNPM_STORE_DIR = Join-Path $root ".cache\pnpm-store"
$env:HF_HOME = Join-Path $root ".cache\huggingface"
$env:HF_HUB_CACHE = Join-Path $env:HF_HOME "hub"
$env:XDG_CACHE_HOME = Join-Path $root ".cache"

function Normalize-Path {
  $seen = @{}
  $items = New-Object System.Collections.Generic.List[string]
  foreach ($item in ($env:Path -split ";")) {
    $entry = $item.Trim()
    if (-not $entry) { continue }
    $key = $entry.TrimEnd("\").ToLowerInvariant()
    if ($seen.ContainsKey($key)) { continue }
    $seen[$key] = $true
    $items.Add($entry)
  }
  $env:Path = ($items -join ";")
}

function Add-PathFront {
  param([string]$Entry)

  if (-not (Test-Path $Entry)) { return }
  $targetKey = $Entry.TrimEnd("\").ToLowerInvariant()
  $items = @($env:Path -split ";" | Where-Object {
    $current = $_.Trim()
    $current -and $current.TrimEnd("\").ToLowerInvariant() -ne $targetKey
  })
  $env:Path = (@($Entry) + $items) -join ";"
}

Normalize-Path

$cargoBin = Join-Path $env:CARGO_HOME "bin"
Add-PathFront $cargoBin

$vsDevCmd = $null
$vsWhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
if (Test-Path $vsWhere) {
  $installationPath = & $vsWhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
  if ($installationPath) {
    $candidate = Join-Path $installationPath "Common7\Tools\VsDevCmd.bat"
    if (Test-Path $candidate) {
      $vsDevCmd = $candidate
    }
  }
}
if (-not $vsDevCmd) {
  $candidate = Join-Path $root ".tools\vs-build-tools\Common7\Tools\VsDevCmd.bat"
  if (Test-Path $candidate) {
    $vsDevCmd = $candidate
  }
}

$msvcLoaded = (Get-Command cl.exe -ErrorAction SilentlyContinue) -and $env:VCINSTALLDIR
if ((-not $msvcLoaded) -and $vsDevCmd -and (Test-Path $vsDevCmd)) {
  cmd /c "`"$vsDevCmd`" -arch=x64 -host_arch=x64 >nul && set" |
    ForEach-Object {
      if ($_ -match "^(.*?)=(.*)$") {
        [Environment]::SetEnvironmentVariable($matches[1], $matches[2], "Process")
      }
    }
  Normalize-Path
}

Write-Host "ShadowTwin dev environment loaded"
Write-Host "Cargo: $env:CARGO_HOME"
Write-Host "uv cache: $env:UV_CACHE_DIR"
Write-Host "uv Python installs: $env:UV_PYTHON_INSTALL_DIR"
Write-Host "pnpm store: $env:PNPM_STORE_DIR"
Write-Host "Hugging Face cache: $env:HF_HOME"
if (Get-Command cl.exe -ErrorAction SilentlyContinue) {
  Write-Host "MSVC: $(Get-Command cl.exe | Select-Object -ExpandProperty Source)"
}
