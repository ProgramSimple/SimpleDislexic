# Builds dist\installers\SimpleDislexic-<version>-Setup.exe on Windows.
# Needs Python 3.12 (py launcher) and Inno Setup 6 (winget install JRSoftware.InnoSetup).
# The natural voice (Piper) needs onnxruntime, which has no wheels for Python 3.15
# yet, so the newest Python is not always usable: set $env:PYTHON to choose one.
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1
$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path "$PSScriptRoot\..\..")

function Check($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed ($LASTEXITCODE)" } }

if (-not (Test-Path build\venv-win)) {
    if ($env:PYTHON) { & $env:PYTHON -m venv build\venv-win }
    elseif ($env:pythonLocation) { & "$env:pythonLocation\python.exe" -m venv build\venv-win }  # actions/setup-python
    else { py -3.12 -m venv build\venv-win }
    Check "venv"
}
& build\venv-win\Scripts\python.exe --version
$py = "build\venv-win\Scripts\python.exe"
& $py -m pip install --quiet --upgrade pip; Check "pip upgrade"
& $py -m pip install --quiet -r requirements.txt "pyinstaller>=6.10" pillow; Check "pip install"

$version = (& $py packaging\prepare.py version).Trim(); Check "version"
$env:QT_QPA_PLATFORM = "offscreen"
& $py packaging\prepare.py icons; Check "icons"
Remove-Item Env:QT_QPA_PLATFORM

if (Test-Path build\pyinstaller) { Remove-Item -Recurse -Force build\pyinstaller }
& $py -m PyInstaller --noconfirm --clean --log-level WARN `
    --distpath build\pyinstaller\dist --workpath build\pyinstaller\work `
    packaging\simpledislexic.spec; Check "PyInstaller"

$iscc = (Get-Command iscc.exe -ErrorAction SilentlyContinue).Source
if (-not $iscc) {
    $iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
              "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
              "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
            Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $iscc) { throw "Inno Setup 6 not found. Install it with: winget install JRSoftware.InnoSetup" }

& $iscc /Q "/DAppVersion=$version" packaging\windows\simpledislexic.iss; Check "Inno Setup"
Get-ChildItem dist\installers\*.exe
