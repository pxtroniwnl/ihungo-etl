# Instalación en Windows (una sola vez). Ejecutar desde la carpeta del repo:
#   powershell -ExecutionPolicy Bypass -File pipelines\historical\scripts\ops\instalar.ps1
# Requisitos: Docker Desktop abierto, Python 3.11+ y Google Drive para escritorio con la unidad G:.
$ErrorActionPreference = "Stop"
$pipeline = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent  # scripts/ops -> pipelines/historical
Set-Location (Split-Path (Split-Path $pipeline -Parent) -Parent)       # repo root: .env and docker-compose.yml

function Aleatorio([int]$n) { -join ((48..57) + (65..90) + (97..122) | Get-Random -Count $n | ForEach-Object { [char]$_ }) }

Write-Host "1/5 Revisando requisitos..."
docker version --format '{{.Server.Version}}' | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Docker Desktop no está corriendo. Ábrelo y vuelve a intentar." }
$py = "python"
if (Get-Command py -ErrorAction SilentlyContinue) { $py = "py" }
& $py --version

Write-Host "2/5 Archivo .env (claves locales; nunca se sube a Git)..."
if (-not (Test-Path .env)) {
    $clave = Aleatorio 24
    $sal = Aleatorio 48
    $lineas = (Get-Content .env.example) `
        -replace 'cambia-esta-clave', $clave `
        -replace 'pon-aqui-una-frase-larga-y-secreta', $sal
    # UTF-8 sin BOM: Docker y Python leen el archivo sin caracteres extraños
    [System.IO.File]::WriteAllLines((Join-Path (Get-Location) ".env"), [string[]]$lineas)
    Write-Host "   .env creado con clave y sal al azar. GUARDA una copia de IHUNGO_SAL_CEDULA en un lugar seguro:"
    Write-Host "   si se pierde, las cédulas ya cargadas no se podrán volver a cruzar."
} else { Write-Host "   .env ya existe, no se toca." }

Write-Host "3/5 Levantando PostgreSQL 16 en Docker..."
docker compose up -d
for ($i = 0; $i -lt 30; $i++) {
    $estado = docker inspect -f '{{.State.Health.Status}}' ihungo-postgres
    if ($estado -eq "healthy") { break }
    Start-Sleep -Seconds 2
}
if ($estado -ne "healthy") { throw "PostgreSQL no arrancó. Revisa: docker logs ihungo-postgres" }

Write-Host "4/5 Entorno de Python..."
Set-Location $pipeline
if (-not (Test-Path .venv)) { & $py -m venv .venv }
.\.venv\Scripts\python -m pip install --upgrade pip | Out-Null
.\.venv\Scripts\pip install -e ".[dev]"

Write-Host "5/5 Creando la base (esquemas, modelo, gobierno, permisos, calendario)..."
.\.venv\Scripts\ihungo-etl iniciar-base

Write-Host ""
Write-Host "Listo. Siguiente paso (desde pipelines\historical):"
Write-Host "   .\.venv\Scripts\ihungo-etl correr --simular   (ver qué archivos leería)"
Write-Host "   powershell -File scripts\ops\correr.ps1           (carga real)"
