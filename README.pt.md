# Video Auto IA — vídeos com um personagem consistente que fala, na sua própria GPU

[English](README.md) · [Español](README.es.md) · **Português** · [Français](README.fr.md) · [Deutsch](README.de.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

Crie vídeos verticais curtos (~1 minuto, 6 cenas × 10 s, 9:16) estrelados **sempre pelo mesmo
personagem**, que **fala** com voz e lábios sincronizados, usando modelos abertos na sua própria GPU
(ComfyUI + Z-Image Turbo + LTX-2.5). Se tiver créditos, também pode animar os mesmos quadros locais no
**Google Flow (Omni)**.

> **Usa um agente de IA (Claude Code, Codex, Gemini CLI, Cursor…)?** Abra-o nesta pasta e diga
> *"instale o necessário para criar vídeos"*. As instruções dele estão em [`AGENTS.md`](AGENTS.md)
> (`CLAUDE.md` é o mesmo arquivo): instala tudo, verifica o ambiente e guia você no primeiro vídeo.

> **Os diagramas têm zoom.** São gráficos Mermaid: no GitHub, passe o mouse por cima e use os botões de
> **zoom / mover / tela cheia** para acompanhar a lógica do programa.


## Resultado de exemplo

O exemplo incluído, gerado com este repositório numa RTX 3050 (6 GB): a folha da **Lucía** (7 fotos, 10 min) e os 6 primeiros quadros de **Café de la mañana** (7 min), com o mesmo rosto em todas as cenas.

<p align="center"><img src="docs/img/cafe_frames.jpg" alt="Os 6 primeiros quadros" width="100%"></p>

<details><summary>Folha do personagem</summary>

<p align="center"><img src="docs/img/lucia_avatar_sheet.jpg" alt="Folha do personagem" width="600"></p>

</details>


## Comparação: LTX-2.5 local vs Google Flow

Mesmo personagem, mesma história e os mesmos 6 primeiros quadros locais. Só muda o motor que os anima.

|  | Local (ComfyUI + LTX-2.5) | Google Flow (Omni 1.2 Flash) |
| --- | --- | --- |
| **Vídeo** | [Ver no YouTube](https://youtube.com/shorts/5-SMrynxOa0) | [Ver no YouTube](https://youtube.com/shorts/HnWc9gOaj90) |
| **Custo** | 0 (sua GPU e a energia) | 144 créditos do Flow (6 × 8 s) |
| **Tempo de geração** | 47 min de clipes (+ 7 min de quadros) | ~2 min de clipes (+ 7 min de quadros) |
| **Resultado** | 60 s · 576×1024 · 6 × 10 s | 48 s · 720×1280 · 6 × 8 s |
| **Voz (QA com Whisper)** | 93–100 % de acerto; a frase termina entre 3,8 e 5,3 s de 10 | 93–100 % de acerto; a frase preenche 5,7–7,3 s de 8 |
| **Privacidade / limites** | Tudo fica no seu PC | Na nuvem; rejeita quadros em traje de banho |
| **Guia** | [directives/pipeline_video_consistente.md](directives/pipeline_video_consistente.md) | [directives/video_flow_omni.md](directives/video_flow_omni.md) |

Os dois vídeos têm uma marca d'água móvel feita com `execution/watermark.py` (`--text "@seu_usuario"`): ela salta para uma posição aleatória a cada 3 s com um fade, então não dá para recortá-la.

---

## Sumário

1. [Como funciona](#1-como-funciona)
2. [Requisitos](#2-requisitos)
3. [Instalação](#3-instalação)
4. [Iniciar e verificar](#4-iniciar-e-verificar)
5. [Seu primeiro vídeo, passo a passo](#5-seu-primeiro-vídeo-passo-a-passo)
6. [Como escrever um bom `story.json`](#6-como-escrever-um-bom-storyjson)
7. [Acabamento: QA de áudio, efeitos, zoom](#7-acabamento-qa-de-áudio-efeitos-zoom)
8. [Alternativa: Google Flow (Omni)](#8-alternativa-google-flow-omni)
9. [Regras que poupam horas de GPU](#9-regras-que-poupam-horas-de-gpu)
10. [Problemas comuns](#10-problemas-comuns)
11. [Estrutura do repositório](#11-estrutura-do-repositório)

---

## 1. Como funciona

### 1.1 O pipeline completo

```mermaid
flowchart LR
  subgraph C["1 · Personagem (uma vez)"]
    CJ["character.json<br/>traços + semente"] --> ZI["Z-Image Turbo<br/>semente fixa"]
    ZI --> SH["fotos de referência"] --> AS["avatar_sheet.png"]
  end
  subgraph S["2 · História"]
    SJ["story.json<br/>6 cenas"] --> PB["prompt_ltx.py<br/>prompt de 5 blocos"]
  end
  CJ -. "âncora de identidade" .-> PB
  PB --> FF["Z-Image<br/>primeiro quadro por cena"]
  FF --> RV{"Você revisa<br/>os 6 quadros"}
  RV -- "errado" --> SJ
  RV -- "aprovados" --> LTX["LTX-2.5 imagem para vídeo<br/>clipe de 10 s + voz"]
  LTX --> QA{"qa_audio.py<br/>Whisper: fala a frase certa?"}
  QA -- "inventa palavras" --> SJ
  QA -- "ok" --> FIN["finish<br/>montagem ffmpeg + fade"]
  FIN --> OUT[("final_fadeout.mp4")]
```

**O rosto do personagem vive na semente.** Cada cena recebe primeiro um quadro fixo (Z-Image, mesma
semente + âncora de identidade); você aprova e só então o LTX-2.5 o anima com voz e som. O LTX anima o
que recebe: um bom quadro é 90 % de um bom clipe.

### 1.2 Como o prompt de cada cena é montado

```mermaid
flowchart TB
  A["character.json → âncora de identidade<br/>rosto, cabelo, pele, corpo, detalhes"] --> P
  W["chave de figurino → roupa"] --> P
  L["local + objetos<br/>os recorrentes têm uma só descrição"] --> P
  X["ação + câmera<br/>um só movimento"] --> P
  Y["luz + atmosfera + estilo"] --> P
  Z["Áudio: idioma + frase exata<br/>+ 'silêncio após a frase' + efeitos + música"] --> P
  B["beats → linha do tempo<br/>00:00-00:03 · 00:03-00:07 · 00:07-00:10"] --> P
  P["prompt final do LTX (em inglês)"] --> G1["Z-Image: primeiro quadro<br/>(local, pose, enquadramento)"]
  P --> G2["LTX-2.5: o clipe de 10 s"]
```

### 1.3 Mapa do código

```mermaid
flowchart LR
  CLI["pipeline.py<br/>check · list · free<br/>new-character · build-character<br/>new-story · prompts<br/>render · qa · finish"]
  CLI --> CH["character.py<br/>Character, anchor()"]
  CLI --> ST["story.py<br/>Story, cenas, caminhos"]
  CLI --> GC["gen_character.py<br/>fotos de referência"]
  CLI --> AV["build_avatar_sheet.py<br/>folha PNG"]
  CLI --> GS["gen_scenes.py<br/>quadros + clipes"]
  CLI --> QA["qa_audio.py<br/>checagem com Whisper"]
  CLI --> SX["stitch.py · sfx.py<br/>ffmpeg"]
  GS --> PL["prompt_ltx.py<br/>build_prompt()"]
  GC --> API
  GS --> API["comfy_api.py<br/>JSON da UI → grafo da API<br/>enviar · executar · liberar VRAM"]
  API -- "HTTP :8188" --> COMFY[("ComfyUI<br/>workflows/*.json")]
  PL --> CH
  ST --> CH
```

---

## 2. Requisitos

| Recurso | Mínimo testado | Notas |
| --- | --- | --- |
| GPU | NVIDIA com **6 GB de VRAM** (RTX 3050) | Mais VRAM = mais rápido. Sem NVIDIA, o LTX-2.5 não é prático |
| RAM | 32 GB (recomendado 64 GB) | O que não cabe na VRAM vai para a RAM |
| Disco | **~70 GB livres** | 61 GB de modelos + ComfyUI + seus vídeos |
| SO | Windows 10/11, Linux ou WSL2 | macOS só para a parte de imagem |
| Software | Git, Python 3.10–3.13, ffmpeg | O instalador verifica tudo (instala o ffmpeg no Windows) |
| Conta | [Hugging Face](https://huggingface.co) (grátis) | Os modelos LTX-2.5 exigem aceitar a licença |

**Medido numa RTX 3050 de 6 GB** (576×1024, 24 fps): um quadro ~1 min · um clipe de 10 s ~7 min ·
vídeo completo de 6 cenas ~50 min · folha do personagem (17 fotos) ~12 min.

---

## 3. Instalação

```mermaid
flowchart TB
  A["git clone"] --> B["aceitar licença LTX-2.5<br/>+ HF_TOKEN"]
  B --> C["setup/install.ps1 · install.sh"]
  C --> C1["verifica git · python · ffmpeg · GPU"]
  C1 --> C2["clona o ComfyUI<br/>+ ambiente PyTorch CUDA"]
  C2 --> C3[".venv do pipeline"]
  C3 --> C4["download_models.py<br/>lê os modelos de workflows/*.json"]
  C4 --> D["iniciar ComfyUI"] --> E["pipeline.py check ✔"]
```

### 3.1 Clonar

```powershell
git clone https://github.com/jhonsu01/video-auto-ia.git
cd video-auto-ia
```

### 3.2 Licença e token do LTX-2.5

1. Entre em <https://huggingface.co/Lightricks/LTX-2.5> com sua conta e aceite a licença.
2. Crie um token de **leitura** em <https://huggingface.co/settings/tokens>.
3. Defina-o no terminal antes de instalar (nunca o salve num arquivo do repositório):

```powershell
$env:HF_TOKEN = "hf_seu_token"
```

```bash
export HF_TOKEN=hf_seu_token
```

### 3.3 Executar o instalador

```powershell
powershell -ExecutionPolicy Bypass -File setup\install.ps1
```

```bash
bash setup/install.sh
```

| Quero… | Comando |
| --- | --- |
| Usar um ComfyUI que já tenho | `setup\install.ps1 -ComfyDir "D:\ComfyUI"` · `COMFY_DIR=/caminho bash setup/install.sh` |
| Instalar sem modelos por enquanto | `-SkipModels` · `--skip-models` |
| Baixar os modelos depois | `.venv\Scripts\python setup\download_models.py --comfy .\ComfyUI` |
| Só a parte de imagem (24 GB) | `... download_models.py --comfy .\ComfyUI --only image` |

É **idempotente**: se algo falhar (internet, token), corrija e rode de novo; ele pula o que já foi feito
e retoma downloads incompletos.

---

## 4. Iniciar e verificar

Deixe o ComfyUI rodando em **outro terminal**:

```powershell
powershell -ExecutionPolicy Bypass -File setup\start_comfyui.ps1
```

```bash
cd ComfyUI && .venv/bin/python main.py --port 8188
```

No terminal de trabalho, ative o ambiente do pipeline e verifique:

```powershell
.venv\Scripts\Activate.ps1
python execution/pipeline.py check
```

Tudo deve mostrar `[ok]`. Se o ComfyUI usar outra porta: `$env:COMFY_URL = "http://127.0.0.1:8189"`.

---

## 5. Seu primeiro vídeo, passo a passo

O repositório traz um exemplo: a personagem inventada **Lucía** (`characters/lucia/`) e a história
**Café de la mañana** (`stories/cafe-de-la-manana/`, diálogo em espanhol). Use-os primeiro e depois crie
os seus; o diálogo pode estar em qualquer idioma que o LTX-2.5 fale.

**Passo 1 — Personagem.** `python execution/pipeline.py new-character --name "Lucia"` cria
`characters/<slug>/character.json`. O que fixa a identidade:

| Campo | Para quê |
| --- | --- |
| `seed` | **O rosto vive na semente.** Mesma semente + mesmos traços = mesma pessoa |
| `identity`, `face`, `hair`, `skin`, `body` | Traços físicos concretos, em inglês |
| `signature_details` | 2–3 **âncoras** visíveis (óculos, sardas, um brinco), escritas **por contagem** ("exactly one silver stud in each earlobe") |
| `wardrobe` | Figurinos por chave (`default`, `casual`, `work`…); as cenas os escolhem pelo nome |
| `negative_prompt`, `style` | O que nunca deve aparecer e o acabamento fotográfico |
| `audio.voice` | Como a voz soa (o LTX a gera a partir disto) |

**Passo 2 — Folha do personagem.**

```powershell
python execution/pipeline.py build-character lucia --quick    # 7 fotos, ~5 min
```

Confira `characters/lucia/avatar_sheet.png`. **Se não gostar do rosto, mude a semente ou os traços
agora**: todo o resto o herda.

**Passo 3 — História.** `python execution/pipeline.py new-story --title "Minha história" --character lucia --language pt-BR`
e preencha as 6 cenas (veja a [seção 6](#6-como-escrever-um-bom-storyjson)). No Claude Code, a skill
incluída **`ltx-prompt-writer`** (`.claude/skills/`) a escreve a partir de uma ideia de uma linha.

**Passo 4 — Ler os prompts (grátis, sem GPU).** `python execution/pipeline.py prompts cafe-de-la-manana`

**Passo 5 — Só os quadros, depois revisão.**

```powershell
python execution/pipeline.py render cafe-de-la-manana --frames-only     # ~1 min por cena
```

Abra `stories/cafe-de-la-manana/frames/` e compare **cada** imagem com sua cena: a mesma pessoa nas 6?
a roupa certa? a ação faz sentido (se a cena diz que ela "pega a caneca", a caneca não pode já estar na
mão)? os mesmos objetos recorrentes? Refaça o que falhar:

```powershell
python execution/gen_scenes.py cafe-de-la-manana --scene 3 --force
```

**Passo 6 — Clipes (a parte lenta).** `python execution/pipeline.py render cafe-de-la-manana --clips-only`
(~7 min por clipe). Se parar, rode de novo: pula o que já existe.

**Passo 7 — Checagem de áudio e montagem.**

```powershell
python execution/pipeline.py qa cafe-de-la-manana
python execution/pipeline.py finish cafe-de-la-manana --no-sfx
python execution/pipeline.py free
```

Resultado em `stories/<slug>/final/`: `_final.mp4` (montagem limpa), `_final_fadeout.mp4` (+ fade para
preto — **normalmente o que você publica**), `_final_sfx.mp4` (+ efeitos sonoros, se adicionar).

---

## 6. Como escrever um bom `story.json`

| Campo | Exemplo | Dica |
| --- | --- | --- |
| `location` | `in a small sunny apartment kitchen in the morning` | Repita igual para o mesmo lugar |
| `wardrobe` | `default` | Uma chave do `wardrobe` do personagem |
| `first_frame` | `smiling at the camera with a mug in both hands` | A pose **inicial** (o que o quadro mostra) |
| `first_frame_framing` | `medium close-up at eye level` | Rosto maior no quadro = boca melhor |
| `action` | `lifts the mug toward the camera and talks` | O que acontece durante os 10 s |
| `camera` | `stays static in a medium close-up` | **Um só** movimento de câmera |
| `lighting`, `atmosphere` | `warm golden morning sunlight from the left` | Igual dentro de um mesmo lugar |
| `dialogue.line` | a frase exata falada | **~45 sílabas** para 10 s |
| `beats` | 3 momentos de ~3 s | Ordenam a ação no tempo |
| `props` | `["mug"]` | Chaves de objetos definidos em `props` da história |
| `negative` | `text on screen, subtitles` | O que esta cena NÃO deve mostrar |

- **Não descreva o personagem dentro das cenas.** A âncora já abre o prompt; repetir faz o modelo
  tirar a média de duas descrições e o rosto muda.
- **A frase deve preencher o clipe** (~45 sílabas em 10 s). Se for curta, o modelo **inventa palavras** no fim.
- **Objetos recorrentes têm âncora própria** em `props`, ou o táxi sai amarelo numa cena e branco na seguinte.
- **Um objeto não muda de mãos dentro de um clipe.** A troca vai no corte.
- **Ações entre dois espaços** (janela do carro, porta): diga onde está o corpo, onde está a câmera e o
  que os separa, e coloque a leitura errada em `negative`.
- **Contra um erro repetido, mude a composição**; não acumule negativos.
- **Nunca peça que um veículo "vá embora"**: o modelo o faz de ré. O carro fica; a pessoa se afasta.

---

## 7. Acabamento: QA de áudio, efeitos, zoom

| Ferramenta | Comando | Para quê |
| --- | --- | --- |
| QA de áudio | `python execution/qa_audio.py --story <slug>` | Transcrição com Whisper vs roteiro: frases cortadas, palavras inventadas |
| Efeitos sonoros | `python execution/sfx.py --catalogo` | Coloque seus `.mp3` em `sfx/` (veja `sfx/README.md`) e declare-os por cena (`sfx_clips`) |
| Zoom de edição | `python execution/edit_zoom.py <slug>` | Aproximação como efeito de edição sobre a boa tomada |
| Close por recorte | `python execution/closeup_crop.py <slug> --scenes 02 04` | Close 9:16 recortado do clipe gerado |
| Refino da boca | `python execution/face_refine.py ...` | Avançado: precisa de nós extras do ComfyUI (veja o cabeçalho do script) |

---

## 8. Alternativa: Google Flow (Omni)

```mermaid
flowchart LR
  F["pipeline.py render --frames-only<br/>quadros locais (grátis)"] --> R{"revisão"}
  R --> P["flow_prompts.py --print<br/>prompts para o Flow"]
  P --> G["Google Flow · Omni<br/>modo Quadros · 9:16 · 8-10 s"]
  G --> D["salvar como clips/scene_NN.mp4"]
  D --> Q["qa_audio.py"]
  Q -- "repete a frase" --> T["flow_post.py trim"]
  T --> Q
  Q -- "ok" --> FN["flow_post.py finish<br/>montagem · -15,5 LUFS · congelamentos"]
```

Os mesmos quadros locais, mas o Omni gera movimento e voz (mais rápido, áudio melhor, créditos pagos).
Procedimento completo, custos medidos e falhas conhecidas em
[`directives/video_flow_omni.md`](directives/video_flow_omni.md) (em espanhol). O Flow **rejeita quadros
em traje de banho** — use roupas cobertas. Para cortar um clipe do Flow use sempre `flow_post.py trim`:
um corte com ffmpeg puro **congela** essa cena na montagem final.

---

## 9. Regras que poupam horas de GPU

1. **Nunca `pipeline.py all` numa história nova.** Quadros primeiro, revisão, depois clipes.
2. **A consistência vive no primeiro quadro.** Se o rosto do quadro está errado, nenhum prompt conserta.
3. **Semente fixa ≠ rosto idêntico garantido.** É consistência "de redes sociais"; para continuidade
   forte, treine um LoRA do personagem com as fotos da folha.
4. **576×1024 a 24 fps** é o equilíbrio para 6 GB (448×832 é mais rápido). A resolução deve ser
   **múltiplo de 64**.
5. **O detalhe da boca depende do tamanho do rosto no quadro**, não da resolução total: enquadre mais
   perto nos diálogos.
6. **Não edite `workflows/*.json` à mão.** São modelos que o pipeline altera na memória.

---

## 10. Problemas comuns

| Sintoma | Causa | Solução |
| --- | --- | --- |
| `ComfyUI no responde` no `check` | Não está rodando ou usa outra porta | `setup\start_comfyui.ps1`, ou defina `COMFY_URL` |
| `[TOKEN]` ao baixar | Licença do LTX-2.5 não aceita ou falta `HF_TOKEN` | Seção 3.2 e rode `download_models.py` de novo |
| `CUDA out of memory` / para no meio | VRAM cheia | Feche outros apps de GPU, `pipeline.py free`, rode de novo |
| O clipe inventa palavras após a frase | Frase curta demais | ~45 sílabas; o `qa` detecta |
| O rosto muda entre cenas | Personagem descrito na cena ou semente alterada | Tire os traços físicos das cenas |
| Uma cena sai congelada no final | Clipe cortado com outra base de tempo | Use `flow_post.py trim` |
| Sai 448×832 pedindo 480×864 | Não é múltiplo de 64 | Use múltiplos de 64 |
| Falta `PatchedRandomNoise` | `noise_patches` na ficha | Remova (exige um nó personalizado não incluído) |

---

## 11. Estrutura do repositório

```
video-auto-ia/
├── README*.md                guia em 9 idiomas
├── AGENTS.md / CLAUDE.md     instruções para agentes de IA (instalar + operar)
├── setup/                    install.ps1 · install.sh · start_comfyui.ps1 · download_models.py
├── workflows/                modelos do ComfyUI (Z-Image, LTX-2.5) — não editar à mão
├── execution/                scripts do pipeline (entrada: pipeline.py)
├── directives/               procedimentos detalhados e casos-limite (em espanhol)
├── characters/<slug>/        character.json (+ fotos e folha geradas)
├── stories/<slug>/           story.json (+ prompts, quadros, clipes e final gerados)
├── sfx/                      seus efeitos sonoros (não incluídos)
└── .claude/skills/           skill ltx-prompt-writer para escrever histórias
```

Os arquivos gerados (fotos, quadros, clipes, finais, modelos, ComfyUI) não vão para o git. Os
comentários do código e as mensagens dos scripts estão em espanhol.

## Uso responsável

Use personagens **inventados**. Não gere o rosto nem a voz de pessoas reais sem consentimento. Respeite
as licenças dos modelos (Z-Image, LTX-2.5, Gemma) e dos sons que adicionar. Indique que o conteúdo é
gerado por IA quando a plataforma pedir.

## Licença

Código sob [MIT](LICENSE). Os modelos e o ComfyUI têm suas próprias licenças.
