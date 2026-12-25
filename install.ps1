# MultiChat One-Command Installer (Windows PowerShell 5.1 & 7+)
# Run directly:
#   irm https://raw.githubusercontent.com/nitinsingh2006/MultiChat/main/install.ps1 | iex

param(
    [switch]$Yes,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$RepoUrl = "https://github.com/nitinsingh2006/MultiChat.git"
$RepoRef = $env:MULTICHAT_REF
$InstallDir = if ($env:MULTICHAT_DIR) { $env:MULTICHAT_DIR } else { Join-Path $env:LOCALAPPDATA "MultiChat" }
$OfficialWingetUrl = "https://aka.ms/getwinget"
$OfficialChromeUrl = "https://www.google.com/chrome/"

function Fail([string]$Message) {
    Write-Host "`nError: $Message" -ForegroundColor Red
    exit 1
}

function Prompt-YN([string]$Message) {
    if ($Yes) { return $true }
    $reply = Read-Host "$Message [y/N]"
    return ($reply -in @("y", "Y", "yes", "YES"))
}

function Find-RealPython {
    foreach ($candidate in @("python", "py")) {
        $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
        if (-not $cmd) { continue }
        try {
            if ($candidate -eq "py") {
                & py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" 2>$null
                if ($LASTEXITCODE -eq 0) { return "py -3" }
            } else {
                & python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" 2>$null
                if ($LASTEXITCODE -eq 0) { return "python" }
            }
        } catch {
            continue
        }
    }
    return $null
}

function Test-Tkinter([string]$PyCmd) {
    if (-not $PyCmd) { return $false }
    try {
        if ($PyCmd -eq "py -3") {
            & py -3 -c "import tkinter" 2>$null
        } else {
            & python -c "import tkinter" 2>$null
        }
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

function Test-ChromiumBrowser {
    $paths = @()
    foreach ($base in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA)) {
        if (-not $base) { continue }
        $paths += (Join-Path $base "Google\Chrome\Application\chrome.exe")
        $paths += (Join-Path $base "BraveSoftware\Brave-Browser\Application\brave.exe")
        $paths += (Join-Path $base "Microsoft\Edge\Application\msedge.exe")
        $paths += (Join-Path $base "Chromium\Application\chrome.exe")
    }
    foreach ($p in $paths) {
        if (Test-Path $p) { return $true }
    }
    foreach ($exe in @("chrome.exe", "brave.exe", "msedge.exe", "chromium.exe")) {
        if (Get-Command $exe -ErrorAction SilentlyContinue) { return $true }
    }
    return $false
}

Write-Host "==> MultiChat Installer (Windows)"
Write-Host "==> Checking prerequisites (nothing already installed will be modified)..."

$MissingLabels = @()
$WingetPkgs = @()

if (Get-Command "git" -ErrorAction SilentlyContinue) {
    Write-Host "  [ok] git"
} else {
    Write-Host "  [missing] git"
    $MissingLabels += "Git (via winget: Git.Git)"
    $WingetPkgs += "Git.Git"
}

$PyCmd = Find-RealPython
if ($PyCmd) {
    Write-Host "  [ok] Python 3.9+ ($PyCmd)"
} else {
    Write-Host "  [missing] Python 3.9+"
    $MissingLabels += "Python 3.12 with Tkinter (via winget: Python.Python.3.12)"
    $WingetPkgs += "Python.Python.3.12"
}

if (Test-Tkinter $PyCmd) {
    Write-Host "  [ok] Tkinter"
} elseif ($PyCmd) {
    Write-Host "  [missing] Tkinter (reinstall Python with 'tcl/tk and IDLE' enabled)"
    $MissingLabels += "Tkinter (reinstall Python from https://www.python.org/downloads/ with tcl/tk enabled)"
}

if (Test-ChromiumBrowser) {
    Write-Host "  [ok] Chromium-based browser"
} else {
    Write-Host "  [missing] Chromium-based browser (Google Chrome)"
    $MissingLabels += "Google Chrome (via winget: Google.Chrome)"
    $WingetPkgs += "Google.Chrome"
}

Write-Host ""
if ($MissingLabels.Count -eq 0) {
    Write-Host "==> All installable dependencies are already present."
} else {
    Write-Host "==> The following missing items will be installed:"
    foreach ($item in $MissingLabels) {
        Write-Host "    - $item"
    }
    Write-Host ""
    Write-Host "Repository will be cloned/updated at: $InstallDir"
}

if ($DryRun) {
    Write-Host "==> Dry run complete. No changes were made."
    exit 0
}

if ($WingetPkgs.Count -gt 0 -and -not (Get-Command "winget" -ErrorAction SilentlyContinue)) {
    Write-Host "`nwinget (App Installer) is not available on this Windows system." -ForegroundColor Yellow
    Write-Host "Install it from: $OfficialWingetUrl"
    Write-Host "Or install manually: https://git-scm.com/download/win , https://www.python.org/downloads/ , $OfficialChromeUrl"
    Fail "Missing prerequisites cannot be auto-installed without winget."
}

if ($MissingLabels.Count -gt 0) {
    if (-not (Prompt-YN "Proceed with installing the missing items above?")) {
        Write-Host "Cancelled by user. Nothing was changed."
        exit 0
    }
}

foreach ($pkg in $WingetPkgs) {
    Write-Host "==> Installing $pkg via winget..."
    winget install --id $pkg -e --accept-source-agreements --accept-package-agreements
    if ($LASTEXITCODE -ne 0) {
        Fail "winget failed to install $pkg."
    }
}
if ($WingetPkgs.Count -gt 0) {
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
}

if (-not (Get-Command "git" -ErrorAction SilentlyContinue)) {
    Fail "git is still not available in PATH. Restart PowerShell and re-run install.ps1."
}
$PyCmd = Find-RealPython
if (-not $PyCmd) {
    Fail "Python 3.9+ is still not available in PATH. Restart PowerShell and re-run install.ps1."
}
if (-not (Test-Tkinter $PyCmd)) {
    Fail "Tkinter is missing. Reinstall Python with 'tcl/tk and IDLE' enabled, then re-run install.ps1."
}

Write-Host "==> Preparing repository at $InstallDir..."
$ParentDir = Split-Path -Parent $InstallDir
if (-not (Test-Path $ParentDir)) {
    New-Item -ItemType Directory -Path $ParentDir -Force | Out-Null
}

if (Test-Path (Join-Path $InstallDir ".git")) {
    Write-Host "    Existing repo found; checking for updates..."
    Push-Location $InstallDir
    try {
        git diff --quiet
        $clean1 = ($LASTEXITCODE -eq 0)
        git diff --cached --quiet
        $clean2 = ($LASTEXITCODE -eq 0)
        if ($clean1 -and $clean2) {
            git pull --ff-only
            if ($LASTEXITCODE -ne 0) { Fail "git pull failed in $InstallDir." }
        } else {
            Write-Host "    Note: Local changes detected in $InstallDir; skipping git pull."
        }
    } finally {
        Pop-Location
    }
} elseif (Test-Path $InstallDir) {
    Fail "$InstallDir exists but is not a git repository. Remove it or set MULTICHAT_DIR."
} else {
    if ($RepoRef) {
        git clone --branch $RepoRef --single-branch $RepoUrl $InstallDir
    } else {
        git clone $RepoUrl $InstallDir
    }
    if ($LASTEXITCODE -ne 0) { Fail "Failed to clone $RepoUrl." }
}

Write-Host "==> Running setup.ps1..."
Push-Location $InstallDir
try {
    & (Join-Path $InstallDir "setup.ps1")
    if ($LASTEXITCODE -ne 0) { Fail "setup.ps1 failed." }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "All set! Double-click 'MultiChat' on your Desktop or run:" -ForegroundColor Green
Write-Host "  `"$InstallDir\run.bat`""
