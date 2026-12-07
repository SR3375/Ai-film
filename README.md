# Between the Rain and the Glass | 《雨幕与玻璃之间》

> A 15-minute bilingual (**English & Chinese**) mini-documentary set in Metro Vancouver — examining immigration, Canada's structural social challenges, and grassroots hope for the future.
>
> **Production Model**: Human field cinematography (**Google Pixel 6**, 4K 30/60fps) + **Multi-Agent Cloud Production Pipeline** (Shot QC, Bilingual Voice/Audio, Stock/SFX Sourcing, and **Remotion** code-driven motion graphics & rendering).

---

## 1. Documentary Blueprint (6 Chapters · ~15 min)

| Chapter | Runtime | Theme | Color & Audio Arc |
| --- | --- | --- | --- |
| **Ch.1 The Postcard / 黄金明信片** | 0:00–2:00 | Global livability ranking (#9 EIU 2026) vs. rainy reality | Golden Pacific blue → abrupt cut to overcast gray & SkyTrain hum |
| **Ch.2 The Price of Staying / 留下的代价** | 2:00–5:00 | Housing crisis (10.8× median multiple, CMHC $2,363–$2,900 rent) | Desaturated slate blue, rhythmic data pulse |
| **Ch.3 One Block Apart / 一街之隔** | 5:00–7:30 | Gastown → East Hastings (300m divide), homelessness (5,232), toxic drugs (1,826), healthcare waits (35.0 wks BC) | Concrete gray & dusk sodium lights, restrained solo cello |
| **Ch.4 The Quiet Weight / 无声的重量** | 7:30–10:30 | Foreign-degree overqualification (25.8% / 28.3% women) & the "Vancouver Freeze" | Indigo twilight, warm indoor tungsten, quiet piano |
| **Ch.5 The Parallel Cities / 平行之城** | 10:30–13:00 | Multicultural vitality across Richmond (60.3%), Surrey (45.0%), Commercial Drive, Granville Island, VPL | Vibrant amber/warm reds, upbeat percussion & street ambience |
| **Ch.6 After the Rain / 雨后的微光** | 13:00–15:00 | Shared commons, civic repair, and hope after the rain | Post-rain golden sunset breaking through dark clouds, swelling strings |

---

## 2. Repository Structure & File Contracts

All human contributors and cloud Agents synchronize strictly through this directory layout:

```text
Ai-film/
├── README.md                              # Project architecture & multi-Agent contracts (this file)
├── docs/
│   ├── 00-中文总览与拍摄手册.md             # Chinese master overview + bilingual script reference
│   ├── 01-research-facts.md               # Verified primary stats (StatCan, CMHC, Demographia, BC Coroners, Fraser, EIU)
│   ├── 02-script-and-storyboard.md        # Master English VO script + shot-by-shot storyboard (CH1-01 to CH6-07)
│   ├── 03-pixel6-field-guide.md           # English Pixel 6 field shooting guide
│   ├── 04-chinese-vo-script.md            # Dedicated Chinese VO script (1:1 synced with English timeline)
│   ├── 05-取景地点与街景构图指南.md         # Verified GPS coordinates, Google Maps & Street View links
│   ├── 06-近期天气拍摄日程表.md             # Weather-matched shooting calendar (Dec 7–13, 2026)
│   └── 温哥华外拍执行总手册.md              # Unified mobile field handbook (weather + locations + framing)
├── footage/                               # Large media files (Git-ignored; sync via cloud storage/LFS)
│   ├── raw/CH1/ ... CH6/                  # Original Pixel 6 4K clips: CH1-01_coal-harbour.mp4
│   └── graded/                            # QC-passed, stabilized, LUT-graded clips ready for Remotion
├── qc/
│   ├── qc_pipeline.py                     # Local FFprobe/FFmpeg and OpenCV shot review script
│   └── reports/                           # Per-batch JSON & Markdown QC reports (PASS / FIX / RESHOOT)
├── assets/
│   ├── stock/                             # CC0 / open-license aerial & macro B-roll + licenses.json
│   ├── audio/                             # Bilingual VO (vo-en.wav, vo-zh.wav) + word-level timestamps JSON
│   └── sfx/                               # Ambient Vancouver soundbeds, transitions (sub-bass), BGM stems
└── remotion/                              # React/Remotion bilingual video engine (lang="en" | "zh")
    ├── src/
    │   ├── components/                    # Kinetic data charts, maps, chapter slates, subtitles
    │   ├── data/                          # Timeline manifests binding Shot IDs to VO timestamps
    │   └── compositions/                  # Full 15-min & per-chapter compositions
    └── out/                               # Rendered 1080p/4K MP4 deliverables (EN & ZH)
```

---

## 3. Multi-Agent Production Architecture

| Agent Role | Responsibility | Inputs | Deliverables (Contract) |
| --- | --- | --- | --- |
| **Director / Orchestrator Agent** *(Main)* | Script, data verification, timeline integration, final Remotion assembly & rendering | All sub-Agent outputs | `docs/`, `remotion/`, final `vancouver-en.mp4` & `vancouver-zh.mp4` |
| **Shot QC / DP Agent** | Same-day technical & aesthetic review of raw Pixel 6 clips (resolution, blur/raindrops, exposure, horizon, negative space, DTES privacy ethics) | `footage/raw/CH*/*.mp4` + `docs/05-*.md` | `qc/reports/<date>-qc.json` (`PASS` / `FIX` / `RESHOOT` + best 4s trim window) + `footage/graded/` |
| **Voice & Audio Agent** | Generate documentary-grade EN & ZH voiceovers, extract word-level timestamps, normalize to `-14 LUFS`, mix BGM with voice ducking | `docs/02-*.md`, `docs/04-*.md` | `assets/audio/vo-{en,zh}.wav`, `timestamps-{en,zh}.json`, mastered mixes |
| **Stock & SFX Sourcing Agent** | Source legal CC0 4K Vancouver aerials/macro gaps (where Pixel 6 lacks drone/telephoto), royalty-free BGM & SFX | `docs/02-*.md` gap list | `assets/stock/`, `assets/sfx/`, `licenses.json` |
| **Remotion Motion Graphics Agent** | Build bilingual (`lang="en" \| "zh"`) Mediastorm-style data overlays (Demographia bar chart, CMHC rent HUD, Gastown 300m map, StatCan Metro Vancouver map) | `docs/01-research-facts.md` | `remotion/src/components/` |

---

## 4. Shot ID & File Naming Convention

Every clip across filming, QC, and Remotion editing uses a strict 1:1 Shot ID:

```text
CH{1..6}-{01..11}_{short-slug}.mp4
```

Example:
- Raw upload: `footage/raw/CH1/CH1-01_coal-harbour-golden.mp4`
- Ambient audio: `footage/raw/CH1/CH1-01_ambient.mp4` (or `.wav`)
- QC-approved graded clip: `footage/graded/CH1-01.mp4`

### Pixel 6 Capture Baseline
- **4K 30fps** (standard) / **4K 60fps** (slow-motion people, markets, rain), **16:9 landscape only**
- **1x main lens** or **0.7x ultrawide** only (no >1.5x digital zoom)
- Lock focus & pull exposure down **~-0.5 EV** to protect skies and wet-street neon
- Record **10–15 seconds per take** + **15 seconds of pure ambient room tone** per location
- **Ethics rule (DTES / sensitive areas)**: Film architecture, street signs, reflections, and wide silhouettes only — never close-ups of vulnerable individuals' faces.

### Run Shot QC

Use Python 3.10+ and an FFmpeg build with `ffprobe`, `libx264`, `deshake`, and `lut3d`
(`zscale` and `tonemap` are also needed for HDR phone video). Download original files from
Drive to a local folder; no Drive credentials or cloud vision service are needed by the script.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r qc/requirements.txt
python qc/qc_pipeline.py                       # Inspect footage/raw recursively
python qc/qc_pipeline.py /path/to/drive-download  # Or give a local folder or file
```

The script writes JSON and Markdown to `qc/reports/YYYY-MM-DD-qc.*` using the local
date (override with `--date YYYY-MM-DD`). Use `--report-dir` and `--graded-dir` for
separate runs; a report with the same date and directory replaces the previous report.
Video QC checks the Pixel capture spec and samples five frames for soft focus or
raindrop blur, clipped luma, near-horizontal lines, overlay space, and face candidates.
Room-tone video files named `*_ambient.mp4` are not treated as shot takes, even
if listed in a privacy review for the batch.
The recommended 4s window is an estimate from those samples, not a frame-by-frame
edit. Stills get framing, exposure, horizon, overlay, and privacy checks only.

- **PASS**: no blocking or fix-level issue found. **FIX**: review or correct the noted
  issue. **RESHOOT**: capture a replacement or recover an undamaged original as noted.
- Face detection can miss faces or flag other objects. It does not identify people,
  determine vulnerability, or clear DTES privacy. A reviewer must check the **entire
  original**, including reflections, before clearing it. For sensitive footage, use
  only architecture, signage, or non-identifiable wide silhouettes.
- To export, supply `--privacy-review /path/to/review.json`. For each reviewed
  clip, record its input-relative path, decision, and the SHA-256 of those exact
  bytes (run `sha256sum /path/to/reviewed.mp4`):

  ```json
  {"CH1/CH1-01_coal-harbour.mp4": {"status": "clear", "sha256": "<64-character hash>"}}
  ```

  Only `"clear"` or `"unsafe"` is accepted. Unreviewed or replaced clips are held
  from export; unsafe clips are marked RESHOOT. A clear, uniquely named PASS/FIX video is
  deshaken and graded using its chapter look to `footage/graded/{SHOT_ID}.mp4` in
  SDR, with audio retained where present. The export is full length so the source
  trim times still apply. Use a fresh output directory for each batch to avoid
  mistaking a previously graded file for a current clearance.

See the [Dec 5 photo sample](qc/reports/2026-12-05-qc.md) for real still-frame
results. No originals or screenshots are included. Run the tests with
`python -m unittest discover -s qc/tests -v`.

---

## 5. Bilingual Rendering Workflow (One Footage Set → Two Films)

Once footage and audio are in place, the Remotion pipeline renders both language editions from the exact same cut list:

```bash
# Preview in Remotion Studio
cd remotion && npm run dev

# Render English edition
npx remotion render VancouverDoc out/vancouver-en.mp4 --props='{"lang":"en"}'

# Render Chinese edition
npx remotion render VancouverDoc out/vancouver-zh.mp4 --props='{"lang":"zh"}'
```

---

## 6. Verified Data Sources

All on-screen statistics are documented with source URLs in [`docs/01-research-facts.md`](docs/01-research-facts.md):
- **EIU** — Global Liveability Index (2026)
- **Demographia** — International Housing Affordability (2026 Edition, Q3 2025)
- **CMHC** — 2025 Rental Market Report (Vancouver CMA)
- **HSABC / City of Vancouver** — 2025 Greater Vancouver Point-in-Time Homeless Count
- **BC Coroners Service** — 2025 Unregulated Drug Toxicity Deaths Report (Feb 2026)
- **Fraser Institute** — *Waiting Your Turn* Healthcare Wait Times (2026)
- **Statistics Canada** — 2021 Census of Population (Immigration & Overqualification)
