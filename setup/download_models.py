# -*- coding: utf-8 -*-
"""Descarga los modelos que piden los workflows de ComfyUI de este repo.

La lista NO esta escrita a mano: se lee de los propios workflows
(`properties.models` de cada nodo, el mismo dato que usa ComfyUI para avisar de
modelos que faltan). Si cambias un workflow, este script se entera solo.

Uso:
    python setup/download_models.py --comfy ./ComfyUI              # lista y pide confirmacion
    python setup/download_models.py --comfy ./ComfyUI --yes        # descarga sin preguntar
    python setup/download_models.py --comfy ./ComfyUI --only image # solo Z-Image (fotogramas)

Los modelos de LTX-2.5 (Lightricks) son de acceso restringido: hay que aceptar
su licencia en Hugging Face y exportar HF_TOKEN. El script lo explica si falta.
Sale con codigo 2 si quedo algun modelo bloqueado por eso.

Es idempotente: salta los archivos que ya existen con el tamano correcto y
reanuda las descargas a medias (.part).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = {
    "image": ROOT / "workflows" / "GenerarImagenes.json",
    "video": ROOT / "workflows" / "First_Frame_video_ltx2_5_i2v.json",
}

GATED = """
Este modelo es de acceso restringido en Hugging Face ({repo}). Para descargarlo:
  1. Crea una cuenta en https://huggingface.co, abre {repo} y acepta la licencia.
  2. Crea un token de LECTURA en https://huggingface.co/settings/tokens
  3. Ponlo en la variable de entorno HF_TOKEN y vuelve a lanzar este script:
       PowerShell:  $env:HF_TOKEN = "hf_..."
       bash:        export HF_TOKEN=hf_...
"""


def models_in(workflow: Path) -> list[dict]:
    data = json.loads(workflow.read_text(encoding="utf-8"))
    found: dict[str, dict] = {}

    def walk(graph: dict) -> None:
        for node in graph.get("nodes", []):
            for m in (node.get("properties") or {}).get("models") or []:
                if m.get("url") and m.get("name") and m.get("directory"):
                    found[m["name"]] = m

    walk(data)
    for sg in (data.get("definitions") or {}).get("subgraphs", []):
        walk(sg)
    return list(found.values())


def _headers() -> dict:
    h = {"User-Agent": "video-auto-ia"}
    token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def _repo(url: str) -> str:
    return "/".join(url.split("/")[:5]) if "huggingface.co" in url else url


def remote_size(url: str) -> int:
    """Tamano remoto en bytes; -1 si el modelo exige token o licencia."""
    req = urllib.request.Request(url, method="HEAD", headers=_headers())
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return int(r.headers.get("Content-Length") or 0)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return -1
        raise


def download(url: str, dest: Path, size: int) -> None:
    part = dest.with_suffix(dest.suffix + ".part")
    have = part.stat().st_size if part.exists() else 0
    headers = _headers()
    if have:
        headers["Range"] = f"bytes={have}-"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r, open(part, "ab" if have else "wb") as f:
        done = have
        while True:
            chunk = r.read(8 * 1024 * 1024)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if size:
                print(f"\r    {done / 2**30:6.2f} / {size / 2**30:.2f} GB", end="", flush=True)
    print()
    part.replace(dest)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--comfy", required=True, help="carpeta de ComfyUI (la que contiene models/)")
    ap.add_argument("--only", choices=list(WORKFLOWS), default=None)
    ap.add_argument("--yes", action="store_true", help="no pedir confirmacion")
    a = ap.parse_args()

    models_dir = Path(a.comfy).resolve() / "models"
    if not models_dir.is_dir():
        sys.exit(f"No existe {models_dir}. Instala ComfyUI primero (setup/install.ps1 o install.sh).")

    plan = []
    for key, wf in WORKFLOWS.items():
        if a.only and key != a.only:
            continue
        for m in models_in(wf):
            dest = models_dir / m["directory"] / m["name"]
            size = remote_size(m["url"])
            ok = dest.exists() and (size <= 0 or dest.stat().st_size == size)
            plan.append((key, m, dest, size, ok))

    print(f"\nModelos en {models_dir}:")
    for key, m, dest, size, ok in plan:
        estado = "ya esta" if ok else ("TOKEN  " if size < 0 else "FALTA  ")
        tam = "?" if size < 0 else f"{size / 2**30:.1f} GB"
        print(f"  [{estado}] {key:5} {m['directory']}/{m['name']}  ({tam})")

    bloqueados = sorted({_repo(m["url"]) for _, m, _, s, ok in plan if not ok and s < 0})
    pendientes = [p for p in plan if not p[4] and p[3] >= 0]
    print(f"\nA descargar ahora: {sum(p[3] for p in pendientes) / 2**30:.1f} GB")
    for repo in bloqueados:
        print(GATED.format(repo=repo))

    if pendientes:
        if not a.yes and input("Continuar? [s/N] ").strip().lower() not in ("s", "si", "y", "yes"):
            return 1
        for key, m, dest, size, ok in pendientes:
            dest.parent.mkdir(parents=True, exist_ok=True)
            print(f"  -> {m['name']}")
            download(m["url"], dest, size)
        print("\nListo. Reinicia ComfyUI para que vea los modelos nuevos.")
    elif not bloqueados:
        print("Todo descargado.")
    return 2 if bloqueados else 0


if __name__ == "__main__":
    sys.exit(main())
