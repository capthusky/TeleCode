param(
  [string]$ContainerName = "n8n"
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

node .\scripts\generate-telecode-workflows.mjs

$workflows = @(
  @{ Name = "TeleCode Ingress"; File = Join-Path $repoRoot "workflows\Utilities\TeleCode Ingress.json" },
  @{ Name = "TeleCode Events"; File = Join-Path $repoRoot "workflows\Utilities\TeleCode Events.json" }
)

foreach ($workflow in $workflows) {
  $containerInput = "/tmp/" + [System.IO.Path]::GetFileName($workflow.File)
  docker cp $workflow.File "${ContainerName}:$containerInput" | Out-Null
  docker exec $ContainerName n8n import:workflow --input=$containerInput | Out-Host
}

$listed = docker exec $ContainerName n8n list:workflow
$workflowIds = @{}
foreach ($line in $listed) {
  if ($line -notmatch "\|") { continue }
  $parts = $line -split "\|", 2
  if ($parts.Count -ne 2) { continue }
  $workflowIds[$parts[1]] = $parts[0]
}

foreach ($workflow in $workflows) {
  if (-not $workflowIds.ContainsKey($workflow.Name)) {
    throw "Could not find workflow ID for '$($workflow.Name)' after import."
  }

  $workflowId = $workflowIds[$workflow.Name]
  docker exec $ContainerName n8n publish:workflow --id=$workflowId | Out-Host

  $containerOutput = "/tmp/export-" + ($workflow.Name -replace "[^A-Za-z0-9]+", "-").Trim("-") + ".json"
  docker exec $ContainerName n8n export:workflow --id=$workflowId --output=$containerOutput | Out-Host
  docker cp "${ContainerName}:$containerOutput" $workflow.File | Out-Null
  node -e "const fs=require('fs'); const file=process.argv[1]; const parsed=JSON.parse(fs.readFileSync(file,'utf8')); const normalized=Array.isArray(parsed)&&parsed.length===1 ? parsed[0] : parsed; fs.writeFileSync(file, JSON.stringify(normalized, null, 2) + '\n', 'utf8');" $workflow.File
}