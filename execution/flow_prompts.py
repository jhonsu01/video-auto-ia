# -*- coding: utf-8 -*-
"""Prompts para Google Flow (Omni 1.2 Flash, modo Fotogramas) a partir de un story.json.

Capa 3 (Ejecucion) - DETERMINISTA.

El fotograma ya trae la cara, la ropa y el lugar: el prompt solo describe lo que pasa
(accion, camara, luz), la frase EXACTA en espanol entre comillas simples y el sonido.
Siempre cierra con "tras la frase se calla" y "sin subtitulos ni texto en pantalla".

Uso:
    python execution/flow_prompts.py mi-historia            # escribe .tmp/flow/<slug>/prompts.json
    python execution/flow_prompts.py mi-historia --print
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ACCENT = {"es-CO": "a warm Colombian accent", "es": "a natural Latin American Spanish accent"}


def _clean(t: str | None) -> str:
    t = (t or "").strip().rstrip(".")
    return t[:1].upper() + t[1:] if t else ""


def _who(story: dict) -> str:
    """'The young Latina woman' a partir de la ficha del personaje; 'The person' si no hay."""
    path = ROOT / "characters" / str(story.get("character", "")) / "character.json"
    if not path.exists():
        return "The person"
    ident = json.loads(path.read_text(encoding="utf-8")).get("identity", {})
    words = [w for w in (ident.get("ethnicity"), ident.get("gender")) if w]
    return "The " + " ".join(words) if words else "The person"


def scene_prompt(story: dict, sc: dict) -> str:
    who = _who(story)
    parts = [_clean(story.get("style")) + "." if story.get("style") else ""]
    if sc.get("location"):
        parts.append(f"Setting: {sc['location']}.")
    if sc.get("action"):
        parts.append(f"{who} {sc['action']}.")
    if sc.get("camera"):
        parts.append(f"Camera: {sc['camera']}.")
    light = ", ".join(x for x in (sc.get("lighting"), sc.get("atmosphere")) if x)
    if light:
        parts.append(_clean(light) + ".")
    d = sc.get("dialogue") or {}
    line = (d.get("line") or "").strip()
    if line:
        acc = ACCENT.get(d.get("language") or story.get("language", ""), ACCENT["es"])
        how = f" ({d['delivery']})" if d.get("delivery") else ""
        parts.append(f"She says in Spanish with {acc}{how}: '{line.replace(chr(39), '')}'")
        parts.append("She says only that line; after it she stays silent with her lips closed.")
    else:
        parts.append("No dialogue: nobody speaks in this shot.")
    beats = [b.strip().rstrip(".") for b in sc.get("beats") or [] if b.strip()]
    if beats:
        parts.append("Moments: " + "; then ".join(beats) + ".")
    snd = [x for x in (sc.get("sfx"), sc.get("music")) if x]
    parts.append(("Sound: " + ", ".join(snd) + ". ") if snd else "Only natural ambient sound. ")
    parts[-1] += "No subtitles, no on-screen text."
    return " ".join(p for p in parts if p)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("slug")
    ap.add_argument("--print", action="store_true")
    a = ap.parse_args()
    sdir = ROOT / "stories" / a.slug
    story = json.loads((sdir / "story.json").read_text(encoding="utf-8"))
    out = ROOT / ".tmp" / "flow" / a.slug
    out.mkdir(parents=True, exist_ok=True)
    res = []
    for sc in story["scenes"]:
        src = sdir / "frames" / f"scene_{sc['id']}.png"
        frame = out / f"{a.slug}_s{sc['id']}.png"
        if src.exists():
            shutil.copy2(src, frame)
        else:
            print(f"[aviso] falta {src.relative_to(ROOT)}: genera antes los fotogramas "
                  f"(pipeline.py render {a.slug} --frames-only)")
        res.append({"id": sc["id"], "frame": str(frame), "prompt": scene_prompt(story, sc),
                    "line": (sc.get("dialogue") or {}).get("line", ""),
                    "duration": int(sc.get("duration") or story.get("duration_per_scene") or 10)})
    (out / "prompts.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.print:
        for r in res:
            print(f"--- {r['id']} ({len(r['prompt'])} car.)\n{r['prompt']}\n")
    print(f"{len(res)} prompts -> {out / 'prompts.json'}")


if __name__ == "__main__":
    main()
