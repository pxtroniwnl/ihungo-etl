# Corrida del ETL con registro en logs\. Uso:
#   powershell -ExecutionPolicy Bypass -File pipelines\historical\scripts\ops\correr.ps1              (incremental)
#   powershell -ExecutionPolicy Bypass -File pipelines\historical\scripts\ops\correr.ps1 --completo   (relee todo)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent)  # scripts/ops -> pipelines/historical
New-Item -ItemType Directory -Force logs | Out-Null
$log = "logs\corrida_{0}.log" -f (Get-Date -Format "yyyyMMdd_HHmm")
if ((docker inspect -f '{{.State.Running}}' ihungo-postgres) -ne "true") { docker compose -f ..\..\docker-compose.yml up -d; Start-Sleep -Seconds 10 }
$env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\ihungo-etl correr @args 2>&1 | Tee-Object -FilePath $log
Write-Host "Registro guardado en $log"
exit $LASTEXITCODE
