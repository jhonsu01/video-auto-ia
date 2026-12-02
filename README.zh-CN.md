# Video Auto IA — 在你自己的显卡上制作角色一致、会说话的视频

[English](README.md) · [Español](README.es.md) · [Português](README.pt.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Русский](README.ru.md) · **简体中文** · [日本語](README.ja.md) · [한국어](README.ko.md)

制作竖屏短视频（约 1 分钟，6 个场景 × 10 秒，9:16），主角**始终是同一个角色**，并且能**开口说话**，
声音与口型同步。全部使用开源模型在你自己的显卡上运行（ComfyUI + Z-Image Turbo + LTX-2.5）。
如果你有额度，也可以把同样的本地画面交给 **Google Flow（Omni）** 来生成动画。

> **在用 AI 智能体（Claude Code、Codex、Gemini CLI、Cursor…）？** 在本文件夹中打开它并说
> *“安装制作视频所需的一切”*。它的说明在 [`AGENTS.md`](AGENTS.md)（`CLAUDE.md` 是同一个文件）：
> 它会安装所有组件、检查环境，并带你完成第一个视频。

> **图表可以缩放。** 这些是 Mermaid 图：在 GitHub 上把鼠标移到图上，使用 **缩放 / 平移 / 全屏**
> 按钮来查看程序逻辑。


## 示例效果

自带示例，使用本仓库在 RTX 3050（6 GB）上生成：**Lucía** 的角色设定图（7 张，10 分钟）和 **Café de la mañana** 的 6 张首帧（7 分钟），每个场景都是同一张脸。

<p align="center"><img src="docs/img/cafe_frames.jpg" alt="6 张首帧" width="100%"></p>

<details><summary>角色设定图</summary>

<p align="center"><img src="docs/img/lucia_avatar_sheet.jpg" alt="角色设定图" width="600"></p>

</details>


## 对比：本地 LTX-2.5 与 Google Flow

同一个角色、同一个故事、同样的 6 张本地首帧，只有动画引擎不同。

|  | 本地（ComfyUI + LTX-2.5） | Google Flow（Omni 1.2 Flash） |
| --- | --- | --- |
| **视频** | [在 YouTube 观看](https://youtube.com/shorts/5-SMrynxOa0) | [在 YouTube 观看](https://youtube.com/shorts/HnWc9gOaj90) |
| **费用** | 0（你的显卡和电费） | 144 个 Flow 额度（6 × 8 秒） |
| **生成时间** | 片段 47 分钟（+ 首帧 7 分钟） | 片段约 2 分钟（+ 首帧 7 分钟） |
| **成片** | 60 秒 · 576×1024 · 6 × 10 秒 | 48 秒 · 720×1280 · 6 × 8 秒 |
| **语音（Whisper 检查）** | 匹配 93–100%；台词在 10 秒中的 3.8–5.3 秒结束 | 匹配 93–100%；台词占满 8 秒中的 5.7–7.3 秒 |
| **隐私 / 限制** | 全部留在你的电脑上 | 云端；拒绝泳装画面 |
| **指南** | [directives/pipeline_video_consistente.md](directives/pipeline_video_consistente.md) | [directives/video_flow_omni.md](directives/video_flow_omni.md) |

两个视频都带有用 `execution/watermark.py`（`--text "@你的账号"`）添加的移动水印：每 3 秒随机换一个位置并淡入淡出，无法被裁掉。

---

## 目录

1. [工作原理](#1-工作原理)
2. [环境要求](#2-环境要求)
3. [安装](#3-安装)
4. [启动与检查](#4-启动与检查)
5. [第一个视频：分步指南](#5-第一个视频分步指南)
6. [如何写好 `story.json`](#6-如何写好-storyjson)
7. [后期：音频检查、音效、缩放](#7-后期音频检查音效缩放)
8. [替代方案：Google Flow（Omni）](#8-替代方案google-flowomni)
9. [节省大量 GPU 时间的规则](#9-节省大量-gpu-时间的规则)
10. [常见问题](#10-常见问题)
11. [仓库结构](#11-仓库结构)

---

## 1. 工作原理

### 1.1 完整流程

```mermaid
flowchart LR
  subgraph C["1 · 角色（只需一次）"]
    CJ["character.json<br/>特征 + 种子"] --> ZI["Z-Image Turbo<br/>固定种子"]
    ZI --> SH["参考图"] --> AS["avatar_sheet.png"]
  end
  subgraph S["2 · 故事"]
    SJ["story.json<br/>6 个场景"] --> PB["prompt_ltx.py<br/>5 段式提示词"]
  end
  CJ -. "身份锚点" .-> PB
  PB --> FF["Z-Image<br/>每个场景的首帧"]
  FF --> RV{"你检查<br/>这 6 张首帧"}
  RV -- "有问题" --> SJ
  RV -- "通过" --> LTX["LTX-2.5 图生视频<br/>10 秒片段 + 语音"]
  LTX --> QA{"qa_audio.py<br/>Whisper：台词对吗？"}
  QA -- "多出编造的词" --> SJ
  QA -- "通过" --> FIN["finish<br/>ffmpeg 剪辑 + 淡出"]
  FIN --> OUT[("final_fadeout.mp4")]
```

**角色的脸取决于种子。** 每个场景先生成一张静态首帧（Z-Image，相同种子 + 身份锚点）；你确认后，
LTX-2.5 才会为它加上动作、语音和声音。LTX 只会让收到的画面动起来：好的首帧就是好片段的 90%。

### 1.2 每个场景的提示词如何组成

```mermaid
flowchart TB
  A["character.json → 身份锚点<br/>脸、头发、皮肤、身材、标志细节"] --> P
  W["服装键 → 服装"] --> P
  L["地点 + 道具<br/>反复出现的道具只用一种描述"] --> P
  X["动作 + 镜头<br/>只有一种镜头运动"] --> P
  Y["光线 + 氛围 + 风格"] --> P
  Z["音频：语言 + 准确台词<br/>+ “说完后保持安静” + 音效 + 音乐"] --> P
  B["beats → 时间线<br/>00:00-00:03 · 00:03-00:07 · 00:07-00:10"] --> P
  P["最终 LTX 提示词（英文）"] --> G1["Z-Image：首帧<br/>（地点、姿势、构图）"]
  P --> G2["LTX-2.5：10 秒片段"]
```

### 1.3 代码地图

```mermaid
flowchart LR
  CLI["pipeline.py<br/>check · list · free<br/>new-character · build-character<br/>new-story · prompts<br/>render · qa · finish"]
  CLI --> CH["character.py<br/>Character, anchor()"]
  CLI --> ST["story.py<br/>Story、场景、路径"]
  CLI --> GC["gen_character.py<br/>参考图"]
  CLI --> AV["build_avatar_sheet.py<br/>角色设定图 PNG"]
  CLI --> GS["gen_scenes.py<br/>首帧 + 片段"]
  CLI --> QA["qa_audio.py<br/>Whisper 检查"]
  CLI --> SX["stitch.py · sfx.py<br/>ffmpeg"]
  GS --> PL["prompt_ltx.py<br/>build_prompt()"]
  GC --> API
  GS --> API["comfy_api.py<br/>界面 JSON → API 图<br/>上传 · 运行 · 释放显存"]
  API -- "HTTP :8188" --> COMFY[("ComfyUI<br/>workflows/*.json")]
  PL --> CH
  ST --> CH
```

---

## 2. 环境要求

| 资源 | 实测最低配置 | 说明 |
| --- | --- | --- |
| 显卡 | NVIDIA，**6 GB 显存**（RTX 3050） | 显存越大越快。没有 NVIDIA 显卡时 LTX-2.5 不实用 |
| 内存 | 32 GB（推荐 64 GB） | 放不进显存的模型会转移到内存 |
| 硬盘 | **约 70 GB 可用空间** | 61 GB 模型 + ComfyUI + 你的视频 |
| 系统 | Windows 10/11、Linux 或 WSL2 | macOS 只能用于图像部分 |
| 软件 | Git、Python 3.10–3.13、ffmpeg | 安装程序会全部检查（Windows 上会安装 ffmpeg） |
| 账号 | [Hugging Face](https://huggingface.co)（免费） | LTX-2.5 模型需要先接受许可协议 |

**在 RTX 3050 6 GB 上实测**（576×1024，24 fps）：一张首帧约 1 分钟 · 一个 10 秒片段约 7 分钟 ·
6 个场景的完整视频约 50 分钟 · 角色设定图（17 张）约 12 分钟。

---

## 3. 安装

```mermaid
flowchart TB
  A["git clone"] --> B["接受 LTX-2.5 许可<br/>+ HF_TOKEN"]
  B --> C["setup/install.ps1 · install.sh"]
  C --> C1["检查 git · python · ffmpeg · GPU"]
  C1 --> C2["克隆 ComfyUI<br/>+ PyTorch CUDA 环境"]
  C2 --> C3["流程用的 .venv"]
  C3 --> C4["download_models.py<br/>从 workflows/*.json 读取模型列表"]
  C4 --> D["启动 ComfyUI"] --> E["pipeline.py check ✔"]
```

### 3.1 克隆

```powershell
git clone https://github.com/jhonsu01/video-auto-ia.git
cd video-auto-ia
```

### 3.2 LTX-2.5 许可与令牌

1. 登录 <https://huggingface.co/Lightricks/LTX-2.5> 并接受许可协议。
2. 在 <https://huggingface.co/settings/tokens> 创建一个**只读**令牌。
3. 安装前在终端中设置它（不要把它保存在仓库的任何文件里）：

```powershell
$env:HF_TOKEN = "hf_你的令牌"
```

```bash
export HF_TOKEN=hf_你的令牌
```

### 3.3 运行安装程序

```powershell
powershell -ExecutionPolicy Bypass -File setup\install.ps1
```

```bash
bash setup/install.sh
```

| 我想… | 命令 |
| --- | --- |
| 使用已有的 ComfyUI | `setup\install.ps1 -ComfyDir "D:\ComfyUI"` · `COMFY_DIR=/路径 bash setup/install.sh` |
| 暂时不下载模型 | `-SkipModels` · `--skip-models` |
| 以后再下载模型 | `.venv\Scripts\python setup\download_models.py --comfy .\ComfyUI` |
| 只要图像部分（24 GB） | `... download_models.py --comfy .\ComfyUI --only image` |

安装程序是**幂等的**：如果出错（网络、令牌），修正后重新运行即可；已完成的步骤会跳过，未下完的文件会续传。

---

## 4. 启动与检查

在**另一个终端**中保持 ComfyUI 运行：

```powershell
powershell -ExecutionPolicy Bypass -File setup\start_comfyui.ps1
```

```bash
cd ComfyUI && .venv/bin/python main.py --port 8188
```

在工作终端中激活流程环境并检查：

```powershell
.venv\Scripts\Activate.ps1
python execution/pipeline.py check
```

所有项目都应显示 `[ok]`。如果 ComfyUI 使用其他端口：`$env:COMFY_URL = "http://127.0.0.1:8189"`。

---

## 5. 第一个视频：分步指南

仓库自带一个示例：虚构角色 **Lucía**（`characters/lucia/`）和故事 **Café de la mañana**
（`stories/cafe-de-la-manana/`，台词为西班牙语）。先用它们试一遍，再创建你自己的；台词可以使用
LTX-2.5 支持的任何语言。

**第 1 步 — 角色。** `python execution/pipeline.py new-character --name "Lucia"` 会创建
`characters/<slug>/character.json`。决定身份的字段：

| 字段 | 作用 |
| --- | --- |
| `seed` | **脸取决于种子。** 相同种子 + 相同特征 = 同一个人 |
| `identity`、`face`、`hair`、`skin`、`body` | 具体的外貌特征，用英文写 |
| `signature_details` | 2–3 个明显的**锚点**（眼镜、雀斑、耳钉），**写明数量**（"exactly one silver stud in each earlobe"） |
| `wardrobe` | 按键名定义的服装（`default`、`casual`、`work`…），场景按名称选用 |
| `negative_prompt`、`style` | 绝不能出现的内容和摄影风格 |
| `audio.voice` | 声音听起来如何（LTX 据此生成声音） |

**第 2 步 — 角色设定图。**

```powershell
python execution/pipeline.py build-character lucia --quick    # 7 张，约 5 分钟
```

查看 `characters/lucia/avatar_sheet.png`。**如果不喜欢这张脸，现在就改种子或特征**——后面的一切都会沿用它。

**第 3 步 — 故事。** `python execution/pipeline.py new-story --title "我的故事" --character lucia --language zh-CN`
然后填写 6 个场景（见[第 6 节](#6-如何写好-storyjson)）。在 Claude Code 中，自带的技能
**`ltx-prompt-writer`**（`.claude/skills/`）可以根据一句话的创意帮你写好。

**第 4 步 — 阅读提示词（免费，不用 GPU）。** `python execution/pipeline.py prompts cafe-de-la-manana`

**第 5 步 — 只生成首帧，然后检查。**

```powershell
python execution/pipeline.py render cafe-de-la-manana --frames-only     # 每个场景约 1 分钟
```

打开 `stories/cafe-de-la-manana/frames/`，把**每一张**图和对应场景对照：6 张都是同一个人吗？服装对吗？
动作合理吗（如果场景说她“拿起杯子”，杯子就不能已经在她手里）？反复出现的道具一致吗？
重新生成有问题的：

```powershell
python execution/gen_scenes.py cafe-de-la-manana --scene 3 --force
```

**第 6 步 — 片段（最慢的一步）。** `python execution/pipeline.py render cafe-de-la-manana --clips-only`
（每个片段约 7 分钟）。如果中断，重新运行即可：已存在的会跳过。

**第 7 步 — 音频检查与剪辑。**

```powershell
python execution/pipeline.py qa cafe-de-la-manana
python execution/pipeline.py finish cafe-de-la-manana --no-sfx
python execution/pipeline.py free
```

结果在 `stories/<slug>/final/`：`_final.mp4`（干净的剪辑）、`_final_fadeout.mp4`（+ 结尾淡出到黑——
**通常发布这个**）、`_final_sfx.mp4`（+ 音效，如果你添加了）。

---

## 6. 如何写好 `story.json`

| 字段 | 示例 | 建议 |
| --- | --- | --- |
| `location` | `in a small sunny apartment kitchen in the morning` | 同一地点逐字重复 |
| `wardrobe` | `default` | 角色 `wardrobe` 中的一个键 |
| `first_frame` | `smiling at the camera with a mug in both hands` | **起始**姿势（首帧画面） |
| `first_frame_framing` | `medium close-up at eye level` | 脸在画面中越大，嘴部越好 |
| `action` | `lifts the mug toward the camera and talks` | 10 秒内发生的事 |
| `camera` | `stays static in a medium close-up` | **只用一种**镜头运动 |
| `lighting`、`atmosphere` | `warm golden morning sunlight from the left` | 同一地点保持一致 |
| `dialogue.line` | 准确的台词 | 10 秒约 **45 个音节** |
| `beats` | 3 个约 3 秒的时刻 | 按时间安排动作 |
| `props` | `["mug"]` | 故事 `props` 中定义的道具键 |
| `negative` | `text on screen, subtitles` | 本场景**不能**出现的内容 |

- **不要在场景里描述角色。** 身份锚点已经放在提示词开头；重复描述会让模型把两段描述取平均，脸就会走样。
- **台词要填满片段**（10 秒约 45 个音节）。太短的话，模型会在结尾**编造词语**。
- **反复出现的道具要有自己的锚点**（写在 `props` 里），否则出租车这一场是黄色，下一场变成白色。
- **道具不要在一个片段内换手。** 交接放在剪辑点。
- **跨越两个空间的动作**（车窗、门口）：写清身体在哪、镜头在哪、二者之间隔着什么，并把错误理解写进 `negative`。
- **遇到反复出现的错误，改构图**，不要堆叠负面词。
- **不要让车辆“开走”**：模型会让它倒车。车停着不动，人走开。

---

## 7. 后期：音频检查、音效、缩放

| 工具 | 命令 | 用途 |
| --- | --- | --- |
| 音频检查 | `python execution/qa_audio.py --story <slug>` | 用 Whisper 转写并与剧本对比：台词被截断、多出编造的词 |
| 音效 | `python execution/sfx.py --catalogo` | 把你自己的 `.mp3` 放进 `sfx/`（见 `sfx/README.md`），在场景中声明（`sfx_clips`） |
| 剪辑推镜 | `python execution/edit_zoom.py <slug>` | 在好的镜头上用剪辑效果做推近 |
| 裁切特写 | `python execution/closeup_crop.py <slug> --scenes 02 04` | 从生成的片段中裁出 9:16 特写 |
| 嘴部精修 | `python execution/face_refine.py ...` | 进阶：需要额外的 ComfyUI 节点（见脚本开头说明） |

---

## 8. 替代方案：Google Flow（Omni）

```mermaid
flowchart LR
  F["pipeline.py render --frames-only<br/>本地首帧（免费）"] --> R{"检查"}
  R --> P["flow_prompts.py --print<br/>Flow 用的提示词"]
  P --> G["Google Flow · Omni<br/>帧模式 · 9:16 · 8-10 秒"]
  G --> D["保存为 clips/scene_NN.mp4"]
  D --> Q["qa_audio.py"]
  Q -- "重复台词" --> T["flow_post.py trim"]
  T --> Q
  Q -- "通过" --> FN["flow_post.py finish<br/>剪辑 · -15.5 LUFS · 检测定格"]
```

使用同样的本地首帧，由 Omni 生成动作和声音（更快、音质更好，需付费额度）。完整流程、实测费用和已知问题见
[`directives/video_flow_omni.md`](directives/video_flow_omni.md)（西班牙语）。Flow **会拒绝泳装画面**——
请使用遮盖较多的服装。剪短 Flow 片段时务必使用 `flow_post.py trim`：直接用 ffmpeg 剪会让该场景在最终视频中**定格**。

---

## 9. 节省大量 GPU 时间的规则

1. **新故事绝不要直接运行 `pipeline.py all`。** 先出首帧，检查，再生成片段。
2. **一致性取决于首帧。** 首帧里的脸不对，任何提示词都救不回来。
3. **固定种子 ≠ 保证完全相同的脸。** 这是“社交媒体级”的一致性；要强一致，请用设定图的图片训练角色 LoRA。
4. **576×1024、24 fps** 是 6 GB 显存的最佳平衡（448×832 更快）。分辨率必须是 **64 的倍数**。
5. **嘴部细节取决于脸在画面中的大小**，而不是整体分辨率：对话场景请拍得更近。
6. **不要手动修改 `workflows/*.json`。** 它们是模板，流程会在内存中修改。

---

## 10. 常见问题

| 现象 | 原因 | 解决方法 |
| --- | --- | --- |
| `check` 显示 `ComfyUI no responde` | 没有启动或端口不同 | 运行 `setup\start_comfyui.ps1`，或设置 `COMFY_URL` |
| 下载时显示 `[TOKEN]` | 未接受 LTX-2.5 许可或缺少 `HF_TOKEN` | 见第 3.2 节，然后重新运行 `download_models.py` |
| `CUDA out of memory` / 中途停止 | 显存已满 | 关闭其他占用显卡的程序，`pipeline.py free`，重新运行 |
| 片段在台词后编造词语 | 台词太短 | 约 45 个音节；`qa` 会检测出来 |
| 不同场景脸不一样 | 在场景中描述了角色或改了种子 | 删掉场景中的外貌描述 |
| 最终视频里某个场景定格 | 片段剪切时时间基不同 | 使用 `flow_post.py trim` |
| 要 480×864 却得到 448×832 | 不是 64 的倍数 | 使用 64 的倍数 |
| 缺少 `PatchedRandomNoise` | 角色文件里有 `noise_patches` | 删除它（需要本仓库未附带的自定义节点） |

---

## 11. 仓库结构

```
video-auto-ia/
├── README*.md                9 种语言的指南
├── AGENTS.md / CLAUDE.md     给 AI 智能体的说明（安装 + 操作）
├── setup/                    install.ps1 · install.sh · start_comfyui.ps1 · download_models.py
├── workflows/                ComfyUI 模板（Z-Image、LTX-2.5）——不要手动修改
├── execution/                流程脚本（入口：pipeline.py）
├── directives/               详细流程和边界情况（西班牙语）
├── characters/<slug>/        character.json（+ 生成的参考图和设定图）
├── stories/<slug>/           story.json（+ 生成的提示词、首帧、片段、成片）
├── sfx/                      你的音效（不附带）
└── .claude/skills/           用于编写故事的 ltx-prompt-writer 技能
```

生成的文件（图片、片段、成片、模型、ComfyUI）不会提交到 git。代码注释和脚本输出为西班牙语。

## 负责任地使用

请使用**虚构**角色。未经本人同意，不要生成真实人物的脸或声音。遵守各模型（Z-Image、LTX-2.5、Gemma）
以及你添加的音效的许可协议。在平台要求时标注 AI 生成内容。

## 许可证

代码采用 [MIT](LICENSE) 许可。模型和 ComfyUI 各有其许可证。
