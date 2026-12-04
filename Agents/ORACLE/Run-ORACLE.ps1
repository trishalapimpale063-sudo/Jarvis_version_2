# Run the source checkout with a compatible interpreter; preserve caller-relative workspace paths.
$candidates = @()
if ($env:CODEX_PRIMARY_RUNTIME_PYTHON) { $candidates += $env:CODEX_PRIMARY_RUNTIME_PYTHON }
foreach ($name in 'python.exe', 'python3.exe', 'py.exe') {
    $command = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { $candidates += $command.Source }
}
$bundles = Get-ChildItem -Path "$env:ProgramFiles\WindowsApps\OpenAI.CodexPrimaryRuntime*\dependencies\python\python.exe" -ErrorAction SilentlyContinue
$candidates += @($bundles | Sort-Object -Property LastWriteTime -Descending | ForEach-Object FullName)
foreach ($executable in $candidates | Select-Object -Unique) {
    try {
        & $executable -I -B -c 'import sys; raise SystemExit(sys.version_info < (3,11))' 2>$null
        if ($LASTEXITCODE -ne 0) { continue }
    } catch { continue }
    $entry = 'import sys, runpy; sys.path.insert(0, sys.argv.pop(1)); runpy.run_module("oracle", run_name="__main__")'
    if ($MyInvocation.ExpectingInput) {
        $input | & $executable -I -B -c $entry $PSScriptRoot @args
    } else {
        & $executable -I -B -c $entry $PSScriptRoot @args
    }
    exit $LASTEXITCODE
}
Write-Error 'ORACLE requires Python 3.11 or later. Supply the path in CODEX_PRIMARY_RUNTIME_PYTHON or add Python to PATH.'
exit 2
