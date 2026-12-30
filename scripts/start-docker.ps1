# Recover stale Docker Desktop unix-socket folders on Windows and start the engine.

$ErrorActionPreference = "Stop"
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$stale = Join-Path $env:LOCALAPPDATA "docker-stale-sockets"
New-Item -ItemType Directory -Force $stale | Out-Null

Get-Process | Where-Object { $_.ProcessName -match '^(Docker Desktop|com.docker.backend|com.docker.build|docker-ai)$' } |
    Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 3

foreach ($dir in @("$env:LOCALAPPDATA\Docker\run", "$env:LOCALAPPDATA\docker-secrets-engine")) {
    if (Test-Path $dir) {
        Move-Item $dir (Join-Path $stale ((Split-Path $dir -Leaf) + "-$stamp"))
        New-Item -ItemType Directory $dir | Out-Null
    }
}

Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"
Write-Host "Waiting for Docker engine..."
$ErrorActionPreference = "Continue"
for ($i = 0; $i -lt 60; $i++) {
    docker info --format "{{.ServerVersion}}" 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { Write-Host "Docker is ready."; exit 0 }
    Start-Sleep -Seconds 5
}
Write-Error "Docker did not start within 5 minutes."
