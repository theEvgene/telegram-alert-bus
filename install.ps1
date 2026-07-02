[CmdletBinding()]
param(
    [switch]$SkipPythonInstall
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$MinimumPython = "3.11"
$RepositoryRoot = $PSScriptRoot
$VenvPath = Join-Path $RepositoryRoot ".venv"
$VenvPython = Join-Path $VenvPath "Scripts\python.exe"

function Test-PythonCandidate {
    param(
        [Parameter(Mandatory)] [string]$Executable,
        [string[]]$PrefixArguments = @()
    )

    try {
        & $Executable @PrefixArguments -c `
            "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" `
            2>$null
        return $LASTEXITCODE -eq 0
    }
    catch {
        return $false
    }
}

function Find-CompatiblePython {
    $candidates = [System.Collections.Generic.List[object]]::new()

    $launcher = Get-Command "py.exe" -ErrorAction SilentlyContinue
    if ($launcher) {
        foreach ($selector in @("-3.13", "-3.12", "-3.11", "-3")) {
            $candidates.Add([pscustomobject]@{
                Executable = $launcher.Source
                Prefix = @($selector)
            })
        }
    }

    foreach ($commandName in @("python.exe", "python3.exe")) {
        $command = Get-Command $commandName -ErrorAction SilentlyContinue
        if ($command -and $command.Source -notlike "*\WindowsApps\*") {
            $candidates.Add([pscustomobject]@{
                Executable = $command.Source
                Prefix = @()
            })
        }
    }

    $pythonRoot = Join-Path $env:LOCALAPPDATA "Programs\Python"
    if (Test-Path -LiteralPath $pythonRoot) {
        Get-ChildItem -LiteralPath $pythonRoot -Directory -Filter "Python3*" |
            Sort-Object Name -Descending |
            ForEach-Object {
                $candidatePath = Join-Path $_.FullName "python.exe"
                if (Test-Path -LiteralPath $candidatePath) {
                    $candidates.Add([pscustomobject]@{
                        Executable = $candidatePath
                        Prefix = @()
                    })
                }
            }
    }

    foreach ($candidate in $candidates) {
        if (Test-PythonCandidate `
                -Executable $candidate.Executable `
                -PrefixArguments $candidate.Prefix) {
            return $candidate
        }
    }

    return $null
}

function Install-PythonWithWinget {
    if ($SkipPythonInstall) {
        throw "Python $MinimumPython+ was not found and automatic installation is disabled."
    }

    $winget = Get-Command "winget.exe" -ErrorAction SilentlyContinue
    if (-not $winget) {
        throw (
            "Python $MinimumPython+ and winget were not found. " +
            "Install Python from https://www.python.org/downloads/windows/ and rerun install.ps1."
        )
    }

    Write-Host "Python $MinimumPython+ was not found. Installing Python 3.13 for the current user..."
    & $winget.Source install `
        --id Python.Python.3.13 `
        --exact `
        --source winget `
        --scope user `
        --silent `
        --accept-package-agreements `
        --accept-source-agreements `
        --disable-interactivity

    if ($LASTEXITCODE -notin @(0, 3010)) {
        throw "winget failed to install Python (exit code $LASTEXITCODE)."
    }
}

Set-Location -LiteralPath $RepositoryRoot

$python = Find-CompatiblePython
if (-not $python) {
    Install-PythonWithWinget
    $python = Find-CompatiblePython
}

if (-not $python) {
    throw "Python was installed but could not be located. Restart PowerShell and rerun install.ps1."
}

$version = & $python.Executable @($python.Prefix) --version
Write-Host "Using $version"

if (-not (Test-Path -LiteralPath $VenvPython)) {
    Write-Host "Creating virtual environment at $VenvPath..."
    & $python.Executable @($python.Prefix) -m venv $VenvPath
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to create the virtual environment."
    }
}
else {
    Write-Host "Reusing virtual environment at $VenvPath"
}

Write-Host "Installing Telegram Alert Bus and its dependencies..."
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) {
    throw "Failed to update pip."
}

& $VenvPython -m pip install $RepositoryRoot
if ($LASTEXITCODE -ne 0) {
    throw "Failed to install Telegram Alert Bus."
}

Write-Host ""
Write-Host "Installation completed. Configure this device with:"
Write-Host '.\.venv\Scripts\telegram-alert.exe configure --device "DEVICE-NAME" --chat-id "CHAT-ID"'

