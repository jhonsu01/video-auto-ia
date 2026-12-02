# -*- coding: utf-8 -*-
"""Marca de agua que salta a posiciones aleatorias durante todo el video.

Capa 3 (Ejecucion) - DETERMINISTA (la semilla fija las posiciones).

Una marca fija en una esquina se recorta o se tapa en segundos; una que cambia de sitio
cada pocos segundos cubre todo el cuadro sin estorbar: cada aparicion entra y sale con
un fundido y nunca cae dos veces seguidas en la misma zona.

Uso:
    python execution/watermark.py video.mp4 --text "@tu_usuario"
    python execution/watermark.py video.mp4 --text "@tu_usuario" --every 3 --opacity 0.45 --seed 7
    python execution/watermark.py video.mp4 --text "@tu_usuario" --out salida.mp4

Sale como <video>_wm.mp4 junto al original (el original no se toca).
"""
from __future__ import annotations

import argparse
import random
import subprocess
import sys
import tempfile
from pathlib import Path

FONTS = [Path(r"C:\Windows\Fonts\arialbd.ttf"), Path(r"C:\Windows\Fonts\segoeuib.ttf"),
         Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
         Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")]


def _probe(path: Path) -> tuple[int, int, float]:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height:format=duration", "-of", "default=nw=1", str(path)],
                       capture_output=True, text=True, check=True)
    v = dict(line.split("=", 1) for line in r.stdout.split())
    return int(v["width"]), int(v["height"]), float(v["duration"])


def _font() -> str:
    for f in FONTS:
        if f.exists():
            # drawtext: los dos puntos de "C:" se escapan dentro del filtro
            return f.as_posix().replace(":", r"\:")
    sys.exit("No encontre una fuente TTF; pasa una con --font")


def positions(w: int, h: int, dur: float, every: float, seed: int) -> list[tuple[float, float, float, float]]:
    """(inicio, fin, x, y) por tramo. Rejilla 3x4 de zonas, sin repetir la anterior."""
    rnd = random.Random(seed)
    zones = [(c, r) for c in range(3) for r in range(4)]
    out, t, last = [], 0.0, None
    while t < dur:
        zone = rnd.choice([z for z in zones if z != last])
        last = zone
        # margenes del 6 % para no salirse; la x/y es la esquina del texto dentro de la zona
        x = (0.06 + zone[0] * 0.30 + rnd.uniform(0, 0.08)) * w
        y = (0.06 + zone[1] * 0.22 + rnd.uniform(0, 0.06)) * h
        out.append((t, min(t + every, dur), x, y))
        t += every
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video")
    ap.add_argument("--text", required=True, help="por ejemplo @tu_usuario")
    ap.add_argument("--every", type=float, default=3.0, help="segundos en cada posicion")
    ap.add_argument("--opacity", type=float, default=0.45)
    ap.add_argument("--size", type=float, default=0.045, help="alto del texto, fraccion del ancho")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--font", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    src = Path(a.video)
    out = Path(a.out) if a.out else src.with_name(src.stem + "_wm.mp4")
    w, h, dur = _probe(src)
    font = a.font.replace(":", r"\:") if a.font else _font()
    size = max(14, int(w * a.size))
    text = a.text.replace("\\", "\\\\").replace(":", r"\:").replace("'", r"\'")
    fade = 0.4

    filters = []
    for t0, t1, x, y in positions(w, h, dur, a.every, a.seed):
        # alpha con fundido de entrada y salida dentro del tramo
        alpha = (f"{a.opacity}*min(1\\,min((t-{t0:.3f})/{fade}\\,({t1:.3f}-t)/{fade}))")
        filters.append(
            f"drawtext=fontfile='{font}':text='{text}':fontsize={size}:fontcolor=white:"
            f"alpha='{alpha}':shadowcolor=black@0.6:shadowx=2:shadowy=2:"
            f"x={x:.0f}:y={y:.0f}:enable='between(t\\,{t0:.3f}\\,{t1:.3f})'")
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write("[0:v]" + ",".join(filters) + "[v]")
        script = f.name
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-filter_complex_script", script,
                        "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                        "-pix_fmt", "yuv420p", "-c:a", "copy", str(out)])
    Path(script).unlink(missing_ok=True)
    if r.returncode:
        return r.returncode
    print(f"[ok] {out}  ({len(filters)} posiciones, cada {a.every}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
