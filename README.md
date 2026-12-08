# Orca first minute — forensic reconstruction

A recreation of the first 60 seconds of
*“Why Do Orcas Keep Trying to Feed Humans. It's Not Kindness”* — rebuilt as a
**60-second film**, a **vector graphics engine**, and an **interactive forensic
player** that shows the measurements next to the result.

Everything is code. No footage is copied, no AI video model is involved, no
external API is called at render time. The artwork is drawn by a Python
rasteriser written for this project; the timing comes from measuring the source
file.

```
python3 -m venv .venv && .venv/bin/pip install numpy pillow scipy imageio-ffmpeg
.venv/bin/python graphics/render_mp4.py --out out/orca-first-minute.mp4
python3 serve.py          # → http://localhost:8000/web/
```

---

## What makes this a reconstruction and not an impression

The first attempt at this project looked at the file's *bytes* and guessed the
look: dark 3D underwater WebGL. That was wrong in every visible way. The source
is **flat 2D vector animation** with amber keyword captions. So the whole thing
was re-done measurement-first:

| Measured | How | Used for |
|---|---|---|
| **24 shots / 23 cuts** in the first minute | three independent detectors (luma Δ, colour-histogram χ², pooled 32×18 grid Δ), locally adaptive thresholds | the edit itself — the recreation cuts where the source cuts |
| **Caption copy** | transcribed frame by frame from the burned-in text | every caption on screen |
| **Caption colours** | `#F3F2EC` white · `#F7B858` amber keyword · `#CC3C2C` alarm red | the typography |
| **Palette** | per-shot dominant colours | every scene's colour |
| **Matte** | per-shot pure-black bar detection | 2.2:1 mattes on the shots that use them |
| **Loudness** | BS.1770 gated integrated loudness | render hits **−14.96 LUFS** vs the source's **−14.92** |
| **Speech density** | 50 ms RMS envelope + adaptive gate | where narration sits |

The report is in [`analysis/FORENSIC_REPORT.md`](analysis/FORENSIC_REPORT.md) and
includes the measured shot table, the cut table, and an explicit list of what is
*not* reproduced.

---

## The engine (`graphics/`)

PIL has no antialiased polygon fill and no vector engine, so `vcanvas.py`
rasterises every shape at 2× and box-downsamples — real coverage antialiasing —
then composites inside each shape's bounding box, which keeps a moving flipper a
few milliseconds instead of a full frame.

```
graphics/
  vcanvas.py      2D vector rasteriser: AA masks, gradients, radial light,
                  vignette, grain, text with tracking, Catmull-Rom smoothing
  orca.py         articulated orca rig — spine-driven outline, independent fins,
                  markings CLIPPED to the body mask, three views
                  (side / belly / top) + a grey seal
  scenery.py      the four visual worlds: abyss, misty Pacific surface + boat,
                  diagram cards, documentary stills
  shots.py        all 24 shots, with their measured timing and captions
  palette.py      every colour, measured
  loudness.py     ITU-R BS.1770 loudness + true peak, so the mix hits a number
  render_mp4.py   60 s @ 30 fps → H.264/AAC, zoom-punch on every cut, synthesised
                  ambience, narration mixed and ducked
```

Two details that carry most of the look:

* **Markings are clipped to the body mask.** Placing a white patch by hand and
  hoping the outline matches is what makes an animal look pasted together; a
  mask intersection cannot leak.
* **Fins are swept blades, not two coincident curves.** A spine offset along its
  normal by a varying half-width gives a paddle with a broad middle and a point;
  two beziers give a spike.

## The film (`out/orca-first-minute.mp4`)

1280×720 · 30 fps · 60.0 s · H.264 + AAC · 36 MB.

* **24 shots**, cut on the measured boundaries, with a 1-frame 1.035× zoom punch
  on each cut so edits land the way the reference's do.
* **9 lines of narration**, written from the source's own captions and cued to
  the measured shot boundaries.
* **Synthesised ambience** — brown-noise water, low drone, bubble blips, sub hits
  on the cuts — normalised to the source's measured loudness.

## The player (`web/`)

`python3 serve.py` → `http://localhost:8000/web/`

* the film, with a **cut-timeline strip** coloured by each shot's measured palette
* a live **forensic HUD**: shot number, exact in/out, the caption with its real
  colours, mean luma, dominant palette
* the **source's audio envelope** with the 23 cut transients drawn on it
* **compare mode**: any of the 60 reference frames from the source beside the
  frame the recreation is showing at that moment
* click the strip to seek

The server implements HTTP range requests; without 206 responses `<video>`
cannot seek at all.

---

## Honest limits

* The documentary photographs and archive footage in shots 4, 9 and 17 are
  third-party. The recreation substitutes original vector illustrations of the
  same subject rather than copying someone else's footage.
* The source carries no subtitle track and no speech-to-text is used, so the
  narration is **written**, grounded in the burned-in captions — not extracted.
  Phrase onsets are measured (23 of them); word-level timing is not.
* Only the first minute is reconstructed, of 13:50.

## Repo layout

```
analysis/     forensic_pass.py (the measurement), data/, frames/, FORENSIC_REPORT.md
graphics/     the engine + the 24 shots + the renderer
web/          interactive player (index.html, data.json, poster.jpg)
audio/wav/    narration clips (generated), mp3 originals
out/          the rendered film
serve.py      preview server with byte-range support
```

---

## Iteration log (what the inspection loop caught)

Every scene was reviewed as a still before it went into the film, which is how
these were found and fixed:

| Symptom | Root cause |
|---|---|
| Orca in a "belly-up" shot appeared sideways, tail pointing at camera | local model space is `x` = snout→tail; the vertical pose needed `rot = +π/2`, not `−π/2` |
| A white plank sticking out sideways from the tail | in the belly view the flukes are edge-on and hidden — they should not be drawn at all |
| A dark wedge across the white chin that looked like a **grin** | the pectoral flipper was drawn under the head, on top of the chin; moved behind it |
| A black notch splitting the chin | a hand-looped Catmull polygon self-intersected; replaced with a straight-edge band and an ellipse eye patch |
| Cuts at ΔY ≈ 0.00 (graph empty) | frame-diff values are 0–100, not 0–1 — the threshold was off by two orders of magnitude |
| Letterbox reported as none / as 57 % | bars are *dark*, not black, and dark *water* is not a bar: bars are **stationary, flat** strips, so detection needs row variance over time, not a luma test |
| Two cuts invisible | dark card → dark scene: neither global luma nor a global histogram sees it; a **pooled 32×18 grid diff** does |
| Audio 8 LU too quiet | RMS is not loudness; BS.1770 K-weighting is required |
| Audio 3 LU too hot after that fix | the meter measured mono while the deliverable is stereo — identical channels sum |

## The film

* **Drive — the film (public, no login):**
  https://drive.google.com/file/d/1CIROBPUWFho2wxFFW8qXpcyhXhri4EuA/view
  — `orca-first-minute-v2.mp4`, 36 MB, 1280×720, 30 fps, 60.0 s, H.264 + AAC
* **Drive — the full source (public, no login):**
  https://drive.google.com/file/d/1gdWOoYD6hQdvg3U4WAtjkhLq3oEjdmoC/view
  — `orca-first-minute-v2-source.zip`, 41 MB: engine, measurement pass, player,
  rendered film, narration, README + START-HERE
* **Interactive player:** `python3 serve.py` → `http://localhost:8000/web/`
  (film + cut timeline + forensic HUD + source compare mode)
* **Local copy:** `out/orca-first-minute.mp4` — rebuild it any time with
  `graphics/render_mp4.py` (≈4 min on one core, no GPU)
