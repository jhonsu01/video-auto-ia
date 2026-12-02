"""Une los clips de una historia en el video largo final.

Capa 3 - DETERMINISTA. Se hace con ffmpeg y no dentro de ComfyUI: unir y
mezclar audio es trabajo de un multiplexor, no de una GPU, y asi el paso
final cuesta segundos en vez de ocupar la VRAM que necesita LTX-2.5.

Modos:
  cut       concatenacion sin recodificar (rapido, sin perdida)
  crossfade fundido encadenado de video y audio (recodifica)
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from story import Story

FFMPEG = "ffmpeg"
FFPROBE = "ffprobe"


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(json.loads(out.stdout)["format"]["duration"])


def has_audio(path: Path) -> bool:
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-select_streams", "a", "-show_entries",
         "stream=index", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    return bool(json.loads(out.stdout).get("streams"))


def _run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"ffmpeg fallo ({result.returncode}):\n{result.stderr[-3000:]}"
        )


def concat_cut(clips: list[Path], out: Path) -> Path:
    """Concatenacion directa. Requiere clips con el mismo codec y formato."""
    listing = out.parent / "_concat.txt"
    listing.parent.mkdir(parents=True, exist_ok=True)
    listing.write_text(
        "".join(f"file '{c.resolve().as_posix()}'\n" for c in clips), encoding="utf-8"
    )
    _run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
          "-c", "copy", "-movflags", "+faststart", str(out)])
    listing.unlink(missing_ok=True)
    return out


def concat_crossfade(clips: list[Path], out: Path, duration: float = 0.5,
                     fps: int = 24) -> Path:
    """Fundido encadenado entre clips consecutivos, video y audio."""
    if len(clips) == 1:
        return concat_cut(clips, out)

    durations = [probe_duration(c) for c in clips]
    audio = all(has_audio(c) for c in clips)

    cmd: list[str] = [FFMPEG, "-y"]
    for clip in clips:
        cmd += ["-i", str(clip)]

    filters: list[str] = []
    for i in range(len(clips)):
        filters.append(f"[{i}:v]fps={fps},format=yuv420p,settb=AVTB[v{i}]")

    # offset acumulado: cada fundido solapa `duration` segundos
    prev_v = "v0"
    offset = durations[0] - duration
    for i in range(1, len(clips)):
        label = f"vx{i}"
        filters.append(
            f"[{prev_v}][v{i}]xfade=transition=fade:duration={duration}:"
            f"offset={offset:.3f}[{label}]"
        )
        prev_v = label
        offset += durations[i] - duration

    maps = ["-map", f"[{prev_v}]"]
    if audio:
        prev_a = "0:a"
        for i in range(1, len(clips)):
            label = f"ax{i}"
            filters.append(
                f"[{prev_a}][{i}:a]acrossfade=d={duration}:c1=tri:c2=tri[{label}]"
            )
            prev_a = label
        maps += ["-map", f"[{prev_a}]"]

    cmd += ["-filter_complex", ";".join(filters), *maps,
            "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p"]
    if audio:
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    cmd += ["-movflags", "+faststart", str(out)]
    _run(cmd)
    return out


def stitch(story: Story, mode: str | None = None, crossfade: float = 0.5) -> Path:
    clips = [story.clip_path(i) for i in range(len(story.scenes))]
    missing = [c.name for c in clips if not c.exists()]
    if missing:
        raise FileNotFoundError("Faltan clips: " + ", ".join(missing))

    out = story.final_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    mode = mode or story.data.get("transition", "cut")

    print(f"\n== Ensamblando {len(clips)} clips (modo: {mode}) ==")
    if mode == "crossfade":
        concat_crossfade(clips, out, duration=crossfade, fps=story.fps)
    else:
        try:
            concat_cut(clips, out)
        except RuntimeError:
            print("  [aviso] concat directo fallo; recodificando con fundido minimo")
            concat_crossfade(clips, out, duration=0.05, fps=story.fps)

    print(f"  [ok] {out}  ({probe_duration(out):.1f}s)")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Une los clips de una historia")
    ap.add_argument("slug")
    ap.add_argument("--mode", choices=["cut", "crossfade"], default=None)
    ap.add_argument("--crossfade", type=float, default=0.5,
                    help="duracion del fundido en segundos")
    args = ap.parse_args()
    stitch(Story.load(args.slug), mode=args.mode, crossfade=args.crossfade)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
