<#
.SYNOPSIS
  Instala todo lo necesario para crear videos con este repo (Windows).

.DESCRIPTION
  1. Comprueba git, Python y ffmpeg (instala ffmpeg con winget si falta).
  2. Clona ComfyUI (si no le pasas uno existente) y crea su entorno con PyTorch + CUDA.
  3. Crea el entorno ligero del pipeline (.venv del repo).
  4. Descarga los modelos que piden los workflows (~61 GB; LTX-2.5 necesita HF_TOKEN).

  Es idempotente: puedes relanzarlo cuantas veces quieras; salta lo que ya esta hecho.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File setup\install.ps1
  powershell -ExecutionPolicy Bypass -File setup\install.ps1 -ComfyDir "D:\ComfyUI" -SkipModels
#>
param(
    [string]$ComfyDir = "",
    [switch]$SkipModels,
    [switch]$Yes,
    [string]$CudaIndex = "https://download.pytorch.org/whl/cu128"
)
$ErrorActionPreference = 'Continue'   # git/pip escriben avisos en stderr: no abortar por eso
$Repo = Split-Path -Parent $PSScriptRoot
if (-not $ComfyDir) { $ComfyDir = Join-Path $Repo "ComfyUI" }

function Step($t) { Write-Host ""; Write-Host ("== " + $t) -ForegroundColor Cyan }
function Fail($t) { Write-Host ("[FALLO] " + $t) -ForegroundColor Red; exit 1 }
function Ok($t)   { Write-Host ("  [ok] " + $t) -ForegroundColor Green }

# ---------------------------------------------------------------- 1. herramientas
Step "Herramientas basicas"
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Fail "Falta git. Instala con: winget install Git.Git" }
Ok ("git: " + (git --version))

$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { Fail "Falta Python 3.10-3.13. Instala con: winget install Python.Python.3.12" }
$pyver = (python -c "import sys;print('%d.%d'%sys.version_info[:2])")
if ([version]$pyver -lt [version]"3.10") { Fail "Python $pyver es muy viejo: hace falta 3.10 o superior" }
Ok "python $pyver"

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host "  ffmpeg no esta en PATH; instalando con winget..."
    winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { Fail "ffmpeg sigue sin aparecer. Abre una terminal NUEVA y relanza este script." }
}
Ok "ffmpeg"

$gpu = (nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>$null)
if ($gpu) { Ok "GPU: $gpu" } else { Write-Host "  [AVISO] No se detecta GPU NVIDIA (nvidia-smi). LTX-2.5 necesita una con >= 6 GB de VRAM." -ForegroundColor Yellow }

# ---------------------------------------------------------------- 2. ComfyUI
Step "ComfyUI en $ComfyDir"
if (-not (Test-Path (Join-Path $ComfyDir "main.py"))) {
    git clone https://github.com/comfyanonymous/ComfyUI "$ComfyDir"
    if ($LASTEXITCODE -ne 0) { Fail "git clone de ComfyUI fallo" }
} else { Ok "ya existe; actualizando"; git -C "$ComfyDir" pull --ff-only }

$cpy = Join-Path $ComfyDir ".venv\Scripts\python.exe"
if (-not (Test-Path $cpy)) {
    python -m venv (Join-Path $ComfyDir ".venv")
    & $cpy -m pip install --upgrade pip
    & $cpy -m pip install torch torchvision torchaudio --index-url $CudaIndex
    if ($LASTEXITCODE -ne 0) { Fail "No se pudo instalar PyTorch con CUDA ($CudaIndex)" }
}
& $cpy -m pip install -r (Join-Path $ComfyDir "requirements.txt")
if ($LASTEXITCODE -ne 0) { Fail "pip install de ComfyUI fallo" }
$cuda = (& $cpy -c "import torch;print(torch.cuda.is_available())")
if ($cuda -eq "True") { Ok "PyTorch ve la GPU" } else { Write-Host "  [AVISO] PyTorch no ve CUDA: revisa el driver de NVIDIA." -ForegroundColor Yellow }

# ---------------------------------------------------------------- 3. pipeline
Step "Entorno del pipeline (.venv)"
$vpy = Join-Path $Repo ".venv\Scripts\python.exe"
if (-not (Test-Path $vpy)) { python -m venv (Join-Path $Repo ".venv") }
& $vpy -m pip install --upgrade pip
& $vpy -m pip install -r (Join-Path $Repo "requirements.txt")
if ($LASTEXITCODE -ne 0) { Fail "pip install del pipeline fallo" }
Ok "dependencias del pipeline"

# ---------------------------------------------------------------- 4. modelos
if (-not $SkipModels) {
    Step "Modelos (~61 GB)"
    $args2 = @((Join-Path $Repo "setup\download_models.py"), "--comfy", $ComfyDir)
    if ($Yes) { $args2 += "--yes" }
    & $vpy @args2
    if ($LASTEXITCODE -eq 2) { Write-Host "  [AVISO] Faltan los modelos de LTX-2.5: sigue las instrucciones de arriba (HF_TOKEN) y relanza." -ForegroundColor Yellow }
}

Step "Listo"
Write-Host "  1. Arranca ComfyUI (dejalo abierto en otra terminal):"
Write-Host "       powershell -ExecutionPolicy Bypass -File setup\start_comfyui.ps1"
Write-Host "  2. Comprueba que todo responde:"
Write-Host "       .venv\Scripts\python execution\pipeline.py check"
Write-Host "  3. Sigue la guia del README desde 'Tu primer video'."
