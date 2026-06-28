param(
    [string]$HermesRoot = "",
    [string]$HermesSidecarUrl = "http://127.0.0.1:8643",
    [string]$HermesSidecarKey = "local-hermes-sidecar-key",
    [string]$HermesApiUrl = "http://127.0.0.1:8642",
    [string]$HermesApiKey = "local-hermes-dev-key",
    [int]$BackendPort = 5000
)

$ErrorActionPreference = "Stop"

if (-not $HermesRoot) {
    $HermesRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\_external\hermes-agent")).Path
}

$backendRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\backend")).Path

# Pick up the random sidecar key written by start_hermes_sidecar.ps1 (if the
# caller did not pass an explicit non-default key).
if (-not $HermesSidecarKey -or $HermesSidecarKey -eq "local-hermes-sidecar-key") {
    $keyFile = Join-Path $backendRoot "data\hermes_home\sidecar_key.txt"
    if (Test-Path $keyFile) {
        $HermesSidecarKey = (Get-Content -Raw $keyFile).Trim()
        Write-Host "Loaded sidecar API key from $keyFile"
    } else {
        Write-Host "WARNING: no sidecar_key.txt found; start the sidecar first or pass -HermesSidecarKey."
    }
}

$env:BACKEND_PORT = [string]$BackendPort
$env:APP_ENV = "production"
$env:HERMES_AGENT_SOURCE = $HermesRoot
$env:HERMES_SIDECAR_URL = $HermesSidecarUrl
$env:HERMES_SIDECAR_API_KEY = $HermesSidecarKey
$env:HERMES_REMOTE_API_URL = $HermesApiUrl
$env:HERMES_REMOTE_API_KEY = $HermesApiKey
$env:ENABLE_HERMES_RUNTIME = "true"
$env:HERMES_FALLBACK_TO_LEGACY = "true"

Write-Host "Starting Flask backend on http://127.0.0.1:$BackendPort"
Write-Host "Hermes MAS sidecar target: $HermesSidecarUrl"
Write-Host "Hermes API target: $HermesApiUrl/v1"

Push-Location $backendRoot
try {
    python run.py
}
finally {
    Pop-Location
}
