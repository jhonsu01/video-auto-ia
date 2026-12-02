"""Modelo de historia: 6 escenas que comparten personaje y continuidad.

Capa 3 - DETERMINISTA. `story.json` es el guion congelado; la skill
`ltx-prompt-writer` lo escribe, el pipeline solo lo ejecuta.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from character import Character, slugify

ROOT = Path(__file__).resolve().parent.parent
STORIES_DIR = ROOT / "stories"

# 9:16 exacto. Verificado el 2026-09-06 en la RTX 3050 de 6 GB: cabe sin
# desbordar y da mas detalle facial (dientes, labios) que 448x832, a costa
# de tiempo: 438 s por clip frente a 296 s, y 74 s por fotograma frente a 20 s.
# Un video de 6 escenas pasa de ~33 min a ~51 min.
#
# DEBEN ser multiplos de 64, no de 32: el workflow genera el latente a la MITAD
# de la resolucion pedida (redondeando a multiplo de 32) y luego lo reescala
# x2. Con 480x864 el latente cae a 224x416 y el video sale 448x832.
DEFAULT_WIDTH, DEFAULT_HEIGHT = 576, 1024
DEFAULT_FPS = 24
DEFAULT_DURATION = 10
DEFAULT_SCENES = 6


def round_to_64(value: int | float) -> int:
    """Redondea al multiplo de 64 mas cercano (minimo 64).

    Ver la nota de DEFAULT_WIDTH: pedir una resolucion que no sea multiplo
    de 64 hace que el video salga mas pequeño de lo pedido, y clips de
    distinto tamaño rompen la concatenacion directa de ffmpeg.
    """
    return max(64, int(round(float(value) / 64.0)) * 64)


@dataclass
class Story:
    data: dict[str, Any]
    path: Path

    @property
    def slug(self) -> str:
        return self.data.get("slug") or self.path.parent.name

    @property
    def dir(self) -> Path:
        return self.path.parent

    @property
    def scenes(self) -> list[dict[str, Any]]:
        return self.data.get("scenes", [])

    @property
    def character(self) -> Character:
        return Character.load(self.data["character"])

    def scene_character(self, index: int) -> Character:
        """Personaje que MANDA en una escena: su semilla genera el fotograma.

        Por defecto es el de la historia. Una escena puede declarar
        `"character": "otro-personaje"` para el contraplano: asi una historia de
un personaje puede tener escenas que salen de la semilla de ella, con su
        ancla, su negativo y sus expresiones. El otro personaje, si aparece,
        entra como prop `@slug` y se describe por texto.
        """
        slug = self.scenes[index].get("character")
        return Character.load(slug) if slug else self.character

    @classmethod
    def load(cls, slug_or_path: str | Path) -> "Story":
        path = Path(slug_or_path)
        if path.is_dir():
            path = path / "story.json"
        elif not path.suffix:
            path = STORIES_DIR / str(slug_or_path) / "story.json"
        if not path.exists():
            raise FileNotFoundError(
                f"No existe {path}. Crea la historia con:\n"
                f"  python execution/pipeline.py new-story --title \"Titulo\" "
                f"--character <slug>"
            )
        return cls(data=json.loads(path.read_text(encoding="utf-8")), path=path)

    def save(self) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return self.path

    # -- rutas de salida --------------------------------------------------
    def frame_path(self, index: int) -> Path:
        return self.dir / "frames" / f"scene_{index + 1:02d}.png"

    def clip_path(self, index: int) -> Path:
        return self.dir / "clips" / f"scene_{index + 1:02d}.mp4"

    def prompt_path(self, index: int) -> Path:
        return self.dir / "prompts" / f"scene_{index + 1:02d}.txt"

    def final_path(self) -> Path:
        return self.dir / "final" / f"{self.slug}_final.mp4"

    # -- resolucion -------------------------------------------------------
    @property
    def width(self) -> int:
        return round_to_64(self.data.get("width", DEFAULT_WIDTH))

    @property
    def height(self) -> int:
        return round_to_64(self.data.get("height", DEFAULT_HEIGHT))

    @property
    def fps(self) -> int:
        return int(self.data.get("fps", DEFAULT_FPS))

    def scene_duration(self, scene: dict[str, Any]) -> int:
        return int(scene.get("duration", self.data.get("duration_per_scene", DEFAULT_DURATION)))

    def total_duration(self) -> int:
        return sum(self.scene_duration(s) for s in self.scenes)


def _blank_scene(index: int, language: str) -> dict[str, Any]:
    return {
        "id": f"{index + 1:02d}",
        "title": "",
        "location": "",
        "wardrobe": "default",
        "first_frame": "",
        "first_frame_framing": "",
        "action": "",
        "camera": "",
        "lighting": "",
        "atmosphere": "",
        "dialogue": {"language": language, "speaker": "she", "line": ""},
        "sfx": "",
        "music": "",
        "beats": ["", "", ""],
        "props": [],
        "negative": "",
        "duration": DEFAULT_DURATION,
        "seed": None,
    }


def new_story(title: str, character_slug: str, scenes: int = DEFAULT_SCENES,
              language: str = "es-CO", logline: str = "") -> Story:
    slug = slugify(title)
    data: dict[str, Any] = {
        "title": title,
        "slug": slug,
        "character": character_slug,
        "logline": logline,
        "language": language,
        "width": DEFAULT_WIDTH,
        "height": DEFAULT_HEIGHT,
        "fps": DEFAULT_FPS,
        "duration_per_scene": DEFAULT_DURATION,
        "style": "cinematic, photorealistic, shallow depth of field, film grain",
        "transition": "cut",
        # Objetos recurrentes: descripcion canonica que se repite en cada
        # escena que los use, para que no cambien de color o forma.
        "props": {},
        "scenes": [_blank_scene(i, language) for i in range(scenes)],
    }
    return Story(data=data, path=STORIES_DIR / slug / "story.json")
