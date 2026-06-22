param(
  [switch]$Background
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

function Import-DotEnv {
  param([string]$Path)

  if (-not (Test-Path -LiteralPath $Path)) {
    return
  }

  foreach ($line in Get-Content -LiteralPath $Path) {
    $trimmed = $line.Trim()
    if (-not $trimmed -or $trimmed.StartsWith("#")) {
      continue
    }

    $parts = $trimmed -split "=", 2
    if ($parts.Count -ne 2) {
      continue
    }

    [System.Environment]::SetEnvironmentVariable($parts[0], $parts[1])
  }
}

Import-DotEnv -Path (Join-Path $repoRoot "bridge\.env")

$venvDir = Join-Path $repoRoot "bridge\.venv"
$pythonExe = Join-Path $venvDir "Scripts\python.exe"

if (-not (Test-Path -LiteralPath $pythonExe)) {
  py -3 -m venv $venvDir
}

& $pythonExe -m pip install --upgrade pip | Out-Host
& $pythonExe -m pip install -r (Join-Path $repoRoot "bridge\requirements.txt") | Out-Host

$port = if ($env:BRIDGE_PORT) { $env:BRIDGE_PORT } else { "8787" }
$args = @("-m", "uvicorn", "bridge.app:app", "--host", "127.0.0.1", "--port", $port)

function Get-ExistingBridgeProcesses {
  param(
    [string]$Port,
    [string]$PythonPath
  )

  $escapedPythonPath = [regex]::Escape($PythonPath)
  $cmdPattern = "${escapedPythonPath}.*-m uvicorn bridge\.app:app --host 127\.0\.0\.1 --port $Port"

  Get-CimInstance Win32_Process |
    Where-Object {
      $_.Name -eq "python.exe" -and
      $_.CommandLine -match $cmdPattern
    }
}

function Stop-ExistingBridgeProcesses {
  param(
    [string]$Port,
    [string]$PythonPath
  )

  $existing = @(Get-ExistingBridgeProcesses -Port $Port -PythonPath $PythonPath)
  foreach ($process in $existing) {
    try {
      Stop-Process -Id $process.ProcessId -Force -ErrorAction Stop
    }
    catch {
      Write-Warning "Could not stop existing bridge PID $($process.ProcessId): $($_.Exception.Message)"
    }
  }

  if ($existing.Count -gt 0) {
    Start-Sleep -Seconds 1
  }
}

function Wait-ForBridgeHealth {
  param([string]$Port)

  $uri = "http://127.0.0.1:$Port/healthz"
  for ($attempt = 0; $attempt -lt 20; $attempt++) {
    try {
      $response = Invoke-RestMethod -Uri $uri -Method Get -TimeoutSec 2
      if ($response.ok) {
        return $response
      }
    }
    catch {
    }
    Start-Sleep -Milliseconds 500
  }

  throw "Bridge did not become healthy at $uri"
}

Stop-ExistingBridgeProcesses -Port $port -PythonPath $pythonExe

if ($Background) {
  $logDir = Join-Path $repoRoot "bridge\.state"
  New-Item -ItemType Directory -Path $logDir -Force | Out-Null
  $stdoutPath = Join-Path $logDir "bridge.stdout.log"
  $stderrPath = Join-Path $logDir "bridge.stderr.log"
  $process = Start-Process -FilePath $pythonExe -ArgumentList $args -WorkingDirectory $repoRoot -WindowStyle Hidden -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath -PassThru
  Wait-ForBridgeHealth -Port $port | Out-Null
  Write-Host "TeleCode bridge started in background on http://127.0.0.1:$port (PID $($process.Id))."
  Write-Host "Logs: $stdoutPath and $stderrPath"
  exit 0
}

& $pythonExe @args
