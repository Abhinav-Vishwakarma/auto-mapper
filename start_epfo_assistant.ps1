<#
.SYNOPSIS
    One-click setup and launcher for EPFO Processing Assistant.
.DESCRIPTION
    - Checks for Python 3.12+ (can install via winget if missing).
    - Creates .\venv on first run and installs all required packages + Playwright Chromium.
    - On subsequent runs, skips installation when dependencies are already present and launches the app immediately.
#>

$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

function Find-Python {
    foreach ($cmd in @("python", "py -3.12", "py -3")) {
        try {
            $parts = $cmd -split " "
            if ($parts.Count -eq 1) {
                $ver = & $parts[0] --version 2>$null
            } else {
                $ver = & $parts[0] $parts[1] --version 2>$null
            }
            if ($LASTEXITCODE -eq 0 -and $ver -match "Python 3\.(\d+)") {
                if ([int]$Matches[1] -ge 12) {
                    return $cmd
                }
            }
        } catch {
            continue
        }
    }
    return $null
}

$venvPython = Join-Path $PSScriptRoot "venv\Scripts\python.exe"
$venvPlaywright = Join-Path $PSScriptRoot "venv\Scripts\playwright.exe"
$markerFile = Join-Path $PSScriptRoot "venv\.epfo_deps_ready"

# 1. Create venv if missing
if (-not (Test-Path $venvPython)) {
    Write-Host "[1/3] Checking Python 3.12+..." -ForegroundColor Cyan
    $pyCmd = Find-Python
    if (-not $pyCmd) {
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            Write-Host "Python 3.12+ not found. Installing Python 3.12 via winget..." -ForegroundColor Yellow
            winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
            $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
            $pyCmd = Find-Python
        }
        if (-not $pyCmd) {
            Write-Host "ERROR: Python 3.12+ is required. Please install Python 3.12+ and re-run this script." -ForegroundColor Red
            exit 1
        }
    }

    Write-Host "[2/3] Creating virtual environment in .\venv ..." -ForegroundColor Cyan
    $parts = $pyCmd -split " "
    if ($parts.Count -eq 1) {
        & $parts[0] -m venv venv
    } else {
        & $parts[0] $parts[1] -m venv venv
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to create virtual environment."
    }
}

# 2. Verify required packages are installed; install only if missing
$needsInstall = $true
if (Test-Path $markerFile) {
    & $venvPython -c "import PySide6, keyring, playwright, pandas, openpyxl, bs4, requests, epfo_assistant" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $needsInstall = $false
    }
}

if ($needsInstall) {
    Write-Host "[3/3] Installing required dependencies and Playwright Chromium..." -ForegroundColor Cyan
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install -e .
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to install Python dependencies."
    }

    & $venvPlaywright install chromium
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to install Playwright Chromium browser."
    }

    Set-Content -Path $markerFile -Value (Get-Date -Format "o")
    Write-Host "Setup complete!" -ForegroundColor Green
}

# 3. Launch application
Write-Host "Starting EPFO Processing Assistant..." -ForegroundColor Green
$env:PYTHONPATH = Join-Path $PSScriptRoot "src"
& $venvPython -m epfo_assistant.main
