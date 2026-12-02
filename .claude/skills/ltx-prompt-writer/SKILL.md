---
name: ltx-prompt-writer
description: Escribe el guion de 6 escenas y los prompts de LTX-2.5 para un video largo consistente. Usar cuando el usuario quiera crear una historia o video con su personaje/avatar/influencer digital, describir escenas, generar prompts de video, o rellenar un story.json. Produce prompts en ingles con la estructura de cinco bloques (sujeto y accion; camara y encuadre; luz, atmosfera y estilo; dialogo, efectos y musica; progresion cronologica) y fija el idioma del audio.
---

# LTX-2.5 Prompt Writer

Convierte una idea en español ("la chica toma un taxi en la playa y le dice al
taxista que la lleve al centro de Miami") en un `story.json` de 6 escenas cuyo
render produce un video de ~1 minuto con el **mismo personaje** en todas.

## Regla que gobierna todo

**El personaje NO se describe en el prompt de la escena.** Su descripción
física sale de `characters/<slug>/character.json` y la inyecta el pipeline
automáticamente delante de cada prompt. Si la describes otra vez, la duplicas
y el modelo deriva.

Tú escribes **solo lo que cambia entre escenas**: dónde está, qué hace, cómo
se mueve la cámara, cómo es la luz, qué dice y qué se oye.

## Procedimiento

### 1. Leer el personaje

```bash
cat characters/<slug>/character.json
```

Fíjate en `wardrobe` (las variantes disponibles) y en `audio.default_language`.
Si el personaje aún no existe, créalo antes:

```bash
python execution/pipeline.py new-character --name "Nombre"
```

### 2. Crear el esqueleto de la historia

```bash
python execution/pipeline.py new-story --title "Mi Historia" --character lucia --language es-CO
```

### 3. Rellenar las 6 escenas

Edita `stories/<slug>/story.json`. Cada escena tiene estos campos y **todos se
escriben en inglés** salvo `dialogue.line`, que va en el idioma del audio:

| Campo | Qué va aquí | Ejemplo |
|---|---|---|
| `title` | Etiqueta corta para ti | `"Hailing the taxi"` |
| `location` | Dónde ocurre | `"a palm-lined beach boardwalk in Miami at sunset"` |
| `wardrobe` | Clave de `character.json` | `"beach"` |
| `first_frame` | El **instante congelado** con el que arranca el clip | `"standing at the curb with one arm raised"` |
| `first_frame_framing` | Encuadre de esa imagen fija, y dónde está la cámara | `"medium shot from the waist up, camera at eye level"` |
| `action` | Lo que ocurre durante los 10 s | `"steps toward the taxi and speaks through the lowered window from the sidewalk"` |
| `camera` | Movimiento y encuadre | `"starts in a wide shot and pushes in slowly to a medium close-up, handheld"` |
| `lighting` | Luz | `"warm golden-hour backlight, long shadows, soft lens flare"` |
| `atmosphere` | Aire y textura | `"salty haze, light breeze moving her hair"` |
| `dialogue` | `language`, `speaker`, `line` | `{"language": "es-CO", "speaker": "she", "line": "¿Me llevas al centro de Miami?"}` |
| `sfx` | Efectos | `"ocean waves, distant traffic, a taxi door handle"` |
| `music` | Cama musical | `"light latin percussion, low volume"` |
| `beats` | 3 momentos en orden cronológico | ver abajo |
| `props` | Claves de objetos recurrentes que salen en la escena | `["taxi"]` |
| `negative` | Lo que NO debe pasar en esta escena | `"inside the car, sitting in the car"` |
| `duration` | Segundos (10 por defecto) | `10` |

### 4. Compilar y revisar

```bash
python execution/pipeline.py prompts <story-slug>
```

Imprime el prompt final de cada escena y lo guarda en `stories/<slug>/prompts/`.
**Léelos antes de renderizar**: 40 minutos de GPU dependen de ese texto.

## Objetos recurrentes: `props`

**El personaje no es lo único que debe mantenerse constante.** Si un taxi
aparece en cuatro escenas, tiene que ser el mismo taxi. El modelo no lo
recuerda entre generaciones: si no se lo repites, en una escena es amarillo y
en la siguiente blanco.

Declara los objetos recurrentes una vez, en la raíz de `story.json`:

```json
"props": {
  "taxi": "a bright yellow Miami taxi cab with a lit roof sign and a black checker stripe along the doors"
}
```

Y en cada escena donde salgan, sólo la clave:

```json
"props": ["taxi"]
```

El pipeline inyecta la descripción canónica en el prompt, igual que hace con el
ancla del personaje. Aplícalo a cualquier cosa que se repita: un coche, un
perro, un bolso, un local, un edificio concreto.

## En POV: mover las manos, no manipular objetos

Regla del usuario tras "El Experimento del Bus Urbano". En primera persona las
manos ocupan medio cuadro y el modelo las deshace en cuanto hacen algo fino.
En una escena POV las manos pueden **señalar, saludar, sostener algo quieto,
apartar, entrar y salir de plano**. No deben **intercambiar, contar, abrir,
desenvolver ni manipular** nada. Si la historia lo exige, esa acción va en una
escena que no sea POV.

## Los objetos NO cambian de manos dentro de un clip

Es la causa número uno de alucinaciones en el vídeo. LTX-2.5 no sabe animar un
intercambio: si escribes *"toma el billete y le pasa la botella"*, el billete se
transforma en botella a media toma, aparecen manos de más, o el objeto
desaparece. Medido en "El Experimento del Bus Urbano": cinco fallos, y los
cinco eran intercambios.

**La regla: un solo estado estable por clip.** El cambio de manos ocurre en el
corte entre escenas, igual que se resuelve en cine real.

| No escribas | Escribe |
|---|---|
| "toma el billete y le pasa la botella" | "él ya tiene su botella; ella sostiene el billete quieto" |
| "reparte botellas a varias manos" | "sujeta la caja firme; los pasajeros ya tienen la suya" |
| "deja la botella y las monedas" | "la botella ya está puesta; su mano se retira vacía" |
| "cuenta el dinero" | "sostiene el dinero inmóvil en las palmas" |

Y añade al `negative` de esas escenas:

```json
"negative": "object changing hands, exchanging objects, passing an item, objects morphing, extra hands, dropped items"
```

Vale lo mismo para **contar, abrir, desenvolver o manipular** cualquier cosa
con los dedos: el modelo lo deshace. Si la acción es imprescindible, dale su
propia escena y déjala como único suceso del clip.

## Objetos que el modelo dibuja mal

Algunos objetos salen deformes porque el modelo intenta imitar un detalle que
no sabe reproducir. Sustitúyelos por versiones de grafismo simple:

| Sale mal | Alternativa que sí funciona |
|---|---|
| billetes reales | billetes de juego de mesa, colores planos, sin texto legible |
| texto, rótulos, pantallas | gráficos abstractos, o fuera de cuadro |
| relojes con esfera legible | reloj digital o muñeca fuera de plano |

## Posición relativa: dónde está el cuerpo y dónde la cámara

Es la causa número uno de frames equivocados. `"leaning toward the open
window"` es ambiguo, y LTX/Z-Image resuelven la ambigüedad metiendo al
personaje **dentro** del coche, asomado por la ventanilla.

Cuando la acción ocurre en el límite entre dos espacios (dentro/fuera de un
coche, a un lado de una puerta, sobre o bajo algo), escribe **tres cosas**:

1. **Dónde está el cuerpo entero**: `"standing upright on the sidewalk outside
   the car, her whole body outside the vehicle"`
2. **Dónde está la cámara**: `"photographed from the sidewalk, camera outside
   the car at eye level"`
3. **Qué los separa**: `"with the closed car door between her and the vehicle
   interior"`

Y añade el `negative` de la escena con la lectura que quieres descartar:

```json
"negative": "inside the car, sitting in the car, leaning out of the car window, passenger seat"
```

**Cuidado con los ángulos extremos.** `"low angle"` puede acabar poniendo la
cámara en el suelo. Si sólo quieres un encuadre entero, pide `"full body shot
at eye level"` y deja los ángulos marcados para cuando de verdad los necesites.

## Cómo se escriben los `beats`

Son la *progresión cronológica*, el quinto bloque. Tres frases, una por tramo;
el pipeline les pone las marcas de tiempo (`00:00-00:03`, `00:03-00:06`,
`00:06-00:10`). Cada beat describe **una sola cosa observable**.

```json
"beats": [
  "she raises her arm and a yellow taxi slows down beside her",
  "she leans toward the open window and speaks to the driver",
  "she opens the door and glances back at the ocean before getting in"
]
```

El beat en el que habla debe coincidir con `dialogue.line`: si el diálogo dura
dos segundos, no lo pongas en un beat de tres donde además cruza la calle.

## Idioma del audio

`dialogue.language` fija cómo suena la voz. Valores admitidos:

| Código | Salida |
|---|---|
| `es-CO` | Colombian Spanish |
| `es-MX` | Mexican Spanish |
| `es-ES` | Castilian Spanish |
| `es-AR` | Argentinian Spanish |
| `es` | Spanish |
| `en-US` | American English |
| `en-GB` | British English |
| `en` | English |

El prompt siempre va en **inglés**; solo la frase entre comillas va en el
idioma elegido. El pipeline la envuelve como
`clean lip-synced audio in Colombian Spanish, she says "..."`.

**Una frase corta por escena.** Diez segundos dan para 8-12 palabras habladas
con naturalidad. Si el diálogo es más largo, el modelo lo acelera o lo corta.

## Continuidad entre las 6 escenas

Lo que hace que las 6 escenas parezcan una historia y no seis clips sueltos:

1. **Vestuario**: usa la misma clave `wardrobe` salvo que la historia
   justifique un cambio de ropa. Un cambio sin motivo rompe la ilusión.
2. **Hora del día**: la luz debe progresar de forma coherente
   (`golden hour` → `dusk` → `night`), no saltar de noche a mediodía.
3. **Continuidad de dirección**: si en la escena 3 sube al taxi por la derecha,
   en la 4 debe seguir a la derecha dentro del coche.
4. **Cama musical**: repite el mismo `music` en escenas contiguas para que el
   montaje final no suene a collage.
5. **Objetos**: todo lo que reaparezca va en `props`, nunca descrito a mano dos
   veces.
6. **Gancho**: la escena 1 abre una pregunta y la 6 la cierra.

## Estructura narrativa recomendada para 6 × 10 s

| Escena | Función | Duración |
|---|---|---|
| 1 | Gancho: dónde estamos y quién es | 10 s |
| 2 | Detonante: aparece la intención | 10 s |
| 3 | Acción: se compromete | 10 s |
| 4 | Giro: algo cambia | 10 s |
| 5 | Clímax: el momento fuerte | 10 s |
| 6 | Cierre: resolución o llamada a la acción | 10 s |

## Lo que NO se debe escribir

- **Nada sobre la cara, el pelo o el cuerpo del personaje.** Ya está en el ancla.
- **Dos movimientos de cámara contradictorios** ("push in and pull back"): el
  modelo elige uno al azar. Uno por escena.
- **Cortes dentro de una escena.** Cada clip es una toma continua; los cortes
  los hace el montaje final.
- **Texto en pantalla o subtítulos**: LTX-2.5 los renderiza como manchas.
- **Marcas comerciales reales** en el prompt de imagen.
- **Un objeto recurrente descrito a mano en cada escena**: va en `props`, o
  acabará cambiando de color entre tomas.
- **Intercambios de objetos dentro de una toma**: el modelo los deshace. Un
  estado estable por clip; el cambio va en el corte.

## Ejemplo completo de una escena

```json
{
  "id": "01",
  "title": "Hailing the taxi",
  "location": "a palm-lined beach boardwalk in Miami at golden hour",
  "wardrobe": "beach",
  "first_frame": "standing at the curb with one arm raised to hail a passing car",
  "first_frame_framing": "medium shot from the waist up, slight low angle, ocean behind her",
  "action": "steps toward a yellow taxi that pulls over and leans down to the open window",
  "camera": "starts wide and pushes in slowly to a medium close-up, subtle handheld sway",
  "lighting": "warm golden-hour backlight, long shadows, soft lens flare",
  "atmosphere": "salty haze, a light breeze moving her hair and clothes",
  "dialogue": {
    "language": "es-CO",
    "speaker": "she",
    "line": "¿Me llevas al centro de Miami?"
  },
  "sfx": "ocean waves, distant traffic, a car slowing down on asphalt",
  "music": "light latin percussion, low in the mix",
  "beats": [
    "she raises her arm and a yellow taxi slows down beside her",
    "she leans toward the open window and speaks to the driver",
    "she opens the rear door and glances back at the ocean before getting in"
  ],
  "props": ["taxi"],
  "negative": "inside the car, sitting in the car, empty street with no taxi",
  "duration": 10
}
```

Ese JSON compila a:

> *[ancla del personaje]*, wearing a black bikini top with an open white linen
> shirt and denim shorts, in a palm-lined beach boardwalk in Miami at golden
> hour. She steps toward a yellow taxi that pulls over and leans down to the
> open window. The camera starts wide and pushes in slowly to a medium
> close-up, subtle handheld sway. Warm golden-hour backlight, long shadows,
> soft lens flare, salty haze, a light breeze moving her hair and clothes,
> cinematic, photorealistic, shallow depth of field, film grain. Audio: clean
> lip-synced audio in Colombian Spanish, she says "¿Me llevas al centro de
> Miami?"; sound effects: ocean waves, distant traffic, a car slowing down on
> asphalt; music: light latin percussion, low in the mix. 00:00-00:03: She
> raises her arm and a yellow taxi slows down beside her. 00:03-00:06: She
> leans toward the open window and speaks to the driver. 00:06-00:10: She
> opens the rear door and glances back at the ocean before getting in.

## Después de escribir

```bash
python execution/pipeline.py prompts <slug>   # revisar
python execution/pipeline.py all <slug>       # renderizar y montar (~40 min)
```
