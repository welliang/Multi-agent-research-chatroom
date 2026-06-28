param(
    [string]$ModelConfigPath = "",
    [string]$HermesHome = "",
    [string]$Toolsets = "research"
)

$ErrorActionPreference = "Stop"

if (-not $ModelConfigPath) {
    $ModelConfigPath = (Resolve-Path (Join-Path $PSScriptRoot "..\backend\config\model_configs.json")).Path
}
if (-not $HermesHome) {
    $HermesHome = (Join-Path $PSScriptRoot "..\backend\data\hermes_home")
}

if (-not (Test-Path $ModelConfigPath)) {
    throw "Model config not found: $ModelConfigPath"
}

function Test-RealApiKey([string]$value) {
    if (-not $value) { return $false }
    $lower = $value.Trim().ToLowerInvariant()
    $markers = @("placeholder", "replace_me", "your_", "api_key", "fill_in", "todo", "填入")
    foreach ($marker in $markers) {
        if ($lower.Contains($marker.ToLowerInvariant())) { return $false }
    }
    return $true
}

function Convert-ProviderForHermes($model) {
    $provider = [string]$model.provider
    $version = ([string]$model.version_label).ToLowerInvariant()
    $baseUrl = ([string]$model.base_url).ToLowerInvariant()
    $modelName = ([string]$model.model_name).ToLowerInvariant()
    if ($provider -eq "openai_responses" -or $version -eq "openai" -or $baseUrl.Contains("api.openai.com")) {
        return "openai-api"
    }
    if ($provider -eq "deepseek") { return "deepseek" }
    if ($provider -eq "qwen" -or $baseUrl.Contains("dashscope") -or $baseUrl.Contains("aliyuncs.com")) {
        return "alibaba"
    }
    if ($provider -eq "anthropic" -or $baseUrl.Contains("api.anthropic.com")) { return "anthropic" }
    if ($version -eq "zai" -or $baseUrl.Contains("z.ai") -or $modelName.StartsWith("glm-")) {
        return "zai"
    }
    if ($version -eq "moonshot" -or $version -eq "kimi" -or $baseUrl.Contains("moonshot") -or $baseUrl.Contains("kimi.com")) {
        return "kimi-coding"
    }
    if ($version -eq "xai" -or $version -eq "grok" -or $baseUrl.Contains("api.x.ai")) { return "xai" }
    if ($version -eq "gemini" -or $baseUrl.Contains("generativelanguage.googleapis.com")) { return "gemini" }
    if ($version -eq "openrouter" -or $baseUrl.Contains("openrouter.ai")) { return "openrouter" }
    if ($version -eq "minimax-cn" -or $baseUrl.Contains("minimaxi.com")) { return "minimax-cn" }
    if ($version -eq "minimax" -or $baseUrl.Contains("minimax.io")) { return "minimax" }
    return "custom"
}

function Convert-KeyEnvForHermes([string]$provider) {
    switch ($provider) {
        "openai-api" { return "OPENAI_API_KEY" }
        "deepseek" { return "DEEPSEEK_API_KEY" }
        "alibaba" { return "DASHSCOPE_API_KEY" }
        "anthropic" { return "ANTHROPIC_API_KEY" }
        "zai" { return "GLM_API_KEY" }
        "kimi-coding" { return "KIMI_API_KEY" }
        "xai" { return "XAI_API_KEY" }
        "gemini" { return "GOOGLE_API_KEY" }
        "openrouter" { return "OPENROUTER_API_KEY" }
        "minimax" { return "MINIMAX_API_KEY" }
        "minimax-cn" { return "MINIMAX_CN_API_KEY" }
        default { return "" }
    }
}

function Convert-ApiModeForHermes($model) {
    if ([string]$model.provider -eq "openai_responses") { return "codex_responses" }
    return "chat_completions"
}

function Convert-BaseUrlForHermes($model) {
    $baseUrl = ([string]$model.base_url).Trim().TrimEnd("/")
    if ([string]$model.provider -eq "deepseek" -and -not $baseUrl.EndsWith("/v1")) {
        return "$baseUrl/v1"
    }
    return $baseUrl
}

function Quote-Yaml([string]$value) {
    return "'" + $value.Replace("'", "''") + "'"
}

function Ensure-MasSoul([string]$HermesHomePath) {
    $soulPath = Join-Path $HermesHomePath "SOUL.md"
    $content = @(
        "You are a neutral model runtime inside a multi-agent scientific research chat system.",
        "",
        "Do not present yourself as Hermes Agent, Nous Research, or any named persona.",
        "Do not add roleplay, biography, permanent personality, or invented identity.",
        "Answer as the selected model participating in the current research workflow.",
        "Follow the user's current instructions and the MAS-provided context exactly.",
        "Use tools only when useful. Report uncertainty and limitations plainly."
    ) -join [Environment]::NewLine

    Set-Content -LiteralPath $soulPath -Value $content -Encoding UTF8
    return $soulPath
}

$payload = Get-Content -LiteralPath $ModelConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
$models = @($payload.models)
$selected = $models |
    Where-Object { $_.enabled -eq $true -and (Test-RealApiKey ([string]$_.api_key)) -and -not ([string]$_.base_url).StartsWith("mock://") } |
    Select-Object -First 1

if (-not $selected) {
    throw "No enabled production model with a real API key was found."
}

New-Item -ItemType Directory -Force -Path $HermesHome | Out-Null
$configPath = Join-Path $HermesHome "config.yaml"
$envPath = Join-Path $HermesHome ".env"
$soulPath = Ensure-MasSoul $HermesHome
$toolsetList = @($Toolsets.Split(",") | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$provider = Convert-ProviderForHermes $selected
$keyEnv = Convert-KeyEnvForHermes $provider

$lines = @()
$lines += "model:"
$lines += "  default: $(Quote-Yaml ([string]$selected.model_name))"
$lines += "  provider: $(Quote-Yaml $provider)"
$lines += "  base_url: $(Quote-Yaml (Convert-BaseUrlForHermes $selected))"
$lines += "  api_mode: $(Quote-Yaml (Convert-ApiModeForHermes $selected))"
if (-not $keyEnv) {
    $lines += "  api_key: $(Quote-Yaml ([string]$selected.api_key))"
}
$lines += "platform_toolsets:"
$lines += "  api_server:"
foreach ($toolset in $toolsetList) {
    $lines += "    - $(Quote-Yaml $toolset)"
}
$lines += "agent:"
$lines += "  disabled_toolsets: []"

Set-Content -LiteralPath $configPath -Value ($lines -join [Environment]::NewLine) -Encoding UTF8

if ($keyEnv) {
    $envLines = @(
        "# Generated from backend/config/model_configs.json.",
        "# Do not commit this file.",
        "$keyEnv=$([string]$selected.api_key)"
    )
    Set-Content -LiteralPath $envPath -Value ($envLines -join [Environment]::NewLine) -Encoding UTF8
}

Write-Host "Synced Hermes default model config for $($selected.display_name) to $configPath"
if ($keyEnv) {
    Write-Host "Synced Hermes provider credential to $envPath as $keyEnv"
}
Write-Host "Synced neutral MAS identity to $soulPath"
