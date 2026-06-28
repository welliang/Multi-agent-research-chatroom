param(
    [string]$HermesRoot = "",
    [string]$HermesHome = "",
    [string]$HostName = "127.0.0.1",
    [int]$Port = 8642,
    [string]$ApiKey = "local-hermes-dev-key",
    [string]$ModelName = "hermes-agent",
    [switch]$SkipModelSync
)

$ErrorActionPreference = "Stop"

if (-not $HermesRoot) {
    $HermesRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\_external\hermes-agent")).Path
}
if (-not $HermesHome) {
    $HermesHome = (Join-Path $PSScriptRoot "..\backend\data\hermes_home")
}

$python = Join-Path $HermesRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    & (Join-Path $PSScriptRoot "setup_hermes_runtime.ps1") -HermesRoot $HermesRoot
}
if (-not (Test-Path $python)) {
    throw "Hermes Python was not found at $python"
}

New-Item -ItemType Directory -Force -Path $HermesHome | Out-Null

if (-not $SkipModelSync) {
    $syncScript = Join-Path $PSScriptRoot "sync_hermes_config_from_models.ps1"
    if (Test-Path $syncScript) {
        & $syncScript -HermesHome $HermesHome -Toolsets "research"
    }
}

$env:HERMES_HOME = (Resolve-Path $HermesHome).Path
$env:API_SERVER_ENABLED = "true"
$env:API_SERVER_KEY = $ApiKey
$env:API_SERVER_HOST = $HostName
$env:API_SERVER_PORT = [string]$Port
$env:API_SERVER_MODEL_NAME = $ModelName
$env:HERMES_AGENT_SOURCE = $HermesRoot

Write-Host "Starting Hermes API server: http://$HostName`:$Port/v1"
Write-Host "API key configured: $([bool]$ApiKey)"

Push-Location $HermesRoot
try {
    & $python -m gateway.run
}
finally {
    Pop-Location
}
