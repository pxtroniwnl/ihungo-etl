# Respaldo completo de la base en respaldos\ (formato comprimido de pg_dump). Restaurar con:
#   docker exec -i ihungo-postgres pg_restore -U <usuario> -d <base> --clean < respaldos\archivo.dump
$ErrorActionPreference = "Stop"
Set-Location (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent)  # scripts/ops -> repo root
Get-Content .env | Where-Object { $_ -match '^\s*([A-Z_]+)=(.*)$' } | ForEach-Object {
    $k, $v = $_ -split '=', 2; Set-Item -Path "env:$($k.Trim())" -Value $v.Trim() }
New-Item -ItemType Directory -Force respaldos | Out-Null
$archivo = "respaldos\ihungo_{0}.dump" -f (Get-Date -Format "yyyyMMdd_HHmm")
cmd /c "docker exec ihungo-postgres pg_dump -U $env:POSTGRES_USER -d $env:POSTGRES_DB -Fc > `"$archivo`""
if ($LASTEXITCODE -ne 0) { throw "Falló el respaldo" }
Write-Host "Respaldo: $archivo ($([math]::Round((Get-Item $archivo).Length / 1MB, 1)) MB)"
# Conserva los 14 respaldos más recientes
Get-ChildItem respaldos\ihungo_*.dump | Sort-Object LastWriteTime -Descending | Select-Object -Skip 14 | Remove-Item
