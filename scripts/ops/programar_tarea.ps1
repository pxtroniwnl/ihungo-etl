# Programa la corrida incremental diaria (6:30 a. m.) y un respaldo después, como tarea de Windows del usuario actual.
# El PC debe estar encendido y con Google Drive sincronizado a esa hora.
$repo = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent  # scripts/ops -> repo root
$accion = New-ScheduledTaskAction -Execute "powershell.exe" -WorkingDirectory $repo `
    -Argument "-ExecutionPolicy Bypass -Command `"& '$repo\scripts\ops\correr.ps1'; & '$repo\scripts\ops\respaldar.ps1'`""
$cuando = New-ScheduledTaskTrigger -Daily -At 6:30am
$ajustes = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 3)
Register-ScheduledTask -TaskName "ihungo-etl diario" -Action $accion -Trigger $cuando -Settings $ajustes -Force
Write-Host "Tarea 'ihungo-etl diario' programada a las 6:30 a. m. Para quitarla: Unregister-ScheduledTask 'ihungo-etl diario'"
