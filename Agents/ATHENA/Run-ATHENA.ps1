$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw 'Install ATHENA using the environment setup in README.md.'
}
Push-Location -LiteralPath $PSScriptRoot
try {
    & $python -m athena @args
    $athenaExit = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $athenaExit

