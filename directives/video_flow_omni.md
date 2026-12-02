# Video con Google Flow (Omni 1.2 Flash) a partir de fotogramas locales

## Metadata
- **Arquitectura:** HIBRIDA — fotogramas, QA y montaje deterministas; guion, prompts y revision visual estocasticos
- **Score:** DET: 6 | STO: 5
- **Creado / Ultima ejecucion:** 2026-11-29 / 2026-11-29
- **Scripts:** `execution/gen_scenes.py`, `execution/flow_prompts.py`, `execution/flow_helpers.js`,
  `execution/qa_audio.py`, `execution/flow_post.py` (+ `edit_zoom.py` opcional)

## Objetivo
Video vertical (9:16, 720×1280) de 6 escenas con un personaje consistente que HABLA en espanol
con voz y labios sincronizados. Los fotogramas iniciales se generan en local (identidad controlada,
gratis); el movimiento, la voz y el sonido los genera Omni 1.2 Flash en Google Flow (de pago, creditos).

## Por que este flujo
- La cara del personaje vive en su SEMILLA de Z-Image (sin LoRA): solo el fotograma local la garantiza.
- Omni en modo **Fotogramas** parte de esa imagen exacta y mantiene la identidad los 8-10 s.
- Omni genera la voz con acento y la boca nitida: no hace falta el refinado de boca H3 que pedia LTX.
- LTX local sigue disponible y gratis, pero tarda mucho mas y su audio es peor.

## Entradas
- `stories/<slug>/story.json` (6 escenas: `location`, `first_frame`, `first_frame_framing`, `action`,
  `camera`, `lighting`, `atmosphere`, `dialogue.line`, `beats`, `sfx`, `music`, `wardrobe`, `duration`).
- Ficha del personaje: `characters/<personaje>/character.json` (vestuarios en `wardrobe`).
- ComfyUI corriendo (puerto 8188) para los fotogramas.
- Un agente con control del navegador (p. ej. Claude in Chrome) y tu sesion de Flow abierta (proyecto en flow.google.com).
- Creditos de Flow suficientes (ver Costos).

## Salidas
- **Entregable:** `stories/<slug>/final/<slug>_final_fadeout.mp4` (y `_final.mp4`), −15,5 LUFS ±0,3.
- **Intermedios:** `.tmp/flow/<slug>/` (prompts y copias de fotogramas), `clips/_sin_recorte/`,
  `final/_sin_normalizar/`. Versiones anteriores en `frames/_v1/`, `clips/_ltx/`, `final/_v1_ltx/`.

## Flujo de ejecucion

### 0. Preparar la historia  [DET]
1. Copia de seguridad: `story.json` → `story.pre-flow.json`; mover fotogramas/clips/finales viejos a
   `frames/_v1/`, `clips/_ltx/`, `final/_v1_ltx/`.
2. Tamano **576×1024** en `story.json` (`width`/`height`).
3. **Vestuario: nada de traje de bano.** Flow RECHAZA fotogramas en bikini (politica de contenido;
   reembolsa). Usar vestuarios cubiertos de la ficha (define en la ficha variantes cubiertas, p. ej. `beach_covered`).
4. Duracion por escena: **10 s** si la frase pasa de ~6 s de habla; **8 s** si es corta (UGC, podcast).

### 1. Fotogramas  [DET]  — luego APROBACION del usuario
```
python execution/gen_scenes.py <slug> --frames-only          # ~1 min por fotograma
```
- Si ComfyUI se cae a mitad (ReadTimeout / ConnectionReset): esperar a que responda y relanzar el mismo
  comando; salta los fotogramas que ya existen.
- Montar una tira antes/despues (viejos arriba, nuevos abajo) y **revisarla. No generar clips
  sin aprobar los fotogramas.** Nunca `pipeline.py all`.
- **Revision de LOGICA (la pide el usuario, fallo real en mi-historia):** comparar cada fotograma con su
  `action` y su `camera`:
  - Si ella llama un taxi, el taxi NO puede estar ya en el fotograma (carril vacio; el taxi entra de frente).
  - Si habla con alguien a traves de una ventanilla, la accion debe acercarla hasta ella.
  - **Nunca pedir que un auto "se vaya"**: Omni lo hizo en reversa. El auto se queda estacionado y
    ella se aleja.
  - Si el prompt dice "selfie" pero el fotograma es de otra persona grabandola (o ya sostiene el
    telefono), cambiar `camera` a "handheld camera held by a friend".
  - Si el fotograma ya muestra el objeto en la mano, la accion no puede decir que lo "agarra".
  Corregir `action`/`camera`/`beats` en `story.json` (o regenerar el fotograma con `--scene N --force`).

### 2. Prompts  [DET]
```
python execution/flow_prompts.py <slug> --print
```
Escribe `.tmp/flow/<slug>/prompts.json` y copia los fotogramas. Cada prompt: estilo, setting, accion,
camara, luz, la frase EXACTA en espanol entre comillas simples con acento colombiano, "She says only
that line; after it she stays silent with her lips closed", momentos, sonido y "No subtitles, no
on-screen text". Copiar los fotogramas con un **nombre corto y unico** (`hist_s01.png`): si en el
proyecto de Flow ya hay una imagen con el mismo nombre, el selector elige la vieja.

### 3. Generar en Flow  [STO + navegador]
Configuracion: **Video · Fotogramas · 9:16 · Omni 1.2 Flash · 720p · x1 · 8 s o 10 s.**
1. Pegar `execution/flow_helpers.js` con `javascript_tool` (se pierde al recargar la pagina).
2. Subir los 6 fotogramas: `await __flowAttachInput()` → `find("claude file input")` →
   `file_upload(ref, rutas)` (max ~10 MB por llamada; el ref cambia tras cada subida: repetir el paso).
3. Duracion: clic en "Boton de configuracion" → `await __flowSetDuration(5)` (8 s) o `(7)` (10 s);
   confirma "usara 24/30 creditos". Escape para cerrar.
4. Por escena: `__flowOpenStart(); await __flowPick('hist_s01.png')` → clic en la caja de texto →
   `computer.type(prompt)` → zoom para ver la miniatura del fotograma → `__flowSubmit()`.
   Se pueden encolar las 6 seguidas (~3 s entre ellas); terminan en ~1-2 min.
5. Revisar `__flowErrors()` y la cuadricula (vista Videos). Ver "Fallos de Flow".
6. Anotar el saldo antes y despues (boton PRO arriba a la derecha → "N creditos de Google Flow").

### 4. Descargar  [requiere PERMISO EXPLICITO del usuario cada vez]
Pedir permiso indicando archivos, origen (flow.google.com) y tamano (~3-7 MB por clip). Sin permiso el
clasificador de seguridad bloquea la descarga.
- Abrir el video mas reciente (vista `/edit/`) → `__dlAll(n)` sin esperarlo (tarda > 45 s) → vigilar
  `~/Downloads` con `find -newermt "<hora de inicio>"`. Llegan como `Woman_<titulo>_<hash>.mp4`.
- Asignar cada archivo a su escena por la frase (Whisper), no por el orden ni por el titulo.
- Copiar a `stories/<slug>/clips/scene_NN.mp4`.

### 5. QA  [DET + STO]
```
python execution/qa_audio.py --story <slug>
```
- `BALBUCEO` o coincidencia < 90 %: transcribir ese clip aislado con `beam_size=5` y
  `word_timestamps=True` antes de decidir. Whisper `small` parte palabras ("que darte" = "quedarte",
  "Javier Nen" = "¡Ya vienen!"): no es error del clip.
- Si repite la frase al final (caso real: "...vende mucho mas, vende mucho mas"), **recortar** en el
  fin de la primera frase en vez de regenerar:
  ```
  python execution/flow_post.py trim <slug> 05 4.12
  ```
  NUNCA recortar con un ffmpeg propio: ver "Restricciones" (escena congelada).
- Tiras de fotogramas por clip (`ffmpeg -vf "fps=0.6,scale=160:-1,tile=6x1"`) para revisar logica,
  vestuario e identidad; recortar tambien si la accion se estropea al final (caso real: volvia la luz al final).

### 6. Montaje, volumen y control  [DET]
```
python execution/flow_post.py finish <slug>
```
Comprueba que todos los clips tengan formato de Flow (24 fps, base 1/90000), llama a
`pipeline.py finish <slug> --no-sfx` (Flow ya trae musica y efectos), normaliza a −15,5 LUFS en dos
pasadas (copia en `final/_sin_normalizar/`) y pasa `freezedetect`. Sale con codigo 1 si hay congelados.
Revisar `final/<slug>_final_fadeout.mp4`.

## Costos (medidos 2026-11-29)
| Duracion | Creditos por clip | Video de 6 escenas |
|---|---|---|
| 8 s | 24 | 144 |
| 10 s | 30 | 180 |
Se cobra el precio anunciado completo. Los fallos y rechazos se **reembolsan** (a veces tarda unos
minutos). El saldo se renueva cada mes (el 25). Sumar margen para 1-2 escenas rehechas.

## Fallos de Flow y que hacer
| Mensaje | Causa | Accion |
|---|---|---|
| Rechazo por politica al generar | Fotograma con traje de bano / ropa reveladora | Vestuario cubierto y regenerar fotograma |
| "No se pudo generar el audio... Puedes actualizar tus configuraciones para obtener videos silenciados" | A veces pasajero; a veces el TEXTO | Reintentar 1 vez igual (boton ↻). Si falla 2 veces, aislar cambiando UNA cosa por intento (los fallos no cobran) |
| La miniatura dice "No se pudo cargar el video" | Fallo de vista previa | Recargar: el clip suele existir |

Caso medido (mi-historia 04): 8 fallos de audio con cualquier frase sobre "un mensaje
manana" / "mensaje de numero desconocido", aunque se quitaron la amenaza, las palabras de miedo, el
sonido de notificacion y se probo con otro fotograma. Paso a la primera una frase neutra. Flow no
dice el motivo: si tras 3-4 variantes no pasa, usar frase neutra y conservar la original en
`story.json` (`_linea_original`).

## Restricciones y casos borde
- **No recortar clips de Flow con ffmpeg a secas.** Sin `-video_track_timescale 90000 -r 24 -ar 48000`
  el clip queda con base 1/12288 y `pipeline.py finish` (concat sin recodificar) lo deja CONGELADO
  entero en el final. Usar `flow_post.py trim`.
- **No dar un final por bueno sin `freezedetect`** (lo hace `flow_post.py finish`).
- **El audio de Flow sale a ~−22 LUFS**: siempre normalizar (lo hace `flow_post.py finish`).
- **Frases:** ~6 s de habla para 8 s; hasta ~9 s para 10 s. Mas larga = se corta; mas corta = riesgo
  de que invente palabras despues (recortar).
- **Git Bash:** no usar filtros de rclone/ffmpeg que empiecen por "/" sin `MSYS_NO_PATHCONV=1`.
- **Datos privados:** no poner el correo ni el nombre del usuario en prompts ni en servicios externos.

## Historial de aprendizajes
| Fecha | Problema | Solucion |
|---|---|---|
| 2026-11-29 | Flow rechazo los 6 fotogramas en bikini de mi-historia | Vestuario `miami_covered` y regenerar |
| 2026-11-29 | "¡Taxi!" con el taxi ya detras; taxi que se va en reversa | Revision de logica fotograma vs accion; autos estacionados |
| 2026-11-29 | Prompts "selfie" con fotogramas grabados por otra persona | Comparar `camera` con el fotograma antes de lanzar |
| 2026-11-29 | Escena 05 congelada en el final | `flow_post.py trim` (base de tiempo 90000) + `freezedetect` |
| 2026-11-29 | Audio bloqueado en una escena | Aislar variable por intento; frase neutra |
| 2026-11-29 | Descarga bloqueada por el clasificador | Pedir permiso explicito antes de descargar |
