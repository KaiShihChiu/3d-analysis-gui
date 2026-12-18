<#
.SYNOPSIS
    Installs the tkinter-app-kit skill for Claude Code.

.DESCRIPTION
    Copies this folder to a Claude Code skills folder as "tkinter-app-kit".
    Default target: the user's skills folder (%USERPROFILE%\.claude\skills).
    With -Project <path>: that project's skills folder (<path>\.claude\skills).
    An existing installation is kept beside the new one as tkinter-app-kit.bak-<time>.
    Nothing outside the target skills folder is touched; nothing is downloaded.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File install.ps1

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File install.ps1 -Project D:\work\my-app

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File install.ps1 -Uninstall
#>
[CmdletBinding()]
param(
    [string]$Project = "",
    [switch]$Uninstall,
    [switch]$NoBackup
)

$ErrorActionPreference = "Stop"
$name = "tkinter-app-kit"
$source = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not (Test-Path (Join-Path $source "SKILL.md"))) {
    Write-Error "SKILL.md is not beside this script: run install.ps1 from inside the $name folder."
}

if ($Project -ne "") {
    if (-not (Test-Path $Project)) { Write-Error "The project folder does not exist: $Project" }
    $skills = Join-Path (Resolve-Path $Project).Path ".claude\skills"
} else {
    $skills = Join-Path $env:USERPROFILE ".claude\skills"
}
$target = Join-Path $skills $name

if ($Uninstall) {
    if (Test-Path $target) {
        Remove-Item -Recurse -Force -Confirm:$false $target
        Write-Host "Removed $target"
    } else {
        Write-Host "Nothing to remove: $target does not exist."
    }
    exit 0
}

if ((Resolve-Path $source).Path -eq $target) {
    Write-Error "The source and the target are the same folder: $target"
}

New-Item -ItemType Directory -Force $skills | Out-Null

if (Test-Path $target) {
    if ($NoBackup) {
        Remove-Item -Recurse -Force -Confirm:$false $target
    } else {
        $backup = "$target.bak-" + (Get-Date -Format "yyyyMMdd-HHmmss")
        Move-Item $target $backup
        Write-Host "The installation that was there is kept as $backup"
    }
}

# What is not part of an installed skill: caches, the test cases of the skill itself, the installers.
$skipDirs = @("__pycache__", "evals", ".git")
$skipFiles = @("install.ps1", "install.cmd", "*.pyc")

New-Item -ItemType Directory -Force $target | Out-Null
$files = Get-ChildItem -Path $source -Recurse -File | Where-Object {
    $rel = $_.FullName.Substring($source.Length).TrimStart("\")
    $parts = $rel.Split("\")
    $inSkipped = $false
    foreach ($p in $parts) { if ($skipDirs -contains $p) { $inSkipped = $true } }
    $isSkippedFile = $false
    if ($parts.Length -eq 1) {
        foreach ($pat in $skipFiles) { if ($_.Name -like $pat) { $isSkippedFile = $true } }
    } elseif ($_.Name -like "*.pyc") { $isSkippedFile = $true }
    -not ($inSkipped -or $isSkippedFile)
}
foreach ($f in $files) {
    $rel = $f.FullName.Substring($source.Length).TrimStart("\")
    $dest = Join-Path $target $rel
    New-Item -ItemType Directory -Force (Split-Path -Parent $dest) | Out-Null
    Copy-Item $f.FullName $dest
}

if (-not (Test-Path (Join-Path $target "SKILL.md"))) {
    Write-Error "The copy did not arrive: $target has no SKILL.md."
}
Write-Host ("Installed {0} file(s) to {1}" -f $files.Count, $target)
Write-Host "Start a new Claude Code session; the skill is listed as $name."
