"""Orquestador del pipeline de video consistente.

Capa 3 - punto de entrada unico. Ver directives/pipeline_video_consistente.md

    python execution/pipeline.py check
    python execution/pipeline.py new-character --name "Lucia"
    python execution/pipeline.py build-character lucia
    python execution/pipeline.py new-story --title "Mi Historia" --character lucia
    python execution/pipeline.py prompts mi-historia
    python execution/pipeline.py render mi-historia
    python execution/pipeline.py stitch mi-historia
    python execution/pipeline.py all mi-historia
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_avatar_sheet
import comfy_api as C
import gen_character
import gen_scenes
import stitch as stitch_mod
from character import Character, new_character
from story import Story, new_story

ROOT = Path(__file__).resolve().parent.parent


def _hr(title: str) -> None:
    print(f"\n{'=' * 68}\n {title}\n{'=' * 68}")


# --------------------------------------------------------------------------
def cmd_check(args: argparse.Namespace) -> int:
    _hr("Verificacion del entorno")
    ok = True
    try:
        stats = C.ping()
        print(f"  [ok] ComfyUI {stats['system'].get('comfyui_version')} en {C.COMFY_URL}")
        vram = stats.get("devices", [{}])[0]
        if vram:
            free = vram.get("vram_free", 0) / 1e9
            total = vram.get("vram_total", 0) / 1e9
            mark = "ok" if free >= 3.5 else "AVISO"
            print(f"  [{mark}] GPU {vram.get('name', '?')}: "
                  f"{free:.1f}/{total:.1f} GB libres")
            if free < 3.5:
                print("         VRAM insuficiente para generar con holgura. "
                      "Libera la GPU con:")
                print("           python -c \"import sys;sys.path.insert(0,'execution');"
                      "import comfy_api as C;C.free_memory()\"")
                print("         y cierra otras aplicaciones que usen la GPU.")
    except Exception as exc:  # noqa: BLE001
        print(f"  [FALLO] ComfyUI no responde en {C.COMFY_URL}: {exc}")
        ok = False

    for name, path in (("workflow imagen", gen_scenes.IMAGE_WORKFLOW),
                       ("workflow video", gen_scenes.VIDEO_WORKFLOW)):
        if path.exists():
            try:
                graph = C.load_workflow(path)
                # La imagen de LoadImage es un hueco: el pipeline sube y pone ahi el
                # fotograma de cada escena al renderizar. Que falte la de ejemplo no importa.
                problems = [p for p in C.validate(graph) if "(LoadImage): 'image'" not in p]
                mark = "ok" if not problems else "AVISO"
                print(f"  [{mark}] {name}: {len(graph)} nodos, {len(problems)} problemas")
                for p in problems[:5]:
                    print(f"         - {p}")
            except Exception as exc:  # noqa: BLE001
                print(f"  [FALLO] {name}: {exc}")
                ok = False
        else:
            print(f"  [FALLO] falta {path}")
            ok = False

    import shutil
    for tool in ("ffmpeg", "ffprobe"):
        where = shutil.which(tool)
        print(f"  [{'ok' if where else 'FALLO'}] {tool}: {where or 'no encontrado'}")
        ok = ok and bool(where)
    return 0 if ok else 1


def cmd_new_character(args: argparse.Namespace) -> int:
    char = new_character(args.name)
    if args.seed is not None:
        char.data["seed"] = args.seed
    path = char.save()
    _hr(f"Personaje creado: {char.name}")
    print(f"  {path}")
    print("\n  1. Edita ese JSON con los rasgos reales del personaje.")
    print(f"  2. python execution/pipeline.py build-character {char.slug}")
    return 0


def cmd_build_character(args: argparse.Namespace) -> int:
    char = Character.load(args.slug)
    _hr(f"Construyendo personaje: {char.name}")
    print(f"  Ancla: {char.anchor()}")
    started = time.time()
    if not args.sheet_only:
        gen_character.generate_all(
            char, quick=args.quick, force=args.force,
            wardrobe_variant=args.wardrobe, steps=args.steps,
        )
    sheet = build_avatar_sheet.build(char)
    (char.dir / "anchor.txt").write_text(char.anchor(), encoding="utf-8")
    print(f"\n  Avatar Sheet: {sheet}")
    print(f"  Tiempo total: {(time.time() - started) / 60:.1f} min")
    _liberar_vram()
    return 0


def cmd_new_story(args: argparse.Namespace) -> int:
    Character.load(args.character)  # falla pronto si no existe
    story = new_story(args.title, args.character, scenes=args.scenes,
                      language=args.language, logline=args.logline or "")
    path = story.save()
    _hr(f"Historia creada: {story.data['title']}")
    print(f"  {path}")
    print(f"  {args.scenes} escenas x {story.data['duration_per_scene']}s "
          f"= {story.total_duration()}s")
    print("\n  Siguiente paso: pide a Claude que rellene las escenas con")
    print("  la skill /ltx-prompt-writer, o editalas a mano.")
    return 0


def cmd_prompts(args: argparse.Namespace) -> int:
    story = Story.load(args.slug)
    _hr(f"Prompts: {story.data.get('title')}")
    story.prompt_path(0).parent.mkdir(parents=True, exist_ok=True)
    for i, scene in enumerate(story.scenes):
        video_prompt = gen_scenes.build_scene_prompt(story, i)
        _pov = bool(scene.get("pov", story.data.get("pov")))
        frame_prompt = __import__("prompt_ltx").build_first_frame_prompt(
            scene,
            anchor=(story.character.pov_anchor() if _pov else story.character.anchor()),
            wardrobe=story.character.wardrobe(scene.get("wardrobe")),
            style=story.data.get("style", ""),
            props=story.data.get("props"),
            pov=bool(scene.get("pov", story.data.get("pov"))),
        )
        story.prompt_path(i).write_text(
            f"# ESCENA {i + 1:02d} - {scene.get('title', '')}\n\n"
            f"## FIRST FRAME (Z-Image)\n{frame_prompt}\n\n"
            f"## VIDEO (LTX-2.5)\n{video_prompt}\n",
            encoding="utf-8",
        )
        print(f"\n--- ESCENA {i + 1:02d}: {scene.get('title', '')} ---")
        print(video_prompt)
    print(f"\n  Guardados en {story.dir / 'prompts'}")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    story = Story.load(args.slug)
    _hr(f"Render: {story.data.get('title')}")
    started = time.time()
    if not args.clips_only:
        gen_scenes.generate_all_frames(story, force=args.force)
    if not args.frames_only:
        gen_scenes.generate_all_clips(story, force=args.force,
                                      prompt_enhance=args.prompt_enhance)
    print(f"\n  Tiempo total: {(time.time() - started) / 60:.1f} min")
    if not args.frames_only:
        # El balbuceo tras la frase se detecta aqui, en el clip, no en el
        # video montado: asi se regenera uno y no se rearma todo dos veces.
        import qa_audio
        print("\n== QA de audio (transcripcion contra guion) ==")
        if qa_audio.check_story(story.slug):
            print("  !! hay clips que no dicen solo su frase: revisar antes de montar")
    _liberar_vram()
    return 0


def _liberar_vram() -> None:
    """ComfyUI deja los modelos en VRAM como cache; al acabar un trabajo son
    5 GB parados. Se descargan para que el equipo quede libre."""
    import comfy_api as C
    if C.free_memory():
        print("  [vram] modelos descargados de ComfyUI")


def cmd_stitch(args: argparse.Namespace) -> int:
    story = Story.load(args.slug)
    stitch_mod.stitch(story, mode=args.mode, crossfade=args.crossfade)
    return 0


def cmd_all(args: argparse.Namespace) -> int:
    story = Story.load(args.slug)
    empty = [i + 1 for i, s in enumerate(story.scenes) if not s.get("action")]
    if empty:
        print(f"[FALLO] Escenas sin escribir: {empty}. Rellena story.json primero.")
        return 1
    started = time.time()
    gen_scenes.generate_all_frames(story, force=args.force)
    gen_scenes.generate_all_clips(story, force=args.force)
    stitch_mod.stitch(story)
    print(f"\n  PIPELINE COMPLETO en {(time.time() - started) / 60:.1f} min")
    print(f"  Video final: {story.final_path()}")
    return 0


def cmd_faces(args: argparse.Namespace) -> int:
    """Contacto de rostros: referencia del personaje vs cada fotograma.

    Sirve para comprobar de un vistazo si la cara deriva entre escenas antes
    de gastar GPU en los clips.
    """
    from PIL import Image, ImageDraw
    import build_avatar_sheet as B

    story = Story.load(args.slug)
    char = story.character
    shots = [("REFERENCIA", char.dir / "shots" / "face_front.png")]
    shots += [(f"escena {i + 1}", story.frame_path(i)) for i in range(len(story.scenes))]
    shots = [(lab, p) for lab, p in shots if p.exists()]
    if len(shots) < 2:
        print("[FALLO] faltan fotogramas o la toma de referencia del personaje")
        return 1

    W = H = 220
    sheet = Image.new("RGB", (len(shots) * W, H + 30), (12, 12, 12))
    draw = ImageDraw.Draw(sheet)
    font = B._font("bold", 15)
    for i, (label, path) in enumerate(shots):
        im = Image.open(path).convert("RGB")
        face = B.crop_feature(im, "face") or im
        draw.text((i * W + 6, 6), label, font=font, fill=(255, 190, 90))
        sheet.paste(face.resize((W, H), Image.LANCZOS), (i * W, 30))

    out = story.dir / "faces.png"
    sheet.save(out)
    _hr(f"Consistencia facial: {story.data.get('title')}")
    print(f"  Personaje: {char.name} (semilla {char.seed})")
    print(f"  {out}")
    print("\n  Compara cada escena con la referencia. Si alguna cara se desvia,")
    print("  regenera ese fotograma antes de lanzar los clips.")
    return 0


def cmd_finish(args: argparse.Namespace) -> int:
    """Cierra una historia: voz propia, montaje, fundido y version con efectos.

    Deja SIEMPRE tres entregables, del mas crudo al mas trabajado:
        <slug>_final.mp4          montaje limpio
        <slug>_final_fadeout.mp4  + fundido a negro
        <slug>_final_sfx.mp4      + efectos de sonido
    Ninguno pisa al anterior: si un efecto no convence, el de al lado sigue ahi.
    """
    import subprocess
    import sfx as SFX

    story = Story.load(args.slug)
    _hr(f"Cierre: {story.data.get('title', args.slug)}")

    # 1) La voz del personaje, si tiene modelo propio. Los clips guardan copia.
    char = story.character
    if char.data.get("voice_model") and not args.no_voice:
        import voice_rvc
        clips = [story.clip_path(i) for i in range(len(story.scenes))]
        clips = [c for c in clips if c.exists()]
        print(f"\n== Voz de {char.name} sobre {len(clips)} clip(s) ==")
        for clip in clips:
            if clip.with_name(clip.stem + "_voz_original.mp4").exists():
                print(f"  [skip] {clip.name} ya tiene la voz aplicada")
                continue
            voice_rvc.revoice_clip(clip, char)

    # 2) Montaje limpio.
    print()
    stitch_mod.stitch(story, mode=args.mode, crossfade=0.5)
    final = story.final_path()

    # 3) Fundido a negro, sobre una copia.
    fade = final.with_name(final.stem + "_fadeout.mp4")
    dur = SFX.clip_duration(final)
    start = round(dur - args.fade, 3)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(final),
                    "-vf", f"fade=t=out:st={start}:d={args.fade}",
                    "-af", f"afade=t=out:st={start}:d={args.fade}",
                    "-c:v", "libx264", "-crf", "21", "-preset", "medium",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                    str(fade)], check=True)
    print(f"  [ok] {fade.name}  (fundido de {args.fade}s)")

    # 4) Version con efectos, a partir de la del fundido.
    if not args.no_sfx:
        print()
        SFX.apply_final(args.slug, source=fade, serio=args.serio)

    # 5) Volumen estandar. LTX entrega el audio a unos -10 LUFS (medido: -9,8),
    #    demasiado fuerte para redes; se lleva a -15,5 en dos pasadas. Los
    #    originales quedan en final/_sin_normalizar/.
    if not args.no_loudnorm:
        import shutil
        import flow_post as FP
        raw = final.parent / "_sin_normalizar"
        raw.mkdir(exist_ok=True)
        print()
        for f in sorted(final.parent.glob(f"{args.slug}_final*.mp4")):
            if f.stem.endswith("_wm"):
                continue
            shutil.move(str(f), raw / f.name)
            FP._loudnorm(raw / f.name, f)
            print(f"  [ok] {f.name}: {FP._lufs(f)} LUFS")

    _hr("Entregables")
    for f in sorted(final.parent.glob("*.mp4")):
        print(f"  {f.name:<44} {f.stat().st_size / 2**20:>5.1f} MB")
    return 0


def cmd_qa(args: argparse.Namespace) -> int:
    """Transcribe cada clip y lo compara con su frase del guion.

    Detecta lo que el usuario oia en el video final: balbuceo tras la frase,
    repeticiones y palabras mal dichas. Sale con 1 si algun clip falla, para
    que no se monte un video con un clip sucio sin enterarse.
    """
    import qa_audio
    _hr(f"QA de audio: {args.slug}")
    malos = qa_audio.check_story(args.slug, args.scene)
    print()
    if malos:
        print(f"  {malos} clip(s) para regenerar: borrar el .mp4, poner clip_seed nuevo y "
              f"render --clips-only")
    else:
        print("  Todos los clips dicen su frase y callan.")
    return 1 if malos else 0


def cmd_list(args: argparse.Namespace) -> int:
    _hr("Personajes")
    for path in sorted((ROOT / "characters").glob("*/character.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        shots = len(list((path.parent / "shots").glob("*.png")))
        sheet = "sheet OK" if (path.parent / "avatar_sheet.png").exists() else "sin sheet"
        # De un vistazo: con que motor se genera cada uno y cual esta archivado.
        if data.get("archived"):
            motor = "ARCHIVADO"
        elif data.get("identity_ref"):
            motor = "Kontext (persona real)"
        else:
            motor = f"Z-Image (semilla {data.get('seed')})"
        voz = " + voz RVC" if data.get("voice_model") else ""
        print(f"  {data.get('slug'):<24} {data.get('name'):<18} {shots:>2} tomas, "
              f"{sheet:<10} {motor}{voz}")
    _hr("Historias")
    for path in sorted((ROOT / "stories").glob("*/story.json")):
        story = Story.load(path)
        frames = sum(story.frame_path(i).exists() for i in range(len(story.scenes)))
        clips = sum(story.clip_path(i).exists() for i in range(len(story.scenes)))
        final = "final OK" if story.final_path().exists() else "-"
        print(f"  {story.slug:<24} {len(story.scenes)} esc, "
              f"{frames} frames, {clips} clips, {final}")
    return 0


# --------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(
        description="Pipeline de video consistente con ComfyUI (Z-Image + LTX-2.5)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("check", help="verifica ComfyUI, workflows y ffmpeg").set_defaults(
        func=cmd_check)
    sub.add_parser("free", help="descarga los modelos de ComfyUI y libera la VRAM").set_defaults(
        func=lambda a: (_liberar_vram(), 0)[1])
    sub.add_parser("list", help="inventario de personajes e historias").set_defaults(
        func=cmd_list)

    p = sub.add_parser("new-character", help="crea la biblia de un personaje")
    p.add_argument("--name", required=True)
    p.add_argument("--seed", type=int, default=None)
    p.set_defaults(func=cmd_new_character)

    p = sub.add_parser("build-character", help="genera tomas + Avatar Sheet")
    p.add_argument("slug")
    p.add_argument("--quick", action="store_true", help="solo las 7 tomas base")
    p.add_argument("--sheet-only", action="store_true", help="recompone la lamina sin generar")
    p.add_argument("--force", action="store_true")
    p.add_argument("--wardrobe", default=None)
    p.add_argument("--steps", type=int, default=None)
    p.set_defaults(func=cmd_build_character)

    p = sub.add_parser("new-story", help="crea el esqueleto de una historia")
    p.add_argument("--title", required=True)
    p.add_argument("--character", required=True)
    p.add_argument("--scenes", type=int, default=6)
    p.add_argument("--language", default="es-CO")
    p.add_argument("--logline", default=None)
    p.set_defaults(func=cmd_new_story)

    p = sub.add_parser("prompts", help="compila y muestra los prompts de las escenas")
    p.add_argument("slug")
    p.set_defaults(func=cmd_prompts)

    p = sub.add_parser("faces", help="contacto de rostros para revisar la consistencia")
    p.add_argument("slug")
    p.set_defaults(func=cmd_faces)

    p = sub.add_parser("render", help="genera primeros fotogramas y clips")
    p.add_argument("slug")
    p.add_argument("--frames-only", action="store_true")
    p.add_argument("--clips-only", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--prompt-enhance", action="store_true")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("qa", help="transcribe los clips y los compara con el guion")
    p.add_argument("slug")
    p.add_argument("--scene", default=None)
    p.set_defaults(func=cmd_qa)

    p = sub.add_parser("stitch", help="une los clips en el video largo")
    p.add_argument("slug")
    p.add_argument("--mode", choices=["cut", "crossfade"], default=None)
    p.add_argument("--crossfade", type=float, default=0.5)
    p.set_defaults(func=cmd_stitch)

    p = sub.add_parser("finish", help="voz + montaje + fundido + efectos")
    p.add_argument("slug")
    p.add_argument("--mode", choices=["cut", "crossfade"], default=None)
    p.add_argument("--fade", type=float, default=1.2, help="segundos de fundido final")
    p.add_argument("--no-voice", action="store_true")
    p.add_argument("--no-sfx", action="store_true")
    p.add_argument("--serio", action="store_true",
                   help="tono serio: solo transiciones, sin efectos de contenido")
    p.add_argument("--no-loudnorm", action="store_true",
                   help="no normalizar el volumen a -15,5 LUFS")
    p.set_defaults(func=cmd_finish)

    p = sub.add_parser("all", help="frames + clips + montaje final")
    p.add_argument("slug")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_all)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
