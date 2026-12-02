# Video Auto IA — videos con un personaje consistente que habla, en tu propia GPU

[English](README.md) · **Español** · [Português](README.pt.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

Crea videos verticales cortos (~1 minuto, 6 escenas × 10 s, 9:16) protagonizados **siempre por el
mismo personaje**, que **habla** con voz y labios sincronizados, usando modelos abiertos en tu propia
GPU (ComfyUI + Z-Image Turbo + LTX-2.5). Si tienes créditos, también puedes animar los mismos
fotogramas locales en **Google Flow (Omni)**.

> **¿Usas un agente de IA (Claude Code, Codex, Gemini CLI, Cursor…)?** Ábrelo en esta carpeta y dile
> *"instala lo necesario para crear videos"*. Sus instrucciones están en [`AGENTS.md`](AGENTS.md)
> (`CLAUDE.md` es el mismo archivo): instala todo, verifica el entorno y te guía en tu primer video.

> **Los diagramas se pueden acercar y alejar.** Son gráficos Mermaid: en GitHub pasa el ratón por
> encima y usa los botones de **zoom / desplazar / pantalla completa** para seguir la lógica del programa.


## Resultado de ejemplo

El ejemplo incluido, generado con este repo en una RTX 3050 (6 GB): la lámina de **Lucía** (7 tomas, 10 min) y los 6 primeros fotogramas de **Café de la mañana** (7 min), con la misma cara en todas las escenas.

<p align="center"><img src="docs/img/cafe_frames.jpg" alt="Los 6 primeros fotogramas" width="100%"></p>

<details><summary>Lámina del personaje</summary>

<p align="center"><img src="docs/img/lucia_avatar_sheet.jpg" alt="Lámina del personaje" width="600"></p>

</details>


## Comparación: LTX-2.5 local vs Google Flow

Mismo personaje, misma historia y los mismos 6 primeros fotogramas locales. Solo cambia el motor que los anima.

|  | Local (ComfyUI + LTX-2.5) | Google Flow (Omni 1.2 Flash) |
| --- | --- | --- |
| **Video** | [Ver en YouTube](https://youtube.com/shorts/5-SMrynxOa0) | [Ver en YouTube](https://youtube.com/shorts/HnWc9gOaj90) |
| **Costo** | 0 (tu GPU y la luz) | 144 créditos de Flow (6 × 8 s) |
| **Tiempo de generación** | 47 min de clips (+ 7 min de fotogramas) | ~2 min de clips (+ 7 min de fotogramas) |
| **Resultado** | 60 s · 576×1024 · 6 × 10 s | 48 s · 720×1280 · 6 × 8 s |
| **Voz (QA con Whisper)** | 93–100 % de coincidencia; la frase acaba entre 3,8 y 5,3 s de 10 | 93–100 % de coincidencia; la frase llena 5,7–7,3 s de 8 |
| **Privacidad / límites** | Todo queda en tu PC | En la nube; rechaza fotogramas en traje de baño |
| **Guía** | [directives/pipeline_video_consistente.md](directives/pipeline_video_consistente.md) | [directives/video_flow_omni.md](directives/video_flow_omni.md) |

Los dos videos llevan una marca de agua móvil hecha con `execution/watermark.py` (`--text "@tu_usuario"`): salta a una posición aleatoria cada 3 s con un fundido, así que no se puede recortar.

---

## Índice

1. [Cómo funciona](#1-cómo-funciona)
2. [Requisitos](#2-requisitos)
3. [Instalación](#3-instalación)
4. [Arrancar y verificar](#4-arrancar-y-verificar)
5. [Tu primer video, paso a paso](#5-tu-primer-video-paso-a-paso)
6. [Cómo escribir un buen `story.json`](#6-cómo-escribir-un-buen-storyjson)
7. [Acabado: QA de audio, efectos, zoom](#7-acabado-qa-de-audio-efectos-zoom)
8. [Alternativa: Google Flow (Omni)](#8-alternativa-google-flow-omni)
9. [Reglas que ahorran horas de GPU](#9-reglas-que-ahorran-horas-de-gpu)
10. [Problemas frecuentes](#10-problemas-frecuentes)
11. [Estructura del repositorio](#11-estructura-del-repositorio)

---

## 1. Cómo funciona

### 1.1 El pipeline completo

```mermaid
flowchart LR
  subgraph C["1 · Personaje (una vez)"]
    CJ["character.json<br/>rasgos + semilla"] --> ZI["Z-Image Turbo<br/>semilla fija"]
    ZI --> SH["tomas de referencia"] --> AS["avatar_sheet.png"]
  end
  subgraph S["2 · Historia"]
    SJ["story.json<br/>6 escenas"] --> PB["prompt_ltx.py<br/>prompt de 5 bloques"]
  end
  CJ -. "ancla de identidad" .-> PB
  PB --> FF["Z-Image<br/>primer fotograma por escena"]
  FF --> RV{"Revisas<br/>los 6 fotogramas"}
  RV -- "mal" --> SJ
  RV -- "aprobados" --> LTX["LTX-2.5 imagen a video<br/>clip de 10 s + voz"]
  LTX --> QA{"qa_audio.py<br/>Whisper: ¿dice su frase?"}
  QA -- "inventa palabras" --> SJ
  QA -- "ok" --> FIN["finish<br/>montaje ffmpeg + fundido"]
  FIN --> OUT[("final_fadeout.mp4")]
```

**La cara del personaje vive en la semilla.** Cada escena recibe primero un fotograma fijo (Z-Image,
misma semilla + ancla de identidad); lo apruebas y solo entonces LTX-2.5 lo anima con voz y sonido.
LTX anima lo que recibe: un buen fotograma es el 90 % de un buen clip.

### 1.2 Cómo se arma el prompt de cada escena

```mermaid
flowchart TB
  A["character.json → ancla de identidad<br/>cara, pelo, piel, cuerpo, detalles"] --> P
  W["clave de vestuario → ropa"] --> P
  L["lugar + objetos<br/>los recurrentes tienen una sola descripción"] --> P
  X["acción + cámara<br/>un solo movimiento"] --> P
  Y["luz + atmósfera + estilo"] --> P
  Z["Audio: idioma + frase exacta<br/>+ 'silencio tras la frase' + efectos + música"] --> P
  B["beats → línea de tiempo<br/>00:00-00:03 · 00:03-00:07 · 00:07-00:10"] --> P
  P["prompt final de LTX (en inglés)"] --> G1["Z-Image: primer fotograma<br/>(lugar, pose, encuadre)"]
  P --> G2["LTX-2.5: el clip de 10 s"]
```

### 1.3 Mapa del código

```mermaid
flowchart LR
  CLI["pipeline.py<br/>check · list · free<br/>new-character · build-character<br/>new-story · prompts<br/>render · qa · finish"]
  CLI --> CH["character.py<br/>Character, anchor()"]
  CLI --> ST["story.py<br/>Story, escenas, rutas"]
  CLI --> GC["gen_character.py<br/>tomas de referencia"]
  CLI --> AV["build_avatar_sheet.py<br/>lámina PNG"]
  CLI --> GS["gen_scenes.py<br/>fotogramas + clips"]
  CLI --> QA["qa_audio.py<br/>control con Whisper"]
  CLI --> SX["stitch.py · sfx.py<br/>ffmpeg"]
  GS --> PL["prompt_ltx.py<br/>build_prompt()"]
  GC --> API
  GS --> API["comfy_api.py<br/>JSON de la UI → grafo API<br/>subir · ejecutar · liberar VRAM"]
  API -- "HTTP :8188" --> COMFY[("ComfyUI<br/>workflows/*.json")]
  PL --> CH
  ST --> CH
```

---

## 2. Requisitos

| Recurso | Mínimo probado | Notas |
| --- | --- | --- |
| GPU | NVIDIA con **6 GB de VRAM** (RTX 3050) | Más VRAM = más rápido. Sin NVIDIA, LTX-2.5 no es práctico |
| RAM | 32 GB (recomendado 64 GB) | Lo que no cabe en VRAM se descarga a RAM |
| Disco | **~70 GB libres** | 61 GB de modelos + ComfyUI + tus videos |
| SO | Windows 10/11, Linux o WSL2 | macOS solo para la parte de imagen |
| Software | Git, Python 3.10–3.13, ffmpeg | El instalador lo comprueba todo (instala ffmpeg en Windows) |
| Cuenta | [Hugging Face](https://huggingface.co) (gratis) | Los modelos de LTX-2.5 piden aceptar su licencia |

**Medido en una RTX 3050 de 6 GB** (576×1024, 24 fps): un fotograma ~1 min · un clip de 10 s ~7 min ·
video completo de 6 escenas ~50 min · lámina del personaje (17 tomas) ~12 min.

---

## 3. Instalación

```mermaid
flowchart TB
  A["git clone"] --> B["aceptar licencia LTX-2.5<br/>+ HF_TOKEN"]
  B --> C["setup/install.ps1 · install.sh"]
  C --> C1["comprueba git · python · ffmpeg · GPU"]
  C1 --> C2["clona ComfyUI<br/>+ entorno PyTorch CUDA"]
  C2 --> C3[".venv del pipeline"]
  C3 --> C4["download_models.py<br/>lee los modelos de workflows/*.json"]
  C4 --> D["arrancar ComfyUI"] --> E["pipeline.py check ✔"]
```

### 3.1 Clonar

```powershell
git clone https://github.com/jhonsu01/video-auto-ia.git
cd video-auto-ia
```

### 3.2 Licencia y token de LTX-2.5

1. Entra en <https://huggingface.co/Lightricks/LTX-2.5> con tu cuenta y acepta la licencia.
2. Crea un token de **lectura** en <https://huggingface.co/settings/tokens>.
3. Ponlo en la terminal antes de instalar (nunca lo guardes en un archivo del repo):

```powershell
$env:HF_TOKEN = "hf_tu_token"
```

```bash
export HF_TOKEN=hf_tu_token
```

### 3.3 Ejecutar el instalador

```powershell
powershell -ExecutionPolicy Bypass -File setup\install.ps1
```

```bash
bash setup/install.sh
```

| Quiero… | Comando |
| --- | --- |
| Usar un ComfyUI que ya tengo | `setup\install.ps1 -ComfyDir "D:\ComfyUI"` · `COMFY_DIR=/ruta bash setup/install.sh` |
| Instalar sin modelos por ahora | `-SkipModels` · `--skip-models` |
| Bajar los modelos más tarde | `.venv\Scripts\python setup\download_models.py --comfy .\ComfyUI` |
| Solo la parte de imagen (24 GB) | `... download_models.py --comfy .\ComfyUI --only image` |

Es **idempotente**: si algo falla (internet, token), corrígelo y vuelve a ejecutarlo; salta lo hecho y
reanuda las descargas a medias.

---

## 4. Arrancar y verificar

Deja ComfyUI abierto en **otra terminal**:

```powershell
powershell -ExecutionPolicy Bypass -File setup\start_comfyui.ps1
```

```bash
cd ComfyUI && .venv/bin/python main.py --port 8188
```

En tu terminal de trabajo activa el entorno del pipeline y comprueba:

```powershell
.venv\Scripts\Activate.ps1
python execution/pipeline.py check
```

Todo debe salir `[ok]`. Si ComfyUI usa otro puerto: `$env:COMFY_URL = "http://127.0.0.1:8189"`.

---

## 5. Tu primer video, paso a paso

El repo trae un ejemplo: el personaje inventado **Lucía** (`characters/lucia/`) y la historia
**Café de la mañana** (`stories/cafe-de-la-manana/`). Úsalos primero y luego crea los tuyos; el
diálogo puede ir en cualquier idioma que hable LTX-2.5.

**Paso 1 — Personaje.** `python execution/pipeline.py new-character --name "Lucia"` crea
`characters/<slug>/character.json`. Lo que fija la identidad:

| Campo | Para qué |
| --- | --- |
| `seed` | **La cara vive en la semilla.** Misma semilla + mismos rasgos = misma persona |
| `identity`, `face`, `hair`, `skin`, `body` | Rasgos físicos concretos, en inglés |
| `signature_details` | 2–3 **anclas** visibles (gafas, pecas, un arete), escritas **por conteo** ("exactly one silver stud in each earlobe") |
| `wardrobe` | Vestuarios por clave (`default`, `casual`, `work`…); las escenas los eligen por nombre |
| `negative_prompt`, `style` | Lo que nunca debe salir y el acabado fotográfico |
| `audio.voice` | Cómo suena la voz (LTX la genera a partir de esto) |

**Paso 2 — Lámina del personaje.**

```powershell
python execution/pipeline.py build-character lucia --quick    # 7 tomas, ~5 min
```

Revisa `characters/lucia/avatar_sheet.png`. **Si no te gusta la cara, cambia la semilla o los rasgos
ahora**: todo lo demás la hereda.

**Paso 3 — Historia.** `python execution/pipeline.py new-story --title "Mi historia" --character lucia --language es-CO`
y rellena las 6 escenas (ver [sección 6](#6-cómo-escribir-un-buen-storyjson)). En Claude Code, la skill
incluida **`ltx-prompt-writer`** (`.claude/skills/`) la escribe a partir de una idea de una línea.

**Paso 4 — Leer los prompts (gratis, sin GPU).** `python execution/pipeline.py prompts cafe-de-la-manana`

**Paso 5 — Solo fotogramas y revisión.**

```powershell
python execution/pipeline.py render cafe-de-la-manana --frames-only     # ~1 min por escena
```

Abre `stories/cafe-de-la-manana/frames/` y revisa **cada** imagen contra su escena: ¿la misma persona
en las 6?, ¿el vestuario correcto?, ¿la acción tiene sentido (si la escena dice que "agarra la taza",
la taza no puede estar ya en su mano)?, ¿los mismos objetos recurrentes? Regenera lo que falle:

```powershell
python execution/gen_scenes.py cafe-de-la-manana --scene 3 --force
```

**Paso 6 — Clips (la parte lenta).** `python execution/pipeline.py render cafe-de-la-manana --clips-only`
(~7 min por clip). Si se corta, relánzalo: salta lo que ya existe.

**Paso 7 — Control de audio y montaje.**

```powershell
python execution/pipeline.py qa cafe-de-la-manana
python execution/pipeline.py finish cafe-de-la-manana --no-sfx
python execution/pipeline.py free
```

Resultado en `stories/<slug>/final/`: `_final.mp4` (montaje limpio), `_final_fadeout.mp4` (+ fundido a
negro, **normalmente el que publicas**), `_final_sfx.mp4` (+ efectos, si los añades).

---

## 6. Cómo escribir un buen `story.json`

| Campo | Ejemplo | Consejo |
| --- | --- | --- |
| `location` | `in a small sunny apartment kitchen in the morning` | Repítelo igual para el mismo sitio |
| `wardrobe` | `default` | Una clave del `wardrobe` del personaje |
| `first_frame` | `smiling at the camera with a mug in both hands` | La pose **inicial** (lo que muestra el fotograma) |
| `first_frame_framing` | `medium close-up at eye level` | Cara más grande en cuadro = mejor boca |
| `action` | `lifts the mug toward the camera and talks` | Lo que pasa durante los 10 s |
| `camera` | `stays static in a medium close-up` | **Un solo** movimiento de cámara |
| `lighting`, `atmosphere` | `warm golden morning sunlight from the left` | Igual dentro de un mismo lugar |
| `dialogue.line` | la frase exacta | **~45 sílabas** para 10 s |
| `beats` | 3 momentos de ~3 s | Ordenan la acción en el tiempo |
| `props` | `["mug"]` | Claves de objetos definidos en `props` de la historia |
| `negative` | `text on screen, subtitles` | Lo que esta escena NO debe mostrar |

- **No describas al personaje dentro de las escenas.** Su ancla ya encabeza el prompt; repetirlo hace
  que el modelo promedie dos descripciones y la cara derive.
- **La frase debe llenar el clip** (~45 sílabas en 10 s). Si es corta, el modelo **inventa palabras** al final.
- **Los objetos recurrentes llevan su propia ancla** en `props`, o el taxi sale amarillo en una escena y
  blanco en la siguiente.
- **Un objeto no cambia de manos dentro de un clip.** El intercambio va en el corte.
- **Acciones entre dos espacios** (ventanilla, puerta): di dónde está el cuerpo, dónde la cámara y qué
  los separa, y pon la lectura equivocada en `negative`.
- **Contra un error repetido, cambia la composición**; no acumules negativos.
- **Nunca pidas que un vehículo "se vaya"**: el modelo lo hace en reversa. El auto se queda; la persona se aleja.

---

## 7. Acabado: QA de audio, efectos, zoom

| Herramienta | Comando | Para qué |
| --- | --- | --- |
| QA de audio | `python execution/qa_audio.py --story <slug>` | Transcribe con Whisper y compara con el guion: frases cortadas, palabras inventadas |
| Efectos de sonido | `python execution/sfx.py --catalogo` | Pon tus `.mp3` en `sfx/` (ver `sfx/README.md`) y decláralos por escena (`sfx_clips`) |
| Zoom de edición | `python execution/edit_zoom.py <slug>` | Acercamiento como efecto de edición sobre la toma buena |
| Primer plano por recorte | `python execution/closeup_crop.py <slug> --scenes 02 04` | Primer plano 9:16 recortado del clip generado |
| Refinado de boca | `python execution/face_refine.py ...` | Avanzado: necesita nodos extra de ComfyUI (ver la cabecera del script) |

---

## 8. Alternativa: Google Flow (Omni)

```mermaid
flowchart LR
  F["pipeline.py render --frames-only<br/>fotogramas locales (gratis)"] --> R{"revisión"}
  R --> P["flow_prompts.py --print<br/>prompts para Flow"]
  P --> G["Google Flow · Omni<br/>modo Fotogramas · 9:16 · 8-10 s"]
  G --> D["guardar como clips/scene_NN.mp4"]
  D --> Q["qa_audio.py"]
  Q -- "repite la frase" --> T["flow_post.py trim"]
  T --> Q
  Q -- "ok" --> FN["flow_post.py finish<br/>montaje · -15,5 LUFS · congelados"]
```

Los mismos fotogramas locales, pero Omni genera movimiento y voz (más rápido, mejor audio, créditos de
pago). Procedimiento completo, costos medidos y fallos conocidos en
[`directives/video_flow_omni.md`](directives/video_flow_omni.md). Flow **rechaza fotogramas en traje de
baño**: usa vestuarios cubiertos. Para recortar un clip de Flow usa siempre `flow_post.py trim`: un
recorte con ffmpeg a secas **congela** esa escena en el montaje final.

---

## 9. Reglas que ahorran horas de GPU

1. **Nunca `pipeline.py all` en una historia nueva.** Fotogramas primero, revisión y luego clips.
2. **La consistencia vive en el primer fotograma.** Si la cara del fotograma está mal, ningún prompt lo arregla.
3. **Semilla fija ≠ cara idéntica garantizada.** Es consistencia "de redes sociales"; para continuidad
   fuerte, entrena un LoRA del personaje con las tomas de la lámina.
4. **576×1024 a 24 fps** es el equilibrio para 6 GB (448×832 es más rápido). La resolución debe ser
   **múltiplo de 64**.
5. **El detalle de la boca depende del tamaño de la cara en cuadro**, no de la resolución total:
   encuadra más cerca en los diálogos.
6. **No edites `workflows/*.json` a mano.** Son plantillas que el pipeline parchea en memoria.

---

## 10. Problemas frecuentes

| Síntoma | Causa | Solución |
| --- | --- | --- |
| `ComfyUI no responde` en `check` | No está arrancado o usa otro puerto | `setup\start_comfyui.ps1`, o define `COMFY_URL` |
| `[TOKEN]` al descargar | No aceptaste la licencia de LTX-2.5 o falta `HF_TOKEN` | Sección 3.2 y relanza `download_models.py` |
| `CUDA out of memory` / se corta a mitad | VRAM llena | Cierra otras apps de GPU, `pipeline.py free`, relanza (salta lo hecho) |
| El clip inventa palabras tras la frase | Frase demasiado corta | ~45 sílabas; `qa` lo detecta |
| La cara cambia entre escenas | Describiste al personaje en la escena o cambiaste la semilla | Quita los rasgos físicos de las escenas |
| Una escena sale congelada en el final | Clip recortado con otra base de tiempo | Usa `flow_post.py trim` |
| Sale 448×832 pidiendo 480×864 | No es múltiplo de 64 | Usa múltiplos de 64 |
| Falta `PatchedRandomNoise` | `noise_patches` en la ficha | Quítalo (requiere un nodo personalizado no incluido) |

---

## 11. Estructura del repositorio

```
video-auto-ia/
├── README*.md                guía en 9 idiomas
├── AGENTS.md / CLAUDE.md     instrucciones para agentes de IA (instalar + operar)
├── setup/                    install.ps1 · install.sh · start_comfyui.ps1 · download_models.py
├── workflows/                plantillas de ComfyUI (Z-Image, LTX-2.5) — no editar a mano
├── execution/                scripts del pipeline (entrada: pipeline.py)
├── directives/               procedimientos detallados y casos borde
├── characters/<slug>/        character.json (+ tomas y lámina generadas)
├── stories/<slug>/           story.json (+ prompts, fotogramas, clips y final generados)
├── sfx/                      tus efectos de sonido (no incluidos)
└── .claude/skills/           skill ltx-prompt-writer para escribir historias
```

Lo generado (tomas, fotogramas, clips, finales, modelos, ComfyUI) no se sube a git.

## Uso responsable

Usa personajes **inventados**. No generes la cara ni la voz de personas reales sin su consentimiento.
Respeta las licencias de los modelos (Z-Image, LTX-2.5, Gemma) y de los sonidos que añadas. Indica que
el contenido está generado con IA cuando la plataforma lo pida.

## Licencia

Código bajo [MIT](LICENSE). Los modelos y ComfyUI tienen sus propias licencias.
