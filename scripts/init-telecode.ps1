param(
  [string]$PublicBaseUrl,
  [string]$TelegramOwnerUserId,
  [string]$TelegramBotToken = "",
  [string]$Timezone = "UTC",
  [string]$DataRoot,
  [string[]]$Workspace = @(),
  [string]$DefaultWorkspace,
  [switch]$Force
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

function New-RandomSecret {
  param([int]$Bytes = 24)
  $buffer = New-Object byte[] $Bytes
  [System.Security.Cryptography.RandomNumberGenerator]::Fill($buffer)
  [Convert]::ToBase64String($buffer).TrimEnd('=')
}

function Escape-YamlSingleQuote {
  param([string]$Value)
  return $Value.Replace("'", "''")
}

function Parse-WorkspaceSpec {
  param([string]$Spec)
  $parts = $Spec -split '=', 2
  if ($parts.Count -ne 2) {
    throw "Workspace specs must look like alias=C:\\path\\to\\folder"
  }

  $alias = $parts[0].Trim().ToLowerInvariant()
  $hostPath = $parts[1].Trim()
  if (-not $alias) {
    throw "Workspace alias cannot be empty."
  }
  if (-not (Test-Path -LiteralPath $hostPath)) {
    throw "Workspace host path not found: $hostPath"
  }

  return [pscustomobject]@{
    Alias = $alias
    HostPath = (Resolve-Path -LiteralPath $hostPath).Path
    ContainerPath = "/workspaces/$alias"
  }
}

if (-not $PublicBaseUrl) {
  $PublicBaseUrl = Read-Host "Public n8n base URL (example: https://your-domain)"
}
if (-not $TelegramOwnerUserId) {
  $TelegramOwnerUserId = Read-Host "Telegram owner user ID"
}
if (-not $DataRoot) {
  $DataRoot = Join-Path $repoRoot 'data'
}

$dataRootResolved = $DataRoot
if (-not [System.IO.Path]::IsPathRooted($dataRootResolved)) {
  $dataRootResolved = Join-Path $repoRoot $dataRootResolved
}

$pathsToCreate = @(
  $dataRootResolved,
  (Join-Path $dataRootResolved 'history'),
  (Join-Path $dataRootResolved 'state'),
  (Join-Path $dataRootResolved 'default-workspace'),
  (Join-Path $repoRoot 'config')
)
foreach ($path in $pathsToCreate) {
  New-Item -ItemType Directory -Force -Path $path | Out-Null
}

$workspaces = @()
foreach ($spec in $Workspace) {
  $workspaces += Parse-WorkspaceSpec -Spec $spec
}


$envPath = Join-Path $repoRoot '.env'
if ((Test-Path -LiteralPath $envPath) -and -not $Force) {
  throw ".env already exists. Re-run with -Force to overwrite it."
}

$envContent = @(
  "TELECODE_PUBLIC_BASE_URL=$PublicBaseUrl",
  "TELEGRAM_OWNER_USER_ID=$TelegramOwnerUserId",
  "TELEGRAM_BOT_TOKEN=$TelegramBotToken",
  "N8N_CALLBACK_SECRET=$(New-RandomSecret)",
  "N8N_ENCRYPTION_KEY=$(New-RandomSecret)",
  "TELECODE_POSTGRES_DB=telecode",
  "TELECODE_POSTGRES_USER=telecode",
  "TELECODE_POSTGRES_PASSWORD=$(New-RandomSecret)",
  "TELECODE_TIMEZONE=$Timezone",
  "TELECODE_N8N_PORT=5678",
  "TELECODE_BRIDGE_PORT=8787"
) -join "`n"
[System.IO.File]::WriteAllText($envPath, $envContent + "`n", (New-Object System.Text.UTF8Encoding($false)))

$workspacePayload = [ordered]@{
  version = 1
  defaultWorkspace = if ($DefaultWorkspace) { $DefaultWorkspace } else { $null }
  workspaces = [ordered]@{}
}
foreach ($workspaceEntry in $workspaces) {
  $workspacePayload.workspaces[$workspaceEntry.Alias] = [ordered]@{
    path = $workspaceEntry.ContainerPath
    hostPath = $workspaceEntry.HostPath
    description = "Mounted workspace: $($workspaceEntry.Alias)"
  }
}
$workspaceJson = $workspacePayload | ConvertTo-Json -Depth 6
[System.IO.File]::WriteAllText((Join-Path $repoRoot 'config\workspaces.json'), $workspaceJson + "`n", (New-Object System.Text.UTF8Encoding($false)))

$overridePath = Join-Path $repoRoot 'docker-compose.override.yml'
if ($workspaces.Count -gt 0) {
  $lines = @(
    'services:',
    '  telecode-bridge:',
    '    volumes:'
  )
  foreach ($workspaceEntry in $workspaces) {
    $source = Escape-YamlSingleQuote -Value $workspaceEntry.HostPath
    $target = Escape-YamlSingleQuote -Value $workspaceEntry.ContainerPath
    $lines += "      - type: bind"
    $lines += "        source: '$source'"
    $lines += "        target: '$target'"
  }
  [System.IO.File]::WriteAllText($overridePath, ($lines -join "`n") + "`n", (New-Object System.Text.UTF8Encoding($false)))
} elseif (Test-Path -LiteralPath $overridePath) {
  Remove-Item -LiteralPath $overridePath -Force
}

Write-Host "TeleCode v2 files created."
Write-Host "- .env"
Write-Host "- config/workspaces.json"
if ($workspaces.Count -gt 0) {
  Write-Host "- docker-compose.override.yml"
}
Write-Host ""
Write-Host "Workspace behavior:"
Write-Host "- By default, Telegram messages stay in the neutral workspace unless you explicitly use @alias or pass -DefaultWorkspace."
if ($DefaultWorkspace) {
  Write-Host "- Default workspace enabled: @$DefaultWorkspace"
}
Write-Host ""
Write-Host "Next steps:"
Write-Host "1. Review .env and config/workspaces.json"
Write-Host "2. Run: docker compose build"
Write-Host "3. Authenticate Codex once: docker compose run --rm telecode-bridge codex"
Write-Host "4. Start everything: docker compose up -d"