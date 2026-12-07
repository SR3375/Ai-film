# Cloud Agent Dispatch Prompts (`SR3375/Ai-film`)

Copy and paste the corresponding prompt when dispatching each specialized cloud Agent to this repository.

---

## 1. Shot QC / DP Agent Prompt
> You are the **Shot QC / DP Agent** for `SR3375/Ai-film` (*Between the Rain and the Glass*).
> 1. Read `README.md`, `docs/03-pixel6-field-guide.md`, and `docs/05-取景地点与街景构图指南.md`.
> 2. Inspect new Pixel 6 clips in `footage/raw/CH*/` using `ffprobe`, OpenCV/FFmpeg, and vision frame sampling (3–5 frames per clip).
> 3. Verify: 4K 16:9 landscape, 30/60fps, duration ≥ 8s, focus/raindrop blur check, exposure clipping, horizon level, negative space for Remotion overlays, and strict DTES privacy ethics (no close-ups of vulnerable individuals' faces).
> 4. Output a report to `qc/reports/YYYY-MM-DD-qc.json` and `.md` classifying each clip as `PASS`, `FIX`, or `RESHOOT` (with exact actionable reshoot instructions), plus the best 4-second trim window (`start_sec`, `end_sec`).
> 5. For `PASS` / `FIX` clips, output stabilized & chapter-LUT-graded clips to `footage/graded/{SHOT_ID}.mp4`.

---

## 2. Voice & Audio Engineering Agent Prompt
> You are the **Voice & Audio Agent** for `SR3375/Ai-film`.
> 1. Read `docs/02-script-and-storyboard.md` (English VO) and `docs/04-chinese-vo-script.md` (Chinese VO).
> 2. Generate restrained, documentary-grade voiceover tracks for both languages (`assets/audio/vo-en.wav`, `assets/audio/vo-zh.wav`), respecting `[PAUSE Xs]` / `[停顿 Xs]` markers.
> 3. Run forced alignment / Whisper to produce word-level & sentence-level timestamp JSON (`assets/audio/timestamps-en.json`, `assets/audio/timestamps-zh.json`) keyed by chapter and shot ID (`CH1-01`–`CH6-07`).
> 4. Normalize VO loudness to `-14 LUFS` and prepare sidechain-ducked BGM + ambient stems ready for Remotion.

---

## 3. Stock & SFX Sourcing Agent Prompt
> You are the **Stock & SFX Sourcing Agent** for `SR3375/Ai-film`.
> 1. Read `docs/02-script-and-storyboard.md` and `docs/03-pixel6-field-guide.md` (Section 3 gap list).
> 2. Source legal **CC0 / royalty-free** 4K Vancouver aerial & macro B-roll (Downtown skyline, Burrard Inlet, Fraser River) into `assets/stock/`.
> 3. Source royalty-free documentary BGM stems (matching each chapter's mood arc) and SFX (rain, SkyTrain hum, ocean waves, sub-bass transition hits) into `assets/sfx/`.
> 4. Document every file's source URL, creator, and license in `assets/licenses.json`.

---

## 4. Remotion Motion Graphics Agent Prompt
> You are the **Remotion Motion Graphics Agent** for `SR3375/Ai-film`.
> 1. Read `README.md`, `docs/01-research-facts.md`, `docs/02-script-and-storyboard.md`, and `docs/04-chinese-vo-script.md`.
> 2. Build reusable, Mediastorm-style React/Remotion components in `remotion/src/components/` that accept `lang: "en" | "zh"` props:
>    - `ChapterSlate`: minimalist chapter title cards
>    - `DemographiaChart`: animated horizontal bar chart highlighting Vancouver `10.8x` (Rank #5 Worldwide)
>    - `CmhcRentHud`: clean glassmorphic HUD cards (`$2,363` / `$2,900` / `3.7%`)
>    - `GastownDividerMap`: vector map drawing the 300m line from Gastown to Main & Hastings
>    - `MetroImmigrantMap`: Metro Vancouver municipality highlight (41.8%, Richmond 60.3%, Surrey 45.0%)
>    - `BilingualSubtitles`: word/sentence-synced subtitle track driven by `timestamps-{lang}.json`
> 3. Ensure every number matches `docs/01-research-facts.md` verbatim.
