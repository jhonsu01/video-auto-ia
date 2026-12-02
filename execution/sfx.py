# -*- coding: utf-8 -*-
"""Mezcla efectos de sonido virales sobre los clips o sobre el video final.

POR QUE
-------
LTX genera el ambiente de la escena (agua, pajaros, trafico) pero no la
PUNTUACION sonora: el golpe tras un remate, el whoosh del corte, el ding que
subraya un dato. Eso es lo que separa un vlog plano de uno que retiene.

DOS MODOS
---------
1) Por escena, declarado en story.json, antes del montaje:

       "sfx_clips": [{"file": "vine boom.mp3", "at": 8.5, "gain": -10}]

   `at` son segundos DENTRO de esa escena.

2) Sobre un video ya terminado, con marcas en tiempo absoluto:

       python execution/sfx.py --video final.mp4 --marks "3.2:whoosh.mp3:-14"

El audio original nunca se pisa: los efectos se suman por debajo con `amix`.

Uso:
    python execution/sfx.py --catalogo
    python execution/sfx.py --story tu-avatar-digital
    python execution/sfx.py --video ruta.mp4 --marks "10:Ting.mp3:-12" "20:pop.mp3:-14"
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
SFX_DIR = ROOT / "sfx"
CATALOG = Path(__file__).resolve().parent / "sfx_catalog.json"

# Por debajo de la voz, siempre. Un efecto que tapa una palabra es un efecto mal
# puesto: estos valores dejan el golpe audible sin comerse el dialogo.
DEFAULT_GAIN = -9.0

# Nivel de salida. Las redes normalizan alrededor de -14 LUFS; se apunta algo por
# encima para que el video no suene flojo al lado de otros en el feed.
TARGET_LUFS = -13.0


def _run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        tail = (r.stderr or r.stdout or "").strip().splitlines()[-8:]
        raise RuntimeError("ffmpeg fallo:\n" + "\n".join(tail))


def resolve(name: str) -> Path:
    """Encuentra un efecto por nombre, tolerando mayusculas y sin extension."""
    direct = SFX_DIR / name
    if direct.exists():
        return direct
    lowered = name.lower().removesuffix(".mp3")
    for path in SFX_DIR.glob("*.mp3"):
        if path.stem.lower() == lowered:
            return path
    raise FileNotFoundError(f"no encuentro el efecto '{name}' en {SFX_DIR}")


def mix_into(video: Path, marks: list[tuple[float, str, float]], dest: Path | None = None,
             keep_original: bool = True) -> Path:
    """Suma efectos al audio de un video en los segundos indicados.

    marks: [(segundo, nombre_del_efecto, ganancia_db), ...]
    """
    if not marks:
        return video
    dest = dest or video

    inputs: list[str] = ["-i", str(video)]
    filters: list[str] = []
    labels: list[str] = ["[0:a]"]

    for i, (at, name, gain) in enumerate(marks, start=1):
        inputs += ["-i", str(resolve(name))]
        # adelay coloca el efecto en su segundo; volume lo deja bajo la voz.
        filters.append(
            f"[{i}:a]volume={gain}dB,adelay={int(at * 1000)}|{int(at * 1000)}[s{i}]")
        labels.append(f"[s{i}]")

    # normalize=0 es CRITICO: por defecto amix divide la senal entre el numero de
    # entradas, asi que cada efecto anadido bajaba TODO el video (medido: 9
    # efectos hundian el final de -19 a -25 LUFS). Con normalize=0 cada pista
    # conserva su nivel y el limitador se encarga de los picos.
    # `duration=first` recorta al largo del video: un efecto al final no lo alarga.
    filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:"
                   f"normalize=0:dropout_transition=0,"
                   f"loudnorm=I={TARGET_LUFS}:TP=-1.0:LRA=11,"
                   f"alimiter=limit=0.97[out]")

    with tempfile.TemporaryDirectory() as tmp:
        mixed = Path(tmp) / "mixed.mp4"
        _run(["ffmpeg", "-y", "-v", "error", *inputs,
              "-filter_complex", ";".join(filters),
              "-map", "0:v:0", "-map", "[out]",
              "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", str(mixed)])
        if keep_original and dest == video:
            backup = video.with_name(video.stem + "_sin_sfx.mp4")
            if not backup.exists():
                shutil.copy2(video, backup)
        shutil.move(str(mixed), str(dest))

    print(f"  [ok] {dest.name}: {len(marks)} efecto(s)")
    return dest


# --------------------------------------------------------------------------
# Eleccion automatica
# --------------------------------------------------------------------------
# Rotan para no repetir el mismo efecto en cortes consecutivos: repetido pierde
# el golpe (regla 5 del catalogo).
TRANSICIONES = ["whoosh.mp3", "Fast Swish(Transition).mp3", "swish.mp3",
                "Whoosh(Transition).mp3", "paper swipe.mp3", "transition.mp3"]

# Pistas de texto -> familia de efecto. Se leen del titulo y del dialogo de la
# escena, que es lo unico que describe de verdad su intencion.
PISTAS: list[tuple[tuple[str, ...], str, float]] = [
    (("escrib", "mensaje", "whatsapp", "contact", "publicar", "notific"),
     "apple notification.mp3", -14),
    (("codigo", "programa", "app", "aplicacion", "computador", "teclado"),
     "keyboard.mp3", -17),
    (("dinero", "precio", "vender", "venta", "cobr", "peso"),
     "cash register.mp3", -15),
    (("listo", "ya esta", "termina", "resultado", "logr"),
     "TaDaa.mp3", -14),
    (("error", "mal", "no se hace", "prohibid", "nunca"),
     "windows error.mp3", -15),
    (("mira", "fijate", "dato", "sabias", "important"),
     "Ting.mp3", -13),
    (("agua", "gota", "grifo", "llave"), "Water Drop.mp3", -16),
    (("basura", "reciclar", "bolsa"), "pop.mp3", -15),
]


def auto_marks(story, index: int, duration: float, serio: bool = False
               ) -> list[tuple[float, str, float]]:
    """Elige efectos para una escena a partir de su texto.

    Solo se usa cuando la escena NO declara `sfx_clips`: lo declarado a mano
    siempre gana, porque quien escribe la historia conoce la intencion real de
    cada frase y esto solo ve palabras.
    """
    scene = story.scenes[index]
    marks: list[tuple[float, str, float]] = []
    ultima = index == len(story.scenes) - 1

    # 1) Transicion en el corte, salvo en la ultima escena: ahi cierra el fundido.
    if not ultima:
        marks.append((max(duration - 0.35, 0.0),
                      TRANSICIONES[index % len(TRANSICIONES)], -14.0))

    # 2) Un solo efecto de contenido, y nunca en la escena de cierre: la frase
    #    final se escucha limpia.
    if not ultima and not serio:
        texto = " ".join([
            str(scene.get("title", "")),
            str((scene.get("dialogue") or {}).get("line", "")),
        ]).lower()
        for claves, efecto, gain in PISTAS:
            if any(k in texto for k in claves):
                # A un tercio de la escena: cae en la pausa, no sobre el arranque.
                marks.append((round(duration / 3, 2), efecto, gain))
                break
    return marks


def clip_duration(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return float(r.stdout.strip() or 10.0)


def apply_story(slug: str, auto: bool = True, serio: bool = False) -> int:
    """Aplica los `sfx_clips` de cada escena; si no hay, los elige por contexto."""
    from story import Story
    story = Story.load(slug)
    total = 0
    for i, scene in enumerate(story.scenes):
        marks = [(float(m["at"]), m["file"], float(m.get("gain", DEFAULT_GAIN)))
                 for m in scene.get("sfx_clips", [])]
        if auto and story.clip_path(i).exists():
            elegidas = auto_marks(story, i, clip_duration(story.clip_path(i)), serio)
            if marks:
                elegidas = [m for m in elegidas if m[1] in TRANSICIONES]
            marks = marks + elegidas
        if not marks:
            continue
        clip = story.clip_path(i)
        if not clip.exists():
            print(f"  [skip] escena {i + 1:02d}: no hay clip todavia")
            continue
        mix_into(clip, marks)
        total += len(marks)
    print(f"\n{total} efecto(s) mezclados. Vuelve a montar con: "
          f"pipeline.py stitch {slug}")
    return 0


def apply_final(slug: str, source: Path | None = None, auto: bool = True,
                serio: bool = False) -> Path | None:
    """Crea una version con efectos del video final, SIN tocar los clips.

    Las marcas de cada escena se pasan a tiempo absoluto sumando lo que dura
    todo lo anterior. Asi conviven tres entregables: el montaje limpio, el que
    lleva fundido y este con efectos, y siempre se puede volver atras.
    """
    from story import Story
    story = Story.load(slug)

    src = source or story.final_path().with_name(
        story.final_path().stem + "_fadeout.mp4")
    if not src.exists():
        src = story.final_path()
    if not src.exists():
        print("  no hay video final que sonorizar")
        return None

    marks: list[tuple[float, str, float]] = []
    offset = 0.0
    for i, scene in enumerate(story.scenes):
        clip = story.clip_path(i)
        if not clip.exists():
            continue
        dur = clip_duration(clip)
        propias = [(float(m["at"]), m["file"], float(m.get("gain", DEFAULT_GAIN)))
                   for m in scene.get("sfx_clips", [])]
        if auto:
            elegidas = auto_marks(story, i, dur, serio)
            if propias:
                # Solo la transicion del corte; el contenido ya lo puso el guion.
                elegidas = [m for m in elegidas if m[1] in TRANSICIONES]
            propias = propias + elegidas
        marks += [(round(offset + at, 3), f, g) for at, f, g in propias]
        offset += dur

    if not marks:
        print("  ninguna escena pide efectos")
        return None

    dest = story.final_path().with_name(story.final_path().stem + "_sfx.mp4")
    shutil.copy2(src, dest)
    mix_into(dest, marks, keep_original=False)
    print(f"  version con efectos: {dest.name}  ({len(marks)} efectos)")
    return dest


def show_catalog(query: str | None = None) -> int:
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    print(data["como_usarlos"].strip())
    print()
    for cat, info in data["categorias"].items():
        if query and query.lower() not in cat.lower():
            continue
        print(f"== {cat.upper()}  ({info['cuando']})")
        print(f"   donde: {info['donde']}")
        print(f"   {', '.join(info['efectos'])}")
        print()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--catalogo", nargs="?", const="", default=None,
                    help="muestra el catalogo por funcion, opcionalmente filtrado")
    ap.add_argument("--story", default=None, help="aplica los sfx_clips de una historia")
    ap.add_argument("--final", default=None,
                    help="crea <slug>_final_sfx.mp4 sin tocar los clips")
    ap.add_argument("--no-auto", action="store_true",
                    help="solo lo declarado a mano, sin eleccion automatica")
    ap.add_argument("--serio", action="store_true",
                    help="piezas de tono serio: solo transiciones")
    ap.add_argument("--video", default=None, help="un video suelto")
    ap.add_argument("--marks", nargs="*", default=[],
                    help="marcas 'segundo:efecto.mp3:ganancia_db'")
    args = ap.parse_args()

    if args.catalogo is not None:
        return show_catalog(args.catalogo or None)
    if args.final:
        apply_final(args.final, auto=not args.no_auto, serio=args.serio)
        return 0
    if args.story:
        return apply_story(args.story, auto=not args.no_auto, serio=args.serio)
    if args.video:
        marks = []
        for m in args.marks:
            parts = m.split(":")
            marks.append((float(parts[0]), parts[1],
                          float(parts[2]) if len(parts) > 2 else DEFAULT_GAIN))
        mix_into(Path(args.video), marks)
        return 0
    ap.error("hace falta --catalogo, --story, --final o --video")


if __name__ == "__main__":
    raise SystemExit(main())
