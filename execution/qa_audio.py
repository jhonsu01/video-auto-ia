# -*- coding: utf-8 -*-
"""Comprueba que el personaje dice SOLO su frase: transcribe el clip y lo compara
con el guion.

POR QUE EXISTE
--------------
Cuando la frase dura menos que el clip, LTX calla un momento y vuelve a
hablar: repite el arranque de la linea o suelta silabas sin sentido ("Hombre,
se masto del ligar", medido en El Disco de 1999 02). Pedirle silencio en el
prompt reduce el problema pero no lo elimina. El usuario lo detectaba de oido
en el video final; esto lo detecta en el clip, antes de montar.

Medir volumen no sirve: una pausa dramatica dentro de la frase ("Espera.
Espera.") se confunde con el final. Transcribir si: las palabras que sobran
respecto al guion son balbuceo, y las que faltan son palabras mal dichas.

Modelo: faster-whisper `small` en CPU (int8), en E:\\models\\whisper. Tarda ~35 s
en cargar la primera vez y menos de 1 s por clip; la GPU queda libre para
ComfyUI.

Uso:
    python execution/qa_audio.py --story el-disco-de-1999
    python execution/qa_audio.py --story el-disco-de-1999 --scene 02
    python execution/pipeline.py qa el-disco-de-1999
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import os  # noqa: E402

MODEL_DIR = Path(os.environ.get("WHISPER_DIR",
                                Path(__file__).resolve().parent.parent / "models" / "whisper"))
MODEL_SIZE = "small"

_model = None


def _load():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        _model = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8",
                              download_root=str(MODEL_DIR))
    return _model


# Whisper escribe los numeros en cifra ("99") y el guion en letra ("noventa y
# nueve"): se quitan de ambos lados antes de alinear, o cada numero cuenta
# como palabra de mas Y palabras de menos.
_NUMEROS = set("""cero uno una dos tres cuatro cinco seis siete ocho nueve diez once doce
trece catorce quince dieciseis diecisiete dieciocho diecinueve veinte veintiuno veintidos
veintitres veinticuatro veinticinco veintiseis veintisiete veintiocho veintinueve treinta
cuarenta cincuenta sesenta setenta ochenta noventa cien ciento doscientos trescientos
cuatrocientos quinientos seiscientos setecientos ochocientos novecientos mil millon
millones""".split())


def normalize(text: str, drop_numbers: bool = True) -> list[str]:
    """Minusculas, sin acentos ni puntuacion, en palabras."""
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    words = re.findall(r"[a-z0-9\u00f1]+", text)
    if drop_numbers:
        words = [w for w in words if not w.isdigit() and w not in _NUMEROS]
    return words


def transcribe(clip: Path, language: str = "es") -> list[dict]:
    """Palabras con tiempo: [{'w': 'hola', 'start': 0.2, 'end': 0.5}, ...]."""
    model = _load()
    segments, _ = model.transcribe(
        str(clip), language=language, beam_size=5, word_timestamps=True,
        vad_filter=False, condition_on_previous_text=False,
    )
    words: list[dict] = []
    for seg in segments:
        for w in (seg.words or []):
            for tok in normalize(w.word):
                words.append({"w": tok, "start": float(w.start), "end": float(w.end)})
    return words


def compare(script: str, words: list[dict]) -> dict:
    """Alinea guion y transcripcion. Lo que sobra tras la ultima palabra del
    guion es balbuceo; lo que sobra en medio, una repeticion; lo que falta, una
    palabra mal dicha."""
    guion = normalize(script)
    dicho = [w["w"] for w in words]
    sm = difflib.SequenceMatcher(None, guion, dicho, autojunk=False)
    ops = sm.get_opcodes()

    # Ultima palabra de la transcripcion que casa con el guion.
    ultimo_match = -1
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            ultimo_match = j2 - 1

    sobra_fin: list[dict] = []
    sobra_medio: list[dict] = []
    faltan: list[str] = []
    for tag, i1, i2, j1, j2 in ops:
        if tag in ("insert", "replace"):
            extra = words[j1:j2]
            if j1 > ultimo_match:
                sobra_fin.extend(extra)
            else:
                sobra_medio.extend(extra)
        if tag in ("delete", "replace"):
            faltan.extend(guion[i1:i2])

    ratio = sm.ratio()

    # Whisper segmenta distinto que el guion cuando la h es muda: "helado" sale
    # como "el lado" y cuenta como palabra de mas Y palabra de menos. Si las
    # dos frases pegadas y sin haches coinciden, la diferencia es de corte de
    # palabras, no de lo que se dijo.
    pegado = lambda ws: "".join(ws).replace("h", "")  # noqa: E731
    ratio_pegado = difflib.SequenceMatcher(None, pegado(guion), pegado(dicho), autojunk=False).ratio()
    if sobra_fin:
        veredicto = "BALBUCEO"
    elif ratio_pegado >= 0.97:
        veredicto = "ok"
    elif len(sobra_medio) >= 2:
        veredicto = "REPITE"
    elif len(faltan) >= max(2, len(guion) // 4):
        veredicto = "MAL DICHA"
    else:
        veredicto = "ok"
    return {
        "veredicto": veredicto,
        "ratio": round(ratio, 2),
        "sobra_fin": sobra_fin,
        "sobra_medio": sobra_medio,
        "faltan": faltan,
        "fin_frase": max((w["end"] for w in words[:ultimo_match + 1]), default=None),
        "transcripcion": " ".join(dicho),
    }


def check_story(slug: str, only: str | None = None) -> int:
    from story import Story
    story = Story.load(slug)
    lang = str(story.data.get("language", "es")).split("-")[0]
    malos = 0
    for i, scene in enumerate(story.scenes):
        if only and scene.get("id") != only:
            continue
        clip = story.clip_path(i)
        if not clip.exists():
            continue
        line = (scene.get("dialogue") or {}).get("line", "").strip()
        if not line:
            print(f"     {clip.name:<14} sin dialogo")
            continue
        res = compare(line, transcribe(clip, lang))
        flag = "  !!" if res["veredicto"] != "ok" else "    "
        fin = f"frase hasta s{res['fin_frase']:.1f}" if res["fin_frase"] else "?"
        print(f"{flag} {clip.name:<14} {fin:<20} {res['veredicto']:<10} (coincide {res['ratio']:.0%})")
        if res["sobra_fin"]:
            a, b = res["sobra_fin"][0]["start"], res["sobra_fin"][-1]["end"]
            print(f"         sobra en s{a:.1f}-{b:.1f}: \"{' '.join(w['w'] for w in res['sobra_fin'])}\"")
        if len(res["sobra_medio"]) >= 2:
            print(f"         repite: \"{' '.join(w['w'] for w in res['sobra_medio'])}\"")
        if res["faltan"] and res["veredicto"] != "ok":
            print(f"         faltan: {', '.join(res['faltan'])}")
        malos += res["veredicto"] != "ok"
    return malos


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--story", required=True, help="slug de la historia")
    ap.add_argument("--scene", default=None, help="solo esa escena (01, 02...)")
    args = ap.parse_args()
    return 1 if check_story(args.story, args.scene) else 0


if __name__ == "__main__":
    raise SystemExit(main())
