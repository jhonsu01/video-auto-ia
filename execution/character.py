"""Biblia del personaje: fuente unica de verdad para toda la consistencia.

Capa 3 - DETERMINISTA. Un `character.json` produce SIEMPRE el mismo bloque
de anclaje textual. Ese bloque se inyecta al inicio de cada prompt de imagen
y de video, y es lo que mantiene al personaje reconocible entre escenas.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CHARACTERS_DIR = ROOT / "characters"


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "personaje"


@dataclass
class Character:
    """Personaje / avatar / influencer digital."""

    name: str
    data: dict[str, Any] = field(default_factory=dict)

    # -- carga / guardado -------------------------------------------------
    @property
    def slug(self) -> str:
        return self.data.get("slug") or slugify(self.name)

    @property
    def dir(self) -> Path:
        return CHARACTERS_DIR / self.slug

    @classmethod
    def load(cls, slug_or_path: str | Path) -> "Character":
        path = Path(slug_or_path)
        if path.is_dir():
            path = path / "character.json"
        elif not path.suffix:
            path = CHARACTERS_DIR / str(slug_or_path) / "character.json"
        if not path.exists():
            raise FileNotFoundError(
                f"No existe {path}. Crea el personaje con:\n"
                f"  python execution/pipeline.py new-character --name \"Nombre\""
            )
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(name=data.get("name", path.parent.name), data=data)

    def save(self) -> Path:
        self.data.setdefault("name", self.name)
        self.data.setdefault("slug", self.slug)
        self.dir.mkdir(parents=True, exist_ok=True)
        out = self.dir / "character.json"
        out.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return out

    # -- consistencia -----------------------------------------------------
    def anchor(self) -> str:
        """Descripcion fisica invariable, en ingles, para inyectar en prompts.

        Solo rasgos que NO deben cambiar entre escenas. La ropa va aparte
        (`wardrobe`) porque puede variar por escena; el cuerpo y la cara no.
        """
        d = self.data
        ident = d.get("identity", {})
        face = d.get("face", {})
        hair = d.get("hair", {})
        body = d.get("body", {})
        skin = d.get("skin", {})

        parts: list[str] = []
        subject = " ".join(
            x for x in [
                ident.get("apparent_age"),
                ident.get("ethnicity"),
                ident.get("gender", "woman"),
            ] if x
        )
        parts.append(f"{d.get('name', 'the character')}, a {subject}".strip())

        if skin.get("tone"):
            parts.append(f"{skin['tone']} skin")
        for key, label in (
            ("face_shape", ""), ("eyes", "eyes"), ("eyebrows", "eyebrows"),
            ("nose", "nose"), ("lips", "lips"),
        ):
            value = face.get(key)
            if value:
                parts.append(f"{value} {label}".strip())
        if hair.get("color") or hair.get("style"):
            parts.append(
                " ".join(x for x in [hair.get("color"), hair.get("texture"),
                                     "hair", hair.get("style")] if x)
            )
        if body.get("build"):
            parts.append(f"{body['build']} build")
        if body.get("height"):
            parts.append(f"approximately {body['height']} tall")

        signature = list(d.get("signature_details") or [])
        # Las unas pintadas de la protagonista se contagian a cualquier persona
        # que comparta el cuadro con ella. Todo personaje masculino declara
        # explicitamente unas naturales, salvo que su ficha diga otra cosa.
        if self.pronoun == "He" and not any(
            "nail" in s.lower() or "manicure" in s.lower() for s in signature
        ):
            signature.insert(0, "short clean unpainted natural fingernails")
        if signature:
            parts.append("always: " + ", ".join(signature))

        text = ", ".join(p for p in parts if p)
        return re.sub(r"\s+", " ", text).strip().rstrip(",") + "."

    def pov_anchor(self, include_nails: bool = True) -> str:
        """Ancla reducida para planos en primera persona.

        En un POV no se ve la cara del personaje: describir su rostro hace que
        el modelo lo dibuje dentro del cuadro. Solo viaja lo que las manos
        muestran: tono de piel y los detalles de manos y muñecas.
        """
        d = self.data
        parts: list[str] = []
        tone = d.get("skin", {}).get("tone")
        if tone:
            parts.append(f"{tone} skin")
        hand_words = ("nail", "ring", "bracelet", "watch", "manicure", "jewelry", "jewellery")
        nail_words = ("nail", "manicure")
        for detail in d.get("signature_details") or []:
            low = detail.lower()
            if not any(w in low for w in hand_words):
                continue
            # Con otras personas en cuadro, las unas pintadas de la
            # protagonista se contagian a todas las manos de la escena: en ese
            # caso se omiten, porque es un detalle que apenas se ve y arruina
            # al resto del reparto.
            if not include_nails and any(w in low for w in nail_words):
                continue
            parts.append(detail)
        return ", ".join(parts)

    def wardrobe(self, variant: str | None = None) -> str:
        """Vestuario. `variant` selecciona un look alternativo si existe."""
        wardrobes = self.data.get("wardrobe", {})
        if variant and variant in wardrobes:
            return wardrobes[variant]
        return wardrobes.get("default", "")

    def negative(self) -> str:
        return self.data.get(
            "negative_prompt",
            "low quality, bad anatomy, deformed face, extra digits, missing digits, "
            "extra limbs, missing limbs, watermark, text, blurry, disfigured",
        )

    @property
    def pronoun(self) -> str:
        """Pronombre en ingles para construir las frases de accion."""
        gender = (self.data.get("identity", {}).get("gender") or "").lower()
        # Ojo: "woman" contiene "man", asi que lo femenino se comprueba PRIMERO.
        if any(w in gender for w in ("woman", "female", "girl", "lady")):
            return "She"
        if any(w in gender for w in ("man", "male", "boy", "guy")):
            return "He"
        return "They"

    @property
    def shot_plan(self) -> str:
        """Que set de tomas genera el Avatar Sheet: full | standard | portrait."""
        return self.data.get("shot_plan", "full")

    @property
    def seed(self) -> int:
        """Semilla fija: mismo ruido base = misma cara entre generaciones."""
        return int(self.data.get("seed", 42))

    @property
    def identity_ref(self) -> Path | None:
        """Foto real de referencia, solo para personajes que son personas reales.

        Cuando existe, el primer fotograma se genera con FLUX.1 Kontext usando
        esta foto como condicionamiento en vez de con Z-Image y el ancla de
        texto: es la unica forma de que salga SU cara y no un parecido.
        """
        ref = self.data.get("identity_ref")
        if not ref:
            return None
        path = Path(ref)
        if not path.is_absolute():
            path = self.dir / ref
        return path if path.exists() else None

    @property
    def lora(self) -> tuple[str | None, float]:
        """LoRA de identidad del personaje: (nombre, fuerza).

        Solo lo tienen los personajes entrenados a partir de fotos reales; el
        resto se sostiene con el ancla y la semilla.
        """
        data = self.data.get("lora") or {}
        return data.get("name"), float(data.get("strength", 1.0))

    def style(self) -> str:
        return self.data.get(
            "style",
            "photorealistic, shot on 50mm lens, natural skin texture, sharp focus, "
            "cinematic color grading",
        )

    def image_prompt(self, scene: str, wardrobe_variant: str | None = None,
                     extra: str = "") -> str:
        """Prompt completo para generar una imagen fija del personaje."""
        chunks = [self.anchor()]
        wardrobe = self.wardrobe(wardrobe_variant)
        if wardrobe:
            chunks.append(f"Wearing {wardrobe}.")
        chunks.append(scene.strip().rstrip(".") + ".")
        if extra:
            chunks.append(extra.strip().rstrip(".") + ".")
        chunks.append(self.style() + ".")
        return " ".join(chunks)


# --------------------------------------------------------------------------
# Plantilla
# --------------------------------------------------------------------------
TEMPLATE: dict[str, Any] = {
    "name": "",
    "slug": "",
    "seed": 42,
    "identity": {
        "apparent_age": "20-25 year old",
        "ethnicity": "Latina",
        "gender": "woman",
        "personality": "confident, focused, charismatic",
        "occupation": "fitness trainer and student",
        "style_tag": "sporty / fitness / casual",
    },
    "skin": {
        "tone": "warm medium olive",
        "undertone": "neutral warm",
        "texture": "smooth, even, softly luminous",
    },
    "face": {
        "face_shape": "oval face with defined cheekbones and a soft jawline",
        "eyes": "almond-shaped dark brown",
        "eyebrows": "thick, well-defined, natural arch",
        "nose": "small straight",
        "lips": "medium full natural-shaped",
    },
    "hair": {
        "color": "jet black",
        "texture": "glossy, soft waves",
        "style": "in a high ponytail with volume at the crown",
    },
    "body": {
        "build": "athletic, toned",
        "height": "1.65 m",
        "shoulders": "medium, defined",
        "waist": "narrow",
        "hips": "wide, proportional",
        "posture": "upright and confident",
    },
    "signature_details": [
        "long glossy black acrylic nails",
        "delicate gold jewelry (layered chain necklace, thin rings, multiple small ear studs)",
        "natural but defined makeup",
    ],
    "wardrobe": {
        "default": "a black long-sleeve cropped zip top and patterned black leggings with white sneakers",
        "beach": "a black bikini top with an open white linen shirt and denim shorts",
        "night": "a fitted black mini dress with gold jewelry and heels",
        "casual": "an oversized beige blazer over a white crop top and straight jeans",
    },
    "negative_prompt": (
        "low quality, bad anatomy, deformed face, extra digits, missing digits, "
        "extra limbs, missing limbs, watermark, text, blurry, disfigured, "
        "inconsistent face, different person"
    ),
    "style": (
        "photorealistic, shot on 50mm lens, natural skin texture, sharp focus, "
        "cinematic color grading, high detail"
    ),
    "palette": {
        "skin": ["#F0D0B4", "#E5BE9C", "#D8A87F", "#C89467", "#B07E52", "#96683F"],
        "lips": ["#C98B8B", "#B96A6A", "#A44C4C"],
        "eyes": ["#2B211C", "#4A3527", "#6B4A33"],
        "hair": ["#151515", "#2A2320", "#3D322B", "#0B0B0B"],
        "clothes": ["#000000", "#3A3A3A", "#8A6A4A", "#D9B486"],
        "accessories": ["#C9A227", "#D4AF37", "#E0C46A", "#B8912F", "#CBB26A", "#C0C0C0"],
    },
    "audio": {
        "voice": "warm mid-range female voice, natural conversational delivery",
        "default_language": "es-CO",
    },
    "artist_notes": (
        "Mantener consistencia en: cejas gruesas, ojos almendrados, labios carnosos, "
        "cabello negro en cola alta, complexion atletica, joyas doradas discretas "
        "y unas largas negras."
    ),
}


def new_character(name: str, overrides: dict[str, Any] | None = None) -> Character:
    data = json.loads(json.dumps(TEMPLATE))  # copia profunda
    data["name"] = name
    data["slug"] = slugify(name)
    if overrides:
        _deep_update(data, overrides)
    return Character(name=name, data=data)


def _deep_update(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_update(base[key], value)
        else:
            base[key] = value
    return base
