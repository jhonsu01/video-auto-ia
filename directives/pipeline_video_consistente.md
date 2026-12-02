# Pipeline de Video Consistente (ComfyUI: Z-Image + LTX-2.5)

## Metadata
- **Arquitectura:** HIBRIDA
- **Score:** DET: 6 | STO: 6
- **Temperatura LLM:** DET 0.0-0.2 (ensamblado de prompts) · STO 0.6-0.7 (escritura del guion)
- **Creado:** 2026-09-06
- **Hardware objetivo:** RTX 3050 6 GB (el minimo probado)

## Objetivo

Producir videos de ~1 minuto (6 escenas x 10 s) protagonizados **siempre por el
mismo personaje**, en escenarios distintos, con audio sincronizado en español o
inglés, sin intervención manual en ComfyUI más allá de tenerlo arrancado.

## Entradas

| Entrada | Origen | Formato |
| --- | --- | --- |
| Biblia del personaje | `characters/<slug>/character.json` | JSON |
| Guion | `stories/<slug>/story.json` | JSON, 6 escenas |
| Workflow de imagen | `workflows/GenerarImagenes.json` | Z-Image Turbo (UI export) |
| Workflow de video | `workflows/First_Frame_video_ltx2_5_i2v.json` | LTX-2.5 i2v (UI export) |
| Servidor | `COMFY_URL` (por defecto `http://127.0.0.1:8188`) | HTTP |

## Salidas

- **Entregable:** `stories/<slug>/final/<slug>_final.mp4` (~60 s, con audio)
- **Avatar Sheet:** `characters/<slug>/avatar_sheet.png` (1600x2400)
- **Intermedios:** `characters/<slug>/shots/`, `stories/<slug>/{frames,clips,prompts}/`

## Flujo de Ejecución

```
[DET]  pipeline.py check ................ ComfyUI + workflows + ffmpeg
  |
[DET]  new-character ................... character.json desde plantilla
[STO]  (humano/Claude edita los rasgos reales)
  |
[DET]  build-character ................. N tomas con semilla fija
  |                                      -> Avatar Sheet compuesto
  |
[DET]  new-story ....................... esqueleto de 6 escenas
[STO]  skill ltx-prompt-writer ......... rellena las escenas (temp 0.7)
  |
[DET]  prompts ......................... ensambla los 5 bloques (temp 0.0)
  |                                      <- CHECKPOINT: revisar antes de renderizar
[DET]  render (frames) ................. Z-Image, 1 imagen por escena
[DET]  render (clips) .................. LTX-2.5 i2v, 6 x ~6 min
[DET]  stitch .......................... ffmpeg concat / crossfade
```

## Mapa de Código

| Símbolo | Ubicación | Responsabilidad |
| --- | --- | --- |
| `ui_to_api()` | `execution/comfy_api.py:_Flattener` | Aplana el workflow de la UI y expande subgrafos |
| `Character.anchor()` | `execution/character.py` | Bloque físico invariable, en inglés |
| `build_prompt()` | `execution/prompt_ltx.py` | Ensambla los cinco bloques de LTX |
| `build()` | `execution/build_avatar_sheet.py` | Compone la lámina PNG |
| `patch_video_workflow()` | `execution/gen_scenes.py` | Inyecta escena en el grafo LTX |
| `stitch()` | `execution/stitch.py` | Montaje final con ffmpeg |

## Herramientas Requeridas

- ComfyUI 0.34.5+ arrancado, con los modelos de LTX-2.5 y Z-Image Turbo descargados
- Python 3.10+ con `requirements.txt` (lo instala `setup/install.ps1`)
- `ffmpeg` / `ffprobe` en PATH

## Configuración de Ejecución

| Parámetro | Valor | Por qué |
| --- | --- | --- |
| Resolución | 576x1024 (9:16 exacto) | Verificado en 6 GB: 438 s/clip. 448x832 es la opción rápida (296 s) |
| FPS | 24 | 10 s x 24 + 1 = 241 fotogramas por clip |
| Duración por escena | 10 s | Límite medido por el usuario (~6 min/tanda) |
| Semilla de personaje | fija (`character.json:seed`) | Misma cara entre tomas |
| Semilla de escena | `seed + 100 + índice` | Varía la escena, no el rostro |
| `prompt_enhance` | `false` | Añade 1-2 min por clip y 10 GB de modelo |
| Sampler imagen | `res_multistep` / `simple`, 8 pasos, CFG 1 | Config nativa de Z-Image Turbo |

## Restricciones y Casos Borde

1. **Nunca editar los
   dos JSON de workflow a mano para cambiar un parámetro de escena.** Se
   parchean en memoria con `patch_video_workflow()`; el JSON en disco es la
   plantilla y debe permanecer intacto.

2. **El JSON exportado por la UI NO es el formato de `/prompt`.** Hay que
   aplanarlo con `comfy_api.ui_to_api()`. Tres trampas ya pagadas ahí:

   - **Los slots del nodo-instancia de un subgrafo NO están alineados con los
     inputs del subgrafo.** La instancia solo expone los que quedaron visibles
     (11 de 14 en este workflow); el resto se sirve por widget. Emparejar por
     índice asigna el VAE de audio al `UNETLoader`. Se empareja **por nombre**.
   - **Los grupos dinámicos viajan PLANOS**, con notación de punto:
     `values.a`, `resize_type.longer_size`, `sampling_mode.temperature`. No se
     anidan en un dict. Fuente: `comfy_api/latest/_io.py:finalize_prefix`.
     El input padre de un `COMFY_AUTOGROW_V3` no se envía; el del
     `COMFY_DYNAMICCOMBO_V3` sí, porque es el selector.
   - **`LoadImage` no ve las subcarpetas de `input/`.** `/object_info` solo
     lista la raíz, así que un nombre `stories/x/scene_01.png` hace que el
     servidor rechace el grafo. Se sube a la raíz con nombre único
     (`<story>_scene_NN.png`).

   `pipeline.py check` detecta las tres antes de gastar GPU.

3. **La consistencia del personaje vive en el PRIMER FOTOGRAMA.** LTX-2.5 i2v
   anima lo que recibe. Si el frame ya trae la cara equivocada, ningún prompt
   la arregla. Por eso los frames se revisan antes de gastar 40 min de GPU.

4. **Semilla fija ≠ mismo rostro garantizado.** Con solo texto + semilla la
   consistencia es *aproximada*: sirve para redes sociales, no para continuidad
   de cine. La solución real es entrenar un LoRA del personaje con las tomas del
   Avatar Sheet (ver "Camino a consistencia fuerte").

5. **No describir al personaje en el prompt de escena.** El ancla ya va delante;
   duplicarlo hace que el modelo promedie dos descripciones y derive.

5b. **Los objetos recurrentes necesitan su propia ancla.** `story.json:props`
   guarda la descripción canónica y cada escena la referencia por clave. Sin
   esto el taxi sale amarillo en una escena y blanco en la siguiente: medido
   el 2026-09-06 en las escenas 2, 3 y 5 de `mi-historia`.

5c. **En acciones a caballo entre dos espacios, declarar cuerpo, cámara y
   separación.** "leaning toward the open window" hizo que el personaje
   apareciera DENTRO del taxi. Hay que escribir dónde está el cuerpo entero,
   dónde está la cámara y qué los separa, y añadir el `negative` de escena con
   la lectura a descartar. Evitar además los ángulos extremos ("low angle")
   salvo que se busquen de verdad.

6. **Un solo movimiento de cámara por escena.** Dos movimientos contradictorios
   ("push in and pull back") hacen que el modelo elija uno al azar.

7. **`concat -c copy` exige codecs idénticos.** Si un clip se generó con otra
   resolución, `stitch()` cae automáticamente a recodificación. Nunca mezclar
   resoluciones dentro de una misma historia.

8. **Los recortes faciales del Avatar Sheet dependen de detectar el rostro.**
   Se usa el clasificador Haar de OpenCV sobre `face_front` y las regiones
   (ojos, ojo, nariz, labios) se calculan relativas al rectángulo detectado.
   Si OpenCV no está o no detecta cara, cae a proporciones fijas de un retrato
   "head and shoulders" y los recortes salen descuadrados: en ese caso
   regenerar `face_front` con encuadre frontal limpio, no tocar el compositor.

9. **`prompt_enhance` carga un modelo de ~10 GB.** En 6 GB de VRAM fuerza
   descarga a RAM y ralentiza mucho. Queda en `false` salvo prueba explícita.

10. **Diálogo corto.** 10 s dan para 8-12 palabras. Más largo y el modelo
    acelera la voz o corta la frase.

11. **Nunca `pipeline.py all`.** Los fotogramas se aprueban con el usuario
    ANTES de renderizar los clips: cada defecto no detectado cuesta 45 min de
    GPU. Regla impuesta por el usuario el 2026-09-07 tras cinco defectos
    encontrados por esta vía en una sola historia.

12. **Un objeto no cambia de manos dentro de un clip.** LTX-2.5 transforma el
    objeto, duplica manos o lo hace desaparecer. Un estado estable por clip; el
    intercambio va en el corte entre escenas.

13. **Contra un sesgo del modelo, cambia la composición, no acumules negativos.**
    Medido: los dos choferes duplicados se resolvieron cerrando el encuadre, y
    el brazo masculino sujetando la caja poniendo al conductor con ambas manos
    al volante. Antes de eso, cuatro y cinco intentos con listas de negativos
    no movieron nada.

## Camino a consistencia fuerte (no implementado)

El orden correcto, de menor a mayor coste:

1. **Ancla textual + semilla fija** — lo que hace este pipeline. Coste cero.
2. **Reciclar el fotograma final** de la escena N como primer fotograma de la
   N+1 cuando la acción es continua. Coste cero, sirve solo en cortes directos.
3. **LoRA del personaje** entrenado con las 17 tomas del Avatar Sheet
   (QLoRA 4-bit, cabe en 6 GB). Es la única vía que da
   consistencia real entre escenarios distintos.

## Historial de Aprendizajes

| Fecha | Problema | Solución |
| --- | --- | --- |
| 2026-09-06 | `/prompt` rechaza el JSON de la UI | Conversor `ui_to_api()` con expansión de subgrafos |
| 2026-09-06 | `ComfyMathExpression` fallaba: falta input `values` | Mantener los sub-inputs planos (`values.a`), no anidarlos |
| 2026-09-06 | Widgets sin nombre en formato API | Usar `widgets_values_named` del export + `/object_info` como filtro |
| 2026-09-06 | Grupos dinámicos: el colapso a dict fue un error de diagnóstico | El backend los quiere planos (`values.a`); confirmado en `_io.py:finalize_prefix` |
| 2026-09-06 | `UNETLoader` recibía el VAE de audio | Los inputs del subgrafo se emparejan por nombre, nunca por índice |
| 2026-09-06 | `LoadImage` rechazaba la imagen subida a subcarpeta | Subir a la raíz de `input/` con nombre único; invalidar el caché de `/object_info` tras subir |
| 2026-09-06 | `CLIPTextEncode` cayó con "Fault failed: 2" a mitad del lote | Era falta de VRAM: `run()` ahora libera GPU y reintenta ante síntomas de OOM |
| 2026-09-06 | El vídeo salía a 448x832 pidiendo 480x864 | El latente se genera a la mitad y se reescala x2: la resolución debe ser múltiplo de 64 (`round_to_64`) |
| 2026-09-06 | Escena 3: el personaje aparecía dentro del taxi | Declarar cuerpo/cámara/separación + `negative` de escena |
| 2026-09-06 | Escena 5: el taxi salía blanco en vez de amarillo | `props`: ancla de continuidad para objetos recurrentes |
| 2026-09-06 | Dientes deformes al hablar rápido | Es resolución del latente, no identidad: un LoRA no lo arregla. Subido a 576x1024 (+48% de tiempo) |
| 2026-09-06 | Comparar resoluciones da resultados contaminados | Cambiar la resolución cambia el encuadre que compone el modelo: fijar `first_frame_framing` para que la única variable sea el tamaño |
