# Publishes the current installer as a GitHub release, so the app's "Check for updates" button can find it.
#
# Run this yourself, only when you want a new version to go public:
#   powershell -ExecutionPolicy Bypass -File tools\publish_release.ps1 -Notes "What changed in this version"
#
# Requirements: the GitHub CLI ('gh') installed and logged in (gh auth login), and the repository
# set in timer_app\updater.py (UPDATE_REPO). The script builds the installer first unless -SkipBuild is given.

param(
    [Parameter(Mandatory = $true)][string]$Notes,
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

$updater = Get-Content (Join-Path $root "timer_app\updater.py") -Raw
$repoMatch = [regex]::Match($updater, 'UPDATE_REPO\s*=\s*"([^"]+)"')
if (-not $repoMatch.Success -or $repoMatch.Groups[1].Value -eq "OWNER/REPO") {
    throw "UPDATE_REPO is not set in timer_app\updater.py. Set it to 'owner/name' first."
}
$repo = $repoMatch.Groups[1].Value

$versionLine = Get-Content (Join-Path $root "timer_app\__init__.py") | Where-Object { $_ -match '^VERSION\s*=' }
$version = ([regex]::Match($versionLine, '"([^"]+)"')).Groups[1].Value
$tag = "v$version"

$ghFolder = Join-Path $env:ProgramFiles "GitHub CLI"
if ((-not (Get-Command gh -ErrorAction SilentlyContinue)) -and (Test-Path (Join-Path $ghFolder "gh.exe"))) {
    $env:PATH = "$ghFolder;$env:PATH"
}
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    throw "The GitHub CLI ('gh') is not installed. Install it from https://cli.github.com/ and run 'gh auth login'."
}
gh auth status | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Not logged in to GitHub. Run 'gh auth login' and try again." }

if (-not $SkipBuild) {
    & powershell -ExecutionPolicy Bypass -File (Join-Path $root "build.ps1")
    if ($LASTEXITCODE -ne 0) { throw "The build failed. Nothing was published." }
}

$installer = Join-Path $root "installer\Output\TrainerSessionTimer-Setup-$version.exe"
if (-not (Test-Path $installer)) { throw "Installer not found: $installer" }

$notesFile = Join-Path $env:TEMP "tst-release-notes.txt"
Set-Content -Path $notesFile -Value $Notes -Encoding utf8

Write-Host "Publishing $tag to $repo ..." -ForegroundColor Cyan
gh release create $tag $installer --repo $repo --title "Trainer Session Timer $version" --notes-file $notesFile
if ($LASTEXITCODE -ne 0) { throw "Publishing failed. Check the messages above." }
Write-Host "Published $tag. Trainers can now use 'Check for updates'." -ForegroundColor Green
