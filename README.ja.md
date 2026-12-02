# Video Auto IA — 自分の GPU で、同じキャラクターが話す動画を作る

[English](README.md) · [Español](README.es.md) · [Português](README.pt.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · **日本語** · [한국어](README.ko.md)

縦型の短い動画（約 1 分、6 シーン × 10 秒、9:16）を作ります。主役は**いつも同じキャラクター**で、
声と口の動きが同期した状態で**話します**。すべて自分の GPU 上のオープンモデルで動きます
（ComfyUI + Z-Image Turbo + LTX-2.5）。クレジットがあれば、同じローカル画像を
**Google Flow（Omni）**でアニメーションにすることもできます。

> **AI エージェント（Claude Code、Codex、Gemini CLI、Cursor など）を使っていますか？** このフォルダで
> 開いて *「動画を作るのに必要なものをインストールして」* と頼んでください。指示は
> [`AGENTS.md`](AGENTS.md)（`CLAUDE.md` は同じファイル）にあります。すべてをインストールし、環境を確認し、
> 最初の動画まで案内します。

> **図はズームできます。** Mermaid の図なので、GitHub 上でマウスを重ね、**ズーム / 移動 / 全画面**
> ボタンでプログラムの流れを追えます。


## 出力例

同梱の例を、このリポジトリで RTX 3050（6 GB）上で生成したものです。**Lucía** のキャラクターシート（7 枚、10 分）と **Café de la mañana** の最初のフレーム 6 枚（7 分）。どのシーンも同じ顔です。

<p align="center"><img src="docs/img/cafe_frames.jpg" alt="最初のフレーム 6 枚" width="100%"></p>

<details><summary>キャラクターシート</summary>

<p align="center"><img src="docs/img/lucia_avatar_sheet.jpg" alt="キャラクターシート" width="600"></p>

</details>


## 比較：ローカルの LTX-2.5 と Google Flow

同じキャラクター、同じストーリー、同じローカルの最初のフレーム 6 枚。違うのはアニメーションのエンジンだけです。

|  | ローカル（ComfyUI + LTX-2.5） | Google Flow（Omni 1.2 Flash） |
| --- | --- | --- |
| **動画** | [YouTube で見る](https://youtube.com/shorts/5-SMrynxOa0) | [YouTube で見る](https://youtube.com/shorts/HnWc9gOaj90) |
| **費用** | 0（自分の GPU と電気代） | Flow クレジット 144（6 × 8 秒） |
| **生成時間** | クリップ 47 分（+ フレーム 7 分） | クリップ 約 2 分（+ フレーム 7 分） |
| **出力** | 60 秒 · 576×1024 · 6 × 10 秒 | 48 秒 · 720×1280 · 6 × 8 秒 |
| **音声（Whisper チェック）** | 一致率 93–100%。10 秒中 3.8–5.3 秒でセリフが終わる | 一致率 93–100%。8 秒中 5.7–7.3 秒をセリフが埋める |
| **プライバシー / 制限** | すべて自分の PC 内 | クラウド。水着の画像は拒否される |
| **ガイド** | [directives/pipeline_video_consistente.md](directives/pipeline_video_consistente.md) | [directives/video_flow_omni.md](directives/video_flow_omni.md) |

どちらの動画にも `execution/watermark.py`（`--text "@あなたのID"`）で動く透かしを入れています。3 秒ごとにフェードしながらランダムな位置へ移動するので、切り取れません。

---

## 目次

1. [仕組み](#1-仕組み)
2. [必要なもの](#2-必要なもの)
3. [インストール](#3-インストール)
4. [起動と確認](#4-起動と確認)
5. [最初の動画をステップごとに](#5-最初の動画をステップごとに)
6. [良い `story.json` の書き方](#6-良い-storyjson-の書き方)
7. [仕上げ：音声チェック、効果音、ズーム](#7-仕上げ音声チェック効果音ズーム)
8. [別の方法：Google Flow（Omni）](#8-別の方法google-flowomni)
9. [GPU 時間を大きく節約するルール](#9-gpu-時間を大きく節約するルール)
10. [よくある問題](#10-よくある問題)
11. [リポジトリ構成](#11-リポジトリ構成)

---

## 1. 仕組み

### 1.1 パイプライン全体

```mermaid
flowchart LR
  subgraph C["1 · キャラクター（1 回だけ）"]
    CJ["character.json<br/>特徴 + シード"] --> ZI["Z-Image Turbo<br/>固定シード"]
    ZI --> SH["参照画像"] --> AS["avatar_sheet.png"]
  end
  subgraph S["2 · ストーリー"]
    SJ["story.json<br/>6 シーン"] --> PB["prompt_ltx.py<br/>5 ブロックのプロンプト"]
  end
  CJ -. "アイデンティティのアンカー" .-> PB
  PB --> FF["Z-Image<br/>シーンごとの最初のフレーム"]
  FF --> RV{"6 枚のフレームを<br/>あなたが確認"}
  RV -- "問題あり" --> SJ
  RV -- "承認" --> LTX["LTX-2.5 画像から動画<br/>10 秒のクリップ + 声"]
  LTX --> QA{"qa_audio.py<br/>Whisper：正しいセリフ？"}
  QA -- "言葉を勝手に追加" --> SJ
  QA -- "OK" --> FIN["finish<br/>ffmpeg で編集 + フェード"]
  FIN --> OUT[("final_fadeout.mp4")]
```

**キャラクターの顔はシードに宿ります。** 各シーンはまず静止画（Z-Image、同じシード + アンカー）を作り、
あなたが承認してから LTX-2.5 が声と音を付けて動かします。LTX は受け取った画を動かすだけなので、
良いフレームが良いクリップの 90 % を決めます。

### 1.2 各シーンのプロンプトの組み立て

```mermaid
flowchart TB
  A["character.json → アンカー<br/>顔、髪、肌、体型、特徴的な細部"] --> P
  W["衣装キー → 服装"] --> P
  L["場所 + 小道具<br/>繰り返し出る物は説明を 1 つに固定"] --> P
  X["動作 + カメラ<br/>カメラの動きは 1 つ"] --> P
  Y["照明 + 雰囲気 + スタイル"] --> P
  Z["音声：言語 + 正確なセリフ<br/>+ 「言い終えたら沈黙」 + 効果音 + 音楽"] --> P
  B["beats → タイムライン<br/>00:00-00:03 · 00:03-00:07 · 00:07-00:10"] --> P
  P["最終的な LTX プロンプト（英語）"] --> G1["Z-Image：最初のフレーム<br/>（場所、ポーズ、構図）"]
  P --> G2["LTX-2.5：10 秒のクリップ"]
```

### 1.3 コードの地図

```mermaid
flowchart LR
  CLI["pipeline.py<br/>check · list · free<br/>new-character · build-character<br/>new-story · prompts<br/>render · qa · finish"]
  CLI --> CH["character.py<br/>Character, anchor()"]
  CLI --> ST["story.py<br/>Story、シーン、パス"]
  CLI --> GC["gen_character.py<br/>参照画像"]
  CLI --> AV["build_avatar_sheet.py<br/>キャラクターシート PNG"]
  CLI --> GS["gen_scenes.py<br/>フレーム + クリップ"]
  CLI --> QA["qa_audio.py<br/>Whisper チェック"]
  CLI --> SX["stitch.py · sfx.py<br/>ffmpeg"]
  GS --> PL["prompt_ltx.py<br/>build_prompt()"]
  GC --> API
  GS --> API["comfy_api.py<br/>UI の JSON → API グラフ<br/>アップロード · 実行 · VRAM 解放"]
  API -- "HTTP :8188" --> COMFY[("ComfyUI<br/>workflows/*.json")]
  PL --> CH
  ST --> CH
```

---

## 2. 必要なもの

| 項目 | 動作確認済みの最低条件 | 備考 |
| --- | --- | --- |
| GPU | NVIDIA、**VRAM 6 GB**（RTX 3050） | VRAM が多いほど速い。NVIDIA 以外では LTX-2.5 は実用的でない |
| メモリ | 32 GB（推奨 64 GB） | VRAM に入らない分は RAM に逃がす |
| ディスク | **空き約 70 GB** | モデル 61 GB + ComfyUI + 動画 |
| OS | Windows 10/11、Linux、WSL2 | macOS は画像部分のみ |
| ソフト | Git、Python 3.10–3.13、ffmpeg | インストーラーがすべて確認（Windows では ffmpeg も導入） |
| アカウント | [Hugging Face](https://huggingface.co)（無料） | LTX-2.5 のモデルはライセンスへの同意が必要 |

**RTX 3050 6 GB での実測**（576×1024、24 fps）：フレーム 1 枚 約 1 分 · 10 秒クリップ 約 7 分 ·
6 シーンの動画全体 約 50 分 · キャラクターシート（17 枚）約 12 分。

---

## 3. インストール

```mermaid
flowchart TB
  A["git clone"] --> B["LTX-2.5 のライセンスに同意<br/>+ HF_TOKEN"]
  B --> C["setup/install.ps1 · install.sh"]
  C --> C1["git · python · ffmpeg · GPU を確認"]
  C1 --> C2["ComfyUI を clone<br/>+ PyTorch CUDA 環境"]
  C2 --> C3["パイプライン用 .venv"]
  C3 --> C4["download_models.py<br/>workflows/*.json からモデルを読み取る"]
  C4 --> D["ComfyUI を起動"] --> E["pipeline.py check ✔"]
```

### 3.1 クローン

```powershell
git clone https://github.com/jhonsu01/video-auto-ia.git
cd video-auto-ia
```

### 3.2 LTX-2.5 のライセンスとトークン

1. <https://huggingface.co/Lightricks/LTX-2.5> にログインしてライセンスに同意します。
2. <https://huggingface.co/settings/tokens> で**読み取り**用トークンを作成します。
3. インストール前にターミナルで設定します（リポジトリのファイルには絶対に保存しないこと）：

```powershell
$env:HF_TOKEN = "hf_あなたのトークン"
```

```bash
export HF_TOKEN=hf_あなたのトークン
```

### 3.3 インストーラーの実行

```powershell
powershell -ExecutionPolicy Bypass -File setup\install.ps1
```

```bash
bash setup/install.sh
```

| やりたいこと | コマンド |
| --- | --- |
| 既存の ComfyUI を使う | `setup\install.ps1 -ComfyDir "D:\ComfyUI"` · `COMFY_DIR=/パス bash setup/install.sh` |
| モデルなしで先にインストール | `-SkipModels` · `--skip-models` |
| モデルを後でダウンロード | `.venv\Scripts\python setup\download_models.py --comfy .\ComfyUI` |
| 画像部分だけ（24 GB） | `... download_models.py --comfy .\ComfyUI --only image` |

**何度実行しても安全**です。失敗したら（ネットワーク、トークンなど）原因を直してもう一度実行してください。
済んだ処理は飛ばし、途中のダウンロードは再開します。

---

## 4. 起動と確認

ComfyUI は**別のターミナル**で起動したままにします：

```powershell
powershell -ExecutionPolicy Bypass -File setup\start_comfyui.ps1
```

```bash
cd ComfyUI && .venv/bin/python main.py --port 8188
```

作業用ターミナルでパイプライン環境を有効にして確認します：

```powershell
.venv\Scripts\Activate.ps1
python execution/pipeline.py check
```

すべて `[ok]` になるはずです。ComfyUI が別ポートの場合：`$env:COMFY_URL = "http://127.0.0.1:8189"`。

---

## 5. 最初の動画をステップごとに

リポジトリには例が入っています。架空のキャラクター **Lucía**（`characters/lucia/`）と、ストーリー
**Café de la mañana**（`stories/cafe-de-la-manana/`、セリフはスペイン語）です。まずこれで試し、
その後で自分のものを作りましょう。セリフは LTX-2.5 が話せる言語なら何でも使えます。

**ステップ 1 — キャラクター。** `python execution/pipeline.py new-character --name "Lucia"` で
`characters/<slug>/character.json` が作られます。アイデンティティを決める項目：

| 項目 | 役割 |
| --- | --- |
| `seed` | **顔はシードで決まる。** 同じシード + 同じ特徴 = 同じ人物 |
| `identity`、`face`、`hair`、`skin`、`body` | 具体的な外見の特徴（英語で） |
| `signature_details` | 2–3 個の目立つ**アンカー**（眼鏡、そばかす、ピアス）を**数で**書く（"exactly one silver stud in each earlobe"） |
| `wardrobe` | キーごとの衣装（`default`、`casual`、`work`…）。シーンは名前で選ぶ |
| `negative_prompt`、`style` | 絶対に出してはいけないものと写真の質感 |
| `audio.voice` | 声の響き（LTX はこれをもとに声を作る） |

**ステップ 2 — キャラクターシート。**

```powershell
python execution/pipeline.py build-character lucia --quick    # 7 枚、約 5 分
```

`characters/lucia/avatar_sheet.png` を確認します。**顔が気に入らなければ、今のうちにシードや特徴を
変えてください。** 以降のすべてがこの顔を引き継ぎます。

**ステップ 3 — ストーリー。** `python execution/pipeline.py new-story --title "私の物語" --character lucia --language ja-JP`
を実行し、6 シーンを埋めます（[セクション 6](#6-良い-storyjson-の書き方) 参照）。Claude Code では、
同梱のスキル **`ltx-prompt-writer`**（`.claude/skills/`）が 1 行のアイデアから書いてくれます。

**ステップ 4 — プロンプトを読む（無料、GPU 不要）。** `python execution/pipeline.py prompts cafe-de-la-manana`

**ステップ 5 — フレームだけ作って確認。**

```powershell
python execution/pipeline.py render cafe-de-la-manana --frames-only     # 1 シーン約 1 分
```

`stories/cafe-de-la-manana/frames/` を開き、**1 枚ずつ**シーンと照らし合わせます。6 枚とも同じ人物か、
衣装は正しいか、動作は筋が通っているか（「マグを手に取る」シーンなら、マグが最初から手にあってはいけない）、
繰り返し出る小道具は同じか。問題があるものは作り直します：

```powershell
python execution/gen_scenes.py cafe-de-la-manana --scene 3 --force
```

**ステップ 6 — クリップ（時間のかかる部分）。** `python execution/pipeline.py render cafe-de-la-manana --clips-only`
（1 クリップ約 7 分）。止まったらもう一度実行すれば、できているものは飛ばします。

**ステップ 7 — 音声チェックと編集。**

```powershell
python execution/pipeline.py qa cafe-de-la-manana
python execution/pipeline.py finish cafe-de-la-manana --no-sfx
python execution/pipeline.py free
```

結果は `stories/<slug>/final/` に出ます：`_final.mp4`（そのままの編集）、`_final_fadeout.mp4`
（+ 最後に黒へフェード — **公開するのは通常これ**）、`_final_sfx.mp4`（+ 効果音、追加した場合）。

---

## 6. 良い `story.json` の書き方

| 項目 | 例 | コツ |
| --- | --- | --- |
| `location` | `in a small sunny apartment kitchen in the morning` | 同じ場所なら一字一句同じに |
| `wardrobe` | `default` | キャラクターの `wardrobe` のキー |
| `first_frame` | `smiling at the camera with a mug in both hands` | **開始時**のポーズ（フレームに写るもの） |
| `first_frame_framing` | `medium close-up at eye level` | 顔が大きく写るほど口元がきれい |
| `action` | `lifts the mug toward the camera and talks` | 10 秒の間に起きること |
| `camera` | `stays static in a medium close-up` | カメラの動きは **1 つだけ** |
| `lighting`、`atmosphere` | `warm golden morning sunlight from the left` | 同じ場所では統一 |
| `dialogue.line` | 正確なセリフ | 10 秒で **約 45 音節** |
| `beats` | 約 3 秒ずつ 3 つの瞬間 | 動作を時間順に並べる |
| `props` | `["mug"]` | ストーリーの `props` で定義した小道具のキー |
| `negative` | `text on screen, subtitles` | このシーンに出してはいけないもの |

- **シーンの中でキャラクターを描写しないこと。** アンカーはすでにプロンプトの先頭にあります。繰り返すと
  モデルが 2 つの説明を平均してしまい、顔がずれます。
- **セリフでクリップを埋めること**（10 秒で約 45 音節）。短いと、モデルが最後に**言葉を勝手に足します**。
- **繰り返し出る物には専用のアンカー**を `props` に。さもないとタクシーがあるシーンでは黄色、次では白になります。
- **クリップの途中で物を手渡ししない。** 受け渡しはカットの切れ目で。
- **2 つの空間にまたがる動作**（車の窓、ドア）：体の位置、カメラの位置、その間を隔てるものを書き、
  誤った解釈を `negative` に入れます。
- **同じ失敗が続くなら構図を変える**。ネガティブを積み重ねない。
- **車に「走り去る」よう指示しない**：モデルはバックさせてしまいます。車は止まったまま、人が離れます。

---

## 7. 仕上げ：音声チェック、効果音、ズーム

| ツール | コマンド | 用途 |
| --- | --- | --- |
| 音声チェック | `python execution/qa_audio.py --story <slug>` | Whisper の書き起こしと台本を比較：途切れたセリフ、勝手に足された言葉 |
| 効果音 | `python execution/sfx.py --catalogo` | 自分の `.mp3` を `sfx/` に置き（`sfx/README.md` 参照）、シーンで指定（`sfx_clips`） |
| 編集ズーム | `python execution/edit_zoom.py <slug>` | 良いテイクに編集効果として寄りを加える |
| 切り抜きクローズアップ | `python execution/closeup_crop.py <slug> --scenes 02 04` | 生成したクリップから 9:16 のアップを切り出す |
| 口元の補正 | `python execution/face_refine.py ...` | 上級者向け：追加の ComfyUI ノードが必要（スクリプト冒頭を参照） |

---

## 8. 別の方法：Google Flow（Omni）

```mermaid
flowchart LR
  F["pipeline.py render --frames-only<br/>ローカルのフレーム（無料）"] --> R{"確認"}
  R --> P["flow_prompts.py --print<br/>Flow 用のプロンプト"]
  P --> G["Google Flow · Omni<br/>フレームモード · 9:16 · 8-10 秒"]
  G --> D["clips/scene_NN.mp4 として保存"]
  D --> Q["qa_audio.py"]
  Q -- "セリフを繰り返す" --> T["flow_post.py trim"]
  T --> Q
  Q -- "OK" --> FN["flow_post.py finish<br/>編集 · -15.5 LUFS · 静止フレーム検出"]
```

同じローカルのフレームを使い、動きと声は Omni が作ります（速く、音質も良いが有料クレジットが必要）。
手順の全体、実測コスト、既知の不具合は [`directives/video_flow_omni.md`](directives/video_flow_omni.md)
（スペイン語）にあります。Flow は**水着の画像を拒否します**。肌の隠れる衣装を使ってください。Flow のクリップを
短くするときは必ず `flow_post.py trim` を使うこと。ffmpeg でそのまま切ると、最終動画でそのシーンが**静止**します。

---

## 9. GPU 時間を大きく節約するルール

1. **新しいストーリーで `pipeline.py all` を使わない。** まずフレーム、確認、それからクリップ。
2. **一貫性は最初のフレームで決まる。** フレームの顔が違えば、どんなプロンプトでも直せません。
3. **固定シード ≠ 完全に同じ顔の保証。** これは「SNS レベル」の一貫性です。強い一貫性が必要なら、
   シートの画像でキャラクターの LoRA を学習させます。
4. **576×1024、24 fps** が 6 GB での最適なバランス（448×832 はより速い）。解像度は **64 の倍数**にします。
5. **口元の細かさは画面に対する顔の大きさで決まり**、全体の解像度ではありません。会話シーンは寄りで。
6. **`workflows/*.json` を手で編集しない。** パイプラインがメモリ上で書き換えるテンプレートです。

---

## 10. よくある問題

| 症状 | 原因 | 対処 |
| --- | --- | --- |
| `check` で `ComfyUI no responde` | 起動していない、またはポートが違う | `setup\start_comfyui.ps1` を実行、または `COMFY_URL` を設定 |
| ダウンロード時に `[TOKEN]` | LTX-2.5 のライセンス未同意、または `HF_TOKEN` がない | 3.2 節を見て `download_models.py` を再実行 |
| `CUDA out of memory` / 途中で止まる | VRAM 不足 | 他の GPU アプリを閉じ、`pipeline.py free` して再実行 |
| セリフの後に言葉を足す | セリフが短すぎる | 約 45 音節に。`qa` が検出します |
| シーンごとに顔が変わる | シーン内でキャラクターを描写した、またはシードを変えた | シーンから外見の記述を消す |
| 最終動画であるシーンが静止する | 別のタイムベースで切ったクリップ | `flow_post.py trim` を使う |
| 480×864 を指定したのに 448×832 になる | 64 の倍数でない | 64 の倍数を使う |
| `PatchedRandomNoise` がない | キャラクターファイルに `noise_patches` がある | 削除する（同梱していないカスタムノードが必要） |

---

## 11. リポジトリ構成

```
video-auto-ia/
├── README*.md                9 言語のガイド
├── AGENTS.md / CLAUDE.md     AI エージェント向けの指示（インストール + 操作）
├── setup/                    install.ps1 · install.sh · start_comfyui.ps1 · download_models.py
├── workflows/                ComfyUI のテンプレート（Z-Image、LTX-2.5）— 手で編集しない
├── execution/                パイプラインのスクリプト（入口：pipeline.py）
├── directives/               詳しい手順と例外ケース（スペイン語）
├── characters/<slug>/        character.json（+ 生成された参照画像とシート）
├── stories/<slug>/           story.json（+ 生成されたプロンプト、フレーム、クリップ、完成動画）
├── sfx/                      自分の効果音（同梱なし）
└── .claude/skills/           ストーリーを書くスキル ltx-prompt-writer
```

生成ファイル（画像、クリップ、完成動画、モデル、ComfyUI）は git に含めません。コードのコメントと
スクリプトのメッセージはスペイン語です。

## 責任ある利用

**架空の**キャラクターを使ってください。本人の同意なく実在の人物の顔や声を生成しないでください。
モデル（Z-Image、LTX-2.5、Gemma）と追加する効果音のライセンスを守り、プラットフォームが求める場合は
AI 生成コンテンツであることを明記してください。

## ライセンス

コードは [MIT](LICENSE) ライセンスです。モデルと ComfyUI にはそれぞれ独自のライセンスがあります。
