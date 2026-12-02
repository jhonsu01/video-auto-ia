# Video Auto IA — consistent-character talking videos on your own GPU

**English** · [Español](README.es.md) · [Português](README.pt.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

Make short vertical videos (~1 minute, 6 scenes × 10 s, 9:16) that always star **the same
character**, who **speaks** with lip-synced voice, using open models on your own GPU
(ComfyUI + Z-Image Turbo + LTX-2.5). Optionally, animate the same local frames in
**Google Flow (Omni)** if you have credits there.

> **Using an AI agent (Claude Code, Codex, Gemini CLI, Cursor…)?** Open it in this folder and say
> *"install what's needed to make videos"*. Its instructions are in [`AGENTS.md`](AGENTS.md)
> (`CLAUDE.md` is the same file): it installs everything, checks the setup and walks you through
> your first video.

> **The diagrams are zoomable.** They are Mermaid charts: on GitHub, hover over one and use the
> **zoom / pan / fullscreen** buttons to follow the program logic.


## Example result

The bundled example, generated with this repo on an RTX 3050 (6 GB): the character sheet of **Lucía** (7 shots, 10 min) and the 6 first frames of **Café de la mañana** (7 min), same face in every scene.

<p align="center"><img src="docs/img/cafe_frames.jpg" alt="The 6 first frames" width="100%"></p>

<details><summary>Character sheet</summary>

<p align="center"><img src="docs/img/lucia_avatar_sheet.jpg" alt="Character sheet" width="600"></p>

</details>


## Comparison: local LTX-2.5 vs Google Flow

Same character, same story, same 6 local first frames. Only the animation engine changes.

|  | Local (ComfyUI + LTX-2.5) | Google Flow (Omni 1.2 Flash) |
| --- | --- | --- |
| **Video** | [Watch on YouTube](https://youtube.com/shorts/5-SMrynxOa0) | [Watch on YouTube](https://youtube.com/shorts/HnWc9gOaj90) |
| **Cost** | 0 (your GPU and electricity) | 144 Flow credits (6 × 8 s) |
| **Generation time** | 47 min of clips (+ 7 min of frames) | ~2 min of clips (+ 7 min of frames) |
| **Output** | 60 s · 576×1024 · 6 × 10 s | 48 s · 720×1280 · 6 × 8 s |
| **Speech (Whisper QA)** | 93–100 % match; lines end at 3.8–5.3 s of 10 s | 93–100 % match; lines fill 5.7–7.3 s of 8 s |
| **Privacy / limits** | Everything stays on your PC | Cloud; rejects swimwear frames |
| **Guide** | [directives/pipeline_video_consistente.md](directives/pipeline_video_consistente.md) | [directives/video_flow_omni.md](directives/video_flow_omni.md) |

Both videos carry a moving watermark added with `execution/watermark.py` (`--text "@your_user"`): it jumps to a random position every 3 s with a fade, so it can't be cropped out.

---

## Contents

1. [How it works](#1-how-it-works)
2. [Requirements](#2-requirements)
3. [Installation](#3-installation)
4. [Start and check](#4-start-and-check)
5. [Your first video, step by step](#5-your-first-video-step-by-step)
6. [Writing a good `story.json`](#6-writing-a-good-storyjson)
7. [Finishing: audio QA, sound effects, zoom](#7-finishing-audio-qa-sound-effects-zoom)
8. [Alternative: Google Flow (Omni)](#8-alternative-google-flow-omni)
9. [Rules that save hours of GPU time](#9-rules-that-save-hours-of-gpu-time)
10. [Troubleshooting](#10-troubleshooting)
11. [Repository layout](#11-repository-layout)

---

## 1. How it works

### 1.1 The whole pipeline

```mermaid
flowchart LR
  subgraph C["1 · Character (once)"]
    CJ["character.json<br/>traits + seed"] --> ZI["Z-Image Turbo<br/>fixed seed"]
    ZI --> SH["reference shots"] --> AS["avatar_sheet.png"]
  end
  subgraph S["2 · Story"]
    SJ["story.json<br/>6 scenes"] --> PB["prompt_ltx.py<br/>5-block prompt"]
  end
  CJ -. "identity anchor" .-> PB
  PB --> FF["Z-Image<br/>first frame per scene"]
  FF --> RV{"You review<br/>the 6 frames"}
  RV -- "wrong" --> SJ
  RV -- "approved" --> LTX["LTX-2.5 image-to-video<br/>10 s clip + voice"]
  LTX --> QA{"qa_audio.py<br/>Whisper: right line?"}
  QA -- "invented words" --> SJ
  QA -- "ok" --> FIN["finish<br/>ffmpeg montage + fade"]
  FIN --> OUT[("final_fadeout.mp4")]
```

**The character's face lives in the seed.** Each scene first gets a still frame (Z-Image, same
seed + identity anchor), you approve it, and only then LTX-2.5 animates it with voice and sound.
LTX animates what it receives: a good frame is 90 % of a good clip.

### 1.2 How each scene prompt is built

```mermaid
flowchart TB
  A["character.json → identity anchor<br/>face, hair, skin, body, signature details"] --> P
  W["wardrobe key → outfit"] --> P
  L["location + props<br/>recurring objects keep one description"] --> P
  X["action + camera<br/>one camera move"] --> P
  Y["lighting + atmosphere + style"] --> P
  Z["Audio: language + exact line<br/>+ 'silent after the line' + sfx + music"] --> P
  B["beats → timeline<br/>00:00-00:03 · 00:03-00:07 · 00:07-00:10"] --> P
  P["final LTX prompt (English)"] --> G1["Z-Image: first frame<br/>(location, pose, framing)"]
  P --> G2["LTX-2.5: the 10 s clip"]
```

### 1.3 Code map

```mermaid
flowchart LR
  CLI["pipeline.py<br/>check · list · free<br/>new-character · build-character<br/>new-story · prompts<br/>render · qa · finish"]
  CLI --> CH["character.py<br/>Character, anchor()"]
  CLI --> ST["story.py<br/>Story, scenes, paths"]
  CLI --> GC["gen_character.py<br/>reference shots"]
  CLI --> AV["build_avatar_sheet.py<br/>sheet PNG"]
  CLI --> GS["gen_scenes.py<br/>frames + clips"]
  CLI --> QA["qa_audio.py<br/>Whisper check"]
  CLI --> SX["stitch.py · sfx.py<br/>ffmpeg"]
  GS --> PL["prompt_ltx.py<br/>build_prompt()"]
  GC --> API
  GS --> API["comfy_api.py<br/>UI JSON → API graph<br/>upload · run · free VRAM"]
  API -- "HTTP :8188" --> COMFY[("ComfyUI<br/>workflows/*.json")]
  PL --> CH
  ST --> CH
```

---

## 2. Requirements

| Resource | Tested minimum | Notes |
| --- | --- | --- |
| GPU | NVIDIA with **6 GB VRAM** (RTX 3050) | More VRAM = faster. Without NVIDIA, LTX-2.5 is not practical |
| RAM | 32 GB (64 GB recommended) | Models that don't fit in VRAM are offloaded to RAM |
| Disk | **~70 GB free** | 61 GB of models + ComfyUI + your videos |
| OS | Windows 10/11, Linux or WSL2 | macOS only for the image part |
| Software | Git, Python 3.10–3.13, ffmpeg | The installer checks everything (installs ffmpeg on Windows) |
| Account | [Hugging Face](https://huggingface.co) (free) | LTX-2.5 models require accepting their license |

**Measured on an RTX 3050 6 GB** (576×1024, 24 fps): one frame ~1 min · one 10 s clip ~7 min ·
full 6-scene video ~50 min · character sheet (17 shots) ~12 min.

---

## 3. Installation

```mermaid
flowchart TB
  A["git clone"] --> B["accept LTX-2.5 license<br/>+ HF_TOKEN"]
  B --> C["setup/install.ps1 · install.sh"]
  C --> C1["check git · python · ffmpeg · GPU"]
  C1 --> C2["clone ComfyUI<br/>+ PyTorch CUDA venv"]
  C2 --> C3[".venv for the pipeline"]
  C3 --> C4["download_models.py<br/>reads models from workflows/*.json"]
  C4 --> D["start ComfyUI"] --> E["pipeline.py check ✔"]
```

### 3.1 Clone

```powershell
git clone https://github.com/jhonsu01/video-auto-ia.git
cd video-auto-ia
```

### 3.2 LTX-2.5 license and token

1. Sign in at <https://huggingface.co/Lightricks/LTX-2.5> and accept the license.
2. Create a **read** token at <https://huggingface.co/settings/tokens>.
3. Set it in your terminal before installing (never save it in a repo file):

```powershell
$env:HF_TOKEN = "hf_your_token"
```

```bash
export HF_TOKEN=hf_your_token
```

### 3.3 Run the installer

```powershell
powershell -ExecutionPolicy Bypass -File setup\install.ps1
```

```bash
bash setup/install.sh
```

| I want to… | Command |
| --- | --- |
| Use a ComfyUI I already have | `setup\install.ps1 -ComfyDir "D:\ComfyUI"` · `COMFY_DIR=/path bash setup/install.sh` |
| Install without models for now | `-SkipModels` · `--skip-models` |
| Download the models later | `.venv\Scripts\python setup\download_models.py --comfy .\ComfyUI` |
| Image part only (24 GB) | `... download_models.py --comfy .\ComfyUI --only image` |

It is **idempotent**: if something fails (network, token), fix it and run it again — it skips what
is done and resumes partial downloads.

---

## 4. Start and check

Keep ComfyUI running in **another terminal**:

```powershell
powershell -ExecutionPolicy Bypass -File setup\start_comfyui.ps1
```

```bash
cd ComfyUI && .venv/bin/python main.py --port 8188
```

In your working terminal, activate the pipeline environment and check:

```powershell
.venv\Scripts\Activate.ps1
python execution/pipeline.py check
```

Everything should say `[ok]`. If ComfyUI uses another port: `$env:COMFY_URL = "http://127.0.0.1:8189"`.

---

## 5. Your first video, step by step

The repo ships an example: the invented character **Lucía** (`characters/lucia/`) and the story
**Café de la mañana** (`stories/cafe-de-la-manana/`, dialogue in Spanish). Use them first, then
create your own — dialogue can be in any language LTX-2.5 speaks.

**Step 1 — Character.** `python execution/pipeline.py new-character --name "Lucia"` creates
`characters/<slug>/character.json`. What fixes the identity:

| Field | Purpose |
| --- | --- |
| `seed` | **The face lives in the seed.** Same seed + same traits = same person |
| `identity`, `face`, `hair`, `skin`, `body` | Concrete physical traits, in English |
| `signature_details` | 2–3 visible **anchors** (glasses, freckles, an earring), written **by count** ("exactly one silver stud in each earlobe") |
| `wardrobe` | Outfits by key (`default`, `casual`, `work`…); scenes pick them by name |
| `negative_prompt`, `style` | What must never appear, and the photographic finish |
| `audio.voice` | How the voice sounds (LTX generates it from this) |

**Step 2 — Character sheet.**

```powershell
python execution/pipeline.py build-character lucia --quick    # 7 shots, ~5 min
```

Check `characters/lucia/avatar_sheet.png`. **If you don't like the face, change the seed or traits
now** — everything else inherits it.

**Step 3 — Story.** `python execution/pipeline.py new-story --title "My story" --character lucia --language en-US`
and fill the 6 scenes (see [section 6](#6-writing-a-good-storyjson)). In Claude Code, the bundled
skill **`ltx-prompt-writer`** (`.claude/skills/`) writes it from a one-line idea.

**Step 4 — Read the prompts (free, no GPU).** `python execution/pipeline.py prompts cafe-de-la-manana`

**Step 5 — Frames only, then review.**

```powershell
python execution/pipeline.py render cafe-de-la-manana --frames-only     # ~1 min per scene
```

Open `stories/cafe-de-la-manana/frames/` and check **each** image against its scene: same person in
all 6? right outfit? does the action make sense (if the scene says she "picks up the mug", the mug
can't already be in her hand)? same recurring objects? Regenerate what fails:

```powershell
python execution/gen_scenes.py cafe-de-la-manana --scene 3 --force
```

**Step 6 — Clips (the slow part).** `python execution/pipeline.py render cafe-de-la-manana --clips-only`
(~7 min per clip). If it stops, run it again: it skips what exists.

**Step 7 — Audio check and montage.**

```powershell
python execution/pipeline.py qa cafe-de-la-manana
python execution/pipeline.py finish cafe-de-la-manana --no-sfx
python execution/pipeline.py free
```

Output in `stories/<slug>/final/`: `_final.mp4` (clean montage), `_final_fadeout.mp4` (+ fade to
black — **usually the one you publish**), `_final_sfx.mp4` (+ sound effects, if you add them).

---

## 6. Writing a good `story.json`

| Field | Example | Tip |
| --- | --- | --- |
| `location` | `in a small sunny apartment kitchen in the morning` | Repeat it verbatim for the same place |
| `wardrobe` | `default` | A key of the character's `wardrobe` |
| `first_frame` | `smiling at the camera with a mug in both hands` | The **starting** pose (what the frame shows) |
| `first_frame_framing` | `medium close-up at eye level` | Bigger face in frame = better mouth |
| `action` | `lifts the mug toward the camera and talks` | What happens during the 10 s |
| `camera` | `stays static in a medium close-up` | **One** camera move only |
| `lighting`, `atmosphere` | `warm golden morning sunlight from the left` | Same within a location |
| `dialogue.line` | the exact spoken line | **~45 syllables** for 10 s |
| `beats` | 3 moments of ~3 s | Orders the action in time |
| `props` | `["mug"]` | Keys of objects defined in the story's `props` |
| `negative` | `text on screen, subtitles` | What this scene must NOT show |

- **Don't describe the character inside scenes.** The anchor already leads the prompt; repeating it
  makes the model average two descriptions and the face drifts.
- **The line must fill the clip** (~45 syllables in 10 s). If it is short, the model **invents
  words** at the end.
- **Recurring objects get their own anchor** in `props`, or the taxi is yellow in one scene and white
  in the next.
- **An object doesn't change hands within a clip.** The handover goes in the cut.
- **Actions across two spaces** (car window, doorway): state where the body is, where the camera is
  and what separates them, and put the wrong reading in `negative`.
- **Against a repeated error, change the composition**; don't pile up negatives.
- **Never ask a vehicle to "drive away"**: the model reverses it. The car stays; the person walks off.

---

## 7. Finishing: audio QA, sound effects, zoom

| Tool | Command | What for |
| --- | --- | --- |
| Audio QA | `python execution/qa_audio.py --story <slug>` | Whisper transcription vs script: cut lines, invented words |
| Sound effects | `python execution/sfx.py --catalogo` | Put your own `.mp3` in `sfx/` (see `sfx/README.md`) and declare them per scene (`sfx_clips`) |
| Edit zoom | `python execution/edit_zoom.py <slug>` | Push-in as an editing effect on the good take |
| Close-up by crop | `python execution/closeup_crop.py <slug> --scenes 02 04` | 9:16 close-up cropped from the generated clip |
| Mouth refine | `python execution/face_refine.py ...` | Advanced: needs extra ComfyUI nodes (see the script header) |

---

## 8. Alternative: Google Flow (Omni)

```mermaid
flowchart LR
  F["pipeline.py render --frames-only<br/>local frames (free)"] --> R{"review"}
  R --> P["flow_prompts.py --print<br/>prompts for Flow"]
  P --> G["Google Flow · Omni<br/>Frames mode · 9:16 · 8-10 s"]
  G --> D["save as clips/scene_NN.mp4"]
  D --> Q["qa_audio.py"]
  Q -- "repeats the line" --> T["flow_post.py trim"]
  T --> Q
  Q -- "ok" --> FN["flow_post.py finish<br/>montage · -15.5 LUFS · freeze check"]
```

Same local frames, but Omni generates motion and voice (faster, better audio, paid credits). Full
procedure, measured costs and known failures in [`directives/video_flow_omni.md`](directives/video_flow_omni.md).
Flow **rejects swimwear frames** — use covered outfits. To trim a Flow clip always use
`flow_post.py trim`: a plain ffmpeg trim **freezes** that scene in the final montage.

---

## 9. Rules that save hours of GPU time

1. **Never `pipeline.py all` on a new story.** Frames first, review, then clips.
2. **Consistency lives in the first frame.** If the frame's face is wrong, no prompt fixes it.
3. **Fixed seed ≠ guaranteed identical face.** It is "social-media" consistency; for strong
   continuity, train a character LoRA from the sheet shots.
4. **576×1024 at 24 fps** is the sweet spot for 6 GB (448×832 is faster). Resolution must be a
   **multiple of 64**.
5. **Mouth detail depends on face size in frame**, not on total resolution: frame tighter for dialogue.
6. **Don't hand-edit `workflows/*.json`.** They are templates the pipeline patches in memory.

---

## 10. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `ComfyUI no responde` in `check` | Not running or another port | `setup\start_comfyui.ps1`, or set `COMFY_URL` |
| `[TOKEN]` when downloading | LTX-2.5 license not accepted or no `HF_TOKEN` | Section 3.2, then rerun `download_models.py` |
| `CUDA out of memory` / stops midway | VRAM full | Close other GPU apps, `pipeline.py free`, rerun (skips done work) |
| Clip invents words after the line | Line too short | ~45 syllables; `qa` detects it |
| Face changes between scenes | Character described in the scene, or seed changed | Remove physical traits from scenes |
| A scene is frozen in the final | Clip trimmed with another time base | Use `flow_post.py trim` |
| Video is 448×832 when asking 480×864 | Not a multiple of 64 | Use multiples of 64 |
| `PatchedRandomNoise` missing | `noise_patches` in the character file | Remove it (needs a custom node not included) |

---

## 11. Repository layout

```
video-auto-ia/
├── README*.md                guide in 9 languages
├── AGENTS.md / CLAUDE.md     instructions for AI agents (install + operate)
├── setup/                    install.ps1 · install.sh · start_comfyui.ps1 · download_models.py
├── workflows/                ComfyUI templates (Z-Image, LTX-2.5) — don't edit by hand
├── execution/                pipeline scripts (entry point: pipeline.py)
├── directives/               detailed procedures and edge cases (Spanish)
├── characters/<slug>/        character.json (+ generated shots and sheet)
├── stories/<slug>/           story.json (+ generated prompts, frames, clips, final)
├── sfx/                      your sound effects (not included)
└── .claude/skills/           ltx-prompt-writer skill for writing stories
```

Generated files (shots, frames, clips, finals, models, ComfyUI) are git-ignored. Code comments and
`directives/` are in Spanish; script messages too.

## Responsible use

Use **invented** characters. Don't generate the face or voice of real people without their consent.
Respect the licenses of the models (Z-Image, LTX-2.5, Gemma) and of any sounds you add. Label
AI-generated content where platforms require it.

## License

Code under [MIT](LICENSE). The models and ComfyUI have their own licenses.
