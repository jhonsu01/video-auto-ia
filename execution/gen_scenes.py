"""Genera los primeros fotogramas y los clips de video de una historia.

Capa 3 - DETERMINISTA.

  story.json -> [Z-Image] first frame -> [LTX-2.5 i2v] clip con audio

La consistencia del personaje vive en el PRIMER FOTOGRAMA: LTX-2.5 anima
lo que recibe, asi que si el frame es correcto el clip lo hereda.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import comfy_api as C
import prompt_ltx
from gen_character import _patch_image_workflow, use_patched_noise
from character import Character
from story import Story

ROOT = Path(__file__).resolve().parent.parent
IMAGE_WORKFLOW = ROOT / "workflows" / "GenerarImagenes.json"
VIDEO_WORKFLOW = ROOT / "workflows" / "First_Frame_video_ltx2_5_i2v.json"

# Kontext se genera cerca de 1 megapixel y luego se reescala al formato del
# video: por debajo deforma las caras. Solo afecta a personas reales.
KONTEXT_SIZE = (768, 1344)
# Por encima de 2.5 el prompt manda mas que la foto: hace falta para que la
# expresion y el encuadre de cada escena se impongan sobre los de la referencia.
KONTEXT_GUIDANCE = 3.2


# --------------------------------------------------------------------------
# Localizacion de nodos por titulo (estable frente a cambios de id)
# --------------------------------------------------------------------------
def _by_title(graph: dict[str, Any], title: str, class_type: str | None = None) -> str | None:
    for key, node in graph.items():
        if (node.get("_meta", {}).get("title") or "") == title:
            if class_type is None or node.get("class_type") == class_type:
                return key
    return None


def _set(graph: dict[str, Any], key: str | None, name: str, value: Any) -> None:
    if key and key in graph:
        graph[key]["inputs"][name] = value


def _sigmas_nodes(graph: dict[str, Any]) -> tuple[str | None, str | None]:
    """Devuelve (nodo de sigmas de la pasada base, nodo de la pasada de refinado).

    El workflow tiene dos ManualSigmas: la base arranca en 1.0 (ruido puro) y
    la de refinado, que corre despues del upscale x2, arranca mas abajo.
    """
    base = refine = None
    for key in C.find_nodes(graph, class_type="ManualSigmas"):
        raw = str(graph[key]["inputs"].get("sigmas", ""))
        try:
            first = float(raw.split(",")[0])
        except ValueError:
            continue
        if first >= 0.999:
            base = key
        else:
            refine = key
    return base, refine


def patch_video_workflow(graph: dict[str, Any], *, image_name: str, prompt: str,
                         duration: int, width: int, height: int, fps: int,
                         seed: int, prefix: str,
                         prompt_enhance: bool = False,
                         base_sigmas: str | None = None,
                         refine_sigmas: str | None = None) -> dict[str, Any]:
    """Inyecta los parametros de una escena en el workflow LTX-2.5 i2v.

    `refine_sigmas` controla la segunda pasada, la que corre a resolucion
    final: mas pasos ahi = mas detalle fino en boca, dientes y manos, sin
    coste de VRAM (solo tiempo).
    """
    for key in C.find_nodes(graph, class_type="LoadImage"):
        graph[key]["inputs"]["image"] = image_name

    _set(graph, _by_title(graph, "Prompt", "PrimitiveStringMultiline"), "value", prompt)
    _set(graph, _by_title(graph, "Duration", "PrimitiveInt"), "value", int(duration))
    _set(graph, _by_title(graph, "Width", "PrimitiveInt"), "value", int(width))
    _set(graph, _by_title(graph, "Height", "PrimitiveInt"), "value", int(height))
    _set(graph, _by_title(graph, "Frame Rate", "PrimitiveInt"), "value", int(fps))
    _set(graph, _by_title(graph, "Boolean (Enable Prompt Enhance)", "PrimitiveBoolean"),
         "value", bool(prompt_enhance))

    # El selector de resolucion del grafo padre, si sigue conectado, mandaria
    # sobre Width/Height: se fija tambien ahi por si acaso.
    for key in C.find_nodes(graph, class_type="ResolutionSelector"):
        graph[key]["inputs"]["megapixels"] = round(width * height / 1_000_000, 3)

    # Misma semilla en las dos pasadas (base y refinado) = clip reproducible.
    for i, key in enumerate(sorted(C.find_nodes(graph, class_type="RandomNoise"))):
        graph[key]["inputs"]["noise_seed"] = int(seed) + i

    base_key, refine_key = _sigmas_nodes(graph)
    if base_sigmas and base_key:
        graph[base_key]["inputs"]["sigmas"] = base_sigmas
    if refine_sigmas and refine_key:
        graph[refine_key]["inputs"]["sigmas"] = refine_sigmas

    for key in C.find_nodes(graph, class_type="SaveVideo"):
        graph[key]["inputs"]["filename_prefix"] = prefix
    return graph


# --------------------------------------------------------------------------
# Primeros fotogramas
# --------------------------------------------------------------------------
def _first_frame_kontext(story: Story, index: int, dest: Path) -> Path:
    """Primer fotograma de una persona real, con FLUX.1 Kontext.

    El prompt describe SOLO escena, ropa, encuadre y luz: los rasgos faciales los
    aporta la foto de referencia y describirlos ademas compite con ella.
    Se genera cerca de 1 MP y se reescala, porque por debajo Kontext deforma la
    cara (ver directives/identidad_real_kontext.md).
    """
    import gen_kontext

    scene = story.scenes[index]
    char = story.scene_character(index)

    # Kontext COPIA la expresion de la foto de referencia, y eso pesa mas que
    # cualquier adjetivo del prompt: con una referencia neutra las escenas que
    # piden sonrisa salian serias. Por eso cada escena puede elegir su propia
    # foto, y se usa una sonriente donde el guion pide sonrisa.
    ref = char.identity_ref
    if scene.get("identity_ref"):
        candidate = char.dir / scene["identity_ref"]
        if candidate.exists():
            ref = candidate

    # El ENCUADRE va primero: Kontext atiende sobre todo al principio del prompt
    # y, colocado al final, lo ignoraba y devolvia planos generales con la cara
    # diminuta en vez del selfie a brazo extendido que pide el guion.
    bits = []
    if scene.get("first_frame_framing"):
        bits.append(scene["first_frame_framing"].strip().rstrip("."))
    bits.append("of the same man from the reference photo")
    bits.append(scene.get("first_frame", "").strip().rstrip("."))
    wardrobe = char.wardrobe(scene.get("wardrobe"))
    if wardrobe:
        bits.append(f"wearing {wardrobe.rstrip('.')}")
    for key in ("location", "lighting"):
        if scene.get(key):
            bits.append(scene[key].strip().rstrip("."))
    if story.data.get("style"):
        bits.append(story.data["style"].strip().rstrip("."))
    prompt = ", ".join(b for b in bits if b) + "."

    gen_kontext.generate(
        ref, prompt, dest,
        width=KONTEXT_SIZE[0], height=KONTEXT_SIZE[1],
        seed=int(scene.get("seed") or char.seed),
        scale_to=(story.width, story.height),
        guidance=KONTEXT_GUIDANCE,
    )

    story.prompt_path(index).parent.mkdir(parents=True, exist_ok=True)
    story.prompt_path(index).write_text(
        f"# ESCENA {index + 1:02d} - {scene.get('title', '')}\n\n"
        f"## FIRST FRAME (FLUX.1 Kontext, ref: {ref.name})\n{prompt}\n",
        encoding="utf-8")
    return dest



def _with_expression(story: Story, scene: dict) -> dict:
    """Inyecta en la escena una expresion definida en la ficha del personaje.

    `"expression": "expr_furioso"` pega el prompt de esa expresion al primer
    fotograma y a la accion, para que el gesto exagerado (dientes de tiburon,
    ojos en X...) salga igual que en el Avatar Sheet y LTX lo sostenga.
    """
    key = scene.get("expression")
    if not key:
        return scene
    who = Character.load(scene["character"]) if scene.get("character") else story.character
    extras = {e["id"]: e for e in (who.data.get("extra_expressions") or [])}
    if key not in extras:
        raise KeyError(f"la ficha de {who.name} no define la expresion {key!r}")
    text = extras[key]["prompt"].strip().rstrip(".")
    out = dict(scene)
    out["first_frame"] = f"{scene.get('first_frame', '').strip().rstrip('.')}, with {text}"
    out["action"] = f"{scene.get('action', '').strip().rstrip('.')}, keeping {text}"
    return out

def generate_first_frame(story: Story, index: int, force: bool = False) -> Path:
    scene = _with_expression(story, story.scenes[index])
    dest = story.frame_path(index)
    if dest.exists() and not force:
        print(f"  [skip] frame {index + 1:02d} ya existe")
        return dest

    char = story.scene_character(index)
    pov = bool(scene.get("pov", story.data.get("pov")))

    # Persona real: el fotograma se genera con Kontext a partir de su foto. Los
    # personajes inventados no entran aqui y siguen con Z-Image como siempre.
    if char.identity_ref is not None:
        return _first_frame_kontext(story, index, dest)

    prompt = prompt_ltx.build_first_frame_prompt(
        scene,
        anchor=(char.pov_anchor(include_nails=not _scene_has_people(story, index))
                if pov else char.anchor()),
        wardrobe=char.wardrobe(scene.get("wardrobe")),
        style=story.data.get("style", ""),
        props=story.data.get("props"),
        pov=pov,
    )
    graph = C.load_workflow(IMAGE_WORKFLOW)
    _patch_image_workflow(
        graph,
        positive=prompt,
        negative=scene_negative(story, index),
        width=story.width, height=story.height,
        # MISMA semilla que las tomas de referencia del personaje: el ruido
        # base identico es lo que mantiene la cara reconocible entre escenas.
        # Variar la semilla por escena hacia derivar el rostro.
        seed=int(scene.get("seed") or char.seed),
        prefix=f"stories/{story.slug}/frame_{index + 1:02d}",
    )
    # Punto que la semilla pone siempre en el mismo pixel (ver character.json,
    # noise_patches): se re-sortea solo ese circulo de ruido, la cara no cambia.
    patches = (char.data.get("noise_patches") or {}).get(f"{story.width}x{story.height}")
    if patches:
        use_patched_noise(graph, patches, int(char.data.get("noise_patch_seed", 7)))
    lora_name, lora_strength = char.lora
    C.apply_lora(graph, lora_name, lora_strength)

    entry = C.run(graph, label=f"{story.slug} frame {index + 1:02d}", timeout=900)
    outputs = C.collect_outputs(entry)
    if not outputs:
        raise RuntimeError(f"La escena {index + 1} no produjo primer fotograma")
    C.download_output(outputs[0], dest)

    # El prompt usado se guarda junto al frame: auditable y reproducible.
    story.prompt_path(index).parent.mkdir(parents=True, exist_ok=True)
    story.prompt_path(index).write_text(
        f"# ESCENA {index + 1:02d} - {scene.get('title', '')}\n\n"
        f"## FIRST FRAME (Z-Image)\n{prompt}\n\n"
        f"## VIDEO (LTX-2.5)\n{build_scene_prompt(story, index)}\n",
        encoding="utf-8",
    )
    print(f"  [ok] {dest.name}")
    return dest


def _scene_has_people(story: Story, index: int) -> bool:
    """True si la escena incluye otro personaje con ficha (`@slug`)."""
    scene = story.scenes[index]
    props = story.data.get("props") or {}
    if any(str(props.get(k, "")).startswith("@") for k in (scene.get("props") or [])):
        return True
    # Tambien cuenta la gente sin ficha: pasajeros, manos que se asoman...
    blob = " ".join(str(scene.get(k, "")) for k in
                    ("first_frame", "first_frame_framing", "action")).lower()
    return any(w in blob for w in ("passenger", "people", "crowd", "another person",
                                   "man ", "woman ", "hands reaching", "other hands"))


def build_scene_prompt(story: Story, index: int) -> str:
    scene = _with_expression(story, story.scenes[index])
    char = story.scene_character(index)
    pov = bool(scene.get("pov", story.data.get("pov")))
    return prompt_ltx.build_prompt(
        scene,
        anchor=(char.pov_anchor(include_nails=not _scene_has_people(story, index))
                if pov else char.anchor()),
        wardrobe=char.wardrobe(scene.get("wardrobe")),
        style=story.data.get("style", ""),
        props=story.data.get("props"),
        pronoun=char.pronoun,
        pov=pov,
    )


def scene_negative(story: Story, index: int) -> str:
    """Negativo del personaje mas el especifico de la escena.

    El negativo por escena sirve para descartar la lectura equivocada de una
    accion ambigua: "inside the car" cuando debe estar en la acera.
    """
    scene = story.scenes[index]
    parts = [story.scene_character(index).negative(), scene.get("negative", "")]
    if (scene.get("dialogue") or {}).get("voiceover"):
        parts.append("talking to camera, mouth open speaking, lip sync")
    # Si en la escena hay otros personajes, se impide que hereden los rasgos
    # de manos de la protagonista (unas pintadas, joyeria).
    props = story.data.get("props") or {}
    if any(str(props.get(k, "")).startswith("@") for k in (scene.get("props") or [])):
        parts.append("black painted nails on other people, nail polish on men, "
                     "long acrylic nails on men")
    return ", ".join(p.strip().rstrip(",") for p in parts if p and p.strip())


# --------------------------------------------------------------------------
# Clips
# --------------------------------------------------------------------------
def generate_clip(story: Story, index: int, force: bool = False,
                  prompt_enhance: bool = False, timeout: int = 3600) -> Path:
    scene = story.scenes[index]
    dest = story.clip_path(index)
    if dest.exists() and not force:
        print(f"  [skip] clip {index + 1:02d} ya existe")
        return dest

    frame = story.frame_path(index)
    if not frame.exists():
        raise FileNotFoundError(
            f"Falta el primer fotograma de la escena {index + 1}: {frame}"
        )

    uploaded = C.upload_image(frame, name=f"{story.slug}_scene_{index + 1:02d}.png")
    graph = C.load_workflow(VIDEO_WORKFLOW)
    patch_video_workflow(
        graph,
        image_name=uploaded,
        prompt=build_scene_prompt(story, index),
        duration=story.scene_duration(scene),
        width=story.width, height=story.height, fps=story.fps,
        # `clip_seed` cambia SOLO la animacion, sin tocar el fotograma: sirve
        # para repetir un clip con un artefacto (ojos raros, manos rotas)
        # conservando el primer fotograma ya aprobado.
        seed=int(scene.get("clip_seed") or scene.get("seed")
                 or (story.scene_character(index).seed + 100 + index)),
        prefix=f"stories/{story.slug}/scene_{index + 1:02d}",
        prompt_enhance=prompt_enhance,
        base_sigmas=story.data.get("base_sigmas"),
        refine_sigmas=story.data.get("refine_sigmas"),
    )
    entry = C.run(graph, label=f"{story.slug} clip {index + 1:02d}", timeout=timeout)
    outputs = [o for o in C.collect_outputs(entry) if o["_kind"] in ("video", "videos", "gifs")]
    if not outputs:
        outputs = C.collect_outputs(entry)
    if not outputs:
        raise RuntimeError(f"La escena {index + 1} no produjo video")
    C.download_output(outputs[0], dest)
    print(f"  [ok] {dest.name}")
    return dest


def generate_all_frames(story: Story, force: bool = False) -> list[Path]:
    print(f"\n== Primeros fotogramas: {story.data.get('title')} ({len(story.scenes)}) ==")
    story.frame_path(0).parent.mkdir(parents=True, exist_ok=True)
    return [generate_first_frame(story, i, force=force) for i in range(len(story.scenes))]


def generate_all_clips(story: Story, force: bool = False,
                       prompt_enhance: bool = False) -> list[Path]:
    total = len(story.scenes)
    print(f"\n== Clips de video: {story.data.get('title')} ({total}) ==")
    print(f"   Estimado: ~{total * 6} min en una RTX 3050 de 6 GB")
    story.clip_path(0).parent.mkdir(parents=True, exist_ok=True)
    return [generate_clip(story, i, force=force, prompt_enhance=prompt_enhance)
            for i in range(total)]


def main() -> int:
    ap = argparse.ArgumentParser(description="Genera fotogramas y clips de una historia")
    ap.add_argument("slug")
    ap.add_argument("--frames-only", action="store_true")
    ap.add_argument("--clips-only", action="store_true")
    ap.add_argument("--scene", type=int, default=None, help="solo esta escena (1-based)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--prompt-enhance", action="store_true")
    args = ap.parse_args()

    story = Story.load(args.slug)
    if args.scene:
        i = args.scene - 1
        if not args.clips_only:
            generate_first_frame(story, i, force=args.force)
        if not args.frames_only:
            generate_clip(story, i, force=args.force, prompt_enhance=args.prompt_enhance)
        return 0

    if not args.clips_only:
        generate_all_frames(story, force=args.force)
    if not args.frames_only:
        generate_all_clips(story, force=args.force, prompt_enhance=args.prompt_enhance)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
