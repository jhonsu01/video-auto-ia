# Video Auto IA — des vidéos avec un personnage cohérent qui parle, sur votre propre GPU

[English](README.md) · [Español](README.es.md) · [Português](README.pt.md) · **Français** · [Deutsch](README.de.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

Créez de courtes vidéos verticales (~1 minute, 6 scènes × 10 s, 9:16) avec **toujours le même
personnage**, qui **parle** avec une voix et des lèvres synchronisées, grâce à des modèles ouverts sur
votre propre GPU (ComfyUI + Z-Image Turbo + LTX-2.5). Si vous avez des crédits, vous pouvez aussi animer
les mêmes images locales dans **Google Flow (Omni)**.

> **Vous utilisez un agent IA (Claude Code, Codex, Gemini CLI, Cursor…) ?** Ouvrez-le dans ce dossier et
> dites *« installe ce qu'il faut pour créer des vidéos »*. Ses instructions sont dans
> [`AGENTS.md`](AGENTS.md) (`CLAUDE.md` est le même fichier) : il installe tout, vérifie
> l'environnement et vous guide pour votre première vidéo.

> **Les diagrammes sont zoomables.** Ce sont des graphiques Mermaid : sur GitHub, survolez-les et
> utilisez les boutons **zoom / déplacer / plein écran** pour suivre la logique du programme.


## Exemple de résultat

L'exemple fourni, généré avec ce dépôt sur une RTX 3050 (6 Go) : la planche de **Lucía** (7 images, 10 min) et les 6 premières images de **Café de la mañana** (7 min), avec le même visage dans chaque scène.

<p align="center"><img src="docs/img/cafe_frames.jpg" alt="Les 6 premières images" width="100%"></p>

<details><summary>Planche du personnage</summary>

<p align="center"><img src="docs/img/lucia_avatar_sheet.jpg" alt="Planche du personnage" width="600"></p>

</details>


## Comparaison : LTX-2.5 en local vs Google Flow

Même personnage, même histoire et les mêmes 6 premières images locales. Seul le moteur d'animation change.

|  | Local (ComfyUI + LTX-2.5) | Google Flow (Omni 1.2 Flash) |
| --- | --- | --- |
| **Vidéo** | [Voir sur YouTube](https://youtube.com/shorts/5-SMrynxOa0) | [Voir sur YouTube](https://youtube.com/shorts/HnWc9gOaj90) |
| **Coût** | 0 (votre GPU et l'électricité) | 144 crédits Flow (6 × 8 s) |
| **Temps de génération** | 47 min de clips (+ 7 min d'images) | ~2 min de clips (+ 7 min d'images) |
| **Résultat** | 60 s · 576×1024 · 6 × 10 s | 48 s · 720×1280 · 6 × 8 s |
| **Voix (QA Whisper)** | 93–100 % de concordance ; la réplique finit entre 3,8 et 5,3 s sur 10 | 93–100 % de concordance ; la réplique remplit 5,7–7,3 s sur 8 |
| **Confidentialité / limites** | Tout reste sur votre PC | Dans le cloud ; refuse les images en maillot de bain |
| **Guide** | [directives/pipeline_video_consistente.md](directives/pipeline_video_consistente.md) | [directives/video_flow_omni.md](directives/video_flow_omni.md) |

Les deux vidéos portent un filigrane mobile ajouté avec `execution/watermark.py` (`--text "@votre_nom"`) : il saute à une position aléatoire toutes les 3 s avec un fondu, impossible à recadrer.

---

## Sommaire

1. [Fonctionnement](#1-fonctionnement)
2. [Prérequis](#2-prérequis)
3. [Installation](#3-installation)
4. [Démarrer et vérifier](#4-démarrer-et-vérifier)
5. [Votre première vidéo, pas à pas](#5-votre-première-vidéo-pas-à-pas)
6. [Bien écrire un `story.json`](#6-bien-écrire-un-storyjson)
7. [Finitions : QA audio, effets, zoom](#7-finitions--qa-audio-effets-zoom)
8. [Alternative : Google Flow (Omni)](#8-alternative--google-flow-omni)
9. [Règles qui économisent des heures de GPU](#9-règles-qui-économisent-des-heures-de-gpu)
10. [Dépannage](#10-dépannage)
11. [Structure du dépôt](#11-structure-du-dépôt)

---

## 1. Fonctionnement

### 1.1 Le pipeline complet

```mermaid
flowchart LR
  subgraph C["1 · Personnage (une fois)"]
    CJ["character.json<br/>traits + graine"] --> ZI["Z-Image Turbo<br/>graine fixe"]
    ZI --> SH["images de référence"] --> AS["avatar_sheet.png"]
  end
  subgraph S["2 · Histoire"]
    SJ["story.json<br/>6 scènes"] --> PB["prompt_ltx.py<br/>prompt en 5 blocs"]
  end
  CJ -. "ancre d'identité" .-> PB
  PB --> FF["Z-Image<br/>première image par scène"]
  FF --> RV{"Vous vérifiez<br/>les 6 images"}
  RV -- "à corriger" --> SJ
  RV -- "validées" --> LTX["LTX-2.5 image vers vidéo<br/>clip de 10 s + voix"]
  LTX --> QA{"qa_audio.py<br/>Whisper : bonne réplique ?"}
  QA -- "mots inventés" --> SJ
  QA -- "ok" --> FIN["finish<br/>montage ffmpeg + fondu"]
  FIN --> OUT[("final_fadeout.mp4")]
```

**Le visage du personnage vit dans la graine.** Chaque scène reçoit d'abord une image fixe (Z-Image,
même graine + ancre d'identité) ; vous la validez, puis seulement LTX-2.5 l'anime avec voix et son.
LTX anime ce qu'il reçoit : une bonne image, c'est 90 % d'un bon clip.

### 1.2 Construction du prompt de chaque scène

```mermaid
flowchart TB
  A["character.json → ancre d'identité<br/>visage, cheveux, peau, corps, détails"] --> P
  W["clé de garde-robe → tenue"] --> P
  L["lieu + objets<br/>les récurrents ont une seule description"] --> P
  X["action + caméra<br/>un seul mouvement"] --> P
  Y["lumière + ambiance + style"] --> P
  Z["Audio : langue + réplique exacte<br/>+ 'silence après la réplique' + effets + musique"] --> P
  B["beats → chronologie<br/>00:00-00:03 · 00:03-00:07 · 00:07-00:10"] --> P
  P["prompt LTX final (en anglais)"] --> G1["Z-Image : première image<br/>(lieu, pose, cadrage)"]
  P --> G2["LTX-2.5 : le clip de 10 s"]
```

### 1.3 Carte du code

```mermaid
flowchart LR
  CLI["pipeline.py<br/>check · list · free<br/>new-character · build-character<br/>new-story · prompts<br/>render · qa · finish"]
  CLI --> CH["character.py<br/>Character, anchor()"]
  CLI --> ST["story.py<br/>Story, scènes, chemins"]
  CLI --> GC["gen_character.py<br/>images de référence"]
  CLI --> AV["build_avatar_sheet.py<br/>planche PNG"]
  CLI --> GS["gen_scenes.py<br/>images + clips"]
  CLI --> QA["qa_audio.py<br/>contrôle Whisper"]
  CLI --> SX["stitch.py · sfx.py<br/>ffmpeg"]
  GS --> PL["prompt_ltx.py<br/>build_prompt()"]
  GC --> API
  GS --> API["comfy_api.py<br/>JSON de l'UI → graphe API<br/>envoi · exécution · libère la VRAM"]
  API -- "HTTP :8188" --> COMFY[("ComfyUI<br/>workflows/*.json")]
  PL --> CH
  ST --> CH
```

---

## 2. Prérequis

| Ressource | Minimum testé | Notes |
| --- | --- | --- |
| GPU | NVIDIA avec **6 Go de VRAM** (RTX 3050) | Plus de VRAM = plus rapide. Sans NVIDIA, LTX-2.5 n'est pas praticable |
| RAM | 32 Go (64 Go recommandés) | Ce qui ne tient pas en VRAM passe en RAM |
| Disque | **~70 Go libres** | 61 Go de modèles + ComfyUI + vos vidéos |
| OS | Windows 10/11, Linux ou WSL2 | macOS seulement pour la partie image |
| Logiciels | Git, Python 3.10–3.13, ffmpeg | L'installeur vérifie tout (installe ffmpeg sous Windows) |
| Compte | [Hugging Face](https://huggingface.co) (gratuit) | Les modèles LTX-2.5 exigent d'accepter leur licence |

**Mesuré sur une RTX 3050 6 Go** (576×1024, 24 i/s) : une image ~1 min · un clip de 10 s ~7 min ·
vidéo complète de 6 scènes ~50 min · planche du personnage (17 images) ~12 min.

---

## 3. Installation

```mermaid
flowchart TB
  A["git clone"] --> B["accepter la licence LTX-2.5<br/>+ HF_TOKEN"]
  B --> C["setup/install.ps1 · install.sh"]
  C --> C1["vérifie git · python · ffmpeg · GPU"]
  C1 --> C2["clone ComfyUI<br/>+ environnement PyTorch CUDA"]
  C2 --> C3[".venv du pipeline"]
  C3 --> C4["download_models.py<br/>lit les modèles dans workflows/*.json"]
  C4 --> D["démarrer ComfyUI"] --> E["pipeline.py check ✔"]
```

### 3.1 Cloner

```powershell
git clone https://github.com/jhonsu01/video-auto-ia.git
cd video-auto-ia
```

### 3.2 Licence et jeton LTX-2.5

1. Connectez-vous sur <https://huggingface.co/Lightricks/LTX-2.5> et acceptez la licence.
2. Créez un jeton en **lecture** sur <https://huggingface.co/settings/tokens>.
3. Définissez-le dans le terminal avant l'installation (ne l'enregistrez jamais dans un fichier du dépôt) :

```powershell
$env:HF_TOKEN = "hf_votre_jeton"
```

```bash
export HF_TOKEN=hf_votre_jeton
```

### 3.3 Lancer l'installeur

```powershell
powershell -ExecutionPolicy Bypass -File setup\install.ps1
```

```bash
bash setup/install.sh
```

| Je veux… | Commande |
| --- | --- |
| Utiliser un ComfyUI existant | `setup\install.ps1 -ComfyDir "D:\ComfyUI"` · `COMFY_DIR=/chemin bash setup/install.sh` |
| Installer sans les modèles pour l'instant | `-SkipModels` · `--skip-models` |
| Télécharger les modèles plus tard | `.venv\Scripts\python setup\download_models.py --comfy .\ComfyUI` |
| Partie image seulement (24 Go) | `... download_models.py --comfy .\ComfyUI --only image` |

Il est **idempotent** : si quelque chose échoue (réseau, jeton), corrigez et relancez ; il saute ce qui
est fait et reprend les téléchargements partiels.

---

## 4. Démarrer et vérifier

Laissez ComfyUI tourner dans **un autre terminal** :

```powershell
powershell -ExecutionPolicy Bypass -File setup\start_comfyui.ps1
```

```bash
cd ComfyUI && .venv/bin/python main.py --port 8188
```

Dans votre terminal de travail, activez l'environnement du pipeline et vérifiez :

```powershell
.venv\Scripts\Activate.ps1
python execution/pipeline.py check
```

Tout doit afficher `[ok]`. Si ComfyUI utilise un autre port : `$env:COMFY_URL = "http://127.0.0.1:8189"`.

---

## 5. Votre première vidéo, pas à pas

Le dépôt contient un exemple : le personnage inventé **Lucía** (`characters/lucia/`) et l'histoire
**Café de la mañana** (`stories/cafe-de-la-manana/`, dialogues en espagnol). Utilisez-les d'abord, puis
créez les vôtres ; les dialogues peuvent être dans toute langue que parle LTX-2.5.

**Étape 1 — Personnage.** `python execution/pipeline.py new-character --name "Lucia"` crée
`characters/<slug>/character.json`. Ce qui fixe l'identité :

| Champ | Rôle |
| --- | --- |
| `seed` | **Le visage vit dans la graine.** Même graine + mêmes traits = même personne |
| `identity`, `face`, `hair`, `skin`, `body` | Traits physiques concrets, en anglais |
| `signature_details` | 2–3 **ancres** visibles (lunettes, taches de rousseur, une boucle d'oreille), écrites **par nombre** ("exactly one silver stud in each earlobe") |
| `wardrobe` | Tenues par clé (`default`, `casual`, `work`…) ; les scènes les choisissent par nom |
| `negative_prompt`, `style` | Ce qui ne doit jamais apparaître et le rendu photo |
| `audio.voice` | Le timbre de la voix (LTX la génère à partir de cela) |

**Étape 2 — Planche du personnage.**

```powershell
python execution/pipeline.py build-character lucia --quick    # 7 images, ~5 min
```

Vérifiez `characters/lucia/avatar_sheet.png`. **Si le visage ne vous plaît pas, changez la graine ou
les traits maintenant** : tout le reste en hérite.

**Étape 3 — Histoire.** `python execution/pipeline.py new-story --title "Mon histoire" --character lucia --language fr-FR`
puis remplissez les 6 scènes (voir la [section 6](#6-bien-écrire-un-storyjson)). Dans Claude Code, la
skill fournie **`ltx-prompt-writer`** (`.claude/skills/`) l'écrit à partir d'une idée en une ligne.

**Étape 4 — Lire les prompts (gratuit, sans GPU).** `python execution/pipeline.py prompts cafe-de-la-manana`

**Étape 5 — Images seulement, puis vérification.**

```powershell
python execution/pipeline.py render cafe-de-la-manana --frames-only     # ~1 min par scène
```

Ouvrez `stories/cafe-de-la-manana/frames/` et comparez **chaque** image à sa scène : la même personne
sur les 6 ? la bonne tenue ? l'action est-elle logique (si la scène dit qu'elle « prend la tasse », la
tasse ne peut pas déjà être dans sa main) ? les mêmes objets récurrents ? Régénérez ce qui ne va pas :

```powershell
python execution/gen_scenes.py cafe-de-la-manana --scene 3 --force
```

**Étape 6 — Clips (la partie lente).** `python execution/pipeline.py render cafe-de-la-manana --clips-only`
(~7 min par clip). S'il s'arrête, relancez : il saute ce qui existe.

**Étape 7 — Contrôle audio et montage.**

```powershell
python execution/pipeline.py qa cafe-de-la-manana
python execution/pipeline.py finish cafe-de-la-manana --no-sfx
python execution/pipeline.py free
```

Résultat dans `stories/<slug>/final/` : `_final.mp4` (montage propre), `_final_fadeout.mp4` (+ fondu au
noir — **en général celui que vous publiez**), `_final_sfx.mp4` (+ effets sonores, si vous en ajoutez).

---

## 6. Bien écrire un `story.json`

| Champ | Exemple | Conseil |
| --- | --- | --- |
| `location` | `in a small sunny apartment kitchen in the morning` | Répétez-le à l'identique pour le même lieu |
| `wardrobe` | `default` | Une clé du `wardrobe` du personnage |
| `first_frame` | `smiling at the camera with a mug in both hands` | La pose **de départ** (ce que montre l'image) |
| `first_frame_framing` | `medium close-up at eye level` | Visage plus grand dans le cadre = meilleure bouche |
| `action` | `lifts the mug toward the camera and talks` | Ce qui se passe pendant les 10 s |
| `camera` | `stays static in a medium close-up` | **Un seul** mouvement de caméra |
| `lighting`, `atmosphere` | `warm golden morning sunlight from the left` | Identique dans un même lieu |
| `dialogue.line` | la réplique exacte | **~45 syllabes** pour 10 s |
| `beats` | 3 moments d'environ 3 s | Ordonnent l'action dans le temps |
| `props` | `["mug"]` | Clés d'objets définis dans les `props` de l'histoire |
| `negative` | `text on screen, subtitles` | Ce que cette scène ne doit PAS montrer |

- **Ne décrivez pas le personnage dans les scènes.** L'ancre ouvre déjà le prompt ; la répéter pousse le
  modèle à moyenner deux descriptions et le visage dérive.
- **La réplique doit remplir le clip** (~45 syllabes en 10 s). Trop courte, le modèle **invente des mots** à la fin.
- **Les objets récurrents ont leur propre ancre** dans `props`, sinon le taxi est jaune dans une scène et
  blanc dans la suivante.
- **Un objet ne change pas de main pendant un clip.** L'échange se fait à la coupe.
- **Actions entre deux espaces** (vitre de voiture, porte) : dites où est le corps, où est la caméra et
  ce qui les sépare, et mettez la mauvaise lecture dans `negative`.
- **Face à une erreur répétée, changez la composition** ; n'empilez pas les négatifs.
- **Ne demandez jamais à un véhicule de « partir »** : le modèle le fait reculer. La voiture reste ; la
  personne s'éloigne.

---

## 7. Finitions : QA audio, effets, zoom

| Outil | Commande | À quoi ça sert |
| --- | --- | --- |
| QA audio | `python execution/qa_audio.py --story <slug>` | Transcription Whisper vs script : répliques coupées, mots inventés |
| Effets sonores | `python execution/sfx.py --catalogo` | Mettez vos `.mp3` dans `sfx/` (voir `sfx/README.md`) et déclarez-les par scène (`sfx_clips`) |
| Zoom de montage | `python execution/edit_zoom.py <slug>` | Avancée de caméra comme effet de montage sur la bonne prise |
| Gros plan par recadrage | `python execution/closeup_crop.py <slug> --scenes 02 04` | Gros plan 9:16 recadré dans le clip généré |
| Affinage de la bouche | `python execution/face_refine.py ...` | Avancé : nécessite des nœuds ComfyUI supplémentaires (voir l'en-tête du script) |

---

## 8. Alternative : Google Flow (Omni)

```mermaid
flowchart LR
  F["pipeline.py render --frames-only<br/>images locales (gratuit)"] --> R{"vérification"}
  R --> P["flow_prompts.py --print<br/>prompts pour Flow"]
  P --> G["Google Flow · Omni<br/>mode Images · 9:16 · 8-10 s"]
  G --> D["enregistrer en clips/scene_NN.mp4"]
  D --> Q["qa_audio.py"]
  Q -- "répète la réplique" --> T["flow_post.py trim"]
  T --> Q
  Q -- "ok" --> FN["flow_post.py finish<br/>montage · -15,5 LUFS · gels d'image"]
```

Les mêmes images locales, mais Omni génère le mouvement et la voix (plus rapide, meilleur son, crédits
payants). Procédure complète, coûts mesurés et pannes connues dans
[`directives/video_flow_omni.md`](directives/video_flow_omni.md) (en espagnol). Flow **refuse les images
en maillot de bain** — utilisez des tenues couvrantes. Pour couper un clip Flow, utilisez toujours
`flow_post.py trim` : une coupe ffmpeg simple **fige** cette scène dans le montage final.

---

## 9. Règles qui économisent des heures de GPU

1. **Jamais `pipeline.py all` sur une nouvelle histoire.** Images d'abord, vérification, puis clips.
2. **La cohérence vit dans la première image.** Si le visage de l'image est faux, aucun prompt ne le corrige.
3. **Graine fixe ≠ visage identique garanti.** C'est une cohérence « réseaux sociaux » ; pour une
   continuité forte, entraînez un LoRA du personnage avec les images de la planche.
4. **576×1024 à 24 i/s** est le bon compromis pour 6 Go (448×832 est plus rapide). La résolution doit
   être un **multiple de 64**.
5. **Le détail de la bouche dépend de la taille du visage dans le cadre**, pas de la résolution totale :
   cadrez plus serré pour les dialogues.
6. **Ne modifiez pas `workflows/*.json` à la main.** Ce sont des modèles que le pipeline modifie en mémoire.

---

## 10. Dépannage

| Symptôme | Cause | Solution |
| --- | --- | --- |
| `ComfyUI no responde` dans `check` | Pas démarré ou autre port | `setup\start_comfyui.ps1`, ou définir `COMFY_URL` |
| `[TOKEN]` au téléchargement | Licence LTX-2.5 non acceptée ou `HF_TOKEN` absent | Section 3.2, puis relancer `download_models.py` |
| `CUDA out of memory` / arrêt en cours | VRAM pleine | Fermez les autres applis GPU, `pipeline.py free`, relancez |
| Le clip invente des mots après la réplique | Réplique trop courte | ~45 syllabes ; `qa` le détecte |
| Le visage change entre les scènes | Personnage décrit dans la scène ou graine modifiée | Retirez les traits physiques des scènes |
| Une scène est figée dans le final | Clip coupé avec une autre base de temps | Utilisez `flow_post.py trim` |
| Sort en 448×832 en demandant 480×864 | Pas un multiple de 64 | Utilisez des multiples de 64 |
| `PatchedRandomNoise` absent | `noise_patches` dans la fiche | Retirez-le (nœud personnalisé non inclus) |

---

## 11. Structure du dépôt

```
video-auto-ia/
├── README*.md                guide en 9 langues
├── AGENTS.md / CLAUDE.md     instructions pour agents IA (installer + utiliser)
├── setup/                    install.ps1 · install.sh · start_comfyui.ps1 · download_models.py
├── workflows/                modèles ComfyUI (Z-Image, LTX-2.5) — ne pas modifier à la main
├── execution/                scripts du pipeline (point d'entrée : pipeline.py)
├── directives/               procédures détaillées et cas limites (en espagnol)
├── characters/<slug>/        character.json (+ images et planche générées)
├── stories/<slug>/           story.json (+ prompts, images, clips et final générés)
├── sfx/                      vos effets sonores (non inclus)
└── .claude/skills/           skill ltx-prompt-writer pour écrire les histoires
```

Les fichiers générés (images, clips, finaux, modèles, ComfyUI) ne sont pas versionnés. Les commentaires
du code et les messages des scripts sont en espagnol.

## Usage responsable

Utilisez des personnages **inventés**. Ne générez pas le visage ni la voix de personnes réelles sans leur
consentement. Respectez les licences des modèles (Z-Image, LTX-2.5, Gemma) et des sons ajoutés. Signalez
le contenu généré par IA quand la plateforme l'exige.

## Licence

Code sous licence [MIT](LICENSE). Les modèles et ComfyUI ont leurs propres licences.
