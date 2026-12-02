#!/usr/bin/env bash
# Instala todo lo necesario para crear videos con este repo (Linux / WSL / macOS).
#   bash setup/install.sh                       # ComfyUI en ./ComfyUI
#   COMFY_DIR=/ruta/ComfyUI bash setup/install.sh --skip-models
# Idempotente: relanzalo cuantas veces quieras.
set -u
REPO="$(cd "$(dirname "$0")/.." && pwd)"
COMFY_DIR="${COMFY_DIR:-$REPO/ComfyUI}"
CUDA_INDEX="${CUDA_INDEX:-https://download.pytorch.org/whl/cu128}"
SKIP_MODELS=0; YES=""
for a in "$@"; do
  case "$a" in --skip-models) SKIP_MODELS=1 ;; --yes) YES="--yes" ;; esac
done
step() { printf '\n== %s\n' "$1"; }
fail() { printf '[FALLO] %s\n' "$1"; exit 1; }

step "Herramientas basicas"
command -v git >/dev/null || fail "Falta git"
PY=$(command -v python3 || command -v python) || fail "Falta Python 3.10+"
"$PY" -c 'import sys; sys.exit(sys.version_info < (3,10))' || fail "Hace falta Python 3.10 o superior"
command -v ffmpeg >/dev/null || fail "Falta ffmpeg (apt install ffmpeg / brew install ffmpeg)"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null || echo "  [AVISO] sin GPU NVIDIA visible: LTX-2.5 necesita >= 6 GB de VRAM"

step "ComfyUI en $COMFY_DIR"
if [ ! -f "$COMFY_DIR/main.py" ]; then
  git clone https://github.com/comfyanonymous/ComfyUI "$COMFY_DIR" || fail "git clone fallo"
else
  git -C "$COMFY_DIR" pull --ff-only || true
fi
CPY="$COMFY_DIR/.venv/bin/python"
if [ ! -x "$CPY" ]; then
  "$PY" -m venv "$COMFY_DIR/.venv"
  "$CPY" -m pip install --upgrade pip
  if [ "$(uname)" = "Darwin" ]; then "$CPY" -m pip install torch torchvision torchaudio
  else "$CPY" -m pip install torch torchvision torchaudio --index-url "$CUDA_INDEX" || fail "PyTorch fallo"; fi
fi
"$CPY" -m pip install -r "$COMFY_DIR/requirements.txt" || fail "requirements de ComfyUI fallo"

step "Entorno del pipeline (.venv)"
VPY="$REPO/.venv/bin/python"
[ -x "$VPY" ] || "$PY" -m venv "$REPO/.venv"
"$VPY" -m pip install --upgrade pip
"$VPY" -m pip install -r "$REPO/requirements.txt" || fail "requirements del pipeline fallo"

if [ "$SKIP_MODELS" = 0 ]; then
  step "Modelos (~61 GB)"
  "$VPY" "$REPO/setup/download_models.py" --comfy "$COMFY_DIR" $YES
  [ $? -eq 2 ] && echo "  [AVISO] Faltan los modelos de LTX-2.5: exporta HF_TOKEN (ver arriba) y relanza."
fi

step "Listo"
echo "  1. Arranca ComfyUI:   (cd \"$COMFY_DIR\" && .venv/bin/python main.py --port 8188)"
echo "  2. Comprueba:         .venv/bin/python execution/pipeline.py check"
echo "  3. Sigue el README desde 'Tu primer video'."
