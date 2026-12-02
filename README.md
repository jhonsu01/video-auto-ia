# Video Auto IA — videos con un personaje consistente, en tu propio PC

Guía completa para producir videos cortos (~1 minuto, 6 escenas de 10 s, formato vertical 9:16)
protagonizados **siempre por el mismo personaje**, que **habla** con la voz y los labios
sincronizados, usando modelos abiertos en tu propia GPU (ComfyUI + Z-Image Turbo + LTX-2.5).

Opcionalmente, puedes generar el movimiento y la voz en **Google Flow (Omni)** a partir de los
fotogramas locales, si tienes créditos allí.

```
character.json ─► [Z-Image Turbo] ─► tomas ─► Avatar Sheet (lámina del personaje)
      │
      └─ ancla de identidad ─┐
                             ▼
story.json ─► prompt (5 bloques) ─► [Z-Image] primer fotograma ─► [LTX-2.5 i2v] clip con audio
                                          │  ▲                                   │
                                     REVISAS AQUÍ                     6 clips ─► [ffmpeg] ─► video final
```

> **¿Usas un agente de IA (Claude Code, Codex, Gemini CLI, Cursor…)?** Ábrelo en esta carpeta y
> dile: *"instala lo necesario para crear videos"*. Las instrucciones para el agente están en
> [`AGENTS.md`](AGENTS.md) (y [`CLAUDE.md`](CLAUDE.md), que es la misma copia): instala todo,
> verifica el entorno y te guía en tu primer video.

---

## Índice

1. [Requisitos](#1-requisitos)
2. [Instalación](#2-instalación)
3. [Arrancar y verificar](#3-arrancar-y-verificar)
4. [Tu primer video, paso a paso](#4-tu-primer-video-paso-a-paso)
5. [Cómo escribir un buen `story.json`](#5-cómo-escribir-un-buen-storyjson)
6. [Acabado: QA de audio, efectos, zoom](#6-acabado-qa-de-audio-efectos-zoom)
7. [Alternativa: Google Flow (Omni)](#7-alternativa-google-flow-omni)
8. [Reglas que ahorran horas de GPU](#8-reglas-que-ahorran-horas-de-gpu)
9. [Problemas frecuentes](#9-problemas-frecuentes)
10. [Estructura del repo](#10-estructura-del-repo)

---

## 1. Requisitos

| Recurso | Mínimo probado | Notas |
| --- | --- | --- |
| GPU | NVIDIA con **6 GB de VRAM** (RTX 3050) | Más VRAM = más rápido. Sin NVIDIA, LTX-2.5 no es práctico |
| RAM | 32 GB (recomendado 64 GB) | Los modelos que no caben en VRAM se descargan a RAM |
| Disco | **~70 GB libres** | 61 GB de modelos + ComfyUI + tus videos |
| SO | Windows 10/11, Linux o WSL2 | macOS solo sirve para la parte de imagen |
| Software | Git, Python 3.10–3.13, ffmpeg | El instalador comprueba todo e instala ffmpeg en Windows |
| Cuenta | [Hugging Face](https://huggingface.co) (gratis) | Los modelos de LTX-2.5 piden aceptar su licencia |

**Tiempos medidos en una RTX 3050 de 6 GB** (576×1024, 24 fps):

| Paso | Tiempo |
| --- | --- |
| Un fotograma (Z-Image) | ~1 min |
| Un clip de 10 s (LTX-2.5) | ~7 min |
| Video completo de 6 escenas | ~50 min |
| Lámina del personaje (17 tomas) | ~12 min |

---

## 2. Instalación

### 2.1 Clona el repo

```powershell
git clone https://github.com/jhonsu01/video-auto-ia.git
cd video-auto-ia
```

### 2.2 Acepta la licencia de LTX-2.5 y crea un token

1. Entra en <https://huggingface.co/Lightricks/LTX-2.5> con tu cuenta y acepta la licencia.
2. Crea un token de **lectura** en <https://huggingface.co/settings/tokens>.
3. Ponlo en la terminal antes de instalar (no lo guardes en ningún archivo del repo):

```powershell
$env:HF_TOKEN = "hf_tu_token"
```

```bash
export HF_TOKEN=hf_tu_token
```

### 2.3 Ejecuta el instalador

**Windows (PowerShell):**

```powershell
powershell -ExecutionPolicy Bypass -File setup\install.ps1
```

**Linux / WSL / macOS:**

```bash
bash setup/install.sh
```

El instalador:

1. Comprueba git, Python, ffmpeg y la GPU.
2. Clona **ComfyUI** en `./ComfyUI` y le crea su entorno con PyTorch + CUDA.
3. Crea el entorno ligero del pipeline en `./.venv` (`requirements.txt`).
4. Lee de los workflows qué modelos hacen falta y los descarga en `ComfyUI/models/` (~61 GB).

Opciones útiles:

| Quiero… | Comando |
| --- | --- |
| Usar un ComfyUI que ya tengo | `setup\install.ps1 -ComfyDir "D:\ComfyUI"` |
| Instalar sin bajar modelos todavía | `setup\install.ps1 -SkipModels` |
| Bajar solo los modelos más tarde | `.venv\Scripts\python setup\download_models.py --comfy .\ComfyUI` |
| Solo la parte de imagen (24 GB) | `... download_models.py --comfy .\ComfyUI --only image` |

Es **idempotente**: si algo falla (internet, token), corrige y vuelve a ejecutarlo; salta lo ya hecho
y reanuda las descargas a medias.

> **Modelos que se descargan** (se leen de `workflows/*.json`):
> Z-Image Turbo (`z_image_turbo_bf16`, `qwen_3_4b`, `ae`) para las imágenes y LTX-2.5
> (`ltx-2.5-22b-distilled int8`, `gemma4-12b`, VAEs de video y audio, upscaler ×2, `gemma4_e2b`)
> para el video con audio.

---

## 3. Arrancar y verificar

Deja ComfyUI abierto en **otra terminal**:

```powershell
powershell -ExecutionPolicy Bypass -File setup\start_comfyui.ps1
```

```bash
cd ComfyUI && .venv/bin/python main.py --port 8188
```

Y en tu terminal de trabajo activa el entorno del pipeline:

```powershell
.venv\Scripts\Activate.ps1
```

```bash
source .venv/bin/activate
```

Comprueba que todo responde:

```powershell
python execution/pipeline.py check
```

Debe salir `[ok]` en ComfyUI, GPU, los dos workflows, ffmpeg y ffprobe. Si ComfyUI usa otro puerto:
`$env:COMFY_URL = "http://127.0.0.1:8189"`.

---

## 4. Tu primer video, paso a paso

El repo trae un ejemplo listo: el personaje inventado **Lucía** (`characters/lucia/`) y la historia
**Café de la mañana** (`stories/cafe-de-la-manana/`). Úsalos para la primera prueba y luego crea los
tuyos.

### Paso 1 — Crear el personaje

```powershell
python execution/pipeline.py new-character --name "Lucia"     # ya existe en el ejemplo
```

Edita `characters/<slug>/character.json`. Lo que fija la identidad:

| Campo | Para qué |
| --- | --- |
| `seed` | **La cara vive en la semilla.** Misma semilla + mismos rasgos = misma persona. Cambiarla = otra persona |
| `identity`, `face`, `hair`, `skin`, `body` | Rasgos físicos en inglés, concretos |
| `signature_details` | 2–3 **anclas** visibles: gafas, pecas, un arete. Escríbelas **por conteo** ("exactly one silver stud in each earlobe") |
| `wardrobe` | Vestuarios por clave (`default`, `casual`, `work`…). Las escenas los eligen por nombre |
| `negative_prompt`, `style` | Lo que nunca debe salir y el acabado fotográfico |
| `audio.voice` | Cómo suena (LTX genera la voz a partir de esto) |

### Paso 2 — Generar la lámina del personaje

```powershell
python execution/pipeline.py build-character lucia --quick    # 7 tomas, ~5 min
python execution/pipeline.py build-character lucia            # 17 tomas, ~12 min
```

Revisa `characters/lucia/avatar_sheet.png`. **Si la cara no te gusta, cambia la semilla o los rasgos
ahora**: todo lo demás hereda esta cara.

### Paso 3 — Escribir la historia

```powershell
python execution/pipeline.py new-story --title "Mi historia" --character lucia --language es-CO
```

Rellena las 6 escenas de `stories/mi-historia/story.json` (ver [sección 5](#5-cómo-escribir-un-buen-storyjson)).
Si usas Claude Code, la skill incluida **`ltx-prompt-writer`** (`.claude/skills/`) lo escribe por ti a
partir de una idea en español: *"Lucía prepara café y explica su truco en 6 escenas"*.

### Paso 4 — Revisar los prompts (gratis, sin GPU)

```powershell
python execution/pipeline.py prompts cafe-de-la-manana
```

Lee lo que se enviará al modelo. Corregir aquí cuesta segundos; corregir después cuesta minutos de GPU.

### Paso 5 — Generar SOLO los fotogramas y revisarlos

```powershell
python execution/pipeline.py render cafe-de-la-manana --frames-only     # ~1 min por escena
```

Abre `stories/cafe-de-la-manana/frames/` y comprueba **cada** imagen contra su escena:

- ¿Es la misma persona en las 6? ¿Lleva el vestuario correcto?
- ¿La acción tiene sentido? Si la escena dice que "agarra la taza", la taza **no** puede estar ya en su mano.
- ¿Los objetos recurrentes (`props`) son iguales entre escenas?

Regenera las que fallen (corrige antes el `story.json` si el error es del texto):

```powershell
python execution/gen_scenes.py cafe-de-la-manana --scene 3 --force
```

### Paso 6 — Generar los clips (la parte lenta)

```powershell
python execution/pipeline.py render cafe-de-la-manana --clips-only      # ~7 min por clip
```

Puedes dejarlo corriendo. Si se corta a mitad, relanza el mismo comando: salta lo que ya existe.

### Paso 7 — Comprobar el audio y montar

```powershell
python execution/pipeline.py qa cafe-de-la-manana          # ¿dice cada clip su frase?
python execution/pipeline.py finish cafe-de-la-manana --no-sfx
```

Resultado en `stories/cafe-de-la-manana/final/`:

| Archivo | Qué es |
| --- | --- |
| `<slug>_final.mp4` | Montaje limpio |
| `<slug>_final_fadeout.mp4` | + fundido a negro al final (**el que normalmente publicas**) |
| `<slug>_final_sfx.mp4` | + efectos de sonido (si pones tus sonidos en `sfx/`) |

Libera la GPU al terminar: `python execution/pipeline.py free`.

---

## 5. Cómo escribir un buen `story.json`

Cada escena tiene estos campos (en inglés, salvo la frase hablada):

| Campo | Ejemplo | Consejo |
| --- | --- | --- |
| `location` | `in a small sunny apartment kitchen in the morning` | Dónde está; se repite igual si es el mismo sitio |
| `wardrobe` | `default` | Clave del `wardrobe` del personaje |
| `first_frame` | `smiling at the camera with a mug in both hands` | La pose **inicial** (lo que verá el fotograma) |
| `first_frame_framing` | `medium close-up at eye level` | Encuadre. Cuanto más grande la cara, mejor la boca |
| `action` | `lifts the mug toward the camera and talks` | Lo que pasa durante los 10 s |
| `camera` | `stays static in a medium close-up` | **Un solo** movimiento de cámara |
| `lighting`, `atmosphere` | `warm golden morning sunlight from the left` | Igual en escenas del mismo lugar |
| `dialogue.line` | `"Este es el café que me salva las mañanas…"` | **~45 sílabas** para 10 s (ver abajo) |
| `beats` | 3 momentos de ~3 s | Ordenan la acción en el tiempo |
| `props` | `["mug"]` | Claves de objetos definidos arriba en `props` |
| `negative` | `text on screen, subtitles` | Lo que esta escena NO debe mostrar |

Reglas que funcionan:

- **No describas al personaje en la escena.** Su ancla ya va delante; repetirlo hace que el modelo
  promedie dos descripciones y la cara derive.
- **La frase debe llenar el clip** (~45 sílabas en 10 s). Si es corta, el modelo **inventa palabras**
  al final. El prompt ya pide silencio tras la frase, pero la longitud es lo que lo garantiza.
- **Objetos recurrentes con ancla propia** en `props`: si no, el taxi sale amarillo en una escena y
  blanco en otra.
- **Un objeto no cambia de manos dentro de un clip.** El intercambio va en el corte.
- **Acciones entre dos espacios** (ventanilla, puerta): di dónde está el cuerpo, dónde la cámara y
  qué los separa, y pon la lectura equivocada en `negative`.
- **Contra un error repetido, cambia la composición**, no acumules negativos.
- **Nunca pidas que un vehículo "se vaya"**: el modelo lo hace en reversa. El auto se queda; ella se aleja.

---

## 6. Acabado: QA de audio, efectos, zoom

| Herramienta | Comando | Para qué |
| --- | --- | --- |
| QA de audio | `python execution/qa_audio.py --story <slug>` | Transcribe con Whisper y compara con el guion: detecta frases cortadas o palabras inventadas |
| Efectos de sonido | `python execution/sfx.py --catalogo` | Pon tus `.mp3` en `sfx/` (ver `sfx/README.md`) y decláralos en la escena (`sfx_clips`) |
| Zoom de edición | `python execution/edit_zoom.py <slug>` | Acerca la cámara como efecto de edición sobre la toma buena (más limpio que generar primeros planos) |
| Primer plano por recorte | `python execution/closeup_crop.py <slug> --scenes 02 04` | Recorta un primer plano 9:16 del clip ya generado |
| Refinado de boca | `python execution/face_refine.py ...` | Avanzado: necesita nodos extra de ComfyUI (ver cabecera del script) |

---

## 7. Alternativa: Google Flow (Omni)

Si tienes créditos en [Google Flow](https://labs.google/flow), puedes usar **los mismos fotogramas
locales** y dejar que Omni genere el movimiento y la voz (más rápido, mejor audio; de pago):

```powershell
python execution/pipeline.py render <slug> --frames-only   # fotogramas locales
python execution/flow_prompts.py <slug> --print            # prompts listos para Flow
# ... generas en Flow (modo Fotogramas, 9:16) y guardas los clips como stories/<slug>/clips/scene_NN.mp4
python execution/qa_audio.py --story <slug>
python execution/flow_post.py finish <slug>                # monta, normaliza a -15,5 LUFS y detecta congelados
```

Procedimiento completo, costos medidos y fallos conocidos en
[`directives/video_flow_omni.md`](directives/video_flow_omni.md). Dos cosas importantes:

- Flow **rechaza fotogramas en traje de baño**: usa vestuarios cubiertos.
- Para recortar un clip de Flow usa **siempre** `flow_post.py trim`; un recorte con ffmpeg a secas
  deja la escena **congelada** en el montaje final.

---

## 8. Reglas que ahorran horas de GPU

1. **Nunca `pipeline.py all` en una historia nueva.** Fotogramas primero, revisión, y solo después
   clips. Cada defecto que se escapa cuesta ~7 min de GPU por escena.
2. **La consistencia vive en el primer fotograma.** LTX anima lo que recibe: si la cara del
   fotograma está mal, ningún prompt lo arregla.
3. **Semilla fija ≠ cara idéntica garantizada.** Es consistencia "de redes sociales". Para
   continuidad fuerte, entrena un LoRA del personaje con las tomas de la lámina.
4. **576×1024 a 24 fps** es el equilibrio para 6 GB. Para ir más rápido: 448×832 en el `story.json`.
   La resolución debe ser **múltiplo de 64**.
5. **Lo que da detalle a la boca es el tamaño de la cara en el cuadro**, no la resolución total.
   En escenas con mucho diálogo, encuadra más cerca.
6. **Los JSON de `workflows/` no se editan a mano.** Son plantillas; el pipeline los parchea en memoria.

---

## 9. Problemas frecuentes

| Síntoma | Causa | Solución |
| --- | --- | --- |
| `ComfyUI no responde` en `check` | No está arrancado o usa otro puerto | `setup\start_comfyui.ps1`; o `$env:COMFY_URL=...` |
| `[TOKEN]` al bajar modelos | No aceptaste la licencia de LTX-2.5 o falta `HF_TOKEN` | Sección 2.2 y relanzar `download_models.py` |
| `CUDA out of memory` / se cae a mitad | VRAM llena | Cierra otras apps de GPU, `pipeline.py free`, relanza (salta lo hecho) |
| El clip inventa palabras tras la frase | Frase demasiado corta | Alarga la frase a ~45 sílabas; `qa` lo detecta |
| La cara cambia entre escenas | Describiste al personaje en la escena o cambiaste la semilla | Quita rasgos físicos de la escena |
| Una escena sale congelada en el final | Clip recortado con otra base de tiempo | `flow_post.py trim` para recortar |
| Video sale a 448×832 pidiendo 480×864 | Resolución no múltiplo de 64 | Usa múltiplos de 64 |
| `PatchedRandomNoise` no existe | Pusiste `noise_patches` en la ficha | Quítalo (requiere un nodo personalizado que este repo no incluye) |

---

## 10. Estructura del repo

```
video-auto-ia/
├── AGENTS.md / CLAUDE.md     instrucciones para agentes de IA (instalar + operar)
├── setup/
│   ├── install.ps1 / .sh     instalador completo (ComfyUI + entornos + modelos)
│   ├── start_comfyui.ps1     arranca ComfyUI en :8188
│   └── download_models.py    descarga los modelos que piden los workflows
├── workflows/                plantillas de ComfyUI (Z-Image y LTX-2.5) — no editar a mano
├── execution/                scripts del pipeline (pipeline.py es la entrada)
├── directives/               procedimientos detallados y casos borde
├── characters/<slug>/        character.json (+ tomas y lámina generadas)
├── stories/<slug>/           story.json (+ prompts, frames, clips, final generados)
├── sfx/                      tus efectos de sonido (no incluidos)
└── .claude/skills/           skill ltx-prompt-writer para escribir historias
```

Lo generado (tomas, fotogramas, clips, finales, modelos, ComfyUI) **no** se sube a git: está en
`.gitignore`.

---

## Uso responsable

- Usa personajes **inventados**. No generes la imagen ni la voz de personas reales sin su permiso.
- Respeta las licencias de los modelos (Z-Image, LTX-2.5, Gemma) y de los sonidos que añadas.
- Si publicas, indica que el contenido está generado con IA cuando la plataforma lo pida.

## Licencia

Código bajo [MIT](LICENSE). Los modelos y ComfyUI tienen sus propias licencias.
