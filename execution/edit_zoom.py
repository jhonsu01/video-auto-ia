# -*- coding: utf-8 -*-
"""Acercamiento como EFECTO DE EDICION sobre un clip ya bueno (sin regenerar).

Capa 3 (Ejecucion) - DETERMINISTA.

Regla del usuario (2026-09-27): el podcast de Lucia va con UNA sola camara de
lejos; los primeros planos generados "se ven fatal". Para dar ritmo se acerca en
edicion: se recorta y amplia la toma que ya se ve bien.

Cada escena puede llevar en story.json:
    "edit_zoom": {"push": [1.0, 1.10]}                       empuje lento en toda la escena
    "edit_zoom": {"punch": {"from_words": "Y tu no naciste", "zoom": 1.25}}
                                                            golpe de zoom al empezar esa frase
    (se pueden combinar: el empuje sigue despues del golpe)
    "trim_to": 6.9   (en la escena, no en edit_zoom) corta el clip en ese segundo con un
                     fundido de audio de 0,2 s: silencio demasiado largo o habla inventada
                     despues de la frase

El momento del golpe sale de Whisper (qa_audio.transcribe): la primera palabra
de `from_words` en el audio del clip. El centro del zoom es FIJO (mediana de la
cara en el clip, con la cara al 40 % del alto del recorte): parece un movimiento
de camara, no un seguimiento que baila con la cabeza. El escalado es subpixel
(warpAffine + Lanczos) para que el empuje lento no tiemble.

El clip sin zoom se guarda en clips/_sin_zoom/ la primera vez y SIEMPRE se parte
de ahi (idempotente).

Uso:
    python execution/edit_zoom.py mi-historia              todas las escenas con edit_zoom
    python execution/edit_zoom.py mi-historia --scenes 02
    python execution/edit_zoom.py mi-historia --dry-run    solo imprime los tiempos
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import qa_audio  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FPS = 24
FACE_Y = 0.40      # altura de la cara dentro del recorte
LEAD = 0.04        # el golpe entra un pelin antes de la palabra


def read_frames(path: Path) -> list:
    cap, out = cv2.VideoCapture(str(path)), []
    while True:
        ok, f = cap.read()
        if not ok:
            return out
        out.append(f)


def face_anchor(frames: list) -> tuple[float, float, float]:
    """Centro mediano de la cara y su alto, sobre un fotograma de cada 6."""
    if not hasattr(cv2, "CascadeClassifier"):  # OpenCV 5: detector YOLO
        from facebox import face_box as _fb
        pts = [(x + w / 2, y + h / 2, h) for x, y, w, h in
               (b for b in (_fb(f) for f in frames[::6]) if b)]
        if not pts:
            H, W = frames[0].shape[:2]
            return W / 2, H * 0.35, H * 0.2
        a = np.median(np.array(pts), axis=0)
        return float(a[0]), float(a[1]), float(a[2])
    cc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    pts = []
    for f in frames[::6]:
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        found = cc.detectMultiScale(g, 1.1, 5, minSize=(80, 80))
        if len(found):
            x, y, w, h = max(found, key=lambda b: b[2] * b[3])
            pts.append((x + w / 2, y + h / 2, h))
    if not pts:
        H, W = frames[0].shape[:2]
        return W / 2, H * 0.35, H * 0.2
    a = np.median(np.array(pts), axis=0)
    return float(a[0]), float(a[1]), float(a[2])


def phrase_time(clip: Path, words: str) -> float:
    """Segundo en que empieza `words` en el audio del clip (Whisper)."""
    target = qa_audio.normalize(words)[:3]
    heard = qa_audio.transcribe(clip)
    toks = [w["w"] for w in heard]
    for i in range(len(toks) - len(target) + 1):
        if toks[i:i + len(target)] == target:
            return max(0.0, heard[i]["start"] - LEAD)
    # Whisper a veces parte o junta palabras: se busca solo la primera
    for i, t in enumerate(toks):
        if t == target[0] and i > 0:
            return max(0.0, heard[i]["start"] - LEAD)
    raise RuntimeError(f"{clip.name}: no se oye '{words}' (Whisper: {' '.join(toks)})")


def zoom_curve(n: int, spec: dict, punch_t: float | None) -> np.ndarray:
    t = np.arange(n) / FPS
    dur = max(t[-1], 1e-6)
    z = np.ones(n)
    if "push" in spec:
        a, b = spec["push"]
        s = t / dur
        ease = s * s * (3 - 2 * s)          # arranca y termina suave
        z = a + (b - a) * ease
    if punch_t is not None:
        k = spec["punch"]["zoom"]
        after = t >= punch_t
        z = np.where(after, z * k, z)
    return z


def render(src: Path, dest: Path, z: np.ndarray, frames: list, fade: bool = False) -> None:
    H, W = frames[0].shape[:2]
    fx, fy, fh = face_anchor(frames)
    silent = dest.with_name(dest.stem + "_mudo.mp4")
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                            "-crf", "16", "-pix_fmt", "yuv420p", str(silent)],
                           stdin=subprocess.PIPE)
    for f, k in zip(frames, z):
        cw, ch = W / k, H / k
        # la cara al FACE_Y del recorte, sin salirse del cuadro
        x0 = min(max(fx - cw / 2, 0.0), W - cw)
        y0 = min(max(fy - FACE_Y * ch, 0.0), H - ch)
        M = np.array([[k, 0, -x0 * k], [0, k, -y0 * k]], np.float32)
        out = cv2.warpAffine(f, M, (W, H), flags=cv2.INTER_LANCZOS4,
                             borderMode=cv2.BORDER_REFLECT)
        if k > 1.03:                          # devolver algo de nitidez al ampliar
            amount = min(0.6, (k - 1.0) * 2.2)
            blur = cv2.GaussianBlur(out, (0, 0), 1.2)
            out = cv2.addWeighted(out, 1 + amount, blur, -amount, 0)
        enc.stdin.write(out.tobytes())
    enc.stdin.close()
    enc.wait()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-i", str(src),
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    *(["-af", f"afade=t=out:st={len(frames) / FPS - 0.2:.3f}:d=0.2"] if fade else []),
                    "-t", f"{len(frames) / FPS:.6f}", str(dest)], check=True)
    silent.unlink(missing_ok=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("slug")
    ap.add_argument("--scenes", nargs="*")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    sdir = ROOT / "stories" / a.slug
    story = json.loads((sdir / "story.json").read_text(encoding="utf-8"))
    keep = sdir / "clips" / "_sin_zoom"
    for sc in story["scenes"]:
        spec = sc.get("edit_zoom")
        if not spec or (a.scenes and sc["id"] not in a.scenes):
            continue
        cur = sdir / "clips" / f"scene_{sc['id']}.mp4"
        orig = keep / cur.name
        src = orig if orig.exists() else cur
        punch_t = (float(spec["punch"]["at"]) if "punch" in spec and "at" in spec["punch"]
                   else phrase_time(src, spec["punch"]["from_words"]) if "punch" in spec else None)
        frames = read_frames(src)
        # "trim_to": corta el final (silencio largo o habla inventada tras la frase)
        cut = int(round(sc["trim_to"] * FPS)) if sc.get("trim_to") else len(frames)
        trimmed = cut < len(frames)
        frames = frames[:cut]
        z = zoom_curve(len(frames), spec, punch_t)
        desc = (f"empuje {spec['push'][0]}->{spec['push'][1]}" if "push" in spec else "")
        if punch_t is not None:
            desc += f"{'  ' if desc else ''}golpe x{spec['punch']['zoom']} en {punch_t:.2f}s " \
                    f"('{spec['punch']['from_words']}')"
        print(f"  scene_{sc['id']}: {desc}  (zoom final {z[-1]:.2f})"
              + (f"  recorte a {len(frames) / FPS:.2f}s" if trimmed else ""))
        if a.dry_run:
            continue
        keep.mkdir(exist_ok=True)
        if not orig.exists():
            shutil.copy2(cur, orig)
        render(orig, cur, z, frames, fade=trimmed)


if __name__ == "__main__":
    main()
