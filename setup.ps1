$ErrorActionPreference = "Stop"

$AppName = "MultiChat"
$RepoUrl = "https://github.com/nitinsingh2006/MultiChat.git"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

# Clone-first enforcement
if (-not (Test-Path (Join-Path $ScriptDir "launcher.py")) -or
    -not (Test-Path (Join-Path $ScriptDir "core.py")) -or
    -not (Test-Path (Join-Path $ScriptDir ".git"))) {
    Write-Host "Error: Please clone the repository first and run setup.ps1 from inside it:" -ForegroundColor Red
    Write-Host "  git clone $RepoUrl; cd MultiChat; .\setup.ps1"
    exit 1
}

# Detect Python executable
$PythonCmd = $null
$PythonArgs = @()
if (Get-Command py -ErrorAction SilentlyContinue) {
    $PythonCmd = "py"
    $PythonArgs = @("-3")
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $PythonCmd = "python"
} else {
    Write-Host "Error: Python 3.9+ is required. Install it from https://www.python.org/downloads/." -ForegroundColor Red
    exit 1
}

# Verify Tkinter
& $PythonCmd @PythonArgs -c "import tkinter" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Error: Tkinter is missing from your Python installation." -ForegroundColor Red
    Write-Host "Re-run the Python installer and enable 'tcl/tk and IDLE'."
    exit 1
}

# Create Desktop shortcut pointing to run.bat with assets\icon.ico
$DesktopDir = [Environment]::GetFolderPath("Desktop")
$ShortcutPath = Join-Path $DesktopDir "$AppName.lnk"
$RunBat = Join-Path $ScriptDir "run.bat"
$IconPath = Join-Path $ScriptDir "assets\icon.ico"

$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $RunBat
$Shortcut.WorkingDirectory = $ScriptDir
$Shortcut.Description = "Manage isolated Claude.ai and ChatGPT.com accounts side-by-side"
if (Test-Path $IconPath) {
    $Shortcut.IconLocation = $IconPath
}
$Shortcut.Save()

Write-Host "Created Desktop shortcut: $ShortcutPath" -ForegroundColor Green

# Run unit tests
Write-Host "Running unit tests..."
Push-Location $ScriptDir
try {
    & $PythonCmd @PythonArgs -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "Setup complete! Launch $AppName from your Desktop or run:" -ForegroundColor Green
Write-Host "  .\run.bat"
