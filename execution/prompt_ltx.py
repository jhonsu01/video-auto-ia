"""Construye el prompt de LTX-2.5 en el formato de cinco bloques.

Capa 3 - DETERMINISTA. La parte creativa (que pasa en la escena) la escribe
la skill `ltx-prompt-writer` y queda congelada en `story.json`; este modulo
solo la ensambla SIEMPRE igual, en ingles, con el ancla del personaje delante.

Formato objetivo (un solo parrafo):
  1. subject and action
  2. camera movement and framing
  3. lighting, atmosphere and visual style
  4. dialogue, sound effects and music
  5. chronological shot progression
"""

from __future__ import annotations

from typing import Any

# Etiqueta de idioma que LTX-2.5 entiende en el bloque de audio.
LANGUAGES: dict[str, str] = {
    "es": "Spanish",
    "es-CO": "Colombian Spanish",
    "es-MX": "Mexican Spanish",
    "es-ES": "Castilian Spanish",
    "es-AR": "Argentinian Spanish",
    "en": "English",
    "en-US": "American English",
    "en-GB": "British English",
}


def language_label(code: str | None) -> str:
    if not code:
        return "American English"
    return LANGUAGES.get(code, LANGUAGES.get(code.split("-")[0], code))


# Si la ubicacion ya trae su propia preposicion, no se le antepone "in".
_PREPOSITIONS = (
    "in ", "on ", "at ", "inside ", "beside ", "next to ", "near ", "under ",
    "above ", "behind ", "in front of ", "outside ", "across ", "along ",
    "aboard ", "within ", "by ",
)


def place_phrase(location: str) -> str:
    """Devuelve la ubicacion con la preposicion correcta delante."""
    location = str(location or "").strip().rstrip(".")
    if not location:
        return ""
    lowered = location.lower()
    if lowered.startswith(_PREPOSITIONS):
        return location
    # "the curb of ..." pide "at", no "in".
    if lowered.startswith(("the curb", "the edge", "the corner", "the door",
                           "the entrance", "the window", "the top", "the foot")):
        return f"at {location}"
    return f"in {location}"


def props_phrase(props: dict, used: list | None) -> str:
    """Descripcion canonica de los objetos recurrentes de la escena.

    Igual que el ancla del personaje, pero para cosas: si el taxi es amarillo
    en la escena 2 debe seguir siendolo en la 5, y el modelo solo lo sabe si
    se lo repites en cada prompt.
    """
    if not props or not used:
        return ""
    described = []
    for key in used:
        value = props.get(key)
        if not value:
            continue
        value = str(value).strip()
        if value.startswith("@"):
            # Referencia a otro personaje con ficha propia: se reutiliza su
            # ancla, para que un secundario sea el mismo en todas las historias.
            # Se incluye TAMBIEN su vestuario: sin el, el modelo lo viste a su
            # antojo y el chofer aparece sin uniforme.
            ref = value[1:]
            variant = None
            if ":" in ref:                      # "@don-hector:jacket"
                ref, variant = ref.split(":", 1)
            try:
                from character import Character
                other = Character.load(ref)
                value = other.anchor().rstrip(".")
                outfit = other.wardrobe(variant)
                if outfit:
                    value += f", wearing {outfit.rstrip('.')}"
            except Exception:  # noqa: BLE001
                value = ref
        described.append(value.rstrip("."))
    return ", ".join(described)


def _pov_opener(style: str, still: bool) -> str:
    """Arranque del prompt en primera persona.

    Las historias fotorrealistas hablan de 'gafas-camara', que empuja al
    realismo; en una historia 2D esa frase saca una mano de foto dentro de un
    dibujo. Si el estilo es anime, el POV se declara dibujado.
    """
    is_2d = any(w in (style or "").lower() for w in ("2d", "anime", "cel shading", "hand-drawn"))
    if is_2d:
        what = "illustration" if still else "animation"
        return (f"First person point-of-view {what} drawn entirely in 2D anime style, cel-shaded "
                f"with bold clean linework and flat colors, hand-drawn, not a photograph.")
    return ("First person POV photograph taken from camera glasses at eye level." if still
            else "First person POV footage filmed from camera glasses at eye level.")


def _sentence(text: str) -> str:
    text = " ".join(str(text or "").split())
    if not text:
        return ""
    if text[-1] not in ".!?":
        text += "."
    return text[0].upper() + text[1:]


def timecodes(duration: int, beats: int) -> list[tuple[int, int]]:
    """Reparte `duration` segundos en `beats` tramos contiguos."""
    beats = max(1, beats)
    step = duration / beats
    spans = []
    for i in range(beats):
        start = round(i * step)
        end = duration if i == beats - 1 else round((i + 1) * step)
        spans.append((start, max(start + 1, end)))
    return spans


def _mmss(seconds: int) -> str:
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def build_prompt(scene: dict[str, Any], anchor: str = "", wardrobe: str = "",
                 style: str = "", props: dict[str, Any] | None = None,
                 pronoun: str = "She", pov: bool = False) -> str:
    """Ensambla el prompt final en ingles a partir de una escena."""
    duration = int(scene.get("duration", 10))
    parts: list[str] = []

    # -- 1. Sujeto y accion ------------------------------------------------
    subject: list[str] = []
    if pov:
        # En primera persona el sujeto no esta en cuadro: solo sus manos.
        parts.append(_pov_opener(style, still=False))
        if anchor:
            # Se marca con claridad que esos rasgos son de la persona que graba:
            # si no, el modelo se los copia a todos los que salen en cuadro.
            parts.append(_sentence(
                f"The camera wearer is a young woman: her own slender feminine hands and "
                f"smooth hairless forearms are the only part of her visible in frame, drawn "
                f"in the same style as everything else, and they have {anchor.rstrip('.')}"))
            parts.append("Every other person in the scene keeps their own natural "
                         "appearance, hands and unpainted nails, and none of them "
                         "touches what she is holding.")
        subject = []
    elif anchor:
        subject.append(anchor.rstrip("."))
    if wardrobe and not pov:
        subject.append(f"wearing {wardrobe.rstrip('.')}")
    subject_txt = ", ".join(subject)
    location = place_phrase(scene.get("location", ""))
    action = scene.get("action", "")
    opener = subject_txt
    if location:
        opener = f"{opener}, {location}" if opener else location
    parts.append(_sentence(opener))

    prop_txt = props_phrase(props or {}, scene.get("props"))
    if prop_txt:
        parts.append(_sentence(f"In the scene: {prop_txt}"))

    if action:
        parts.append(_sentence(f"{pronoun} {action}" if not action[:1].isupper() else action))

    # -- 2. Camara y encuadre ---------------------------------------------
    if scene.get("camera"):
        parts.append(_sentence(f"The camera {scene['camera'].rstrip('.')}"))

    # -- 3. Luz, atmosfera y estilo visual --------------------------------
    look = [scene.get("lighting", ""), scene.get("atmosphere", ""), style]
    look_txt = ", ".join(x.rstrip(".") for x in look if x)
    if look_txt:
        parts.append(_sentence(look_txt))

    # -- 4. Dialogo, efectos y musica -------------------------------------
    audio_bits: list[str] = []
    dialogue = scene.get("dialogue") or {}
    line = dialogue.get("line", "").strip()
    if line:
        lang = language_label(dialogue.get("language"))
        # Quien habla lo dice el guion; si no lo dice, el dueno de la semilla.
        # Antes "she" se sustituia siempre por el pronombre del personaje
        # principal, y en un plano de dos donde habla ELLA desde la semilla de
        # EL, la frase salia en boca equivocada.
        speaker = str(dialogue.get("speaker") or pronoun.lower()).strip().lower()
        poss_speaker = {"she": "her", "he": "his"}.get(speaker, "their")
        if dialogue.get("voiceover"):
            # Narracion: la voz no nace de la boca del personaje en cuadro.
            # `voice` describe esa voz cuando NO es la del personaje: un villano
            # IA que habla desde un holograma mientras el heroe escucha.
            voice = {"She": "female", "He": "male"}.get(pronoun, "")
            poss = {"She": "her", "He": "his"}.get(pronoun, "their")
            voice_desc = (str(dialogue.get("voice", "")).strip().rstrip(".")
                          or f"warm {voice} voiceover narration")
            audio_bits.append(
                f'{voice_desc} in {lang} saying "{line}", '
                f'spoken off camera while {poss} lips stay pressed shut for the entire shot, '
                f'{poss} mouth never opens, {poss} jaw still, no lip movement at all'
                .replace("  ", " ")
            )
        else:
            # `delivery` fija el ritmo: sin el, LTX tiende a un habla pausada
            # que en un personaje energico suena a camara lenta.
            delivery = str(dialogue.get("delivery", "")).strip().rstrip(".")
            # `voice` fija el TIMBRE cuando el personaje habla en cuadro; sin
            # el, LTX lo decide por la cara y puede ponerle una voz que no
            # corresponde a su edad.
            timbre = str(dialogue.get("voice", "")).strip().rstrip(".")
            poss = poss_speaker
            audio_bits.append(
                f'clean lip-synced audio in {lang}, {speaker} says "{line}"'
                + (f" in {timbre}" if timbre else "")
                + (f", {delivery} delivery" if (delivery and timbre) else
                   (f" in a {delivery} delivery" if delivery else ""))
                # Regla del usuario: cuando la frase acaba, silencio. Sin esto
                # LTX rellena los segundos sobrantes con habla inventada
                # (medido tres veces: El Salto 02, El Disco 04 y 05).
                + f", and after the line {speaker} stays silent with {poss} mouth "
                  f"closed until the end of the shot, no other words, no mumbling, "
                  f"no vocal sounds"
            )
        # Nada que no este en el guion: ni voces extra ni ruidos inventados.
        audio_bits.append("no other voices, no sounds beyond the ones listed here")
    if scene.get("sfx"):
        audio_bits.append(f"sound effects: {scene['sfx'].rstrip('.')}")
    if scene.get("music"):
        audio_bits.append(f"music: {scene['music'].rstrip('.')}")
    if audio_bits:
        parts.append(_sentence("Audio: " + "; ".join(audio_bits)))

    # -- 5. Progresion cronologica de la toma -----------------------------
    beats = [b for b in (scene.get("beats") or []) if str(b).strip()]
    if beats:
        spans = timecodes(duration, len(beats))
        progression = " ".join(
            f"{_mmss(a)}-{_mmss(b)}: {_sentence(beat)}"
            for (a, b), beat in zip(spans, beats)
        )
        parts.append(progression)

    return " ".join(p for p in parts if p)


def build_first_frame_prompt(scene: dict[str, Any], anchor: str = "",
                             wardrobe: str = "", style: str = "",
                             props: dict[str, Any] | None = None,
                             pov: bool = False) -> str:
    """Prompt de la imagen fija que sirve de primer fotograma de la escena.

    Describe el instante inicial, no el movimiento: LTX anima desde aqui.
    """
    if pov:
        chunks = [_pov_opener(style, still=True)]
        if anchor:
            chunks.append(_sentence(
                f"The camera wearer is a young woman: her own slender feminine hands and "
                f"smooth hairless forearms are the only part of her visible in frame, and "
                f"they have {anchor.rstrip('.')}"))
            chunks.append("Every other person in the scene keeps their own natural "
                          "appearance, hands and unpainted nails, and none of them "
                          "touches what she is holding.")
    else:
        chunks = [anchor.rstrip(".") + "." if anchor else ""]
        if wardrobe:
            chunks.append(f"Wearing {wardrobe.rstrip('.')}.")
    if scene.get("location"):
        chunks.append(_sentence(place_phrase(scene["location"])))

    prop_txt = props_phrase(props or {}, scene.get("props"))
    if prop_txt:
        chunks.append(_sentence(f"In the scene: {prop_txt}"))

    opening = scene.get("first_frame") or scene.get("beats", [""])[0] or scene.get("action", "")
    if opening:
        chunks.append(_sentence(opening))

    framing = scene.get("first_frame_framing") or scene.get("framing") or ""
    if framing:
        chunks.append(_sentence(framing))

    look = ", ".join(
        x.rstrip(".") for x in (scene.get("lighting", ""), scene.get("atmosphere", ""), style) if x
    )
    if look:
        chunks.append(_sentence(look))
    if pov:
        chunks.append("No face visible, the camera is her own eyes.")
    chunks.append("Single still frame, no motion blur, sharp focus.")
    return " ".join(c for c in chunks if c)
