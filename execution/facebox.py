# -*- coding: utf-8 -*-
"""Caja de la cara mas grande de un fotograma BGR: (x, y, w, h) o None.

Usa el Haar de OpenCV 4 si existe. OpenCV 5 (el de los entornos de ComfyUI) ya no trae
CascadeClassifier: entonces usa el detector YOLO de caras del refinado de boca
(models/ultralytics/bbox/face_yolov8m.pt), en CPU. La caja YOLO es algo mas alta que la de
Haar (incluye frente y barbilla); los recortes que dependen de ella usan proporciones, asi
que el efecto es pequeno.
"""
from __future__ import annotations

from functools import lru_cache

import cv2

import os
YOLO_FACE = os.environ.get("YOLO_FACE", "models/ultralytics/bbox/face_yolov8m.pt")


@lru_cache(maxsize=1)
def _yolo():
    from ultralytics import YOLO
    return YOLO(YOLO_FACE)


def face_box(img, min_size: int = 80):
    if hasattr(cv2, "CascadeClassifier"):
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        for name in ("frontalface_default", "profileface"):
            cc = cv2.CascadeClassifier(cv2.data.haarcascades + f"haarcascade_{name}.xml")
            found = cc.detectMultiScale(gray, 1.1, 5, minSize=(min_size, min_size))
            if len(found):
                return tuple(int(v) for v in max(found, key=lambda f: f[2] * f[3]))
        return None
    r = _yolo().predict(img, device="cpu", conf=0.35, verbose=False)[0]
    boxes = [b for b in r.boxes.xyxy.tolist() if b[2] - b[0] >= min_size * 0.6]
    if not boxes:
        return None
    x0, y0, x1, y1 = max(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
    return int(x0), int(y0), int(x1 - x0), int(y1 - y0)
