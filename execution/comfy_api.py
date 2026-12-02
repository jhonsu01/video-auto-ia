"""Cliente ComfyUI + conversor de workflows UI -> API.

Capa 3 (Ejecucion) - DETERMINISTA. Sin logica de negocio: solo transporte
y traduccion de formatos.

El formato que exporta la UI de ComfyUI (con `nodes`, `links`, `definitions`)
NO es el que acepta POST /prompt. Este modulo aplana el grafo, expande los
subgrafos y nombra los widgets usando /object_info del servidor.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

import requests

COMFY_URL = os.environ.get("COMFY_URL", "http://127.0.0.1:8188").rstrip("/")
CLIENT_ID = str(uuid.uuid4())

# Nodos puramente decorativos: nunca llegan a la API.
_SKIP_TYPES = {"MarkdownNote", "Note", "PrimitiveNode"}

# Widgets sinteticos del frontend que no son inputs reales del backend.
_SYNTHETIC_WIDGETS = {"control_after_generate", "fixed", "increment", "decrement", "randomize"}

_object_info_cache: dict[str, Any] | None = None


# --------------------------------------------------------------------------
# Transporte
# --------------------------------------------------------------------------
def object_info(refresh: bool = False) -> dict[str, Any]:
    """Esquema de todos los nodos instalados en el servidor."""
    global _object_info_cache
    if _object_info_cache is None or refresh:
        r = requests.get(f"{COMFY_URL}/object_info", timeout=120)
        r.raise_for_status()
        _object_info_cache = r.json()
    return _object_info_cache


def ping() -> dict[str, Any]:
    r = requests.get(f"{COMFY_URL}/system_stats", timeout=10)
    r.raise_for_status()
    return r.json()


def upload_image(path: str | Path, name: str | None = None,
                 overwrite: bool = True) -> str:
    """Sube una imagen a input/ y devuelve el nombre que espera LoadImage.

    NO se usan subcarpetas: ComfyUI no las incluye en la lista de LoadImage
    de /object_info, asi que el grafo seria rechazado. Se sube a la raiz con
    un nombre unico.
    """
    path = Path(path)
    with open(path, "rb") as fh:
        files = {"image": (name or path.name, fh, "image/png")}
        data = {"overwrite": "true" if overwrite else "false"}
        r = requests.post(f"{COMFY_URL}/upload/image", files=files, data=data, timeout=120)
    r.raise_for_status()
    info = r.json()
    name = info["name"]
    if info.get("subfolder"):
        name = f"{info['subfolder']}/{name}"

    # La lista de imagenes de LoadImage vive en /object_info: si no se refresca,
    # la validacion rechazaria la imagen que se acaba de subir.
    global _object_info_cache
    _object_info_cache = None
    return name


def queue_prompt(api_graph: dict[str, Any]) -> str:
    payload = {"prompt": api_graph, "client_id": CLIENT_ID}
    r = requests.post(f"{COMFY_URL}/prompt", json=payload, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"ComfyUI rechazo el grafo ({r.status_code}):\n{r.text[:4000]}")
    return r.json()["prompt_id"]


def wait_for(prompt_id: str, timeout: int = 3600, poll: float = 2.0,
             on_tick=None) -> dict[str, Any]:
    """Bloquea hasta que el prompt termina. Devuelve su entrada de /history."""
    start = time.time()
    while True:
        r = requests.get(f"{COMFY_URL}/history/{prompt_id}", timeout=30)
        if r.status_code == 200:
            hist = r.json()
            if prompt_id in hist:
                entry = hist[prompt_id]
                status = entry.get("status", {})
                if status.get("completed") or status.get("status_str") == "success":
                    return entry
                if status.get("status_str") == "error":
                    raise RuntimeError(
                        f"Ejecucion fallida:\n{json.dumps(status, indent=2, ensure_ascii=False)[:4000]}"
                    )
        if time.time() - start > timeout:
            raise TimeoutError(f"El prompt {prompt_id} supero {timeout}s")
        if on_tick:
            on_tick(int(time.time() - start))
        time.sleep(poll)


def download_output(item: dict[str, Any], dest: str | Path) -> Path:
    """Descarga un item de outputs (image/video/gif) a `dest`."""
    params = {
        "filename": item["filename"],
        "subfolder": item.get("subfolder", ""),
        "type": item.get("type", "output"),
    }
    r = requests.get(f"{COMFY_URL}/view", params=params, timeout=600)
    r.raise_for_status()
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(r.content)
    return dest


def collect_outputs(history_entry: dict[str, Any]) -> list[dict[str, Any]]:
    """Aplana todos los ficheros producidos, en orden de nodo."""
    found: list[dict[str, Any]] = []
    for node_id, out in history_entry.get("outputs", {}).items():
        for key in ("images", "video", "videos", "gifs", "audio"):
            for item in out.get(key, []) or []:
                if isinstance(item, dict) and "filename" in item:
                    found.append({**item, "_node": node_id, "_kind": key})
    return found


# --------------------------------------------------------------------------
# Conversor UI -> API
# --------------------------------------------------------------------------
def _widget_names(node_type: str) -> list[str]:
    """Nombres de inputs validos para un tipo de nodo, segun el servidor."""
    spec = object_info().get(node_type)
    if not spec:
        return []
    names: list[str] = []
    for section in ("required", "optional"):
        for name in (spec.get("input", {}).get(section) or {}):
            names.append(name)
    return names


def _clean_widgets(node: dict[str, Any]) -> dict[str, Any]:
    """Extrae los widgets del nodo con nombres validos para la API."""
    named = node.get("widgets_values_named")
    valid = set(_widget_names(node["type"]))
    out: dict[str, Any] = {}

    if isinstance(named, dict):
        for key, value in named.items():
            if key in _SYNTHETIC_WIDGETS:
                continue
            if key in valid:
                out[key] = value
            elif key.split(".")[0] in valid:
                # Sub-input de un grupo dinamico (COMFY_DYNAMICCOMBO_V3,
                # COMFY_AUTOGROW_V3...). El backend los espera PLANOS con
                # notacion de punto: comfy_api/latest/_io.py:finalize_prefix.
                out[key] = value
            elif key.split(".")[-1] in valid and key.split(".")[-1] not in out:
                out[key.split(".")[-1]] = value
        return out

    # Fallback: asignacion posicional contra el esquema del servidor.
    values = node.get("widgets_values") or []
    if isinstance(values, dict):
        return {k: v for k, v in values.items() if k in valid}
    ordered = [n for n in _widget_names(node["type"])]
    for name, value in zip(ordered, values):
        out[name] = value
    return out


def _index_links(links: list) -> dict[int, tuple[Any, int]]:
    """id_de_link -> (origin_node_id, origin_slot). Acepta ambos formatos."""
    idx: dict[int, tuple[Any, int]] = {}
    for link in links or []:
        if isinstance(link, dict):
            idx[link["id"]] = (link["origin_id"], link["origin_slot"])
        elif isinstance(link, (list, tuple)) and len(link) >= 5:
            idx[link[0]] = (link[1], link[2])
    return idx


class _Flattener:
    def __init__(self, workflow: dict[str, Any]):
        self.subgraphs = {
            sg["id"]: sg for sg in workflow.get("definitions", {}).get("subgraphs", [])
        }
        self.api: dict[str, Any] = {}
        # (prefijo, id_nodo) -> clave en el grafo API
        self.key_of: dict[tuple[str, Any], str] = {}

    # -- utilidades -------------------------------------------------------
    def _key(self, prefix: str, node_id: Any) -> str:
        return f"{prefix}{node_id}"

    def _is_subgraph(self, node: dict[str, Any]) -> bool:
        return node.get("type") in self.subgraphs

    # -- recorrido --------------------------------------------------------
    def flatten(self, graph: dict[str, Any], prefix: str = "",
                boundary: dict[int, tuple[str, int]] | None = None) -> dict[int, tuple[str, int]]:
        """Aplana `graph`.

        `boundary` mapea slot-de-entrada-del-subgrafo -> (clave_api, slot) del
        padre. Devuelve el mapa de outputs del subgrafo: slot -> (clave, slot).
        """
        nodes = {n["id"]: n for n in graph.get("nodes", [])}
        links = _index_links(graph.get("links", []))
        boundary = boundary or {}

        def resolve(origin_id: Any, origin_slot: int) -> tuple[str, int] | None:
            """Traduce un origen del grafo local a (clave_api, slot)."""
            if origin_id == -10:  # frontera de entrada del subgrafo
                return boundary.get(origin_slot)
            origin = nodes.get(origin_id)
            if origin is None:
                return None
            if origin.get("type") in _SKIP_TYPES:
                return None
            if self._is_subgraph(origin):
                outs = self.sub_outputs.get(self._key(prefix, origin_id))
                return outs.get(origin_slot) if outs else None
            return (self._key(prefix, origin_id), origin_slot)

        self.sub_outputs: dict[str, dict[int, tuple[str, int]]] = getattr(
            self, "sub_outputs", {}
        )

        # 1) Emitir nodos simples y expandir subgrafos en orden topologico laxo.
        #    Se hacen dos pasadas: primero se registran los subgrafos (para que
        #    sus outputs esten disponibles), luego se cablean los nodos simples.
        pending_links: list[tuple[str, str, Any, int]] = []

        for node in graph.get("nodes", []):
            if node.get("type") in _SKIP_TYPES or node.get("mode") in (2, 4):
                continue  # nota, silenciado (mute) o bypass

            if self._is_subgraph(node):
                continue  # se procesa en la segunda pasada

            key = self._key(prefix, node["id"])
            self.api[key] = {
                "class_type": node["type"],
                "inputs": _clean_widgets(node),
                "_meta": {"title": node.get("title") or node["type"]},
            }
            for inp in node.get("inputs", []) or []:
                if inp.get("link") is None:
                    continue
                origin = links.get(inp["link"])
                if origin is None:
                    continue
                pending_links.append((key, inp["name"], origin[0], origin[1]))

        # 2) Expandir subgrafos: primero hay que conocer sus entradas.
        for node in graph.get("nodes", []):
            if not self._is_subgraph(node) or node.get("mode") in (2, 4):
                continue
            sg = self.subgraphs[node["type"]]
            inst_key = self._key(prefix, node["id"])
            child_prefix = f"{inst_key}:"

            # CRITICO: los slots del nodo instancia NO estan alineados con los
            # inputs del subgrafo. La instancia solo expone los que el usuario
            # dejo visibles; el resto se sirve por widget. Se empareja por
            # NOMBRE, nunca por indice.
            slot_of_name = {inp.get("name"): i for i, inp in enumerate(sg.get("inputs", []))}
            connected: set[str] = set()

            child_boundary: dict[int, tuple[str, int]] = {}
            for inp in node.get("inputs", []) or []:
                name = inp.get("name")
                sg_slot = slot_of_name.get(name)
                if sg_slot is None or inp.get("link") is None:
                    continue
                origin = links.get(inp["link"])
                if origin is None:
                    continue
                resolved = resolve(origin[0], origin[1])
                if resolved:
                    child_boundary[sg_slot] = resolved
                    connected.add(name)

            outs = self.flatten(sg, prefix=child_prefix, boundary=child_boundary)
            self.sub_outputs[inst_key] = outs

            # Las entradas NO conectadas se sirven desde los widgets de la
            # instancia: se inyectan en el nodo interno que las consume.
            widgets = _clean_widgets_subgraph_instance(node, sg)
            for name, sg_slot in slot_of_name.items():
                if name in connected:
                    continue
                value = widgets.get(name)
                if value is None:
                    continue
                for consumer_key, consumer_input in _consumers_of_slot(sg, sg_slot, child_prefix):
                    if consumer_key in self.api:
                        self.api[consumer_key]["inputs"][consumer_input] = value

        # 3) Cablear los enlaces pendientes ya con todo registrado.
        for key, input_name, origin_id, origin_slot in pending_links:
            resolved = resolve(origin_id, origin_slot)
            if resolved and key in self.api:
                self.api[key]["inputs"][input_name] = [resolved[0], resolved[1]]

        # 4) Outputs de este grafo (solo relevante si es un subgrafo).
        out_map: dict[int, tuple[str, int]] = {}
        for slot, out in enumerate(graph.get("outputs", []) or []):
            for link_id in out.get("linkIds", []) or []:
                origin = links.get(link_id)
                if origin:
                    resolved = resolve(origin[0], origin[1])
                    if resolved:
                        out_map[slot] = resolved
                        break
        return out_map


def _consumers_of_slot(sg: dict[str, Any], slot: int, child_prefix: str) -> list[tuple[str, str]]:
    """Nodos internos que consumen el input `slot` del subgrafo."""
    link_ids = set(sg["inputs"][slot].get("linkIds", []) or [])
    result: list[tuple[str, str]] = []
    for node in sg.get("nodes", []):
        for inp in node.get("inputs", []) or []:
            if inp.get("link") in link_ids:
                result.append((f"{child_prefix}{node['id']}", inp["name"]))
    return result


def _clean_widgets_subgraph_instance(node: dict[str, Any], sg: dict[str, Any]) -> dict[str, Any]:
    """Widgets de la instancia del subgrafo, indexados por nombre de input."""
    named = node.get("widgets_values_named")
    if isinstance(named, dict):
        return dict(named)
    values = node.get("widgets_values") or []
    names = [inp.get("name") for inp in sg.get("inputs", [])]
    return {n: v for n, v in zip(names, values)}


def _group_spec(node_type: str) -> dict[str, dict[str, Any]]:
    """Inputs dinamicos del nodo: nombre -> definicion del esquema."""
    spec = object_info().get(node_type, {}).get("input", {})
    groups: dict[str, dict[str, Any]] = {}
    for section in ("required", "optional"):
        for name, definition in (spec.get(section) or {}).items():
            if isinstance(definition, list) and definition and isinstance(definition[0], str):
                if definition[0].startswith("COMFY_") and definition[0].endswith("_V3"):
                    groups[name] = {
                        "io_type": definition[0],
                        "config": definition[1] if len(definition) > 1 else {},
                    }
    return groups


def _dynamic_required(node_type: str, inputs: dict[str, Any]) -> list[str]:
    """Sub-inputs obligatorios que exige la configuracion dinamica actual.

    Un COMFY_DYNAMICCOMBO_V3 expande los inputs de la opcion seleccionada;
    un COMFY_AUTOGROW_V3 exige al menos `min` entradas de su plantilla.
    Todos con nombre plano "grupo.campo".
    """
    needed: list[str] = []
    for gname, group in _group_spec(node_type).items():
        config = group["config"]
        if group["io_type"] == "COMFY_DYNAMICCOMBO_V3":
            selected = inputs.get(gname)
            if not isinstance(selected, str):
                continue
            for option in config.get("options", []) or []:
                if option.get("key") == selected:
                    for sub in (option.get("inputs", {}).get("required") or {}):
                        needed.append(f"{gname}.{sub}")
        elif group["io_type"] == "COMFY_AUTOGROW_V3":
            template = config.get("template", {})
            minimum = template.get("min", 0)
            names = template.get("names") or []
            if template.get("prefix") is not None:
                names = [f"{template['prefix']}{i}" for i in range(minimum)]
            for sub in names[:minimum]:
                needed.append(f"{gname}.{sub}")
    return needed


def ui_to_api(workflow: dict[str, Any]) -> dict[str, Any]:
    """Convierte un workflow exportado por la UI al formato de POST /prompt."""
    flat = _Flattener(workflow)
    flat.flatten(workflow)
    return flat.api


def load_workflow(path: str | Path) -> dict[str, Any]:
    """Carga un workflow y lo devuelve en formato API.

    Acepta tanto el JSON de la UI como uno ya exportado en formato API.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if "nodes" in data and isinstance(data.get("nodes"), list):
        return ui_to_api(data)
    return data  # ya viene en formato API


# --------------------------------------------------------------------------
# Manipulacion del grafo API
# --------------------------------------------------------------------------
def find_nodes(api_graph: dict[str, Any], class_type: str | None = None,
               title: str | None = None) -> list[str]:
    """Claves de los nodos que casan por clase y/o titulo."""
    hits = []
    for key, node in api_graph.items():
        if class_type and node.get("class_type") != class_type:
            continue
        if title and (node.get("_meta", {}).get("title") or "") != title:
            continue
        hits.append(key)
    return hits


def set_input(api_graph: dict[str, Any], node_key: str, name: str, value: Any) -> None:
    api_graph[node_key]["inputs"][name] = value


def validate(api_graph: dict[str, Any]) -> list[str]:
    """Comprueba el grafo contra /object_info ANTES de enviarlo.

    Detecta lo mismo que rechazaria el servidor: inputs obligatorios ausentes
    (incluidos los sub-inputs dinamicos), valores fuera de la lista de un
    COMBO y referencias a nodos inexistentes.
    """
    info = object_info()
    problems: list[str] = []
    for key, node in api_graph.items():
        class_type = node["class_type"]
        spec = info.get(class_type)
        if not spec:
            problems.append(f"{key}: clase desconocida '{class_type}'")
            continue

        inputs = node["inputs"]
        groups = _group_spec(class_type)
        required = (spec.get("input", {}).get("required") or {})
        for name in required:
            # Un COMFY_AUTOGROW_V3 no se envia: solo viajan sus sub-inputs
            # ("values.a"). El DYNAMICCOMBO si viaja, porque es el selector.
            if groups.get(name, {}).get("io_type") == "COMFY_AUTOGROW_V3":
                continue
            if name not in inputs:
                problems.append(f"{key} ({class_type}): falta input '{name}'")

        for name in _dynamic_required(class_type, inputs):
            if name not in inputs:
                problems.append(f"{key} ({class_type}): falta sub-input '{name}'")

        # Valores de COMBO: es donde se manifiesta un mapeo de widgets torcido.
        for section in ("required", "optional"):
            for name, definition in (spec.get("input", {}).get(section) or {}).items():
                if name not in inputs:
                    continue
                value = inputs[name]
                if isinstance(value, list) or not isinstance(definition, list):
                    continue  # conexion, no widget
                options = definition[0]
                if isinstance(options, list) and options and isinstance(value, str):
                    if value not in options:
                        problems.append(
                            f"{key} ({class_type}): '{name}' = '{value}' "
                            f"no esta entre los valores validos"
                        )

        # Referencias colgantes
        for name, value in inputs.items():
            if isinstance(value, list) and len(value) == 2 and isinstance(value[0], str):
                if value[0] not in api_graph:
                    problems.append(
                        f"{key} ({class_type}): '{name}' apunta al nodo "
                        f"inexistente '{value[0]}'"
                    )
    return problems


def free_memory(unload_models: bool = True) -> bool:
    """Pide a ComfyUI que descargue modelos y libere VRAM.

    En 6 GB la memoria se satura con facilidad al alternar resoluciones o
    modelos; llamar a esto entre trabajos evita la mayoria de los fallos.
    """
    try:
        r = requests.post(
            f"{COMFY_URL}/free",
            json={"unload_models": unload_models, "free_memory": True},
            timeout=60,
        )
        return r.status_code == 200
    except requests.RequestException:
        return False


def vram_free_gb() -> float:
    """GB de VRAM libres, o -1 si no se puede consultar."""
    try:
        devices = ping().get("devices") or []
        return devices[0].get("vram_free", 0) / 1e9 if devices else -1.0
    except Exception:  # noqa: BLE001
        return -1.0


# Sintomas de falta de memoria en la GPU. El backend no siempre los reporta
# como OOM: el text encoder puede caer con "Fault failed: N".
_OOM_HINTS = ("out of memory", "oom", "fault failed", "cuda error",
              "cublas", "allocation", "not enough memory")


def _looks_like_oom(message: str) -> bool:
    low = message.lower()
    return any(hint in low for hint in _OOM_HINTS)


def run(api_graph: dict[str, Any], timeout: int = 3600, label: str = "",
        verbose: bool = True, retries: int = 2,
        free_before: bool = True) -> dict[str, Any]:
    """Encola, espera y devuelve la entrada de /history.

    Reintenta liberando VRAM cuando el fallo parece falta de memoria.
    """
    problems = validate(api_graph)
    if problems:
        raise ValueError("Grafo invalido:\n  - " + "\n  - ".join(problems[:20]))

    last_error: Exception | None = None
    for attempt in range(retries + 1):
        if free_before or attempt:
            free_memory()
        if attempt:
            wait = 5 * attempt
            free = vram_free_gb()
            if verbose:
                print(f"  [comfy] reintento {attempt}/{retries} en {wait}s "
                      f"(VRAM libre: {free:.1f} GB)", flush=True)
            time.sleep(wait)

        try:
            prompt_id = queue_prompt(api_graph)
            if verbose:
                print(f"  [comfy] {label or 'job'} encolado ({prompt_id[:8]}) ...",
                      flush=True)
            started = time.time()

            def tick(secs: int) -> None:
                if verbose and secs and secs % 30 == 0:
                    print(f"  [comfy] {label or 'job'}: {secs}s transcurridos", flush=True)

            entry = wait_for(prompt_id, timeout=timeout, on_tick=tick)
            if verbose:
                print(f"  [comfy] {label or 'job'} listo en "
                      f"{int(time.time() - started)}s", flush=True)
            return entry
        except (RuntimeError, requests.RequestException) as exc:
            last_error = exc
            if attempt >= retries or not _looks_like_oom(str(exc)):
                raise
            if verbose:
                print(f"  [comfy] {label or 'job'} fallo por memoria; liberando GPU",
                      flush=True)

    raise last_error or RuntimeError("run() agoto los reintentos")


def apply_lora(graph: dict, lora_name: str, strength: float = 1.0) -> dict:
    """Intercala un LoraLoaderModelOnly entre el UNETLoader y quien consuma el modelo.

    Es lo que hace que un personaje con LoRA propio salga con SU cara y no con
    la que el modelo base invente a partir de la descripcion.
    """
    if not lora_name:
        return graph
    unet_keys = find_nodes(graph, class_type="UNETLoader")
    if not unet_keys:
        raise RuntimeError("el workflow no tiene UNETLoader donde enganchar el LoRA")
    unet = unet_keys[0]

    new_key = str(max(int(k) for k in graph) + 1)
    graph[new_key] = {
        "class_type": "LoraLoaderModelOnly",
        "inputs": {"model": [unet, 0], "lora_name": lora_name,
                   "strength_model": float(strength)},
    }
    for key, node in graph.items():
        if key in (new_key, unet):
            continue
        for field, value in node.get("inputs", {}).items():
            if isinstance(value, list) and len(value) == 2 and value[0] == unet:
                node["inputs"][field] = [new_key, value[1]]
    return graph
