"""Genera el set de tomas de referencia de un personaje con ComfyUI.

Capa 3 - DETERMINISTA. Reutiliza `GenerarImagenes.json` (Z-Image Turbo)
parcheando prompt, semilla y resolucion. La semilla es fija por personaje:
es lo que hace que la cara se parezca entre tomas.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import comfy_api as C
from character import Character

ROOT = Path(__file__).resolve().parent.parent
IMAGE_WORKFLOW = ROOT / "workflows" / "GenerarImagenes.json"
# Kontext necesita ~1 MP o deforma la cara; luego se reescala al tamano de la toma.
KONTEXT_SIZE = (768, 1344)

PORTRAIT = (1024, 1024)
FULLBODY = (832, 1216)

# (id, encuadre/escena, resolucion, offset_semilla)
# El offset de semilla varia lo justo para cambiar de pose sin cambiar de cara.
SHOTS: list[tuple[str, str, tuple[int, int], int]] = [
    ("hero",
     "medium shot from the waist up, standing, looking directly at the camera with a "
     "confident subtle smile, soft studio key light from the left, clean dark neutral background",
     PORTRAIT, 0),
    ("face_front",
     "head and shoulders portrait, face perfectly centered and straight-on frontal view, "
     "neutral relaxed expression, eyes open looking at the camera, flat even soft lighting, "
     "plain dark grey background, no hair covering the face",
     PORTRAIT, 0),
    ("face_34",
     "head and shoulders portrait, three-quarter view turned slightly to the left, "
     "calm expression, soft directional lighting, plain dark grey background",
     PORTRAIT, 1),
    ("hair_back",
     "back view of the head and upper shoulders, camera behind the subject, "
     "hairstyle fully visible in sharp detail, soft even lighting, plain dark background",
     PORTRAIT, 2),
    ("body_front",
     "full body shot from head to feet, standing straight facing the camera, arms relaxed "
     "at the sides, entire figure inside the frame, studio lighting, plain dark background",
     FULLBODY, 0),
    ("body_side",
     "full body shot from head to feet, standing in a strict side profile view, "
     "entire figure inside the frame, studio lighting, plain dark background",
     FULLBODY, 3),
    ("body_back",
     "full body shot from head to feet, standing with the back to the camera, "
     "entire figure inside the frame, studio lighting, plain dark background",
     FULLBODY, 4),
]

EXPRESSIONS: list[tuple[str, str]] = [
    ("expr_neutral", "a completely neutral relaxed expression"),
    ("expr_subtle_smile", "a subtle closed-mouth smile"),
    ("expr_focused", "a focused concentrated expression, slight frown"),
    ("expr_smiling", "a warm open genuine smile"),
    ("expr_serious", "a serious confident expression"),
    ("expr_side_glance", "looking away to the side, eyes off camera"),
]

STYLE_REFS: list[tuple[str, str]] = [
    ("style_1", "medium shot in a bright modern interior, natural window light"),
    ("style_2", "medium close-up outdoors at golden hour, warm backlight"),
    ("style_3", "full body shot in an urban street at night, neon ambient light"),
    ("style_4", "medium shot in a gym, cool overhead lighting"),
]


def _patch_image_workflow(graph: dict, positive: str, negative: str,
                          width: int, height: int, seed: int,
                          prefix: str, steps: int | None = None) -> dict:
    """Inyecta los parametros de una toma en el grafo de Z-Image Turbo."""
    samplers = C.find_nodes(graph, class_type="KSampler")
    if not samplers:
        raise RuntimeError("GenerarImagenes.json no tiene un nodo KSampler")
    ks = samplers[0]
    inputs = graph[ks]["inputs"]

    pos_key = inputs["positive"][0]
    neg_key = inputs["negative"][0]
    graph[pos_key]["inputs"]["text"] = positive
    graph[neg_key]["inputs"]["text"] = negative

    inputs["seed"] = int(seed)
    if steps:
        inputs["steps"] = int(steps)

    latent_key = inputs["latent_image"][0]
    graph[latent_key]["inputs"]["width"] = int(width)
    graph[latent_key]["inputs"]["height"] = int(height)
    graph[latent_key]["inputs"]["batch_size"] = 1

    for key in C.find_nodes(graph, class_type="SaveImage"):
        graph[key]["inputs"]["filename_prefix"] = prefix
    return graph


def use_patched_noise(graph: dict, patches: str, patch_seed: int) -> dict:
    """Cambia el KSampler por su equivalente por piezas con ruido parcheado.

    Mismo modelo, cfg, sampler, scheduler, pasos y semilla: sin parches da la
    misma imagen. `patches` ("x,y,r;...", pixeles) re-sortea con `patch_seed`
    solo el ruido de esos circulos (nodo local PatchedRandomNoise). Sirve para
    quitar un rasgo que la semilla pone siempre en el mismo pixel (el punto en
    la mejilla de Lucia con la semilla 42) sin cambiar la cara.
    """
    ks = C.find_nodes(graph, class_type="KSampler")[0]
    k = graph.pop(ks)["inputs"]
    graph["pn"] = {"class_type": "PatchedRandomNoise",
                   "inputs": {"noise_seed": int(k["seed"]), "patch_seed": int(patch_seed),
                              "patches": patches, "scale": 8}}
    graph["cg"] = {"class_type": "CFGGuider",
                   "inputs": {"model": k["model"], "positive": k["positive"],
                              "negative": k["negative"], "cfg": k["cfg"]}}
    graph["ss"] = {"class_type": "KSamplerSelect", "inputs": {"sampler_name": k["sampler_name"]}}
    graph["bs"] = {"class_type": "BasicScheduler",
                   "inputs": {"model": k["model"], "scheduler": k["scheduler"],
                              "steps": k["steps"], "denoise": k["denoise"]}}
    graph["sca"] = {"class_type": "SamplerCustomAdvanced",
                    "inputs": {"noise": ["pn", 0], "guider": ["cg", 0], "sampler": ["ss", 0],
                               "sigmas": ["bs", 0], "latent_image": k["latent_image"]}}
    for node in graph.values():
        for name, value in node["inputs"].items():
            if isinstance(value, list) and len(value) == 2 and value[0] == ks:
                node["inputs"][name] = ["sca", value[1]]
    return graph


def generate_shot(char: Character, shot_id: str, scene: str,
                  size: tuple[int, int], seed_offset: int,  # noqa: ARG001 - ver abajo
                  out_dir: Path, wardrobe_variant: str | None = None,
                  steps: int | None = None, force: bool = False) -> Path:
    """Genera una toma y la guarda en `out_dir/<shot_id>.png`."""
    dest = out_dir / f"{shot_id}.png"
    if dest.exists() and not force:
        print(f"  [skip] {shot_id} ya existe")
        return dest

    # Persona real: la toma sale de su foto por Kontext, no del ancla de texto.
    # Misma bifurcacion que en gen_scenes, para que la lamina muestre la cara que
    # se usa de verdad en los videos y no una parecida.
    if char.identity_ref is not None:
        import gen_kontext
        bits = [scene.strip().rstrip("."), "of the same man from the reference photo"]
        wardrobe = char.wardrobe(wardrobe_variant)
        if wardrobe:
            bits.append(f"wearing {wardrobe.rstrip('.')}")
        bits.append(char.style().rstrip("."))
        gen_kontext.generate(
            char.identity_ref, ", ".join(bits) + ".", dest,
            width=KONTEXT_SIZE[0], height=KONTEXT_SIZE[1],
            seed=char.seed, scale_to=size,
        )
        return dest

    graph = C.load_workflow(IMAGE_WORKFLOW)
    prompt = char.image_prompt(scene, wardrobe_variant=wardrobe_variant)
    _patch_image_workflow(
        graph,
        positive=prompt,
        negative=char.negative(),
        width=size[0], height=size[1],
        # MISMA semilla en todas las tomas. El offset por toma hacia que cada
        # imagen partiera de un ruido base distinto y la cara derivaba: en la
        # lamina salian caras que no eran la misma persona. Es el mismo fallo
        # que ya se corrigio en gen_scenes para los fotogramas de escena.
        seed=char.seed,
        prefix=f"characters/{char.slug}/{shot_id}",
        steps=steps,
    )
    lora_name, lora_strength = char.lora
    C.apply_lora(graph, lora_name, lora_strength)

    entry = C.run(graph, label=f"{char.slug}/{shot_id}", timeout=900)
    outputs = C.collect_outputs(entry)
    if not outputs:
        raise RuntimeError(f"La toma {shot_id} no produjo ninguna imagen")
    C.download_output(outputs[0], dest)
    print(f"  [ok] {dest.name}")
    return dest


# Cuantas tomas produce cada plan. `portrait` evita el set de cuerpo completo
# y se usa para personajes menores de edad: basta el rostro y el plano medio
# para mantenerlos reconocibles entre escenas.
SHOT_PLANS = {
    "full": {"base": None, "expressions": 6, "style_refs": 4},
    "standard": {"base": None, "expressions": 3, "style_refs": 0},
    "portrait": {"base": ("hero", "face_front", "face_34", "hair_back"),
                 "expressions": 3, "style_refs": 0},
}


def generate_all(char: Character, quick: bool = False, force: bool = False,
                 wardrobe_variant: str | None = None,
                 steps: int | None = None) -> dict[str, Path]:
    """Genera el set de referencia del personaje segun su `shot_plan`."""
    out_dir = char.dir / "shots"
    out_dir.mkdir(parents=True, exist_ok=True)

    cfg = SHOT_PLANS.get(char.shot_plan, SHOT_PLANS["full"])
    plan: list[tuple[str, str, tuple[int, int], int]] = [
        s for s in SHOTS if cfg["base"] is None or s[0] in cfg["base"]
    ]
    if quick:
        cfg = {"expressions": 0, "style_refs": 0}
    if True:
        for i, (sid, expr) in enumerate(EXPRESSIONS[:cfg["expressions"]]):
            plan.append((
                sid,
                f"head and shoulders portrait, straight-on frontal view, {expr}, "
                f"flat even soft lighting, plain dark grey background",
                PORTRAIT, 10 + i,
            ))
        for i, (sid, scene) in enumerate(STYLE_REFS[:cfg["style_refs"]]):
            plan.append((sid, scene, (832, 1216), 20 + i))

    # Expresiones propias del personaje: viven en su ficha (`extra_expressions`)
    # porque dependen del estilo. Las exageradas del anime comico (dientes de
    # tiburon, ojos en X, ojos de corazon) no tienen sentido en un personaje
    # fotorrealista, asi que no van en la lista global.
    for ex in char.data.get("extra_expressions") or []:
        plan.append((
            ex["id"],
            f"head and shoulders portrait, straight-on frontal view, {ex['prompt']}, "
            f"flat even soft lighting, plain dark grey background",
            PORTRAIT, 30,
        ))

    print(f"\n== Tomas de referencia: {char.name} ({len(plan)} imagenes) ==")
    results: dict[str, Path] = {}
    for shot_id, scene, size, offset in plan:
        results[shot_id] = generate_shot(
            char, shot_id, scene, size, offset, out_dir,
            wardrobe_variant=wardrobe_variant, steps=steps, force=force,
        )
    return results


def main() -> int:
    ap = argparse.ArgumentParser(description="Genera las tomas de referencia de un personaje")
    ap.add_argument("slug", help="slug del personaje (carpeta en characters/)")
    ap.add_argument("--quick", action="store_true",
                    help="solo las 7 tomas base (sin expresiones ni style refs)")
    ap.add_argument("--force", action="store_true", help="regenerar tomas existentes")
    ap.add_argument("--wardrobe", default=None, help="variante de vestuario del character.json")
    ap.add_argument("--steps", type=int, default=None, help="pasos del sampler")
    args = ap.parse_args()

    char = Character.load(args.slug)
    generate_all(char, quick=args.quick, force=args.force,
                 wardrobe_variant=args.wardrobe, steps=args.steps)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
