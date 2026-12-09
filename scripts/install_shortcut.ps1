# Creates the "Light CAD" shortcut on the desktop and in the Start menu: runs scripts\catalog.ps1
# in a minimized console and opens the catalog in the browser. Closing that console stops the server.
# Usage: .\scripts\install_shortcut.ps1 [-Remove] [-Folder <dir>]
#   -Remove        delete the shortcut(s) instead of creating them
#   -Folder <dir>  only act on that folder (for testing), not on the desktop and Start menu
param(
    [switch]$Remove,
    [string]$Folder = ""
)
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
$Icon = Join-Path $Root "docs\branding\light-cad.ico"

if ($Folder -ne "") {
    $Folders = @($Folder)
} else {
    $Folders = @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))
}

if ($Remove) {
    foreach ($dir in $Folders) {
        $Link = Join-Path $dir "Light CAD.lnk"
        if (Test-Path $Link) { Remove-Item -Force $Link; Write-Host "Removed $Link" }
        else { Write-Host "Not present: $Link" }
    }
    exit 0
}

if (-not (Test-Path $Icon)) { throw "Missing $Icon. Run docs\branding\hero-wip\build_branding.py first." }

foreach ($dir in $Folders) {
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force $dir | Out-Null }
    $Link = Join-Path $dir "Light CAD.lnk"
    $Shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($Link)
    $Shortcut.TargetPath = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
    $Shortcut.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $Root 'scripts\catalog.ps1')`""
    $Shortcut.WorkingDirectory = $Root
    $Shortcut.IconLocation = "$Icon,0"
    $Shortcut.WindowStyle = 7  # minimized
    $Shortcut.Description = "Light CAD: web catalog on 127.0.0.1:3940"
    $Shortcut.Save()
    Write-Host "Created $Link"
}
