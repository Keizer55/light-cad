# Serves the web catalog (scripts/serve_catalog.py, 127.0.0.1:3940) and opens the browser once it
# answers. The desktop shortcut runs this; closing its console stops the server.
# Usage: .\scripts\catalog.ps1 [-Rebuild]
param([switch]$Rebuild)

$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "No venv. Run: py -3.14 -m venv .venv; .venv\Scripts\python.exe -m pip install -r requirements-dev.txt" }

$Url = "http://127.0.0.1:3940/"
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
