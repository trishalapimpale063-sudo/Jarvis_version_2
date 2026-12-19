# Install Freefall (github.com/walidboulanouar/freefall, MIT) into this JARVIS folder, unmodified.
#   freefall\      the repo at release v0.3.0 (never edited)
#   freefall_env\  its own Python environment, so its pinned packages never touch JARVIS's
# Run from the JARVIS folder:  powershell -ExecutionPolicy Bypass -File tools\install_freefall.ps1
param([string]$Tag = "v0.3.0", [string]$Python = "python")
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

if (-not (Test-Path "freefall\pyproject.toml")) {
    Write-Host "Cloning Freefall $Tag ..."
    git clone --branch $Tag --depth 1 https://github.com/walidboulanouar/freefall.git freefall
    if ($LASTEXITCODE -ne 0) { throw "git clone failed (is Git installed?)" }
}
if (-not (Test-Path "freefall_env\Scripts\python.exe")) {
    Write-Host "Creating freefall_env ..."
    & $Python -m venv freefall_env
    if ($LASTEXITCODE -ne 0) { throw "python -m venv failed" }
}
Write-Host "Installing Freefall into freefall_env ..."
& .\freefall_env\Scripts\python.exe -m pip install --upgrade pip --quiet
& .\freefall_env\Scripts\python.exe -m pip install .\freefall
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
& .\freefall_env\Scripts\freefall.exe --version
$changed = git -C freefall status --short
if ($changed) { Write-Warning "The Freefall repo has local changes:`n$changed" } else { Write-Host "Freefall repo unmodified." }
Write-Host "Done. In JARVIS say: initialize my free fall"
