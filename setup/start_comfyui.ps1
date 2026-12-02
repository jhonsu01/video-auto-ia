<#
.SYNOPSIS
  Arranca ComfyUI en http://127.0.0.1:8188 con el entorno creado por install.ps1.
  Deja esta terminal abierta mientras generas.
#>
param(
    [string]$ComfyDir = "",
    [int]$Port = 8188,
    [string]$Extra = ""
)
$Repo = Split-Path -Parent $PSScriptRoot
if (-not $ComfyDir) { $ComfyDir = Join-Path $Repo "ComfyUI" }
$cpy = Join-Path $ComfyDir ".venv\Scripts\python.exe"
if (-not (Test-Path $cpy)) { Write-Host "No existe $cpy. Ejecuta primero setup\install.ps1"; exit 1 }
Set-Location $ComfyDir
$a = @("main.py", "--port", "$Port")
if ($Extra) { $a += $Extra.Split(" ") }
& $cpy @a
