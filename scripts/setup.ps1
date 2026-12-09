# One-command setup after `git clone`: venv, packages, pre-commit, first catalog build, shortcut.
# Usage: powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
#          [-Python 3.13] [-Recreate] [-Minimal] [-SkipCatalog] [-Shortcut | -NoShortcut]
# Safe to run again: an existing .venv is kept and only the packages are updated.
param(
    [string]$Python = "",
    [switch]$Recreate,
    [switch]$Minimal,
    [switch]$SkipCatalog,
    [switch]$Shortcut,
    [switch]$NoShortcut
)

# Supported Python range: keep equal to PYTHON_MIN / PYTHON_MAX in scripts/doctor.py
$PythonMin = [version]"3.11"
$PythonMax = [version]"3.14"

$ErrorActionPreference = "Continue"
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
$Venv = Join-Path $Root ".venv"
$VenvPython = Join-Path $Venv "Scripts\python.exe"

function Step($text) { Write-Host "==> $text" -ForegroundColor Cyan }
function Fail($text) { Write-Host "ERROR: $text" -ForegroundColor Red; exit 1 }
function InRange($v) { return ($v -ge $PythonMin -and $v -le $PythonMax) }

$Supported = "$($PythonMin.ToString(2)) to $($PythonMax.ToString(2))"
$Help = "Supported Python versions: $Supported. Get one at https://www.python.org/downloads/ (tick 'py launcher' in the installer)."

# 1. Find a supported Python
Step "Looking for Python $Supported"
$Chosen = $null
if ($Python -ne "") {
    $parsed = $null
    if (-not [version]::TryParse($Python, [ref]$parsed)) { Fail "Invalid -Python value '$Python' (use e.g. 3.13). $Help" }
    $want = [version]("{0}.{1}" -f $parsed.Major, $parsed.Minor)
    if (-not (InRange $want)) { Fail "Python $Python is not supported. $Help" }
    $candidates = @($want.ToString(2))
} else {
    $candidates = @()
    for ($m = $PythonMax.Minor; $m -ge $PythonMin.Minor; $m--) { $candidates += "$($PythonMax.Major).$m" }
}
if (-not (Get-Command py -ErrorAction SilentlyContinue)) { Fail "The 'py' launcher was not found. $Help" }
foreach ($c in $candidates) {
    $exe = & py "-$c" -c "import sys; print(sys.executable)" 2>$null
    if ($LASTEXITCODE -eq 0 -and $exe) { $Chosen = @{ Version = $c; Exe = ("$exe").Trim() }; break }
}
if (-not $Chosen) { Fail "No supported Python found (tried: $($candidates -join ', ')). $Help" }
Write-Host "    using Python $($Chosen.Version): $($Chosen.Exe)"

# 2. Create the venv (or keep it)
if ((Test-Path $Venv) -and $Recreate) {
    Step "Deleting .venv (-Recreate)"
    Remove-Item -Recurse -Force $Venv
}
if (Test-Path $VenvPython) {
    $found = & $VenvPython -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
    $venvVersion = $null
    if ($LASTEXITCODE -ne 0 -or -not [version]::TryParse(("$found").Trim(), [ref]$venvVersion) -or -not (InRange $venvVersion)) {
        Fail ".venv uses an unsupported or broken Python ($found). $Help Rerun with -Recreate to rebuild .venv."
    }
    Step "Keeping existing .venv (Python $found)"
} else {
    Step "Creating .venv"
    & $Chosen.Exe -m venv $Venv
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $VenvPython)) { Fail "Could not create .venv." }
}

# 3. Packages
Step "Updating pip"
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { Fail "pip upgrade failed (see the error above)." }
$Requirements = "requirements-dev.txt"
if ($Minimal) { $Requirements = "requirements.txt" }
Step "Installing $Requirements (this can take a few minutes)"
& $VenvPython -m pip install -r (Join-Path $Root $Requirements)
if ($LASTEXITCODE -ne 0) { Fail "pip install -r $Requirements failed (see the error above)." }

# 4. pre-commit (gitleaks on every commit)
if ($Minimal) {
    Step "Skipping pre-commit (-Minimal)"
} elseif (-not (Test-Path (Join-Path $Root ".git"))) {
    Step "Skipping pre-commit (not a git checkout)"
} else {
    $precommit = Join-Path $Venv "Scripts\pre-commit.exe"
    if (Test-Path $precommit) {
        Step "Installing the pre-commit hook"
        & $precommit install
        if ($LASTEXITCODE -ne 0) { Write-Host "    pre-commit install failed; continuing" -ForegroundColor Yellow }
    } else {
        Step "Skipping pre-commit (not installed in .venv)"
    }
}

# 5. First catalog build
$Manifest = Join-Path $Root "artifacts\web\manifest.json"
if ($SkipCatalog) {
    Step "Skipping the catalog build (-SkipCatalog)"
} elseif (Test-Path $Manifest) {
    Step "Catalog already built"
} else {
    Step "Building the catalog (a few minutes, only the first time)"
    & $VenvPython (Join-Path $Root "scripts\build_catalog.py")
    if ($LASTEXITCODE -ne 0) { Write-Host "    catalog build failed; the shortcut will retry it" -ForegroundColor Yellow }
}

# 6. Shortcut
$MakeShortcut = $false
if ($Shortcut) {
    $MakeShortcut = $true
} elseif (-not $NoShortcut) {
    if ([Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
        $answer = Read-Host 'Create the "Light CAD" shortcut on the desktop and Start menu? [Y/n]'
        $MakeShortcut = ($answer -eq "" -or $answer -match "^[yYsS]")
    }
}
if ($MakeShortcut) {
    Step "Creating the Light CAD shortcut"
    & (Join-Path $PSScriptRoot "install_shortcut.ps1")
    if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) { Write-Host "    shortcut failed; continuing" -ForegroundColor Yellow }
} else {
    Step "No shortcut created"
}

# 7. Doctor (its problems never fail setup: Bambu Studio is optional)
Step "Checking the installation"
& $VenvPython (Join-Path $Root "scripts\doctor.py")

# 8. Next steps
Write-Host ""
Write-Host "Setup finished. Next steps:" -ForegroundColor Green
Write-Host "  1. Double-click Light CAD (or run .\scripts\catalog.ps1) to open the catalog."
Write-Host "  2. Open your AI coding agent (Claude Code, Antigravity, Codex, etc.) in this folder."
Write-Host "  3. Use 'Nueva pieza' in the catalog, then paste the prompt it shows into your agent."
exit 0
