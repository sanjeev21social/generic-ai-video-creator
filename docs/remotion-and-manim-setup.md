# Cinematic Hybrid, Remotion & Optional Manim Setup (Zero-Cost, 8 GB RAM Windows)

The application now offers **three local zero-cost video engines** in the UI:
1. **`Cinematic Documentary (B-Roll + SFX)`** *(new default in UI)* — Rapid 4–6s cuts mixing **real HD moving video B-roll** (NASA Video Library no-key + optional free Pexels/Pixabay keys), optional Remotion animated scientific scenes, Wikimedia photos with slow cinematic push-in, category-tuned color grading, subtle theatrical letterbox bars, **procedural cinema SFX** (opening sub-bass boom, transition whooshes, climax riser), ducked music, and kinetic karaoke `.ass` captions.
2. **`Remotion Motion Graphics`** — Pure React + TypeScript + SVG animated scenes (10 reusable templates).
3. **`FFmpeg Slideshow Fallback`** — Lightweight fallback renderer.

## Optional Free Stock Video Keys (For Non-Space Topics)

- **NASA Image & Video Library:** Works automatically with **zero API key** (`$0.00`, public domain).
- **Pexels Videos (optional, `$0.00`):** Create a free account at https://www.pexels.com/api/ and add `PEXELS_API_KEY=your_key` to your Windows `.env`.
- **Pixabay Videos (optional, `$0.00`):** Create a free account at https://pixabay.com/api/docs/ and add `PIXABAY_API_KEY=your_key` to your Windows `.env`.

## 1. Install Remotion Engine (Required for Motion Graphics & Hybrid Slots)

From the repository root:

```powershell
cd remotion
npm install
cd ..
```

> **8 GB RAM Tip:** Remotion reuses your existing Google Chrome or Microsoft Edge installation automatically (`--browser-executable=...`), avoiding extra browser downloads and keeping memory flat with `--concurrency=1` at **1280x720 @ 24 FPS** (default).
> Switch to **1080p 30fps HD** in the UI dropdown when you want higher resolution.

### Test the 42-second Black Hole Motion Graphics Demo directly

```powershell
cd remotion
npx remotion render src/index.ts MotionVideo out/black-hole-demo.mp4 --props=sample-black-hole.json --concurrency=1
```

Or open the interactive Remotion Studio preview:

```powershell
npm --prefix remotion run studio
```

## 2. Optional: Free Neural Narration (`edge-tts`)

For natural documentary-grade voices (English, Hindi, Hinglish, Spanish, French, etc.) at **$0.00** with no API key:

```powershell
.\.venv\Scripts\pip.exe install edge-tts
```

Then select **Edge TTS (Free Neural)** in the project dropdown. (Windows SAPI5 remains available offline as `Local TTS (OS Voices)`.)

## 3. Optional: Manim Community (Physics / Math / Spacetime Curvature)

Manim is **completely optional**. The app works without it.

```powershell
.\.venv\Scripts\pip.exe install manim
```

> Only audited, predefined Manim templates are executed (`spacetime_curvature`, `gravitational_field`, `equation_reveal`). The LLM never emits executable Python code.
> When Manim is installed, `RemotionVideoProvider` automatically splices Manim scenes for `engine_hint == "manim_optional"` into the scene-by-scene FFmpeg concat and falls back cleanly to Remotion otherwise.

## 4. Generating Videos for ANY Topic or Category

The scene planner (`backend/schemas/scene_plan.py`) validates Ollama JSON output against 10 reusable templates:

| Template | Best For |
|---|---|
| `black_hole` | Black holes, event horizons, accretion disks, gravitational lensing |
| `space_astronomy` | Galaxies, Big Bang, nebulae, cosmos |
| `planetary_system` | Solar systems, planets, moons, orbits |
| `science_diagram` | Forces, atoms, quantum concepts, scientific mechanisms |
| `equation_graph` | Math, formulas, curves, physics laws |
| `historical_timeline` | History, empires, eras, milestones |
| `human_biology` | DNA, cells, brain, anatomy, health |
| `geography` | Earth, climate, continents, maps, migration arcs |
| `technology` | AI, software, chips, networks, cybersecurity |
| `general_educational` | Business, finance, general facts, animated bar charts |

Simply enter **any** topic and category in the UI — Ollama picks the best template, camera move, background palette, labels, and transition per scene, and falls back deterministically if JSON validation fails.
