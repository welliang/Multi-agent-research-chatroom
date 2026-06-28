param(
    [string]$HermesRoot = "",
    [string]$Python = "",
    [string]$IndexUrl = "https://pypi.tuna.tsinghua.edu.cn/simple"
)

$ErrorActionPreference = "Stop"

if (-not $HermesRoot) {
    $HermesRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\_external\hermes-agent")).Path
}

$uv = Join-Path $env:USERPROFILE ".local\bin\uv.exe"
if (-not (Test-Path $uv)) {
    powershell -ExecutionPolicy Bypass -NoProfile -Command "irm https://astral.sh/uv/install.ps1 | iex"
}
if (-not (Test-Path $uv)) {
    throw "uv was not found after installation."
}

if (-not $Python) {
    $candidates = @(
        "d:\miniconda3\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe"
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) {
            $Python = $candidate
            break
        }
    }
}

if (-not $Python) {
    throw "Python 3.11-3.13 is required for Hermes. Install Python 3.13 or pass -Python <path>."
}

Push-Location $HermesRoot
try {
    & $Python --version
    & $uv venv .venv --python $Python
    & $uv pip install --index-url $IndexUrl -e . aiohttp
}
finally {
    Pop-Location
}

Write-Host "Hermes runtime is ready at $HermesRoot\.venv"
