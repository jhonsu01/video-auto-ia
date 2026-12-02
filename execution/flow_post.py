# -*- coding: utf-8 -*-
"""Posproduccion de los clips generados en Google Flow (Omni 1.2 Flash).

Capa 3 (Ejecucion) - DETERMINISTA. Ver directives/video_flow_omni.md.

Subcomandos:
    trim   <slug> <escena> <segundos>   recorta un clip SIN romper el montaje
    finish <slug>                       monta, normaliza a -15,5 LUFS y busca fotogramas congelados

POR QUE EXISTE
--------------
- Los clips de Flow vienen en H.264 High, 24 fps, base de tiempo 1/90000 y AAC 48 kHz.
  `pipeline.py finish` los une SIN recodificar: si un clip recortado queda con otra base de tiempo
  (ffmpeg pone 1/12288 por defecto) esa escena sale CONGELADA entera en el final. Paso en
  mi-historia 05 y lo vio el usuario. `trim` recodifica siempre con los mismos parametros.
- El audio de Flow sale a unos -22 LUFS: hay que normalizar el final a -15,5 (loudnorm en 2 pasadas).
- `freezedetect` tras cada montaje detecta el problema anterior antes de entregar.

Uso:
    python execution/flow_post.py trim mi-historia 05 4.12
    python execution/flow_post.py finish mi-historia
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET_LUFS = -15.5


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def _dur(path: Path) -> float:
    r = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)])
    return float(r.stdout.strip() or 0)


def trim(slug: str, scene: str, seconds: float, fade: float = 0.2) -> Path:
    clips = ROOT / "stories" / slug / "clips"
    src = clips / f"scene_{scene}.mp4"
    keep = clips / "_sin_recorte" / f"scene_{scene}.mp4"
    keep.parent.mkdir(exist_ok=True)
    if not keep.exists():                      # el original se guarda una sola vez
        shutil.copy2(src, keep)
    st = max(0.0, seconds - fade)
    r = _run(["ffmpeg", "-v", "error", "-y", "-i", str(keep), "-t", f"{seconds:.3f}",
              "-af", f"afade=t=out:st={st:.3f}:d={fade}",
              "-c:v", "libx264", "-profile:v", "high", "-crf", "16", "-preset", "medium",
              "-pix_fmt", "yuv420p", "-r", "24", "-video_track_timescale", "90000",
              "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(src)])
    if r.returncode:
        sys.exit(f"ffmpeg fallo:\n{r.stderr}")
    print(f"[ok] {src.name} recortado a {_dur(src):.2f} s (original en {keep.relative_to(ROOT)})")
    return src


def _loudnorm(src: Path, dst: Path) -> None:
    probe = _run(["ffmpeg", "-hide_banner", "-i", str(src), "-af",
                  f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"])
    m = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", probe.stderr, re.S).group(0))
    af = (f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
          f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
          f":offset={m['target_offset']}:linear=true")
    r = _run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-c:v", "copy", "-af", af,
              "-ar", "48000", "-c:a", "aac", "-b:a", "192k", str(dst)])
    if r.returncode:
        sys.exit(f"loudnorm fallo:\n{r.stderr}")


def _lufs(path: Path) -> str:
    r = _run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "ebur128", "-f", "null", "-"])
    found = re.findall(r"^\s+I:\s+(-?[\d.]+) LUFS", r.stderr, re.M)
    return found[-1] if found else "?"


def _freezes(path: Path) -> list[str]:
    r = _run(["ffmpeg", "-hide_banner", "-i", str(path), "-vf", "freezedetect=n=0.001:d=0.5",
              "-map", "0:v", "-f", "null", "-"])
    return re.findall(r"freeze_start: ([\d.]+)", r.stderr)


def finish(slug: str) -> int:
    clips = sorted((ROOT / "stories" / slug / "clips").glob("scene_*.mp4"))
    bad = []
    for c in clips:                             # base de tiempo distinta = escena congelada en el final
        r = _run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                  "stream=time_base,r_frame_rate", "-of", "csv=p=0", str(c)])
        if r.stdout.strip() != "24/1,1/90000":
            bad.append(f"{c.name}: {r.stdout.strip()}")
    if bad:
        sys.exit("Clips con formato distinto a Flow (usar `flow_post.py trim`):\n  " + "\n  ".join(bad))
    r = subprocess.run([sys.executable, str(ROOT / "execution" / "pipeline.py"), "finish", slug, "--no-sfx",
                        "--no-loudnorm"])  # la normalizacion la hace este script
    if r.returncode:
        sys.exit("pipeline.py finish fallo")
    final = ROOT / "stories" / slug / "final"
    raw = final / "_sin_normalizar"
    raw.mkdir(exist_ok=True)
    problemas = 0
    for f in sorted(final.glob(f"{slug}_final*.mp4")):
        if f.stem.endswith("_wm"):              # copias con marca de agua: ya salen de un final normalizado
            continue
        shutil.move(str(f), raw / f.name)
        _loudnorm(raw / f.name, f)
        fr = _freezes(f)
        problemas += bool(fr)
        print(f"[ok] {f.name}: {_dur(f):.1f} s, {_lufs(f)} LUFS, congelados: {fr or 'ninguno'}")
    return 1 if problemas else 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("trim")
    t.add_argument("slug")
    t.add_argument("scene")
    t.add_argument("seconds", type=float)
    f = sub.add_parser("finish")
    f.add_argument("slug")
    a = ap.parse_args()
    if a.cmd == "trim":
        trim(a.slug, a.scene, a.seconds)
    else:
        sys.exit(finish(a.slug))


if __name__ == "__main__":
    main()
