# -*- coding: utf-8 -*-
"""Primeros planos por recorte del fotograma (Z-Image no los hace en vertical).

Capa 3 (Ejecucion) - DETERMINISTA.

Z-Image, en 576x1024, devuelve un plano medio aunque el prompt pida un primer
plano. Se recorta una ventana 360x640 (misma proporcion) alrededor de la cara
y se vuelve a llevar a 576x1024 con LANCZOS + UnsharpMask. La cara queda donde
la dejo el episodio 1 de Lucia: centro al 35 % del ancho (mas aire a la
derecha) y al 36 % del alto.

El original se guarda en frames/_sin_recorte/ la primera vez; volver a correr
el script recorta siempre desde ese original, nunca desde un recorte.

Uso:
    python execution/closeup_crop.py mi-historia --scenes 02 04
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import cv2
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
CROP_W, CROP_H = 360, 640
FACE_X, FACE_Y = 0.35, 0.357


def face_center(img) -> tuple[float, float]:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    found = []
    # Frontal primero: el de perfil da cajas mas anchas y desplaza el recorte.
    for name in ("frontalface_default", "profileface"):
        cc = cv2.CascadeClassifier(cv2.data.haarcascades + f"haarcascade_{name}.xml")
        found = [tuple(f) for f in cc.detectMultiScale(gray, 1.1, 5, minSize=(100, 100))]
        if found:
            break
    if not found:
        raise RuntimeError("no se encontro la cara")
    x, y, w, h = max(found, key=lambda f: f[2] * f[3])  # la mas grande: la de ella
    return x + w / 2, y + h / 2


def crop(src: Path, dest: Path) -> tuple[int, int]:
    img = cv2.imread(str(src))
    H, W = img.shape[:2]
    cx, cy = face_center(img)
    x0 = int(round(min(max(cx - FACE_X * CROP_W, 0), W - CROP_W)))
    y0 = int(round(min(max(cy - FACE_Y * CROP_H, 0), H - CROP_H)))
    im = Image.open(src).convert("RGB").crop((x0, y0, x0 + CROP_W, y0 + CROP_H))
    im = im.resize((W, H), Image.LANCZOS).filter(
        ImageFilter.UnsharpMask(radius=2, percent=80, threshold=2))
    im.save(dest)
    return x0, y0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("slug")
    ap.add_argument("--scenes", nargs="+", required=True)
    a = ap.parse_args()
    frames = ROOT / "stories" / a.slug / "frames"
    keep = frames / "_sin_recorte"
    keep.mkdir(exist_ok=True)
    for sid in a.scenes:
        cur, orig = frames / f"scene_{sid}.png", keep / f"scene_{sid}.png"
        if not orig.exists():
            shutil.copy2(cur, orig)
        x0, y0 = crop(orig, cur)
        print(f"  scene_{sid}: recorte {CROP_W}x{CROP_H} en ({x0}, {y0}) -> {cur.name}")


if __name__ == "__main__":
    main()
