$ErrorActionPreference = "Stop"
. "$PSScriptRoot\dev-env.ps1"

node --version
pnpm --version
python --version
uv --version
rustc --version
cargo --version
cl.exe /? | Select-Object -First 1
