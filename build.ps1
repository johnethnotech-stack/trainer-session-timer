# Builds the Windows program and the installer.
#
#   powershell -ExecutionPolicy Bypass -File build.ps1
#
# Output:
#   dist\TrainerSessionTimer\TrainerSessionTimer.exe   (the program folder)
#   installer\Output\TrainerSessionTimer-Setup-<version>.exe   (the installer to share)

param([switch]$SkipTests)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    throw "Virtual environment not found. Create it with: python -m venv .venv ; .venv\Scripts\python -m pip install -r requirements.txt"
}

if (-not $SkipTests) {
    Write-Host "Running tests..." -ForegroundColor Cyan
    & $py -m pytest -q tests
    if ($LASTEXITCODE -ne 0) { throw "Tests failed. The build has stopped." }
}

$version = (& $py -c "import timer_app; print(timer_app.VERSION)").Trim()
Write-Host "Building program version $version..." -ForegroundColor Cyan

& $py -m PyInstaller --noconfirm --clean --windowed --name TrainerSessionTimer `
    --distpath dist --workpath build --specpath build main.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

$iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    throw "Inno Setup 6 was not found. Install it from https://jrsoftware.org/isinfo.php and run this again."
}

Write-Host "Building installer..." -ForegroundColor Cyan
& $iscc "/DMyAppVersion=$version" (Join-Path $root "installer\TrainerSessionTimer.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed." }

$setup = Join-Path $root "installer\Output\TrainerSessionTimer-Setup-$version.exe"
Write-Host ""
Write-Host "Done. Installer: $setup" -ForegroundColor Green
