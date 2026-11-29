# Creates the "Light CAD" desktop shortcut: runs scripts\catalog.ps1 in a minimized console and
# opens the catalog in the browser. Closing that console stops the server.
# Usage: .\scripts\install_shortcut.ps1
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
$Icon = Join-Path $Root "docs\branding\light-cad.ico"
if (-not (Test-Path $Icon)) { throw "Missing $Icon. Run docs\branding\hero-wip\build_branding.py first." }

$Link = Join-Path ([Environment]::GetFolderPath("Desktop")) "Light CAD.lnk"
$Shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($Link)
$Shortcut.TargetPath = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$Shortcut.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $Root 'scripts\catalog.ps1')`""
$Shortcut.WorkingDirectory = $Root
$Shortcut.IconLocation = "$Icon,0"
$Shortcut.WindowStyle = 7  # minimized
$Shortcut.Description = "Light CAD: web catalog on 127.0.0.1:3940"
$Shortcut.Save()
Write-Host "Created $Link"
