# Video Auto IA — Videos mit einer konsistenten, sprechenden Figur auf deiner eigenen GPU

[English](README.md) · [Español](README.es.md) · [Português](README.pt.md) · [Français](README.fr.md) · **Deutsch** · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

Erstelle kurze Hochkant-Videos (~1 Minute, 6 Szenen × 10 s, 9:16), in denen **immer dieselbe Figur**
die Hauptrolle spielt und mit lippensynchroner Stimme **spricht** — mit offenen Modellen auf deiner
eigenen GPU (ComfyUI + Z-Image Turbo + LTX-2.5). Mit Guthaben kannst du dieselben lokalen Bilder auch in
**Google Flow (Omni)** animieren.

> **Nutzt du einen KI-Agenten (Claude Code, Codex, Gemini CLI, Cursor…)?** Öffne ihn in diesem Ordner
> und sag *„installiere alles, was ich zum Erstellen von Videos brauche"*. Seine Anweisungen stehen in
> [`AGENTS.md`](AGENTS.md) (`CLAUDE.md` ist dieselbe Datei): Er installiert alles, prüft die Umgebung
> und führt dich durch dein erstes Video.

> **Die Diagramme sind zoombar.** Es sind Mermaid-Diagramme: Fahre auf GitHub mit der Maus darüber und
> nutze die Schaltflächen **Zoom / Verschieben / Vollbild**, um der Programmlogik zu folgen.


## Beispielergebnis

Das mitgelieferte Beispiel, mit diesem Repository auf einer RTX 3050 (6 GB) erzeugt: der Figurenbogen von **Lucía** (7 Bilder, 10 min) und die 6 Startbilder von **Café de la mañana** (7 min), mit demselben Gesicht in jeder Szene.

<p align="center"><img src="docs/img/cafe_frames.jpg" alt="Die 6 Startbilder" width="100%"></p>

<details><summary>Figurenbogen</summary>

<p align="center"><img src="docs/img/lucia_avatar_sheet.jpg" alt="Figurenbogen" width="600"></p>

</details>


## Vergleich: LTX-2.5 lokal vs. Google Flow

Dieselbe Figur, dieselbe Geschichte und dieselben 6 lokalen Startbilder. Nur die Animations-Engine ist anders.

|  | Lokal (ComfyUI + LTX-2.5) | Google Flow (Omni 1.2 Flash) |
| --- | --- | --- |
| **Video** | [Auf YouTube ansehen](https://youtube.com/shorts/5-SMrynxOa0) | [Auf YouTube ansehen](https://youtube.com/shorts/HnWc9gOaj90) |
| **Kosten** | 0 (deine GPU und Strom) | 144 Flow-Credits (6 × 8 s) |
| **Generierungszeit** | 47 min Clips (+ 7 min Bilder) | ~2 min Clips (+ 7 min Bilder) |
| **Ergebnis** | 60 s · 576×1024 · 6 × 10 s | 48 s · 720×1280 · 6 × 8 s |
| **Sprache (Whisper-QA)** | 93–100 % Übereinstimmung; Satz endet bei 3,8–5,3 s von 10 | 93–100 % Übereinstimmung; Satz füllt 5,7–7,3 s von 8 |
| **Datenschutz / Grenzen** | Alles bleibt auf deinem PC | Cloud; lehnt Bilder in Badekleidung ab |
| **Anleitung** | [directives/pipeline_video_consistente.md](directives/pipeline_video_consistente.md) | [directives/video_flow_omni.md](directives/video_flow_omni.md) |

Beide Videos tragen ein bewegliches Wasserzeichen aus `execution/watermark.py` (`--text "@dein_name"`): Es springt alle 3 s mit Überblendung an eine zufällige Stelle und lässt sich nicht wegschneiden.

---

## Inhalt

1. [So funktioniert es](#1-so-funktioniert-es)
2. [Voraussetzungen](#2-voraussetzungen)
3. [Installation](#3-installation)
4. [Starten und prüfen](#4-starten-und-prüfen)
5. [Dein erstes Video, Schritt für Schritt](#5-dein-erstes-video-schritt-für-schritt)
6. [Eine gute `story.json` schreiben](#6-eine-gute-storyjson-schreiben)
7. [Feinschliff: Audio-QA, Effekte, Zoom](#7-feinschliff-audio-qa-effekte-zoom)
8. [Alternative: Google Flow (Omni)](#8-alternative-google-flow-omni)
9. [Regeln, die Stunden an GPU-Zeit sparen](#9-regeln-die-stunden-an-gpu-zeit-sparen)
10. [Fehlerbehebung](#10-fehlerbehebung)
11. [Aufbau des Repositorys](#11-aufbau-des-repositorys)

---

## 1. So funktioniert es

### 1.1 Die gesamte Pipeline

```mermaid
flowchart LR
  subgraph C["1 · Figur (einmalig)"]
    CJ["character.json<br/>Merkmale + Seed"] --> ZI["Z-Image Turbo<br/>fester Seed"]
    ZI --> SH["Referenzbilder"] --> AS["avatar_sheet.png"]
  end
  subgraph S["2 · Geschichte"]
    SJ["story.json<br/>6 Szenen"] --> PB["prompt_ltx.py<br/>Prompt aus 5 Blöcken"]
  end
  CJ -. "Identitätsanker" .-> PB
  PB --> FF["Z-Image<br/>erstes Bild pro Szene"]
  FF --> RV{"Du prüfst<br/>die 6 Bilder"}
  RV -- "falsch" --> SJ
  RV -- "freigegeben" --> LTX["LTX-2.5 Bild-zu-Video<br/>10-s-Clip + Stimme"]
  LTX --> QA{"qa_audio.py<br/>Whisper: richtiger Satz?"}
  QA -- "erfundene Wörter" --> SJ
  QA -- "ok" --> FIN["finish<br/>ffmpeg-Schnitt + Abblende"]
  FIN --> OUT[("final_fadeout.mp4")]
```

**Das Gesicht der Figur steckt im Seed.** Jede Szene bekommt zuerst ein Standbild (Z-Image, gleicher
Seed + Identitätsanker); du gibst es frei, und erst dann animiert LTX-2.5 es mit Stimme und Ton. LTX
animiert, was es bekommt: Ein gutes Bild ist 90 % eines guten Clips.

### 1.2 So entsteht der Prompt jeder Szene

```mermaid
flowchart TB
  A["character.json → Identitätsanker<br/>Gesicht, Haare, Haut, Körper, Details"] --> P
  W["Garderoben-Schlüssel → Outfit"] --> P
  L["Ort + Requisiten<br/>wiederkehrende haben eine feste Beschreibung"] --> P
  X["Aktion + Kamera<br/>nur eine Bewegung"] --> P
  Y["Licht + Atmosphäre + Stil"] --> P
  Z["Audio: Sprache + exakter Satz<br/>+ 'Stille nach dem Satz' + Effekte + Musik"] --> P
  B["Beats → Zeitleiste<br/>00:00-00:03 · 00:03-00:07 · 00:07-00:10"] --> P
  P["finaler LTX-Prompt (Englisch)"] --> G1["Z-Image: erstes Bild<br/>(Ort, Pose, Bildausschnitt)"]
  P --> G2["LTX-2.5: der 10-s-Clip"]
```

### 1.3 Code-Übersicht

```mermaid
flowchart LR
  CLI["pipeline.py<br/>check · list · free<br/>new-character · build-character<br/>new-story · prompts<br/>render · qa · finish"]
  CLI --> CH["character.py<br/>Character, anchor()"]
  CLI --> ST["story.py<br/>Story, Szenen, Pfade"]
  CLI --> GC["gen_character.py<br/>Referenzbilder"]
  CLI --> AV["build_avatar_sheet.py<br/>Bogen als PNG"]
  CLI --> GS["gen_scenes.py<br/>Bilder + Clips"]
  CLI --> QA["qa_audio.py<br/>Whisper-Prüfung"]
  CLI --> SX["stitch.py · sfx.py<br/>ffmpeg"]
  GS --> PL["prompt_ltx.py<br/>build_prompt()"]
  GC --> API
  GS --> API["comfy_api.py<br/>UI-JSON → API-Graph<br/>Upload · Ausführen · VRAM freigeben"]
  API -- "HTTP :8188" --> COMFY[("ComfyUI<br/>workflows/*.json")]
  PL --> CH
  ST --> CH
```

---

## 2. Voraussetzungen

| Ressource | Getestetes Minimum | Hinweise |
| --- | --- | --- |
| GPU | NVIDIA mit **6 GB VRAM** (RTX 3050) | Mehr VRAM = schneller. Ohne NVIDIA ist LTX-2.5 nicht praktikabel |
| RAM | 32 GB (64 GB empfohlen) | Was nicht in den VRAM passt, wird in den RAM ausgelagert |
| Festplatte | **~70 GB frei** | 61 GB Modelle + ComfyUI + deine Videos |
| Betriebssystem | Windows 10/11, Linux oder WSL2 | macOS nur für den Bildteil |
| Software | Git, Python 3.10–3.13, ffmpeg | Der Installer prüft alles (installiert ffmpeg unter Windows) |
| Konto | [Hugging Face](https://huggingface.co) (kostenlos) | Die LTX-2.5-Modelle erfordern das Akzeptieren ihrer Lizenz |

**Gemessen auf einer RTX 3050 mit 6 GB** (576×1024, 24 fps): ein Bild ~1 min · ein 10-s-Clip ~7 min ·
komplettes Video mit 6 Szenen ~50 min · Figurenbogen (17 Bilder) ~12 min.

---

## 3. Installation

```mermaid
flowchart TB
  A["git clone"] --> B["LTX-2.5-Lizenz akzeptieren<br/>+ HF_TOKEN"]
  B --> C["setup/install.ps1 · install.sh"]
  C --> C1["prüft git · python · ffmpeg · GPU"]
  C1 --> C2["klont ComfyUI<br/>+ PyTorch-CUDA-Umgebung"]
  C2 --> C3[".venv der Pipeline"]
  C3 --> C4["download_models.py<br/>liest die Modelle aus workflows/*.json"]
  C4 --> D["ComfyUI starten"] --> E["pipeline.py check ✔"]
```

### 3.1 Klonen

```powershell
git clone https://github.com/jhonsu01/video-auto-ia.git
cd video-auto-ia
```

### 3.2 LTX-2.5-Lizenz und Token

1. Melde dich auf <https://huggingface.co/Lightricks/LTX-2.5> an und akzeptiere die Lizenz.
2. Erstelle ein **Lese**-Token unter <https://huggingface.co/settings/tokens>.
3. Setze es vor der Installation im Terminal (speichere es nie in einer Datei des Repositorys):

```powershell
$env:HF_TOKEN = "hf_dein_token"
```

```bash
export HF_TOKEN=hf_dein_token
```

### 3.3 Installer ausführen

```powershell
powershell -ExecutionPolicy Bypass -File setup\install.ps1
```

```bash
bash setup/install.sh
```

| Ich möchte… | Befehl |
| --- | --- |
| Ein vorhandenes ComfyUI nutzen | `setup\install.ps1 -ComfyDir "D:\ComfyUI"` · `COMFY_DIR=/pfad bash setup/install.sh` |
| Vorerst ohne Modelle installieren | `-SkipModels` · `--skip-models` |
| Die Modelle später laden | `.venv\Scripts\python setup\download_models.py --comfy .\ComfyUI` |
| Nur den Bildteil (24 GB) | `... download_models.py --comfy .\ComfyUI --only image` |

Er ist **idempotent**: Wenn etwas fehlschlägt (Netz, Token), behebe es und starte ihn erneut; Erledigtes
wird übersprungen, halbe Downloads werden fortgesetzt.

---

## 4. Starten und prüfen

Lass ComfyUI in **einem anderen Terminal** laufen:

```powershell
powershell -ExecutionPolicy Bypass -File setup\start_comfyui.ps1
```

```bash
cd ComfyUI && .venv/bin/python main.py --port 8188
```

Aktiviere im Arbeitsterminal die Umgebung der Pipeline und prüfe:

```powershell
.venv\Scripts\Activate.ps1
python execution/pipeline.py check
```

Alles sollte `[ok]` zeigen. Wenn ComfyUI einen anderen Port nutzt: `$env:COMFY_URL = "http://127.0.0.1:8189"`.

---

## 5. Dein erstes Video, Schritt für Schritt

Das Repository enthält ein Beispiel: die erfundene Figur **Lucía** (`characters/lucia/`) und die
Geschichte **Café de la mañana** (`stories/cafe-de-la-manana/`, Dialog auf Spanisch). Nutze sie zuerst
und erstelle dann deine eigenen; der Dialog kann in jeder Sprache sein, die LTX-2.5 spricht.

**Schritt 1 — Figur.** `python execution/pipeline.py new-character --name "Lucia"` erstellt
`characters/<slug>/character.json`. Was die Identität festlegt:

| Feld | Zweck |
| --- | --- |
| `seed` | **Das Gesicht steckt im Seed.** Gleicher Seed + gleiche Merkmale = dieselbe Person |
| `identity`, `face`, `hair`, `skin`, `body` | Konkrete körperliche Merkmale, auf Englisch |
| `signature_details` | 2–3 sichtbare **Anker** (Brille, Sommersprossen, ein Ohrring), **mit Anzahl** geschrieben ("exactly one silver stud in each earlobe") |
| `wardrobe` | Outfits per Schlüssel (`default`, `casual`, `work`…); Szenen wählen sie per Name |
| `negative_prompt`, `style` | Was nie erscheinen darf, und der fotografische Look |
| `audio.voice` | Wie die Stimme klingt (LTX erzeugt sie daraus) |

**Schritt 2 — Figurenbogen.**

```powershell
python execution/pipeline.py build-character lucia --quick    # 7 Bilder, ~5 min
```

Prüfe `characters/lucia/avatar_sheet.png`. **Gefällt dir das Gesicht nicht, ändere jetzt den Seed oder
die Merkmale** — alles andere übernimmt es.

**Schritt 3 — Geschichte.** `python execution/pipeline.py new-story --title "Meine Geschichte" --character lucia --language de-DE`
und fülle die 6 Szenen aus (siehe [Abschnitt 6](#6-eine-gute-storyjson-schreiben)). In Claude Code
schreibt die mitgelieferte Skill **`ltx-prompt-writer`** (`.claude/skills/`) sie aus einer einzeiligen Idee.

**Schritt 4 — Prompts lesen (kostenlos, ohne GPU).** `python execution/pipeline.py prompts cafe-de-la-manana`

**Schritt 5 — Nur Bilder, dann prüfen.**

```powershell
python execution/pipeline.py render cafe-de-la-manana --frames-only     # ~1 min pro Szene
```

Öffne `stories/cafe-de-la-manana/frames/` und vergleiche **jedes** Bild mit seiner Szene: dieselbe
Person in allen 6? das richtige Outfit? ergibt die Aktion Sinn (wenn sie laut Szene „die Tasse nimmt",
darf die Tasse nicht schon in ihrer Hand sein)? dieselben wiederkehrenden Requisiten? Erzeuge neu, was
nicht passt:

```powershell
python execution/gen_scenes.py cafe-de-la-manana --scene 3 --force
```

**Schritt 6 — Clips (der langsame Teil).** `python execution/pipeline.py render cafe-de-la-manana --clips-only`
(~7 min pro Clip). Bricht es ab, starte erneut: Vorhandenes wird übersprungen.

**Schritt 7 — Audioprüfung und Schnitt.**

```powershell
python execution/pipeline.py qa cafe-de-la-manana
python execution/pipeline.py finish cafe-de-la-manana --no-sfx
python execution/pipeline.py free
```

Ergebnis in `stories/<slug>/final/`: `_final.mp4` (sauberer Schnitt), `_final_fadeout.mp4` (+ Abblende
auf Schwarz — **meist die Version zum Veröffentlichen**), `_final_sfx.mp4` (+ Soundeffekte, falls vorhanden).

---

## 6. Eine gute `story.json` schreiben

| Feld | Beispiel | Tipp |
| --- | --- | --- |
| `location` | `in a small sunny apartment kitchen in the morning` | Für denselben Ort wortgleich wiederholen |
| `wardrobe` | `default` | Ein Schlüssel aus dem `wardrobe` der Figur |
| `first_frame` | `smiling at the camera with a mug in both hands` | Die **Start**-Pose (was das Bild zeigt) |
| `first_frame_framing` | `medium close-up at eye level` | Größeres Gesicht im Bild = besserer Mund |
| `action` | `lifts the mug toward the camera and talks` | Was in den 10 s passiert |
| `camera` | `stays static in a medium close-up` | Nur **eine** Kamerabewegung |
| `lighting`, `atmosphere` | `warm golden morning sunlight from the left` | Am selben Ort gleich lassen |
| `dialogue.line` | der exakte gesprochene Satz | **~45 Silben** für 10 s |
| `beats` | 3 Momente von je ~3 s | Ordnen die Aktion zeitlich |
| `props` | `["mug"]` | Schlüssel der in `props` der Geschichte definierten Objekte |
| `negative` | `text on screen, subtitles` | Was diese Szene NICHT zeigen darf |

- **Beschreibe die Figur nicht in den Szenen.** Der Anker steht schon am Anfang des Prompts; eine
  Wiederholung lässt das Modell zwei Beschreibungen mitteln, und das Gesicht driftet.
- **Der Satz muss den Clip füllen** (~45 Silben in 10 s). Ist er zu kurz, **erfindet** das Modell am Ende Wörter.
- **Wiederkehrende Objekte bekommen einen eigenen Anker** in `props`, sonst ist das Taxi in einer Szene
  gelb und in der nächsten weiß.
- **Ein Objekt wechselt innerhalb eines Clips nicht die Hand.** Die Übergabe gehört in den Schnitt.
- **Aktionen zwischen zwei Räumen** (Autofenster, Tür): Sag, wo der Körper ist, wo die Kamera ist und was
  sie trennt, und schreib die falsche Lesart in `negative`.
- **Gegen einen wiederholten Fehler die Komposition ändern**; keine Negativ-Listen stapeln.
- **Lass ein Fahrzeug nie „wegfahren"**: Das Modell fährt es rückwärts. Das Auto bleibt; die Person geht.

---

## 7. Feinschliff: Audio-QA, Effekte, Zoom

| Werkzeug | Befehl | Wofür |
| --- | --- | --- |
| Audio-QA | `python execution/qa_audio.py --story <slug>` | Whisper-Transkript vs. Drehbuch: abgeschnittene Sätze, erfundene Wörter |
| Soundeffekte | `python execution/sfx.py --catalogo` | Lege deine `.mp3` in `sfx/` (siehe `sfx/README.md`) und gib sie pro Szene an (`sfx_clips`) |
| Schnitt-Zoom | `python execution/edit_zoom.py <slug>` | Heranzoomen als Schnitteffekt auf der guten Aufnahme |
| Nahaufnahme per Ausschnitt | `python execution/closeup_crop.py <slug> --scenes 02 04` | 9:16-Nahaufnahme aus dem erzeugten Clip |
| Mund-Verfeinerung | `python execution/face_refine.py ...` | Fortgeschritten: braucht zusätzliche ComfyUI-Nodes (siehe Skriptkopf) |

---

## 8. Alternative: Google Flow (Omni)

```mermaid
flowchart LR
  F["pipeline.py render --frames-only<br/>lokale Bilder (kostenlos)"] --> R{"prüfen"}
  R --> P["flow_prompts.py --print<br/>Prompts für Flow"]
  P --> G["Google Flow · Omni<br/>Modus Frames · 9:16 · 8-10 s"]
  G --> D["als clips/scene_NN.mp4 speichern"]
  D --> Q["qa_audio.py"]
  Q -- "wiederholt den Satz" --> T["flow_post.py trim"]
  T --> Q
  Q -- "ok" --> FN["flow_post.py finish<br/>Schnitt · -15,5 LUFS · Standbild-Check"]
```

Dieselben lokalen Bilder, aber Omni erzeugt Bewegung und Stimme (schneller, besserer Ton, kostenpflichtige
Credits). Vollständiges Verfahren, gemessene Kosten und bekannte Fehler in
[`directives/video_flow_omni.md`](directives/video_flow_omni.md) (auf Spanisch). Flow **lehnt Bilder in
Badekleidung ab** — nutze bedeckte Outfits. Kürze Flow-Clips immer mit `flow_post.py trim`: Ein einfacher
ffmpeg-Schnitt **friert** diese Szene im fertigen Video ein.

---

## 9. Regeln, die Stunden an GPU-Zeit sparen

1. **Nie `pipeline.py all` bei einer neuen Geschichte.** Erst Bilder, prüfen, dann Clips.
2. **Konsistenz steckt im ersten Bild.** Stimmt das Gesicht im Bild nicht, rettet es kein Prompt.
3. **Fester Seed ≠ garantiert identisches Gesicht.** Das ist „Social-Media"-Konsistenz; für starke
   Kontinuität trainiere ein LoRA der Figur mit den Bildern des Bogens.
4. **576×1024 bei 24 fps** ist der beste Kompromiss für 6 GB (448×832 ist schneller). Die Auflösung muss
   ein **Vielfaches von 64** sein.
5. **Munddetails hängen von der Gesichtsgröße im Bild ab**, nicht von der Gesamtauflösung: bei Dialogen
   enger kadrieren.
6. **`workflows/*.json` nicht von Hand bearbeiten.** Es sind Vorlagen, die die Pipeline im Speicher anpasst.

---

## 10. Fehlerbehebung

| Symptom | Ursache | Lösung |
| --- | --- | --- |
| `ComfyUI no responde` bei `check` | Läuft nicht oder anderer Port | `setup\start_comfyui.ps1`, oder `COMFY_URL` setzen |
| `[TOKEN]` beim Download | LTX-2.5-Lizenz nicht akzeptiert oder `HF_TOKEN` fehlt | Abschnitt 3.2, dann `download_models.py` erneut |
| `CUDA out of memory` / Abbruch mittendrin | VRAM voll | Andere GPU-Apps schließen, `pipeline.py free`, erneut starten |
| Clip erfindet Wörter nach dem Satz | Satz zu kurz | ~45 Silben; `qa` erkennt es |
| Gesicht ändert sich zwischen Szenen | Figur in der Szene beschrieben oder Seed geändert | Körpermerkmale aus den Szenen entfernen |
| Eine Szene ist im fertigen Video eingefroren | Clip mit anderer Zeitbasis gekürzt | `flow_post.py trim` verwenden |
| 448×832 statt 480×864 | Kein Vielfaches von 64 | Vielfache von 64 verwenden |
| `PatchedRandomNoise` fehlt | `noise_patches` in der Figurendatei | Entfernen (benötigt einen nicht enthaltenen Node) |

---

## 11. Aufbau des Repositorys

```
video-auto-ia/
├── README*.md                Anleitung in 9 Sprachen
├── AGENTS.md / CLAUDE.md     Anweisungen für KI-Agenten (installieren + bedienen)
├── setup/                    install.ps1 · install.sh · start_comfyui.ps1 · download_models.py
├── workflows/                ComfyUI-Vorlagen (Z-Image, LTX-2.5) — nicht von Hand bearbeiten
├── execution/                Pipeline-Skripte (Einstieg: pipeline.py)
├── directives/               detaillierte Abläufe und Grenzfälle (Spanisch)
├── characters/<slug>/        character.json (+ erzeugte Bilder und Bogen)
├── stories/<slug>/           story.json (+ erzeugte Prompts, Bilder, Clips, Endvideo)
├── sfx/                      deine Soundeffekte (nicht enthalten)
└── .claude/skills/           Skill ltx-prompt-writer zum Schreiben von Geschichten
```

Erzeugte Dateien (Bilder, Clips, Endvideos, Modelle, ComfyUI) werden nicht versioniert. Code-Kommentare
und Skriptmeldungen sind auf Spanisch.

## Verantwortungsvoller Einsatz

Verwende **erfundene** Figuren. Erzeuge Gesicht oder Stimme realer Personen nicht ohne deren Zustimmung.
Beachte die Lizenzen der Modelle (Z-Image, LTX-2.5, Gemma) und der hinzugefügten Sounds. Kennzeichne
KI-generierte Inhalte, wo Plattformen es verlangen.

## Lizenz

Code unter [MIT](LICENSE). Die Modelle und ComfyUI haben eigene Lizenzen.
