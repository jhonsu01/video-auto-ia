"""Compone el Avatar Sheet: una lamina PNG de referencia del personaje.

Capa 3 - DETERMINISTA. No genera imagenes: toma las que produjo
`gen_character.py` y las maqueta junto a los datos de `character.json`.

Layout replicado del ejemplo de referencia del proyecto (Imagen1.png).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Iterable, Sequence

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from character import Character

W, H = 1600, 2400
MARGIN = 26
GAP = 14

BG = (10, 9, 8)
PANEL_BG = (20, 18, 16)
BORDER = (122, 92, 48)
GOLD = (201, 162, 39)
GOLD_SOFT = (214, 183, 106)
TEXT = (232, 228, 220)
DIM = (150, 143, 132)

FONT_DIRS = [Path(r"C:\Windows\Fonts"), Path("/usr/share/fonts")]
_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def _font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    candidates = {
        "display": ["bahnschrift.ttf", "arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf"],
        "bold": ["arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf"],
        "regular": ["arial.ttf", "segoeui.ttf", "DejaVuSans.ttf"],
    }[kind]
    for name in candidates:
        for d in FONT_DIRS:
            path = d / name
            if path.exists():
                font = ImageFont.truetype(str(path), size)
                _FONT_CACHE[key] = font
                return font
    font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


# --------------------------------------------------------------------------
# Primitivas de dibujo
# --------------------------------------------------------------------------
def panel(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int],
          title: str | None = None, title_size: int = 26) -> int:
    """Dibuja el marco de un panel. Devuelve la Y donde empieza el contenido."""
    x0, y0, x1, y1 = box
    draw.rectangle(box, fill=PANEL_BG, outline=BORDER, width=2)
    y = y0 + 16
    if title:
        draw.text((x0 + 18, y), title.upper(), font=_font("display", title_size), fill=GOLD)
        y += title_size + 12
    return y


def kv(draw: ImageDraw.ImageDraw, x: int, y: int, label: str, value: str,
       width: int, size: int = 17, label_color=GOLD_SOFT) -> int:
    """Escribe 'LABEL: valor' con ajuste de linea. Devuelve la nueva Y."""
    fl, fr = _font("bold", size), _font("regular", size)
    label_txt = f"{label.upper()}: "
    draw.text((x, y), label_txt, font=fl, fill=label_color)
    offset = draw.textlength(label_txt, font=fl)
    lines = _wrap(draw, value, fr, width - offset, width)
    if not lines:
        return y + size + 8
    draw.text((x + offset, y), lines[0], font=fr, fill=TEXT)
    y += size + 6
    for line in lines[1:]:
        draw.text((x + 12, y), line, font=fr, fill=TEXT)
        y += size + 6
    return y + 4


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, first_width: float,
          width: float) -> list[str]:
    """Parte `text` en lineas; la primera puede ser mas corta."""
    words, lines, current, limit = str(text).split(), [], "", first_width
    for word in words:
        probe = f"{current} {word}".strip()
        if draw.textlength(probe, font=font) <= limit or not current:
            current = probe
        else:
            lines.append(current)
            current, limit = word, width
    if current:
        lines.append(current)
    return lines


def paragraph(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, width: int,
              size: int = 17, color=TEXT, leading: int = 7,
              max_y: int | None = None) -> int:
    """Escribe un parrafo. Con `max_y` recorta y cierra con puntos suspensivos."""
    font = _font("regular", size)
    lines = _wrap(draw, text, font, width, width)
    for i, line in enumerate(lines):
        if max_y is not None and y + size > max_y:
            draw.text((x, y - size - leading), lines[i - 1][:-1] + "..." if i else "...",
                      font=font, fill=color)
            break
        draw.text((x, y), line, font=font, fill=color)
        y += size + leading
    return y


def bullets(draw: ImageDraw.ImageDraw, x: int, y: int, items: Iterable[str],
            width: int, size: int = 17) -> int:
    font = _font("regular", size)
    for item in items:
        draw.ellipse((x + 2, y + size // 2 - 2, x + 7, y + size // 2 + 3), fill=GOLD)
        for i, line in enumerate(_wrap(draw, item, font, width - 18, width - 18)):
            draw.text((x + 18, y), line, font=font, fill=TEXT)
            y += size + 6
        y += 5
    return y


def caption(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], text: str,
            size: int = 14) -> None:
    x0, y0, x1, y1 = box
    font = _font("bold", size)
    tw = draw.textlength(text.upper(), font=font)
    draw.rectangle((x0, y1 - size - 10, x1, y1), fill=(0, 0, 0))
    draw.text(((x0 + x1 - tw) / 2, y1 - size - 6), text.upper(), font=font, fill=GOLD_SOFT)


def place(canvas: Image.Image, img: Image.Image | None,
          box: tuple[int, int, int, int], anchor: str = "center",
          label: str | None = None) -> None:
    """Encaja `img` en `box` recortando por el centro (estilo object-fit: cover)."""
    x0, y0, x1, y1 = box
    bw, bh = max(1, x1 - x0), max(1, y1 - y0)
    draw = ImageDraw.Draw(canvas)
    if img is None:
        draw.rectangle(box, fill=(28, 25, 22), outline=(60, 50, 40), width=1)
        f = _font("regular", 15)
        draw.text((x0 + 10, y0 + bh // 2 - 8), "(sin imagen)", font=f, fill=DIM)
        return

    scale = max(bw / img.width, bh / img.height)
    new = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))),
                     Image.LANCZOS)
    if anchor == "top":
        top = 0
    elif anchor == "bottom":
        top = new.height - bh
    else:
        top = (new.height - bh) // 2
    left = (new.width - bw) // 2
    canvas.paste(new.crop((left, top, left + bw, top + bh)), (x0, y0))
    draw.rectangle(box, outline=(70, 58, 44), width=1)
    if label:
        caption(draw, box, label)


def swatches(draw: ImageDraw.ImageDraw, x: int, y: int, colors: Sequence[str],
             size: int = 34, gap: int = 8, per_row: int = 6) -> int:
    for i, hexcolor in enumerate(colors):
        col, row = i % per_row, i // per_row
        cx = x + col * (size + gap)
        cy = y + row * (size + gap)
        try:
            fill = tuple(int(str(hexcolor).lstrip("#")[j:j + 2], 16) for j in (0, 2, 4))
        except ValueError:
            fill = (80, 80, 80)
        draw.ellipse((cx, cy, cx + size, cy + size), fill=fill, outline=(0, 0, 0))
    rows = (len(colors) + per_row - 1) // per_row
    return y + rows * (size + gap)


# --------------------------------------------------------------------------
# Recortes faciales
# --------------------------------------------------------------------------
# Regiones expresadas en fracciones del rectangulo DEL ROSTRO detectado,
# no del encuadre completo: asi funcionan con cualquier plano.
FACE_CROPS = {
    "face":  (-0.28, -0.42, 1.28, 1.30),
    "eyes":  (-0.06, 0.18, 1.06, 0.50),
    "eye":   (0.50, 0.22, 1.00, 0.46),
    "nose":  (0.22, 0.40, 0.78, 0.72),
    "lips":  (0.16, 0.62, 0.84, 0.92),
}

# Si no hay deteccion, se asume un retrato "head and shoulders" y se estima
# el rostro en el tercio superior-central del encuadre.
_FALLBACK_FACE = (0.30, 0.12, 0.40, 0.34)  # x, y, w, h en fracciones


def detect_face(img: Image.Image) -> tuple[int, int, int, int] | None:
    """Rectangulo del rostro (x, y, w, h). None si no se detecta."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return None
    try:
        gray = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2GRAY)
        cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5,
                                         minSize=(60, 60))
        if len(faces) == 0:
            return None
        # El rostro mas grande: el sujeto principal.
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        return int(x), int(y), int(w), int(h)
    except Exception:  # noqa: BLE001
        return None


def face_box(img: Image.Image) -> tuple[int, int, int, int]:
    detected = detect_face(img)
    if detected:
        return detected
    fx, fy, fw, fh = _FALLBACK_FACE
    return (round(img.width * fx), round(img.height * fy),
            round(img.width * fw), round(img.height * fh))


def crop_feature(portrait: Image.Image | None, feature: str,
                 box: tuple[int, int, int, int] | None = None) -> Image.Image | None:
    """Recorta un rasgo relativo al rostro detectado en `portrait`."""
    if portrait is None:
        return None
    fx, fy, fw, fh = box or face_box(portrait)
    left, top, right, bottom = FACE_CROPS[feature]
    crop = (
        max(0, round(fx + fw * left)),
        max(0, round(fy + fh * top)),
        min(portrait.width, round(fx + fw * right)),
        min(portrait.height, round(fy + fh * bottom)),
    )
    if crop[2] <= crop[0] or crop[3] <= crop[1]:
        return None
    return portrait.crop(crop)


def _load(shots: Path, name: str) -> Image.Image | None:
    path = shots / f"{name}.png"
    if not path.exists():
        return None
    try:
        return Image.open(path).convert("RGB")
    except OSError:
        return None


def silhouette(size: tuple[int, int], body: Image.Image | None,
               shape: str = "hourglass") -> Image.Image:
    """Silueta esquematica con canon de 8 cabezas.

    Se dibuja en vez de extraerse de la foto: sobre fondo oscuro y con ropa
    negra ningun umbral separa figura de fondo de forma fiable.
    """
    w, h = size
    canvas = Image.new("RGB", (w, h), (16, 14, 12))
    draw = ImageDraw.Draw(canvas)
    gold = (198, 158, 92)

    pad = h * 0.03
    top, bottom = pad, h - pad
    span = bottom - top
    head = span / 8.0            # una cabeza = 1/8 de la altura total
    cx = w / 2.0
    unit = head * 0.62           # media anchura de la cabeza

    def y(heads: float) -> float:
        return top + head * heads

    # cabeza
    draw.ellipse((cx - unit, y(0), cx + unit, y(1)), fill=gold)
    # cuello
    draw.rectangle((cx - unit * 0.34, y(0.92), cx + unit * 0.34, y(1.25)), fill=gold)
    # torso: la proporcion hombro/cintura/cadera cambia con la complexion
    sh, wa, hi = {
        "hourglass": (1.55, 0.98, 1.42),   # hombros y caderas anchas
        "straight":  (1.70, 1.30, 1.30),   # torso recto, tipico masculino
        "round":     (1.55, 1.55, 1.55),   # complexion ancha uniforme
        "slight":    (1.25, 0.90, 1.05),   # menudo, infantil o delgado
    }.get(shape, (1.55, 0.98, 1.42))
    draw.polygon([
        (cx - unit * sh, y(1.30)), (cx + unit * sh, y(1.30)),
        (cx + unit * (sh - 0.2), y(2.35)), (cx + unit * wa, y(3.30)),
        (cx + unit * hi, y(4.10)), (cx - unit * hi, y(4.10)),
        (cx - unit * wa, y(3.30)), (cx - unit * (sh - 0.2), y(2.35)),
    ], fill=gold)
    # brazos
    for side in (-1, 1):
        draw.polygon([
            (cx + side * unit * 1.50, y(1.40)),
            (cx + side * unit * 1.95, y(1.55)),
            (cx + side * unit * 1.70, y(3.70)),
            (cx + side * unit * 1.28, y(3.60)),
        ], fill=gold)
    # piernas
    for side in (-1, 1):
        draw.polygon([
            (cx + side * unit * 0.10, y(4.05)),
            (cx + side * unit * 1.40, y(4.05)),
            (cx + side * unit * 1.02, y(6.10)),
            (cx + side * unit * 0.72, y(7.92)),
            (cx + side * unit * 0.16, y(7.92)),
            (cx + side * unit * 0.30, y(6.10)),
        ], fill=gold)
    return canvas


# --------------------------------------------------------------------------
# Lamina
# --------------------------------------------------------------------------
def build(char: Character, out_path: Path | None = None) -> Path:
    shots = char.dir / "shots"
    d = char.data
    # Las expresiones propias del personaje piden una fila mas: la lamina crece
    # en vez de encoger las seis basicas hasta que no se lean.
    extras = d.get("extra_expressions") or []
    extra_row_h = 320 if extras else 0
    h = H + (extra_row_h + GAP if extras else 0)
    canvas = Image.new("RGB", (W, h), BG)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((6, 6, W - 7, h - 7), outline=BORDER, width=3)

    face = _load(shots, "face_front")
    inner_w = W - 2 * MARGIN

    # ---- Cabecera ------------------------------------------------------
    y = MARGIN + 6
    draw.text((MARGIN + 8, y), "AVATAR SHEET", font=_font("display", 62), fill=GOLD)
    draw.text((MARGIN + 12, y + 66), "REFERENCIA DE PERSONAJE",
              font=_font("regular", 20), fill=DIM)
    top = y + 104

    # ---- Fila 1: hero | informacion general | paleta --------------------
    row1_h = 640
    col_a = (MARGIN, top, MARGIN + 600, top + row1_h)
    col_b = (col_a[2] + GAP, top, col_a[2] + GAP + 470, top + row1_h)
    col_c = (col_b[2] + GAP, top, W - MARGIN, top + row1_h)

    place(canvas, _load(shots, "hero"), col_a, anchor="top")

    cy = panel(draw, col_b, "Informacion general")
    ident = d.get("identity", {})
    tx, tw = col_b[0] + 18, col_b[2] - col_b[0] - 36
    cy = kv(draw, tx, cy, "Nombre", d.get("name", "-"), tw)
    cy = kv(draw, tx, cy, "Edad aparente", ident.get("apparent_age", "-"), tw)
    cy = kv(draw, tx, cy, "Origen", ident.get("ethnicity", "-"), tw)
    cy = kv(draw, tx, cy, "Personalidad", ident.get("personality", "-"), tw)
    cy = kv(draw, tx, cy, "Estilo", ident.get("style_tag", "-"), tw)
    cy = kv(draw, tx, cy, "Ocupacion", ident.get("occupation", "-"), tw)
    cy = kv(draw, tx, cy, "Semilla", str(d.get("seed", 42)), tw)

    cy = panel(draw, col_c, "Paleta de colores")
    palette = d.get("palette", {})
    px, py = col_c[0] + 18, cy
    for group, label in (("skin", "Piel"), ("lips", "Labios"), ("eyes", "Ojos"),
                         ("hair", "Cabello"), ("clothes", "Ropa"),
                         ("accessories", "Accesorios")):
        colors = palette.get(group) or []
        if not colors:
            continue
        draw.text((px, py), label.upper(), font=_font("bold", 16), fill=GOLD_SOFT)
        py = swatches(draw, px, py + 22, colors, size=32, gap=7, per_row=6) + 14

    # ---- Fila 2: rasgos faciales ---------------------------------------
    top = col_a[3] + GAP
    row2_h = 470
    box = (MARGIN, top, W - MARGIN, top + row2_h)
    cy = panel(draw, box, "Rasgos faciales")
    fbox = face_box(face) if face else None
    place(canvas, crop_feature(face, "face", fbox) or face,
          (MARGIN + 18, cy, MARGIN + 18 + 330, top + row2_h - 18))

    fx = MARGIN + 18 + 330 + 24
    fy = cy
    fw = 330
    face_d = d.get("face", {})
    for label, key in (("Cejas", "eyebrows"), ("Ojos", "eyes"), ("Nariz", "nose"),
                       ("Labios", "lips"), ("Rostro", "face_shape")):
        fy = kv(draw, fx, fy, label, face_d.get(key, "-"), fw, size=17)

    crop_x = fx + fw + 30
    crop_w = W - MARGIN - 18 - crop_x
    crop_h = (top + row2_h - 18 - cy - 3 * 8) // 4
    for i, feature in enumerate(("eyes", "eye", "nose", "lips")):
        cbox = (crop_x, cy + i * (crop_h + 8), crop_x + crop_w, cy + i * (crop_h + 8) + crop_h)
        place(canvas, crop_feature(face, feature, fbox), cbox)

    # ---- Fila 3: cabello | accesorios | tono de piel ---------------------
    top = box[3] + GAP
    row3_h = 330
    a = (MARGIN, top, MARGIN + 520, top + row3_h)
    b = (a[2] + GAP, top, a[2] + GAP + 520, top + row3_h)
    c = (b[2] + GAP, top, W - MARGIN, top + row3_h)

    cy = panel(draw, a, "Cabello")
    hair = d.get("hair", {})
    hx, hw = a[0] + 18, 250
    hy = cy
    for label, key in (("Color", "color"), ("Textura", "texture"), ("Peinado", "style")):
        hy = kv(draw, hx, hy, label, hair.get(key, "-"), hw, size=16)
    place(canvas, _load(shots, "hair_back"), (a[0] + 290, cy, a[2] - 18, a[3] - 18))

    cy = panel(draw, b, "Accesorios")
    ax, aw = b[0] + 18, 250
    ay = cy
    ay = bullets(draw, ax, ay, d.get("signature_details", []), aw, size=16)
    place(canvas, _load(shots, "hero"), (b[0] + 290, cy, b[2] - 18, b[3] - 18),
          anchor="center")

    cy = panel(draw, c, "Tono de piel")
    skin = d.get("skin", {})
    sx, sw = c[0] + 18, 230
    sy = cy
    for label, key in (("Tono", "tone"), ("Subtono", "undertone"), ("Textura", "texture")):
        sy = kv(draw, sx, sy, label, skin.get(key, "-"), sw, size=16)
    strip = d.get("palette", {}).get("skin", [])[:5]
    if strip:
        bw = sw // max(1, len(strip))
        for i, hexcolor in enumerate(strip):
            try:
                fill = tuple(int(str(hexcolor).lstrip("#")[j:j + 2], 16) for j in (0, 2, 4))
            except ValueError:
                fill = (80, 80, 80)
            draw.rectangle((sx + i * bw, sy + 6, sx + (i + 1) * bw, sy + 52), fill=fill)
    face34 = _load(shots, "face_34")
    place(canvas, crop_feature(face34, "face") or face34,
          (c[0] + 270, cy, c[2] - 18, c[3] - 18))

    # ---- Fila 4: proporciones | detalles | expresiones -------------------
    top = a[3] + GAP
    row4_h = 560
    left_box = (MARGIN, top, MARGIN + 960, top + row4_h)
    right_box = (left_box[2] + GAP, top, W - MARGIN, top + row4_h)

    cy = panel(draw, left_box, "Proporciones corporales")
    body = d.get("body", {})
    bx, bw2 = left_box[0] + 18, 250
    by = cy
    for label, key in (("Altura", "height"), ("Complexion", "build"),
                       ("Hombros", "shoulders"), ("Cintura", "waist"),
                       ("Caderas", "hips"), ("Postura", "posture")):
        if body.get(key):
            by = kv(draw, bx, by, label, body[key], bw2, size=16)

    fig_x = left_box[0] + 290
    fig_top, fig_bot = cy, left_box[3] - 18
    body_front = _load(shots, "body_front")
    body_shots = [n for n in ("body_front", "body_side", "body_back") if _load(shots, n)]
    # Sin tomas de cuerpo (plan `portrait`) no se dibujan cajas vacias: el
    # panel se reorganiza con el retrato disponible y la escala de altura.
    if body_shots:
        fig_w = (left_box[2] - 90 - fig_x) // len(body_shots)
        for i, name in enumerate(body_shots):
            fbox = (fig_x + i * (fig_w + 6), fig_top,
                    fig_x + i * (fig_w + 6) + fig_w - 6, fig_bot)
            place(canvas, _load(shots, name), fbox)
    else:
        fbox = (fig_x, fig_top, left_box[2] - 90, fig_bot)
        place(canvas, _load(shots, "hero"), fbox, anchor="top")
        draw.text((fig_x + 8, fig_bot - 26), "SIN TOMAS DE CUERPO COMPLETO",
                  font=_font("bold", 15), fill=DIM)

    # Escala de altura
    scale_x = left_box[2] - 78
    draw.line((scale_x, fig_top, scale_x, fig_bot), fill=BORDER, width=2)
    height_m = 1.65
    try:
        height_m = float(str(body.get("height", "1.65")).split()[0].replace(",", "."))
    except (ValueError, IndexError):
        pass
    ticks = 5
    for i in range(ticks + 1):
        ty = fig_bot - (fig_bot - fig_top) * i / ticks
        draw.line((scale_x - 8, ty, scale_x + 8, ty), fill=BORDER, width=2)
        draw.text((scale_x + 14, ty - 9), f"{height_m * i / ticks:.2f}",
                  font=_font("regular", 14), fill=DIM)

    # Silueta: ocupa el hueco vertical que queda bajo el texto de proporciones
    draw.text((bx, by + 6), "SILUETA", font=_font("bold", 16), fill=GOLD_SOFT)
    sil_box = (bx, by + 30, bx + 140, left_box[3] - 18)
    sil_h = max(60, sil_box[3] - sil_box[1])
    place(canvas, silhouette((140, sil_h), body_front,
                             shape=d.get("body", {}).get("silhouette", "hourglass")), sil_box)

    # Detalles + expresiones (columna derecha, dividida)
    det_h = 230
    det_box = (right_box[0], right_box[1], right_box[2], right_box[1] + det_h)
    exp_box = (right_box[0], det_box[3] + GAP, right_box[2], right_box[3])

    cy = panel(draw, det_box, "Detalles importantes")
    notes = d.get("signature_details", []) + [
        d.get("identity", {}).get("style_tag", ""),
    ]
    bullets(draw, det_box[0] + 18, cy, [n for n in notes if n],
            det_box[2] - det_box[0] - 40, size=16)

    cy = panel(draw, exp_box, "Expresiones")
    labels = ["Neutral", "Sonrisa sutil", "Concentrada", "Sonriente", "Seria", "Mirada lateral"]
    names = ["expr_neutral", "expr_subtle_smile", "expr_focused",
             "expr_smiling", "expr_serious", "expr_side_glance"]
    ew = (exp_box[2] - exp_box[0] - 36 - 2 * 8) // 3
    eh = (exp_box[3] - cy - 18 - 8) // 2
    for i, (name, label) in enumerate(zip(names, labels)):
        col, row = i % 3, i // 3
        ebox = (exp_box[0] + 18 + col * (ew + 8), cy + row * (eh + 8),
                exp_box[0] + 18 + col * (ew + 8) + ew, cy + row * (eh + 8) + eh)
        place(canvas, _load(shots, name) or face, ebox, anchor="top", label=label)

    # ---- Fila 4b: expresiones propias del personaje (solo si las tiene) ---
    top = left_box[3] + GAP
    if extras:
        x_box = (MARGIN, top, W - MARGIN, top + extra_row_h)
        cy = panel(draw, x_box, "Expresiones exageradas")
        n = len(extras)
        xw = (x_box[2] - x_box[0] - 36 - (n - 1) * 8) // n
        for i, ex in enumerate(extras):
            ebox = (x_box[0] + 18 + i * (xw + 8), cy,
                    x_box[0] + 18 + i * (xw + 8) + xw, x_box[3] - 18)
            place(canvas, _load(shots, ex["id"]) or face, ebox, anchor="top",
                  label=ex.get("label", ex["id"]))
        top = x_box[3] + GAP

    # ---- Fila 5: notas | referencia de estilo ----------------------------
    row5_h = h - MARGIN - top
    n_box = (MARGIN, top, MARGIN + 700, top + row5_h)
    s_box = (n_box[2] + GAP, top, W - MARGIN, top + row5_h)

    cy = panel(draw, n_box, "Notas para artistas")
    limit = n_box[3] - 16
    cy = paragraph(draw, n_box[0] + 18, cy, d.get("artist_notes", ""),
                   n_box[2] - n_box[0] - 36, size=16, max_y=limit)
    cy = paragraph(draw, n_box[0] + 18, cy + 6,
                   f"ANCLA DE PROMPT: {char.anchor()}",
                   n_box[2] - n_box[0] - 36, size=14, color=DIM, max_y=limit)

    cy = panel(draw, s_box, "Referencia de estilo")
    sw2 = (s_box[2] - s_box[0] - 36 - 3 * 6) // 4
    for i, name in enumerate(("style_1", "style_2", "style_3", "style_4")):
        sbox = (s_box[0] + 18 + i * (sw2 + 6), cy,
                s_box[0] + 18 + i * (sw2 + 6) + sw2, s_box[3] - 18)
        place(canvas, _load(shots, name) or _load(shots, "hero"), sbox, anchor="top")

    out_path = Path(out_path) if out_path else (char.dir / "avatar_sheet.png")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, "PNG")
    return out_path


def main() -> int:
    ap = argparse.ArgumentParser(description="Compone el Avatar Sheet de un personaje")
    ap.add_argument("slug")
    ap.add_argument("-o", "--out", default=None)
    args = ap.parse_args()
    char = Character.load(args.slug)
    path = build(char, Path(args.out) if args.out else None)
    print(f"Avatar Sheet: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
