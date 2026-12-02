<#
  install-windows.ps1 - Instala Edgar Assistant como una aplicacion de escritorio.

  Uso (desde esta carpeta, en PowerShell):
      .\install-windows.ps1                  # instala y crea los accesos directos
      .\install-windows.ps1 -AlIniciarWindows # ademas, se abre solo al encender el PC

  Que hace:
    1. Crea el entorno .venv (si no existe) e instala la aplicacion.
    2. Comprueba que Ollama esta instalado.
    3. Crea "Edgar Assistant" en el Escritorio y en el menu Inicio, con su icono.
  Para desinstalar: borra los accesos directos y la carpeta .venv.
#>
param([switch]$AlIniciarWindows)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Set-Location $root

Write-Host "`n== Edgar Assistant ==" -ForegroundColor Yellow

# 1. Entorno de Python
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "Creando el entorno .venv..."
    python -m venv .venv
}
Write-Host "Instalando la aplicacion (puede tardar un minuto)..."
& $venvPython -m pip install --quiet --upgrade pip
& $venvPython -m pip install --quiet -e .

$appExe = Join-Path $root ".venv\Scripts\edgar-app.exe"
if (-not (Test-Path $appExe)) { throw "No se ha creado $appExe. Revisa los mensajes de pip." }

# 2. Ollama
if (Get-Command ollama -ErrorAction SilentlyContinue) {
    Write-Host "Ollama encontrado." -ForegroundColor Green
} else {
    Write-Host "Aviso: no encuentro Ollama. Instalalo con: winget install Ollama.Ollama" -ForegroundColor Red
}

# 3. Accesos directos
function New-Shortcut([string]$folder) {
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut((Join-Path $folder "Edgar Assistant.lnk"))
    $lnk.TargetPath = $appExe
    $lnk.WorkingDirectory = $root
    $lnk.IconLocation = (Join-Path $root "assets\icon.ico")
    $lnk.Description = "Emails y documentacion de codigo con IA local"
    $lnk.Save()
    Write-Host "Acceso directo creado en: $folder" -ForegroundColor Green
}
New-Shortcut ([Environment]::GetFolderPath("Desktop"))
New-Shortcut ([Environment]::GetFolderPath("Programs"))
if ($AlIniciarWindows) { New-Shortcut ([Environment]::GetFolderPath("Startup")) }

Write-Host "`nListo. Abre 'Edgar Assistant' desde el Escritorio o el menu Inicio." -ForegroundColor Yellow
