# -*- coding: utf-8 -*-
"""Refinado de cara y boca de un clip ya generado, con MiniMax-H3 (ComfyUI-H3-FaceRefine).

Capa 3 (Ejecucion) - DETERMINISTA.

LTX deja la boca blanda: dientes empastados y labios sin borde cuando la cara
ocupa menos de ~300 px. Este paso recorta la cara de cada fotograma (seguida y
suavizada), la vuelve a pasar por H3 con denoise parcial y el AUDIO REAL fijado
en el latente (MiniMaxH3NativeAudioLock: solo se desruida el video, que atiende
a la voz verdadera, y eso es lo que redibuja la boca), y la pega de vuelta solo
sobre la cara. El resto del plano no se toca.

Grafo (adaptado de example_workflows/H3_Face_Refine_Auto_Select.json):
    VHS_LoadVideoPath -> H3FaceTrackCrop -> H3InjectVideoLatent
    MiniMaxH3ReferenceToVideo (prompt + fotograma de referencia + voz)
    MiniMaxH3NativeAudioLock -> SamplerCustomAdvanced (denoise parcial)
    VAEDecode -> H3FaceStitch -> VHS_VideoCombine (audio original)

Requisitos en ComfyUI (una vez): nodos H3-FaceRefine y H3-NativeAudioLock,
paquete `ultralytics` en el .venv y `models/ultralytics/bbox/face_yolov8m.pt`.

Uso:
    python execution/face_refine.py story mi-historia --scene 01 --seconds 5
    python execution/face_refine.py story mi-historia --scene 01
    python execution/face_refine.py clip entrada.mp4 --ref cara.png --out salida.mp4
    python execution/face_refine.py compare original.mp4 refinado.mp4 --out cmp.png
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import comfy_api as C  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FPS = 24
DETECTOR = "bbox\\face_yolov8m.pt"

# Dos recetas. "fl8" es la del ejemplo del autor del nodo (validada por el);
# "ref4" usa el modelo de referencias con el LoRA turbo de 4 pasos: la mitad
# de tiempo, sin validar todavia para refinado.
MODELOS = {
    "fl8": ("minimax_h3_fl2va_pruned_int8_convrot.safetensors",
            "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors", 8),
    # El fl2va int8 se borro del disco (2026-10); queda en GGUF.
    "fl8gguf": ("MiniMax-H3-FL2VA-Q4_K_M.gguf",
                "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors", 8),
    "ref4": ("minimax_h3_ref2va_pruned_int8_convrot.safetensors",
             "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors", 4),
}

PROMPT_BASE = (
    "Close-up of the same woman from the reference image, {action}. She speaks Spanish "
    "with precise, natural lip movements that follow her voice exactly: crisp defined lip "
    "edges, clean separate teeth, a natural tongue, no smeared or melted mouth. She keeps "
    "her exact identity, face, hairstyle, earrings and clothing from the reference. "
    "Photorealistic, sharp focus on the face, real skin texture, soft studio light, "
    "steady camera."
)


def grid_frames(n: int) -> int:
    """Rejilla de H3 (17k+5) mas cercana por debajo, minimo 22."""
    return max(22, ((n - 5) // 17) * 17 + 5)


def grid_up(n: int) -> int:
    """Rejilla de H3 (17k+5) mas cercana por encima."""
    return max(22, -(-(n - 5) // 17) * 17 + 5)


def pad_to_grid(video: Path, n: int, dest: Path) -> int:
    """Alarga los n primeros fotogramas hasta la rejilla de H3, en espejo.

    Si se deja al nodo rellenar, los fotogramas reales que comparten el ultimo
    bloque temporal con el relleno salen destrozados (escena 05: 217 -> 226,
    los 7 ultimos convertidos en un dibujo abstracto). Repetir el final hacia
    atras da movimiento natural, y el audio se rellena con silencio para que
    la boca quede cerrada. Luego se descarta todo lo que pase de n.
    """
    g = grid_up(n)
    pad = g - n
    dest.parent.mkdir(parents=True, exist_ok=True)
    graph = (f"[0:v]trim=end_frame={n},setpts=PTS-STARTPTS,split[a][b];"
             f"[b]reverse,trim=start_frame=1:end_frame={1 + pad},setpts=PTS-STARTPTS[r];"
             f"[a][r]concat=n=2:v=1:a=0[v];"
             f"[0:a]atrim=end={n / FPS:.6f},asetpts=PTS-STARTPTS,"
             f"apad=whole_dur={g / FPS:.6f}[au]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video),
                    "-filter_complex", graph, "-map", "[v]", "-map", "[au]",
                    "-r", str(FPS), "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", str(dest)], check=True)
    got = probe_frames(dest)
    if got != g:
        raise RuntimeError(f"relleno: esperaba {g} fotogramas y salieron {got}")
    return g


def mux_audio(silent: Path, source: Path, n: int, dest: Path) -> None:
    """Video refinado (sin audio) + audio original, cortado a n fotogramas."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-i", str(source),
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-t", f"{n / FPS:.6f}", str(dest)], check=True)


def probe_frames(video: Path) -> int:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
         "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True).stdout.strip()
    return int(out)


def build(video: Path, ref_name: str, prompt: str, *, frames: int, keep: int,
          canvas: int, crop_factor: float, denoise: float, modelo: str, seed: int,
          prefix: str) -> dict:
    """`frames` (en la rejilla) entran al modelo; solo los `keep` primeros se guardan."""
    unet, lora, steps = MODELOS[modelo]
    link = lambda node, slot=0: [node, slot]  # noqa: E731
    g: dict[str, dict] = {}

    def add(key: str, cls: str, **inputs) -> None:
        g[key] = {"class_type": cls, "inputs": inputs}

    add("video", "VHS_LoadVideoPath", video=str(video), force_rate=FPS,
        custom_width=0, custom_height=0, frame_load_cap=frames,
        skip_first_frames=0, select_every_nth=1)
    add("track", "H3FaceTrackCrop", images=link("video"), detector=DETECTOR,
        confidence=0.35, crop_factor=crop_factor, canvas_width=canvas,
        canvas_height=canvas, canvas_mode="manual", smooth_window=21,
        size_smooth_window=51, smooth_method="gaussian", size_mode="per_frame",
        # Una sola persona en plano: sin seguimiento de identidad (evita insightface).
        identity_track=False, identity_threshold=0.28, select="largest_face",
        fallback_detector="none", fallback_head_frac=0.5, select_index=0,
        identity_model="insightface", cut_detection="none", cut_threshold=3.0,
        absent_shots="off", X=0, Y=0, frame_index=0)
    add("clip", "CLIPLoader", clip_name="qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
        type="minimax", device="default")
    if unet.endswith(".gguf"):
        add("unet", "UnetLoaderGGUF", unet_name=unet)
    else:
        add("unet", "UNETLoader", unet_name=unet, weight_dtype="default")
    add("lora", "LoraLoaderModelOnly", model=link("unet"), lora_name=lora,
        strength_model=1.0)
    add("vae", "VAELoader", vae_name="minimax_h3_video_vae_fp16.safetensors")
    add("avae", "VAELoader", vae_name="minimax_h3_audio_vae_fp32.safetensors")
    add("ref", "LoadImage", image=ref_name)
    add("rtv", "MiniMaxH3ReferenceToVideo", clip=link("clip"), vae=link("vae"),
        audio_vae=link("avae"), prompt=prompt, width=link("track", 4),
        height=link("track", 5), length=link("track", 6), ref_image_size="match",
        **{"ref_images.ref_image_0": link("ref"),
           "ref_audios.ref_audio_0": link("video", 2)})
    add("inject", "H3InjectVideoLatent", av_latent=link("rtv", 1),
        images=link("track"), vae=link("vae"))
    add("lock", "MiniMaxH3NativeAudioLock", model=link("lora"),
        av_latent=link("inject"), audio_vae=link("avae"), audio=link("video", 2))
    add("guider", "BasicGuider", model=link("lock"), conditioning=link("rtv"))
    add("sched", "BasicScheduler", model=link("lock"), scheduler="simple",
        steps=steps, denoise=denoise)
    add("sampler", "KSamplerSelect", sampler_name="er_sde")
    add("noise", "RandomNoise", noise_seed=seed)
    add("sample", "SamplerCustomAdvanced", noise=link("noise"), guider=link("guider"),
        sampler=link("sampler"), sigmas=link("sched"), latent_image=link("lock", 1))
    add("decode", "VAEDecode", samples=link("sample"), vae=link("vae"))
    add("stitch", "H3FaceStitch", base_images=link("video"), refined_crops=link("decode"),
        transform=link("track", 1), paste_region="face_only", mask_dilation=24,
        feather=24, colour_match=1.0, blend=1.0, undetected_frames="fade_out",
        feather_scales_with_crop=False)
    # Fuera el relleno; el audio original se pone despues con ffmpeg.
    add("keep", "ImageFromBatch", image=link("stitch"), batch_index=0, length=keep)
    add("keep_crops", "ImageFromBatch", image=link("decode"), batch_index=0, length=keep)
    add("save", "VHS_VideoCombine", images=link("keep"),
        frame_rate=FPS, loop_count=0, filename_prefix=prefix,
        format="video/h264-mp4", pingpong=False, save_output=True,
        pix_fmt="yuv420p", crf=16, save_metadata=False, trim_to_audio=False)
    # Los recortes refinados sueltos, para ver la boca sin el pegado.
    add("save_crops", "VHS_VideoCombine", images=link("keep_crops"), frame_rate=FPS,
        loop_count=0, filename_prefix=prefix + "_crops", format="video/h264-mp4",
        pingpong=False, save_output=True, pix_fmt="yuv420p", crf=16,
        save_metadata=False, trim_to_audio=False)
    return g


def refine(video: Path, ref: Path, out: Path, *, action: str, seconds: float | None,
           canvas: int, crop_factor: float, denoise: float, modelo: str,
           seed: int, prompt: str | None = None) -> Path:
    total = probe_frames(video)
    keep = total if not seconds else grid_frames(min(total, int(round(seconds * FPS))))
    source, frames = video, keep
    if grid_up(keep) != keep:
        source = ROOT / ".tmp" / "face_refine" / f"{out.stem}_pad.mp4"
        frames = pad_to_grid(video, keep, source)
    prompt = prompt or PROMPT_BASE.format(action=action)
    ref_name = C.upload_image(ref, name=f"fr_ref_{out.stem}{ref.suffix}")
    prefix = f"face_refine/{out.stem}"
    graph = build(source, ref_name, prompt, frames=frames, keep=keep, canvas=canvas,
                  crop_factor=crop_factor, denoise=denoise, modelo=modelo,
                  seed=seed, prefix=prefix)
    print(f"  refinado: {video.name}  {keep} fotogramas"
          f"{f' (+{frames - keep} de relleno en espejo)' if frames != keep else ''}  "
          f"lienzo {canvas}  crop {crop_factor}  denoise {denoise}  modelo {modelo}",
          flush=True)
    t0 = time.time()
    try:
        entry = C.run(graph, timeout=4 * 3600, label=f"refine {out.stem}")
    finally:
        C.free_memory()
    items = [i for i in C.collect_outputs(entry) if i["filename"].endswith(".mp4")]
    main = [i for i in items if i["_node"] == "save"]
    crops = [i for i in items if i["_node"] == "save_crops"]
    if not main:
        raise RuntimeError(f"ComfyUI no devolvio el video: {items}")
    silent = C.download_output(main[-1], ROOT / ".tmp" / "face_refine" / f"{out.stem}_mudo.mp4")
    mux_audio(silent, video, keep, out)
    if probe_frames(out) != keep:
        raise RuntimeError(f"{out.name}: esperaba {keep} fotogramas y hay {probe_frames(out)}")
    if crops:
        C.download_output(crops[-1], out.with_name(out.stem + "_crops.mp4"))
    meta = {"video": str(video), "ref": str(ref), "frames": keep,
            "frames_modelo": frames, "canvas": canvas,
            "crop_factor": crop_factor, "denoise": denoise, "modelo": modelo,
            "seed": seed, "prompt": prompt, "segundos": round(time.time() - t0)}
    out.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                        encoding="utf-8")
    print(f"  -> {out}  ({meta['segundos']} s)", flush=True)
    return out


# --------------------------------------------------------------------------
# Comparacion: boca ampliada, original arriba y refinado abajo
# --------------------------------------------------------------------------
def _frame(video: Path, t: float):
    import cv2
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video),
                          "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
                         capture_output=True, check=True).stdout
    return cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)


def _face_box(img):
    import cv2
    if not hasattr(cv2, "CascadeClassifier"):  # OpenCV 5: detector YOLO
        from facebox import face_box as _fb
        return _fb(img)
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    found = []
    for name, flip in (("frontalface_default", False), ("profileface", False),
                       ("profileface", True)):
        cc = cv2.CascadeClassifier(cv2.data.haarcascades + f"haarcascade_{name}.xml")
        src = cv2.flip(g, 1) if flip else g
        for (x, y, w, h) in cc.detectMultiScale(src, 1.1, 5, minSize=(80, 80)):
            if flip:
                x = g.shape[1] - x - w
            found.append((w * h, x, y, w, h))
    return max(found)[1:] if found else None


def compare(orig: Path, refined: Path, out: Path, times: list[float] | None = None) -> Path:
    import cv2
    import numpy as np
    dur = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
         "csv=p=0", str(refined)], capture_output=True, text=True).stdout.strip())
    times = times or [dur * f for f in (0.15, 0.4, 0.65, 0.9)]
    cols = []
    for t in times:
        a, b = _frame(orig, t), _frame(refined, t)
        box = _face_box(a)
        if box is None:
            continue
        x, y, w, h = box
        # Mitad inferior de la cara: nariz, boca y barbilla.
        x0, x1 = max(0, x - w // 8), min(a.shape[1], x + w + w // 8)
        y0, y1 = max(0, y + h * 35 // 100), min(a.shape[0], y + h)
        size = (360, int(360 * (y1 - y0) / (x1 - x0)))
        ca = cv2.resize(a[y0:y1, x0:x1], size, interpolation=cv2.INTER_LANCZOS4)
        cb = cv2.resize(b[y0:y1, x0:x1], size, interpolation=cv2.INTER_LANCZOS4)
        cv2.putText(ca, f"original {t:.1f}s", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    (255, 255, 255), 2)
        cv2.putText(cb, "refinado", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    (255, 255, 255), 2)
        cols.append(np.vstack([ca, np.full((6, size[0], 3), 255, np.uint8), cb]))
    if not cols:
        raise RuntimeError("no se encontro la cara en ningun fotograma")
    hmax = max(c.shape[0] for c in cols)
    cols = [np.pad(c, ((0, hmax - c.shape[0]), (0, 6), (0, 0)), constant_values=255)
            for c in cols]
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), np.hstack(cols))
    print(f"  comparacion -> {out}")
    return out


# --------------------------------------------------------------------------
# Punto que inventa H3: se devuelve esa zona de piel desde el clip original
# --------------------------------------------------------------------------
def restore_spot(orig: Path, refined: Path, out: Path, at_time: float, xy: tuple[int, int],
                 radius: int = 10, skip: list[tuple[float, float]] | None = None) -> Path:
    """Sustituye un disco de piel del refinado por el del original (sin el punto).

    H3 a veces anade un lunar/punto en la mejilla que el clip de LTX no tiene
    (mi-historia, escena 01). El refinado se pego SOBRE el original, asi
    que en la mejilla (que no necesita refinado) se recupera el original con
    seamlessClone: gradientes del original, tono del refinado en el borde, sin
    disco visible. La posicion se da en un fotograma (`at_time`, `xy`) y sigue
    a la cara con la caja de Haar suavizada. `skip` excluye tramos en los que
    ese punto relativo cae sobre la boca o la nariz.
    """
    import cv2
    import numpy as np

    def read(p: Path) -> list:
        cap, frames = cv2.VideoCapture(str(p)), []
        while True:
            ok, f = cap.read()
            if not ok:
                return frames
            frames.append(f)

    o, r = read(orig), read(refined)
    boxes = []
    for f in o:
        b = _face_box(f)
        boxes.append(b if b else (boxes[-1] if boxes else None))
    first = next(b for b in boxes if b)
    boxes = [b or first for b in boxes]
    B = np.array(boxes, float)
    k = np.ones(9) / 9
    B = np.stack([np.convolve(np.pad(B[:, i], 4, mode="edge"), k, "valid") for i in range(4)], 1)
    i0 = int(round(at_time * FPS))
    x, y, w, h = B[i0]
    rx, ry = (xy[0] - x) / w, (xy[1] - y) / h
    skip = skip or []
    H, W = r[0].shape[:2]
    silent = ROOT / ".tmp" / "face_refine" / f"{out.stem}_parche_mudo.mp4"
    silent.parent.mkdir(parents=True, exist_ok=True)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                            "-crf", "16", "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
    done = 0
    for i, (a, b) in enumerate(zip(o, r)):
        t = i / FPS
        if not any(s <= t <= e for s, e in skip):
            x, y, w, h = B[i]
            c = (int(round(x + rx * w)), int(round(y + ry * h)))
            m = np.zeros(b.shape[:2], np.uint8)
            cv2.circle(m, c, radius, 255, -1)
            b = cv2.seamlessClone(a, b, m, c, cv2.NORMAL_CLONE)
            done += 1
        enc.stdin.write(b.tobytes())
    enc.stdin.close()
    enc.wait()
    mux_audio(silent, refined, len(r), out)
    print(f"  parche de piel en {done}/{len(r)} fotogramas -> {out.name}")
    return out


# --------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def knobs(p: argparse.ArgumentParser) -> None:
        p.add_argument("--seconds", type=float, default=None,
                       help="refinar solo los primeros N segundos (pruebas)")
        p.add_argument("--canvas", type=int, default=512)
        p.add_argument("--crop", type=float, default=2.0,
                       help="margen alrededor de la cara (menor = cara mas grande)")
        p.add_argument("--denoise", type=float, default=0.4)
        p.add_argument("--modelo", choices=sorted(MODELOS), default="fl8gguf")
        p.add_argument("--seed", type=int, default=42)
        p.add_argument("--prompt", default=None)

    s = sub.add_parser("story", help="refina una escena de una historia")
    s.add_argument("slug")
    s.add_argument("--scene", required=True, nargs="+")
    s.add_argument("--tag", default="", help="sufijo del archivo de salida")
    knobs(s)

    c = sub.add_parser("clip", help="refina un video cualquiera")
    c.add_argument("video", type=Path)
    c.add_argument("--ref", type=Path, required=True)
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--action", default="talking naturally")
    knobs(c)

    p = sub.add_parser("restore", help="quita un punto que invento H3 devolviendo la piel del original")
    p.add_argument("orig", type=Path)
    p.add_argument("refined", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--at", type=float, required=True, help="segundo en que se midio el punto")
    p.add_argument("--xy", required=True, help="x,y del punto en ese fotograma")
    p.add_argument("--radius", type=int, default=10)
    p.add_argument("--skip", nargs="*", default=[], help="tramos a no tocar, p. ej. 4.3-5.7")

    k = sub.add_parser("compare", help="boca ampliada: original vs refinado")
    k.add_argument("orig", type=Path)
    k.add_argument("refined", type=Path)
    k.add_argument("--out", type=Path, required=True)

    ap.add_argument("--fps", type=int, default=FPS, help="fps del clip (Wan-Animate: 16)")
    a = ap.parse_args()
    globals()["FPS"] = a.fps
    kw = {}
    if a.cmd in ("story", "clip"):
        kw = dict(seconds=a.seconds, canvas=a.canvas, crop_factor=a.crop,
                  denoise=a.denoise, modelo=a.modelo, seed=a.seed, prompt=a.prompt)

    if a.cmd == "story":
        sdir = ROOT / "stories" / a.slug
        story = json.loads((sdir / "story.json").read_text(encoding="utf-8"))
        scenes = {sc["id"]: sc for sc in story["scenes"]}
        for sid in a.scene:
            sc = scenes[sid]
            video = sdir / "clips" / f"scene_{sid}.mp4"
            ref = sdir / "frames" / f"scene_{sid}.png"
            out = sdir / "clips" / "_refined" / f"scene_{sid}{a.tag}.mp4"
            out.parent.mkdir(parents=True, exist_ok=True)
            refine(video, ref, out, action=sc.get("action", "talking naturally"), **kw)
            compare(video, out, out.with_name(out.stem + "_cmp.png"))
    elif a.cmd == "clip":
        a.out.parent.mkdir(parents=True, exist_ok=True)
        refine(a.video, a.ref, a.out, action=a.action, **kw)
        compare(a.video, a.out, a.out.with_name(a.out.stem + "_cmp.png"))
    elif a.cmd == "restore":
        xy = tuple(int(v) for v in a.xy.split(","))
        skip = [tuple(float(v) for v in s.split("-")) for s in a.skip]
        restore_spot(a.orig, a.refined, a.out, a.at, xy, a.radius, skip)
    else:
        compare(a.orig, a.refined, a.out)


if __name__ == "__main__":
    main()
