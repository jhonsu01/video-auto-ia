# Instrucciones para agentes de IA

Este archivo es para el agente (Claude Code, Codex, Gemini CLI, Cursor, etc.) que trabaja en este
repo. La guía para personas está en [`README.md`](README.md); léela si necesitas detalle.
`CLAUDE.md` es una copia idéntica de este archivo.

## Qué es este repo

Pipeline para crear videos cortos (6 escenas × 10 s, 9:16) con un personaje consistente que habla,
usando ComfyUI (Z-Image Turbo para imágenes, LTX-2.5 para video con audio) en la GPU del usuario.
Punto de entrada: `execution/pipeline.py`.

## Si el usuario pide "instala lo necesario" (o algo parecido)

Sigue estos pasos en orden y **reporta el resultado de cada uno**. No inventes que algo funcionó:
ejecuta y lee la salida.

1. **Detecta el sistema** (Windows → PowerShell; Linux/WSL/macOS → bash) y comprueba requisitos:
   - GPU NVIDIA con ≥ 6 GB de VRAM (`nvidia-smi`). Si no hay, avisa: la parte de video no es
     práctica sin ella; la de imagen sí funciona.
   - **Espacio libre ≥ 70 GB** en el disco donde irá ComfyUI. Mídelo antes de descargar.
     Si no hay espacio, pregunta al usuario en qué disco instalar (`-ComfyDir` / `COMFY_DIR`).
   - git, Python 3.10–3.13, ffmpeg.
2. **Pregunta al usuario si ya tiene ComfyUI instalado.** Si lo tiene, usa su carpeta
   (`-ComfyDir`); no clones otro.
3. **Token de Hugging Face para LTX-2.5.** Explica al usuario que debe:
   aceptar la licencia en <https://huggingface.co/Lightricks/LTX-2.5>, crear un token de lectura en
   <https://huggingface.co/settings/tokens> y ponerlo él mismo en la variable `HF_TOKEN` de su
   terminal. **Nunca pidas que te pegue el token en el chat, nunca lo escribas en un archivo del repo
   y nunca lo teclees tú.** Si el usuario prefiere, instala primero sin modelos de video
   (`download_models.py --only image`).
4. **Ejecuta el instalador:**
   - Windows: `powershell -ExecutionPolicy Bypass -File setup\install.ps1 [-ComfyDir <ruta>]`
   - Linux/WSL/macOS: `bash setup/install.sh` (`COMFY_DIR=<ruta>` para usar uno existente)
   - Las descargas pesan ~61 GB y tardan: ejecútalo en segundo plano si tu entorno lo permite y
     avisa del progreso. Es idempotente: si falla, corrige la causa y relánzalo.
   - Código de salida 2 de `download_models.py` = faltan modelos restringidos (token/licencia).
5. **Arranca ComfyUI** en otra terminal o en segundo plano (`setup\start_comfyui.ps1`, o
   `cd ComfyUI; .venv/bin/python main.py --port 8188`) y espera a que responda en
   `http://127.0.0.1:8188`.
6. **Verifica:** `python execution/pipeline.py check` con el Python de `.venv`. Todo debe salir `[ok]`.
7. **Prueba de humo barata:** `python execution/pipeline.py prompts cafe-de-la-manana` (sin GPU) y,
   si el usuario acepta gastar ~6 min de GPU, `python execution/pipeline.py render cafe-de-la-manana --frames-only`.
   Enséñale los fotogramas de `stories/cafe-de-la-manana/frames/`.

## Si el usuario pide un video

1. Personaje: usa uno de `characters/` o crea uno con `pipeline.py new-character` y rellena
   `character.json` con rasgos **inventados**. Genera la lámina (`build-character <slug> --quick`) y
   pide aprobación de la cara antes de seguir.
2. Historia: `pipeline.py new-story` y rellena las 6 escenas siguiendo la sección 5 del README
   (o la skill `.claude/skills/ltx-prompt-writer`). Frases en el idioma pedido, **~45 sílabas** por
   escena de 10 s. Prompts visuales en inglés.
3. `pipeline.py prompts <slug>` → revísalos tú.
4. `pipeline.py render <slug> --frames-only` → **muestra los fotogramas al usuario y espera su
   aprobación.** Compara cada fotograma con su `action` y `camera` (¿el objeto ya está en la mano?,
   ¿el vehículo ya está ahí?, ¿"selfie" pero la cámara la sostiene otro?). Corrige y regenera con
   `gen_scenes.py <slug> --scene N --force`.
5. Solo con aprobación: `pipeline.py render <slug> --clips-only` (~7 min por clip en 6 GB; en
   segundo plano).
6. `pipeline.py qa <slug>` → si un clip inventa palabras o corta la frase, díselo al usuario
   (alargar la frase o regenerar esa escena).
7. `pipeline.py finish <slug> --no-sfx` → entrega `final/<slug>_final_fadeout.mp4`.
8. `pipeline.py free` para liberar la VRAM al terminar.

## Reglas

- **Nunca `pipeline.py all`** en una historia nueva: fotogramas aprobados primero.
- **No edites `workflows/*.json` a mano.** El pipeline los parchea en memoria.
- **No describas al personaje dentro de las escenas**: su ancla ya va en el prompt.
- **Recortes de clips de Flow solo con `flow_post.py trim`** (un ffmpeg a secas congela la escena).
- **Personas reales:** no generes la cara ni la voz de una persona real sin su consentimiento
  explícito. Por defecto, personajes inventados.
- **Secretos:** nunca subas a git tokens, `.env` ni credenciales (ya están en `.gitignore`).
- **Descargas y gastos:** pide permiso antes de descargas grandes que no estén en el instalador y
  antes de gastar créditos de servicios de pago (Google Flow).
- Si algo no se pudo verificar, dilo. Un "no lo pude comprobar" vale más que un "listo" falso.

## Referencia rápida

```
python execution/pipeline.py check | list | free
python execution/pipeline.py new-character --name "X"
python execution/pipeline.py build-character <slug> [--quick] [--sheet-only] [--force]
python execution/pipeline.py new-story --title "T" --character <slug> [--language es-CO]
python execution/pipeline.py prompts <slug>
python execution/pipeline.py render <slug> --frames-only | --clips-only [--force]
python execution/gen_scenes.py <slug> --scene N --force
python execution/pipeline.py qa <slug> [--scene NN]
python execution/pipeline.py finish <slug> [--no-sfx] [--mode cut|crossfade]
python execution/flow_prompts.py <slug> --print      # alternativa Google Flow
python execution/flow_post.py trim <slug> <NN> <segundos> | finish <slug>
```

Detalle y casos borde: `directives/pipeline_video_consistente.md` y `directives/video_flow_omni.md`.
