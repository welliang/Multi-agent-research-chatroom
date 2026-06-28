param(
    [string]$HermesRoot = "",
    [string]$HermesHome = "",
    [string]$HostName = "127.0.0.1",
    [int]$Port = 8643,
    [string]$ApiKey = "local-hermes-sidecar-key",
    [int]$MaxIterations = 30,
    [string]$EnabledToolsets = "research",
    [string]$DisabledToolsets = ""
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
& (Join-Path $PSScriptRoot "sync_hermes_config_from_models.ps1") -HermesHome $HermesHome -Toolsets $EnabledToolsets

# Replace the well-known default key with a random per-run secret and hand it to
# the Flask backend through a file under hermes_home (both processes are local).
if (-not $ApiKey -or $ApiKey -eq "local-hermes-sidecar-key") {
    $ApiKey = [guid]::NewGuid().ToString("N")
    $keyFile = Join-Path $HermesHome "sidecar_key.txt"
    Set-Content -Path $keyFile -Value $ApiKey -Encoding ascii -NoNewline
    Write-Host "Generated random sidecar API key -> $keyFile"
}

$sidecar = (Resolve-Path (Join-Path $PSScriptRoot "..\backend\hermes_sidecar\server.py")).Path

$env:HERMES_HOME = (Resolve-Path $HermesHome).Path
$env:HERMES_HOME_DIR = (Resolve-Path $HermesHome).Path
$env:HERMES_AGENT_SOURCE = $HermesRoot
$env:HERMES_SIDECAR_API_KEY = $ApiKey
$env:HERMES_MAX_ITERATIONS = [string]$MaxIterations
$env:HERMES_ENABLED_TOOLSETS = $EnabledToolsets
$env:HERMES_DISABLED_TOOLSETS = $DisabledToolsets

Write-Host "Starting Hermes MAS sidecar: http://$HostName`:$Port"
Write-Host "Sidecar API key configured: $([bool]$ApiKey)"

$argsList = @(
    $sidecar,
    "--host", $HostName,
    "--port", [string]$Port,
    "--api-key", $ApiKey,
    "--hermes-root", $HermesRoot,
    "--hermes-home", $env:HERMES_HOME,
    "--max-iterations", [string]$MaxIterations,
    "--enabled-toolsets", $EnabledToolsets
)
if ($DisabledToolsets) {
    $argsList += @("--disabled-toolsets", $DisabledToolsets)
}

& $python @argsList
