# Video Auto IA — 내 GPU에서 같은 캐릭터가 말하는 영상 만들기

[English](README.md) · [Español](README.es.md) · [Português](README.pt.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · **한국어**

세로형 짧은 영상(약 1분, 6장면 × 10초, 9:16)을 만듭니다. 주인공은 **항상 같은 캐릭터**이며,
목소리와 입 모양이 맞춰진 상태로 **말을 합니다**. 모든 작업은 내 GPU에서 오픈 모델로 돌아갑니다
(ComfyUI + Z-Image Turbo + LTX-2.5). 크레딧이 있다면 같은 로컬 이미지를 **Google Flow(Omni)**에서
애니메이션으로 만들 수도 있습니다.

> **AI 에이전트(Claude Code, Codex, Gemini CLI, Cursor 등)를 쓰나요?** 이 폴더에서 열고
> *"영상을 만드는 데 필요한 것을 설치해 줘"* 라고 말하세요. 에이전트용 지침은 [`AGENTS.md`](AGENTS.md)
> (`CLAUDE.md`는 같은 파일)에 있습니다. 모든 것을 설치하고, 환경을 점검하고, 첫 영상까지 안내합니다.

> **다이어그램은 확대·축소할 수 있습니다.** Mermaid 차트이므로 GitHub에서 마우스를 올리고
> **확대 / 이동 / 전체 화면** 버튼으로 프로그램의 흐름을 따라가 보세요.


## 결과 예시

포함된 예제를 이 저장소로 RTX 3050(6 GB)에서 생성한 결과입니다. **Lucía**의 캐릭터 시트(7장, 10분)와 **Café de la mañana**의 첫 프레임 6장(7분)이며, 모든 장면에서 같은 얼굴입니다.

<p align="center"><img src="docs/img/cafe_frames.jpg" alt="첫 프레임 6장" width="100%"></p>

<details><summary>캐릭터 시트</summary>

<p align="center"><img src="docs/img/lucia_avatar_sheet.jpg" alt="캐릭터 시트" width="600"></p>

</details>


## 비교: 로컬 LTX-2.5 vs Google Flow

같은 캐릭터, 같은 스토리, 같은 로컬 첫 프레임 6장. 애니메이션 엔진만 다릅니다.

|  | 로컬 (ComfyUI + LTX-2.5) | Google Flow (Omni 1.2 Flash) |
| --- | --- | --- |
| **영상** | [YouTube에서 보기](https://youtube.com/shorts/hplyGfCUJx0) | [YouTube에서 보기](https://youtube.com/shorts/HnWc9gOaj90) |
| **비용** | 0 (내 GPU와 전기료) | Flow 크레딧 144 (6 × 8초) |
| **생성 시간** | 클립 47분 (+ 프레임 7분) | 클립 약 2분 (+ 프레임 7분) |
| **결과물** | 60초 · 576×1024 · 6 × 10초 | 48초 · 720×1280 · 6 × 8초 |
| **음성 (Whisper 점검)** | 일치율 93–100%. 10초 중 5.7–8.2초를 대사가 채움 | 일치율 93–100%. 8초 중 5.7–7.3초를 대사가 채움 |
| **개인정보 / 제한** | 모두 내 PC에 남음 | 클라우드. 수영복 이미지는 거부 |
| **가이드** | [directives/pipeline_video_consistente.md](directives/pipeline_video_consistente.md) | [directives/video_flow_omni.md](directives/video_flow_omni.md) |

두 영상 모두 `execution/watermark.py`(`--text "@내_아이디"`)로 넣은 움직이는 워터마크가 있습니다. 3초마다 페이드와 함께 무작위 위치로 옮겨 가서 잘라낼 수 없습니다.

---

## 목차

1. [작동 방식](#1-작동-방식)
2. [요구 사항](#2-요구-사항)
3. [설치](#3-설치)
4. [실행과 점검](#4-실행과-점검)
5. [첫 영상, 단계별로](#5-첫-영상-단계별로)
6. [좋은 `story.json` 작성법](#6-좋은-storyjson-작성법)
7. [마무리: 오디오 점검, 효과음, 줌](#7-마무리-오디오-점검-효과음-줌)
8. [대안: Google Flow(Omni)](#8-대안-google-flowomni)
9. [GPU 시간을 크게 아끼는 규칙](#9-gpu-시간을-크게-아끼는-규칙)
10. [자주 생기는 문제](#10-자주-생기는-문제)
11. [저장소 구조](#11-저장소-구조)

---

## 1. 작동 방식

### 1.1 전체 파이프라인

```mermaid
flowchart LR
  subgraph C["1 · 캐릭터 (한 번만)"]
    CJ["character.json<br/>특징 + 시드"] --> ZI["Z-Image Turbo<br/>고정 시드"]
    ZI --> SH["참조 이미지"] --> AS["avatar_sheet.png"]
  end
  subgraph S["2 · 스토리"]
    SJ["story.json<br/>6장면"] --> PB["prompt_ltx.py<br/>5블록 프롬프트"]
  end
  CJ -. "정체성 앵커" .-> PB
  PB --> FF["Z-Image<br/>장면별 첫 프레임"]
  FF --> RV{"6개 프레임을<br/>직접 검토"}
  RV -- "문제 있음" --> SJ
  RV -- "승인" --> LTX["LTX-2.5 이미지→영상<br/>10초 클립 + 목소리"]
  LTX --> QA{"qa_audio.py<br/>Whisper: 대사가 맞나?"}
  QA -- "없는 말을 지어냄" --> SJ
  QA -- "OK" --> FIN["finish<br/>ffmpeg 편집 + 페이드"]
  FIN --> OUT[("final_fadeout.mp4")]
```

**캐릭터의 얼굴은 시드에 담겨 있습니다.** 각 장면은 먼저 정지 프레임(Z-Image, 같은 시드 + 정체성 앵커)을
만들고, 승인한 뒤에야 LTX-2.5가 목소리와 소리를 넣어 움직입니다. LTX는 받은 그림을 움직일 뿐이므로,
좋은 프레임이 좋은 클립의 90%를 결정합니다.

### 1.2 장면 프롬프트가 만들어지는 방식

```mermaid
flowchart TB
  A["character.json → 정체성 앵커<br/>얼굴, 머리, 피부, 체형, 특징적인 디테일"] --> P
  W["의상 키 → 옷"] --> P
  L["장소 + 소품<br/>반복되는 소품은 설명 하나로 고정"] --> P
  X["동작 + 카메라<br/>카메라 움직임은 하나"] --> P
  Y["조명 + 분위기 + 스타일"] --> P
  Z["오디오: 언어 + 정확한 대사<br/>+ '대사 후 침묵' + 효과음 + 음악"] --> P
  B["beats → 타임라인<br/>00:00-00:03 · 00:03-00:07 · 00:07-00:10"] --> P
  P["최종 LTX 프롬프트 (영어)"] --> G1["Z-Image: 첫 프레임<br/>(장소, 포즈, 구도)"]
  P --> G2["LTX-2.5: 10초 클립"]
```

### 1.3 코드 지도

```mermaid
flowchart LR
  CLI["pipeline.py<br/>check · list · free<br/>new-character · build-character<br/>new-story · prompts<br/>render · qa · finish"]
  CLI --> CH["character.py<br/>Character, anchor()"]
  CLI --> ST["story.py<br/>Story, 장면, 경로"]
  CLI --> GC["gen_character.py<br/>참조 이미지"]
  CLI --> AV["build_avatar_sheet.py<br/>캐릭터 시트 PNG"]
  CLI --> GS["gen_scenes.py<br/>프레임 + 클립"]
  CLI --> QA["qa_audio.py<br/>Whisper 점검"]
  CLI --> SX["stitch.py · sfx.py<br/>ffmpeg"]
  GS --> PL["prompt_ltx.py<br/>build_prompt()"]
  GC --> API
  GS --> API["comfy_api.py<br/>UI JSON → API 그래프<br/>업로드 · 실행 · VRAM 해제"]
  API -- "HTTP :8188" --> COMFY[("ComfyUI<br/>workflows/*.json")]
  PL --> CH
  ST --> CH
```

---

## 2. 요구 사항

| 항목 | 검증된 최소 사양 | 참고 |
| --- | --- | --- |
| GPU | NVIDIA, **VRAM 6 GB** (RTX 3050) | VRAM이 클수록 빠름. NVIDIA가 아니면 LTX-2.5는 실용적이지 않음 |
| RAM | 32 GB (64 GB 권장) | VRAM에 안 들어가는 모델은 RAM으로 내려감 |
| 디스크 | **약 70 GB 여유** | 모델 61 GB + ComfyUI + 영상 |
| OS | Windows 10/11, Linux, WSL2 | macOS는 이미지 부분만 가능 |
| 소프트웨어 | Git, Python 3.10–3.13, ffmpeg | 설치 스크립트가 모두 점검(Windows에서는 ffmpeg 설치) |
| 계정 | [Hugging Face](https://huggingface.co) (무료) | LTX-2.5 모델은 라이선스 동의가 필요 |

**RTX 3050 6 GB 실측** (576×1024, 24 fps): 프레임 1장 약 1분 · 10초 클립 약 7분 ·
6장면 영상 전체 약 50분 · 캐릭터 시트(17장) 약 12분.

---

## 3. 설치

```mermaid
flowchart TB
  A["git clone"] --> B["LTX-2.5 라이선스 동의<br/>+ HF_TOKEN"]
  B --> C["setup/install.ps1 · install.sh"]
  C --> C1["git · python · ffmpeg · GPU 점검"]
  C1 --> C2["ComfyUI clone<br/>+ PyTorch CUDA 환경"]
  C2 --> C3["파이프라인용 .venv"]
  C3 --> C4["download_models.py<br/>workflows/*.json에서 모델 목록 읽기"]
  C4 --> D["ComfyUI 실행"] --> E["pipeline.py check ✔"]
```

### 3.1 클론

```powershell
git clone https://github.com/jhonsu01/video-auto-ia.git
cd video-auto-ia
```

### 3.2 LTX-2.5 라이선스와 토큰

1. <https://huggingface.co/Lightricks/LTX-2.5>에 로그인해 라이선스에 동의합니다.
2. <https://huggingface.co/settings/tokens>에서 **읽기** 토큰을 만듭니다.
3. 설치 전에 터미널에 설정합니다(저장소 파일에는 절대 저장하지 마세요):

```powershell
$env:HF_TOKEN = "hf_내_토큰"
```

```bash
export HF_TOKEN=hf_내_토큰
```

### 3.3 설치 스크립트 실행

```powershell
powershell -ExecutionPolicy Bypass -File setup\install.ps1
```

```bash
bash setup/install.sh
```

| 하고 싶은 것 | 명령 |
| --- | --- |
| 이미 있는 ComfyUI 사용 | `setup\install.ps1 -ComfyDir "D:\ComfyUI"` · `COMFY_DIR=/경로 bash setup/install.sh` |
| 모델 없이 먼저 설치 | `-SkipModels` · `--skip-models` |
| 모델은 나중에 다운로드 | `.venv\Scripts\python setup\download_models.py --comfy .\ComfyUI` |
| 이미지 부분만(24 GB) | `... download_models.py --comfy .\ComfyUI --only image` |

**여러 번 실행해도 안전**합니다. 실패하면(네트워크, 토큰 등) 원인을 고치고 다시 실행하세요.
끝난 단계는 건너뛰고, 중간에 멈춘 다운로드는 이어서 받습니다.

---

## 4. 실행과 점검

ComfyUI는 **다른 터미널**에서 계속 실행해 둡니다:

```powershell
powershell -ExecutionPolicy Bypass -File setup\start_comfyui.ps1
```

```bash
cd ComfyUI && .venv/bin/python main.py --port 8188
```

작업 터미널에서 파이프라인 환경을 활성화하고 점검합니다:

```powershell
.venv\Scripts\Activate.ps1
python execution/pipeline.py check
```

모두 `[ok]`가 나와야 합니다. ComfyUI가 다른 포트를 쓰면: `$env:COMFY_URL = "http://127.0.0.1:8189"`.

---

## 5. 첫 영상, 단계별로

저장소에는 예제가 들어 있습니다. 가상의 캐릭터 **Lucía**(`characters/lucia/`)와 스토리
**Café de la mañana**(`stories/cafe-de-la-manana/`, 대사는 스페인어)입니다. 먼저 이것으로 해 보고
그다음 직접 만드세요. 대사는 LTX-2.5가 말할 수 있는 언어라면 무엇이든 됩니다.

**1단계 — 캐릭터.** `python execution/pipeline.py new-character --name "Lucia"`를 실행하면
`characters/<slug>/character.json`이 만들어집니다. 정체성을 정하는 항목:

| 항목 | 역할 |
| --- | --- |
| `seed` | **얼굴은 시드에 담겨 있습니다.** 같은 시드 + 같은 특징 = 같은 사람 |
| `identity`, `face`, `hair`, `skin`, `body` | 구체적인 외모 특징(영어로) |
| `signature_details` | 눈에 띄는 **앵커** 2–3개(안경, 주근깨, 귀걸이)를 **개수로** 적기("exactly one silver stud in each earlobe") |
| `wardrobe` | 키별 의상(`default`, `casual`, `work`…). 장면에서 이름으로 고름 |
| `negative_prompt`, `style` | 절대 나오면 안 되는 것과 사진의 질감 |
| `audio.voice` | 목소리의 느낌(LTX가 이것을 바탕으로 목소리를 만듦) |

**2단계 — 캐릭터 시트.**

```powershell
python execution/pipeline.py build-character lucia --quick    # 7장, 약 5분
```

`characters/lucia/avatar_sheet.png`를 확인하세요. **얼굴이 마음에 들지 않으면 지금 시드나 특징을
바꾸세요.** 이후 모든 것이 이 얼굴을 물려받습니다.

**3단계 — 스토리.** `python execution/pipeline.py new-story --title "나의 이야기" --character lucia --language ko-KR`
를 실행하고 6장면을 채웁니다([6절](#6-좋은-storyjson-작성법) 참고). Claude Code에서는 함께 제공되는 스킬
**`ltx-prompt-writer`**(`.claude/skills/`)가 한 줄 아이디어로 작성해 줍니다.

**4단계 — 프롬프트 읽기(무료, GPU 불필요).** `python execution/pipeline.py prompts cafe-de-la-manana`

**5단계 — 프레임만 만들고 검토.**

```powershell
python execution/pipeline.py render cafe-de-la-manana --frames-only     # 장면당 약 1분
```

`stories/cafe-de-la-manana/frames/`를 열고 **한 장씩** 장면과 비교하세요. 6장 모두 같은 사람인지,
의상이 맞는지, 동작이 말이 되는지(장면이 "머그잔을 집는다"라면 머그잔이 이미 손에 있으면 안 됨),
반복 소품이 같은지. 문제가 있는 것은 다시 만듭니다:

```powershell
python execution/gen_scenes.py cafe-de-la-manana --scene 3 --force
```

**6단계 — 클립(시간이 오래 걸리는 부분).** `python execution/pipeline.py render cafe-de-la-manana --clips-only`
(클립당 약 7분). 중간에 멈추면 다시 실행하세요. 이미 있는 것은 건너뜁니다.

**7단계 — 오디오 점검과 편집.**

```powershell
python execution/pipeline.py qa cafe-de-la-manana
python execution/pipeline.py finish cafe-de-la-manana --no-sfx
python execution/pipeline.py free
```

결과는 `stories/<slug>/final/`에 있습니다: `_final.mp4`(깔끔한 편집본), `_final_fadeout.mp4`
(+ 끝에 검은 화면으로 페이드 — **보통 이것을 게시**), `_final_sfx.mp4`(+ 효과음, 추가한 경우).

---

## 6. 좋은 `story.json` 작성법

| 항목 | 예시 | 팁 |
| --- | --- | --- |
| `location` | `in a small sunny apartment kitchen in the morning` | 같은 장소는 글자 그대로 반복 |
| `wardrobe` | `default` | 캐릭터 `wardrobe`의 키 |
| `first_frame` | `smiling at the camera with a mug in both hands` | **시작** 포즈(프레임에 보이는 것) |
| `first_frame_framing` | `medium close-up at eye level` | 화면 속 얼굴이 클수록 입 모양이 좋음 |
| `action` | `lifts the mug toward the camera and talks` | 10초 동안 일어나는 일 |
| `camera` | `stays static in a medium close-up` | 카메라 움직임은 **하나만** |
| `lighting`, `atmosphere` | `warm golden morning sunlight from the left` | 같은 장소에서는 통일 |
| `dialogue.line` | 정확한 대사 | 10초에 **약 45음절** |
| `beats` | 약 3초씩 3개의 순간 | 동작을 시간 순으로 정리 |
| `props` | `["mug"]` | 스토리 `props`에 정의한 소품의 키 |
| `negative` | `text on screen, subtitles` | 이 장면에 나오면 안 되는 것 |

- **장면 안에서 캐릭터를 묘사하지 마세요.** 앵커가 이미 프롬프트 맨 앞에 있습니다. 반복하면 모델이 두
  설명을 평균 내어 얼굴이 달라집니다.
- **대사가 클립을 채워야 합니다**(10초에 약 45음절). 짧으면 모델이 끝에 **없는 말을 지어냅니다**.
- **반복되는 소품에는 전용 앵커**를 `props`에 두세요. 그렇지 않으면 택시가 한 장면에서는 노란색,
  다음 장면에서는 흰색이 됩니다.
- **클립 안에서 물건을 주고받지 마세요.** 건네는 동작은 컷 사이에.
- **두 공간에 걸친 동작**(차 창문, 문): 몸의 위치, 카메라의 위치, 그 사이를 가로막는 것을 적고,
  잘못된 해석은 `negative`에 넣으세요.
- **같은 오류가 반복되면 구도를 바꾸세요.** 네거티브를 쌓지 마세요.
- **차가 "떠나도록" 하지 마세요**: 모델이 후진시킵니다. 차는 그대로 두고 사람이 멀어지게 하세요.

---

## 7. 마무리: 오디오 점검, 효과음, 줌

| 도구 | 명령 | 용도 |
| --- | --- | --- |
| 오디오 점검 | `python execution/qa_audio.py --story <slug>` | Whisper 받아쓰기와 대본 비교: 잘린 대사, 지어낸 말 |
| 효과음 | `python execution/sfx.py --catalogo` | 직접 고른 `.mp3`를 `sfx/`에 넣고(`sfx/README.md` 참고) 장면에서 지정(`sfx_clips`) |
| 편집 줌 | `python execution/edit_zoom.py <slug>` | 좋은 테이크에 편집 효과로 줌인 |
| 크롭 클로즈업 | `python execution/closeup_crop.py <slug> --scenes 02 04` | 생성된 클립에서 9:16 클로즈업 잘라내기 |
| 입 모양 보정 | `python execution/face_refine.py ...` | 고급: 추가 ComfyUI 노드 필요(스크립트 머리말 참고) |

---

## 8. 대안: Google Flow(Omni)

```mermaid
flowchart LR
  F["pipeline.py render --frames-only<br/>로컬 프레임(무료)"] --> R{"검토"}
  R --> P["flow_prompts.py --print<br/>Flow용 프롬프트"]
  P --> G["Google Flow · Omni<br/>프레임 모드 · 9:16 · 8-10초"]
  G --> D["clips/scene_NN.mp4로 저장"]
  D --> Q["qa_audio.py"]
  Q -- "대사를 반복함" --> T["flow_post.py trim"]
  T --> Q
  Q -- "OK" --> FN["flow_post.py finish<br/>편집 · -15.5 LUFS · 정지 화면 검사"]
```

같은 로컬 프레임을 쓰되 움직임과 목소리는 Omni가 만듭니다(더 빠르고 음질이 좋지만 유료 크레딧 필요).
전체 절차, 실측 비용, 알려진 문제는 [`directives/video_flow_omni.md`](directives/video_flow_omni.md)
(스페인어)에 있습니다. Flow는 **수영복 이미지를 거부합니다** — 몸을 가리는 의상을 쓰세요. Flow 클립을
자를 때는 반드시 `flow_post.py trim`을 쓰세요. ffmpeg로 그냥 자르면 최종 영상에서 그 장면이 **멈춥니다**.

---

## 9. GPU 시간을 크게 아끼는 규칙

1. **새 스토리에서 `pipeline.py all`을 쓰지 마세요.** 먼저 프레임, 검토, 그다음 클립.
2. **일관성은 첫 프레임에서 정해집니다.** 프레임의 얼굴이 틀리면 어떤 프롬프트로도 고칠 수 없습니다.
3. **고정 시드 ≠ 완전히 같은 얼굴 보장.** "SNS 수준"의 일관성입니다. 강한 일관성이 필요하면 시트 이미지로
   캐릭터 LoRA를 학습시키세요.
4. **576×1024, 24 fps**가 6 GB에서 가장 균형이 좋습니다(448×832는 더 빠름). 해상도는 **64의 배수**여야 합니다.
5. **입 모양의 디테일은 화면 속 얼굴 크기에 달려 있습니다**. 전체 해상도가 아닙니다. 대화 장면은 더 가깝게.
6. **`workflows/*.json`을 직접 고치지 마세요.** 파이프라인이 메모리에서 수정하는 템플릿입니다.

---

## 10. 자주 생기는 문제

| 증상 | 원인 | 해결 |
| --- | --- | --- |
| `check`에서 `ComfyUI no responde` | 실행 중이 아니거나 포트가 다름 | `setup\start_comfyui.ps1` 실행 또는 `COMFY_URL` 설정 |
| 다운로드 중 `[TOKEN]` | LTX-2.5 라이선스 미동의 또는 `HF_TOKEN` 없음 | 3.2절 확인 후 `download_models.py` 다시 실행 |
| `CUDA out of memory` / 중간에 멈춤 | VRAM 부족 | 다른 GPU 앱 종료, `pipeline.py free`, 다시 실행 |
| 대사 뒤에 말을 지어냄 | 대사가 너무 짧음 | 약 45음절로. `qa`가 감지합니다 |
| 장면마다 얼굴이 바뀜 | 장면 안에서 캐릭터를 묘사했거나 시드를 바꿈 | 장면에서 외모 묘사 삭제 |
| 최종 영상에서 한 장면이 멈춤 | 다른 타임베이스로 자른 클립 | `flow_post.py trim` 사용 |
| 480×864를 요청했는데 448×832로 나옴 | 64의 배수가 아님 | 64의 배수 사용 |
| `PatchedRandomNoise`가 없음 | 캐릭터 파일에 `noise_patches`가 있음 | 삭제(포함되지 않은 커스텀 노드 필요) |

---

## 11. 저장소 구조

```
video-auto-ia/
├── README*.md                9개 언어 가이드
├── AGENTS.md / CLAUDE.md     AI 에이전트용 지침(설치 + 운영)
├── setup/                    install.ps1 · install.sh · start_comfyui.ps1 · download_models.py
├── workflows/                ComfyUI 템플릿(Z-Image, LTX-2.5) — 직접 수정 금지
├── execution/                파이프라인 스크립트(진입점: pipeline.py)
├── directives/               자세한 절차와 예외 상황(스페인어)
├── characters/<slug>/        character.json (+ 생성된 참조 이미지와 시트)
├── stories/<slug>/           story.json (+ 생성된 프롬프트, 프레임, 클립, 완성본)
├── sfx/                      직접 넣는 효과음(포함되지 않음)
└── .claude/skills/           스토리 작성용 ltx-prompt-writer 스킬
```

생성된 파일(이미지, 클립, 완성본, 모델, ComfyUI)은 git에 올라가지 않습니다. 코드 주석과 스크립트 메시지는
스페인어입니다.

## 책임 있는 사용

**가상의** 캐릭터를 쓰세요. 본인의 동의 없이 실제 인물의 얼굴이나 목소리를 생성하지 마세요. 모델(Z-Image,
LTX-2.5, Gemma)과 추가하는 효과음의 라이선스를 지키고, 플랫폼이 요구하면 AI 생성 콘텐츠임을 표시하세요.

## 라이선스

코드는 [MIT](LICENSE) 라이선스입니다. 모델과 ComfyUI에는 각자의 라이선스가 있습니다.
