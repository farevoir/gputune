# Builds dist\gputune.exe (single file). Run from the repository root:
#   .\packaging\build_exe.ps1
# PyInstaller logs to stderr. Windows PowerShell turns native stderr into errors, and GitHub
# Actions runs steps with $ErrorActionPreference = 'Stop', so this script sets 'Continue' and
# judges success by the exit code only.
$ErrorActionPreference = 'Continue'
$root = Split-Path $PSScriptRoot -Parent
Push-Location $root
try {
    python -m PyInstaller --noconfirm --clean --onefile --console --name gputune `
        --paths src --distpath dist --workpath build --specpath build `
        packaging\gputune_entry.py 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }
    & .\dist\gputune.exe --version
    if ($LASTEXITCODE -ne 0) { throw "dist\gputune.exe did not start" }
} finally {
    Pop-Location
}
