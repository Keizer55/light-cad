# Serves the web catalog (scripts/serve_catalog.py, 127.0.0.1:3940) and opens the browser once it
# answers. The desktop shortcut runs this; closing its console stops the server.
# If the catalog is already being served it only opens the browser.
# Usage: .\scripts\catalog.ps1 [-Rebuild] [-NoGui]
#   -NoGui  show fatal errors only in the console, not in a message box
param([switch]$Rebuild, [switch]$NoGui)

$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Url = "http://127.0.0.1:3940/"

# Fatal errors must be visible even though the shortcut starts a minimized console.
function Show-Fatal($Message) {
    Write-Host "ERROR: $Message" -ForegroundColor Red
    if (-not $NoGui) {
        try {
            Add-Type -AssemblyName System.Windows.Forms
            [System.Windows.Forms.MessageBox]::Show($Message, "Light CAD", "OK", "Error") | Out-Null
        } catch { }
    }
}

try {
    # Already running: just open the browser (a second double-click must not fail on the port)
    try {
        Invoke-WebRequest $Url -UseBasicParsing -TimeoutSec 2 | Out-Null
        Start-Process $Url
        exit 0
    } catch { }

    if (-not (Test-Path $Python)) {
        Show-Fatal "The Python environment (.venv) is missing.`n`nRun scripts\setup.ps1 once:`npowershell -ExecutionPolicy Bypass -File `"$Root\scripts\setup.ps1`""
        exit 1
    }

    $Manifest = Join-Path $Root "artifacts\web\manifest.json"
    if ($Rebuild -or -not (Test-Path $Manifest)) {
        # restore the minimized console so the user sees the first build is not a hang
        try {
            Add-Type -Namespace Win32 -Name Native -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("kernel32.dll")] public static extern System.IntPtr GetConsoleWindow();
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool ShowWindow(System.IntPtr hWnd, int nCmdShow);
'@
            $hwnd = [Win32.Native]::GetConsoleWindow()
            if ($hwnd -ne [System.IntPtr]::Zero) { [Win32.Native]::ShowWindow($hwnd, 9) | Out-Null }  # 9 = SW_RESTORE
        } catch { }
        Write-Host "Building the catalog. The first build takes a few minutes;" -ForegroundColor Cyan
        Write-Host "the browser opens by itself when it is ready." -ForegroundColor Cyan
    }

    Start-Job -ArgumentList $Url -ScriptBlock {
        param($Url)
        # the first start may build the site (build123d exports), so wait a few minutes
        for ($i = 0; $i -lt 600; $i++) {
            try { Invoke-WebRequest $Url -UseBasicParsing -TimeoutSec 2 | Out-Null; Start-Process $Url; return }
            catch { Start-Sleep -Seconds 1 }
        }
    } | Out-Null

    $ServeArgs = @((Join-Path $Root "scripts\serve_catalog.py"))
    if ($Rebuild) { $ServeArgs += "--rebuild" }
    Push-Location $Root
    try { & $Python @ServeArgs } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) {
        Show-Fatal "The catalog server stopped with an error (exit code $LASTEXITCODE).`n`nSee the console for details. If packages are missing, run scripts\setup.ps1."
        exit 1
    }
} catch {
    Show-Fatal "$($_.Exception.Message)`n`nIf the environment is broken, run scripts\setup.ps1."
    exit 1
}
