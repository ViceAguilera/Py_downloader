# Crea (o actualiza) el acceso directo "Descargador YouTube" en el escritorio.
# Uso: powershell -ExecutionPolicy Bypass -File crear_acceso_directo.ps1

$pythonw = (Get-Command pythonw -ErrorAction Stop).Source
$escritorio = [Environment]::GetFolderPath('Desktop')
$ruta = Join-Path $escritorio 'Descargador YouTube.lnk'

$acceso = (New-Object -ComObject WScript.Shell).CreateShortcut($ruta)
$acceso.TargetPath = $pythonw
$acceso.Arguments = '"' + (Join-Path $PSScriptRoot 'descargador.pyw') + '"'
$acceso.WorkingDirectory = $PSScriptRoot
$acceso.IconLocation = (Join-Path $PSScriptRoot 'assets\icono.ico') + ',0'
$acceso.Description = 'Descargar videos de YouTube como MP3 o MP4'
$acceso.Save()

Write-Output "Acceso directo creado: $ruta"
