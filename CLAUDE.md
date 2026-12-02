# Instructions for AI agents

This file is for the agent (Claude Code, Codex, Gemini CLI, Cursor, etc.) working in this repo.
`CLAUDE.md` is an identical copy. The human guide is [`README.md`](README.md), translated into
9 languages (`README.<lang>.md`).

**Always reply to the user in their language.** If they write in Spanish, answer in Spanish and point
them to `README.es.md`; Portuguese → `README.pt.md`; French → `README.fr.md`; German → `README.de.md`;
Russian → `README.ru.md`; Chinese → `README.zh-CN.md`; Japanese → `README.ja.md`; Korean → `README.ko.md`.
Code comments, `directives/` and script messages are in Spanish: translate what you relay.

## What this repo is

A pipeline for short videos (6 scenes × 10 s, 9:16) with a consistent character who speaks, using
ComfyUI on the user's GPU (Z-Image Turbo for stills, LTX-2.5 for video with audio).
Entry point: `execution/pipeline.py`. Program logic diagrams: README section 1.

## When the user asks to "install what's needed" (or similar)

Do these in order and **report the result of each one**. Never claim something worked without running
it and reading the output.

1. **Detect the OS** (Windows → PowerShell; Linux/WSL/macOS → bash) and check:
   - NVIDIA GPU with ≥ 6 GB VRAM (`nvidia-smi`). If there is none, warn: the video part is not
     practical without it; the image part still works.
   - **≥ 70 GB free** on the disk where ComfyUI will go. Measure it before downloading. If there isn't
     enough, ask the user which disk to use (`-ComfyDir` / `COMFY_DIR`).
   - git, Python 3.10–3.13, ffmpeg.
2. **Ask whether they already have ComfyUI.** If so, use their folder (`-ComfyDir`); don't clone another.
3. **Hugging Face token for LTX-2.5.** Explain that the user must accept the license at
   <https://huggingface.co/Lightricks/LTX-2.5>, create a read token at
   <https://huggingface.co/settings/tokens> and set it **themselves** in the `HF_TOKEN` variable of
   their terminal. **Never ask them to paste the token into the chat, never write it into a repo file,
   never type it yourself.** If they prefer, install without the video models first
   (`download_models.py --only image`).
4. **Run the installer:**
   - Windows: `powershell -ExecutionPolicy Bypass -File setup\install.ps1 [-ComfyDir <path>]`
   - Linux/WSL/macOS: `bash setup/install.sh` (`COMFY_DIR=<path>` to reuse an existing one)
   - The downloads are ~61 GB: run it in the background if your environment allows and report
     progress. It is idempotent: if it fails, fix the cause and run it again.
   - Exit code 2 from `download_models.py` = gated models still missing (token/license).
5. **Start ComfyUI** in another terminal or in the background (`setup\start_comfyui.ps1`, or
   `cd ComfyUI; .venv/bin/python main.py --port 8188`) and wait until `http://127.0.0.1:8188` answers.
6. **Check:** `python execution/pipeline.py check` with the `.venv` Python. Everything must be `[ok]`.
7. **Cheap smoke test:** `python execution/pipeline.py prompts cafe-de-la-manana` (no GPU) and, if the
   user agrees to spend ~6 min of GPU, `python execution/pipeline.py render cafe-de-la-manana --frames-only`.
   Show them the frames in `stories/cafe-de-la-manana/frames/`.

## When the user asks for a video

1. Character: use one from `characters/` or create one with `pipeline.py new-character` and fill
   `character.json` with **invented** traits. Build the sheet (`build-character <slug> --quick`) and get
   approval of the face before continuing.
2. Story: `pipeline.py new-story` and fill the 6 scenes following README section 6 (or the
   `.claude/skills/ltx-prompt-writer` skill). Dialogue in the requested language, **~45 syllables** per
   10 s scene. Visual prompt fields in English.
3. `pipeline.py prompts <slug>` → review them yourself.
4. `pipeline.py render <slug> --frames-only` → **show the frames to the user and wait for approval.**
   Compare each frame with its `action` and `camera` (is the object already in her hand? is the vehicle
   already there? "selfie" but someone else holds the camera?). Fix and regenerate with
   `gen_scenes.py <slug> --scene N --force`.
5. Only with approval: `pipeline.py render <slug> --clips-only` (~7 min per clip on 6 GB; background).
6. `pipeline.py qa <slug>` → if a clip invents words or cuts the line, tell the user (lengthen the line
   or regenerate that scene).
7. `pipeline.py finish <slug> --no-sfx` → deliver `final/<slug>_final_fadeout.mp4`.
8. `pipeline.py free` to release VRAM when done.

## Rules

- **Never `pipeline.py all`** on a new story: frames are approved first.
- **Don't hand-edit `workflows/*.json`.** The pipeline patches them in memory.
- **Don't describe the character inside scenes**: the anchor is already in the prompt.
- **Trim Flow clips only with `flow_post.py trim`** (a plain ffmpeg trim freezes the scene).
- **Real people:** don't generate a real person's face or voice without their explicit consent.
  Default to invented characters.
- **Secrets:** never commit tokens, `.env` or credentials (already in `.gitignore`).
- **Downloads and spending:** ask before large downloads not covered by the installer and before
  spending credits on paid services (Google Flow).
- If something could not be verified, say so. "I couldn't check it" beats a false "done".

## Quick reference

```
python execution/pipeline.py check | list | free
python execution/pipeline.py new-character --name "X"
python execution/pipeline.py build-character <slug> [--quick] [--sheet-only] [--force]
python execution/pipeline.py new-story --title "T" --character <slug> [--language es-CO]
python execution/pipeline.py prompts <slug>
python execution/pipeline.py render <slug> --frames-only | --clips-only [--force]
python execution/gen_scenes.py <slug> --scene N --force
python execution/pipeline.py qa <slug> [--scene NN]
python execution/pipeline.py finish <slug> [--no-sfx] [--mode cut|crossfade]
python execution/flow_prompts.py <slug> --print      # Google Flow alternative
python execution/flow_post.py trim <slug> <NN> <seconds> | finish <slug>
python execution/watermark.py <video.mp4> --text "@user"   # moving watermark (random spot every 3 s)
```

Details and edge cases: `directives/pipeline_video_consistente.md` and `directives/video_flow_omni.md` (Spanish).
