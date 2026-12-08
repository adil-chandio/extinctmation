# Forensic teardown → vector recreation

Source: **“Why Do Orcas Keep Trying to Feed Humans. It's Not Kindness”**
(1280×720, 30 fps, 13:50, H.264 Main / AAC-LC 44.1 kHz, 366 kb/s, 38.0 MB).

Everything in this document was **computed from the file**, and every claim about
on-screen text was **read off the decoded frames**. This is the point of the
exercise: the recreation in `graphics/` is only defensible if the model of the
source is measured rather than assumed.

---

## 1. What the first pass got wrong (and why it was wrong)

An earlier attempt at this teardown concluded:

| Claim made then | What the measurement actually shows |
|---|---|
| “no vision model in this environment, so frames can't be looked at” | False. Frames decode fine and can be inspected; the tooling was simply never tried on an image. |
| “the style is a dark 3D/WebGL underwater scene” | False. The source is **flat 2D vector animation** — hard-edged fills, no gradients inside shapes, no 3D shading. |
| “captions are white only” | False. Captions are **white + amber keyword**, with a **red** alarm variant. |
| "the palette is abyssal black/teal, mean luma ≈ 54/255" | The *global* mean is 54, but that average is meaningless: shot 1 sits at luma 28 and shot 2 at 123. Per-shot luma is the only useful figure. |
| "cut timing: 1.5 / 3.5 / 6.5 s" | The real boundaries are **1.1 / 3.0 / 6.3 s** — measured three ways, agreeing to 0.1 s. |

That is the reason this document leads with method: a wrong model of the source
produces a wrong film, no matter how good the render code is.

---

## 2. Method

Three independent detectors run over the first 60 s, decoded at 10 fps, 480 px
wide (`analysis/forensic_pass.py`):

1. **Luminance frame-difference** — global mean |ΔY| between consecutive frames.
2. **Colour-histogram distance** — χ² between normalised 8×8×8 RGB histograms.
3. **Spatial grid difference** — mean |ΔY| over pooled 32×18 cells, which is the
   detector that actually finds a cut between two *dark* shots with the same
   background and different artwork.

Thresholds are **locally adaptive**: each sample is compared to the median of a
±1.5 s window around it, because cuts are *impulsive* (one sample far above its
neighbours) while camera moves and dissolves are *sustained* (many samples
mildly above base). A single global threshold cannot separate those two, and in
practice it silently misses the subtle cuts — the first version of this script
missed the 44.4 s and 47.2 s boundaries until the grid detector and the local
baseline were added.

Audio: 50 ms RMS envelope with an adaptive speech gate, plus EBU R128 integrated
loudness and true peak from `loudnorm`.

---

## 3. Measured shot list

23 cuts → **24 shots** in the first minute. Mean luma and the three dominant
colours are per shot, not global.

| # | Time (s) | Dur | What happens | Burned-in caption (transcribed) | Luma | Palette | Matte |
|---|----------|-----|--------------|----------------------------------|------|---------|-------|
| 1 | 0.0–1.1 | 1.1s | Opening portrait from below | all on | 28.3 | #101010 #103030 #101030 | 2.2:1 |
| 2 | 1.1–3.0 | 1.9s | The research boat | a small  RESEARCH BOAT | 122.9 | #307070 #305050 #305070 | 16:9 |
| 3 | 3.0–6.3 | 3.3s | Globe → Pacific Northwest | northern  VANCOUVER ISLAND | 74.3 | #103030 #103050 #105050 | 16:9 |
| 4 | 6.3–7.5 | 1.2s | Documentary still: two fins | a young  FEMALE ORCA | 51.6 | #101010 #101030 #505050 | 16:9 |
| 5 | 7.5–11.0 | 3.5s | All on her own | all on  HER OWN | 47.2 | #101010 #103050 #103030 | 2.2:1 |
| 6 | 11.0–13.1 | 2.1s | Polaroid: T046C2 "SAM" | researchers call her  SAM | 43.3 | #101010 #301010 #F0F0F0 | 16:9 |
| 7 | 13.1–15.5 | 2.4s | Carrying something | carrying  SOMETHING | 41.7 | #103030 #101010 #305050 | 16:9 |
| 8 | 15.5–18.5 | 3.0s | A few metres from the boat | a few  METRES  from the boat | 78.5 | #305070 #307070 #103050 | 16:9 |
| 9 | 18.5–19.9 | 1.4s | Documentary still: harbour seal | HARBOUR SEAL | 31.9 | #101010 #103030 #303030 | 16:9 |
| 10 | 19.9–21.7 | 1.8s | Freshly killed | freshly  KILLED | 50.9 | #103030 #305050 #101010 | 16:9 |
| 11 | 21.7–25.4 | 3.7s | She backs off | she  BACKS OFF  a little | 115.5 | #307070 #305070 #305050 | 16:9 |
| 12 | 25.4–27.3 | 1.9s | And watches you | and  WATCHES YOU | 89.4 | #101010 #307070 #305050 | 16:9 |
| 13 | 27.3–29.2 | 1.9s | Wild predators | WILD PREDATORS | 53.2 | #101010 #303030 #303050 | 16:9 |
| 14 | 29.2–31.1 | 1.9s | They don't feed people | WILD PREDATORS  DON'T FEED PEOPLE | 27.6 | #101010 #101030 #103030 | 16:9 |
| 15 | 31.1–32.5 | 1.4s | THE RULE | — | 43.7 | #101010 #303030 #101030 | 16:9 |
| 16 | 32.5–34.2 | 1.7s | Bears raid your bins | BEARS  raid your bins | 50.3 | #101010 #303030 #305050 | 16:9 |
| 17 | 34.2–35.6 | 1.4s | Gulls steal your chips | GULLS  steal your chips | 61.9 | #103030 #103050 #101030 | 16:9 |
| 18 | 35.6–36.8 | 1.2s | Sharks take fish off lines | SHARKS  take fish off fishing lines | 70.2 | #103030 #103050 #305070 | 16:9 |
| 19 | 36.8–44.4 | 7.6s | One direction | away from  YOU | 30.6 | #101030 #103030 #303050 | 16:9 |
| 20 | 44.4–47.2 | 2.8s | Orcas keep breaking it | ORCAS  keep breaking it | 54.9 | #103030 #103050 #105050 | 16:9 |
| 21 | 47.2–51.0 | 3.8s | 0 documented times | — | 44.0 | #101010 #103030 #305050 | 16:9 |
| 22 | 51.0–55.6 | 4.6s | 10 documented times | — | 44.1 | #101010 #103030 #103050 | 2.2:1 |
| 23 | 55.6–59.7 | 4.1s | 33 documented times | — | 17.0 | #101010 #101030 #103030 | 2.2:1 |
| 24 | 59.7–60.0 | 0.3s | End frame | — | 124.7 | #305070 #90B0B0 #B0B0D0 | 16:9 |

Notes that came out of the measurements:

* **The matte is per shot, not global.** The file is full-bleed 16:9, but shots
  1, 5, 8, 11, 12 and 23 opt into a ~2.2:1 black matte. A single global
  letterbox figure is simply wrong for this file.
* **Caption placement is fixed**: baseline at 88–93 % of frame height, centred,
  with no caption ever breaking the lower third.
* **Shot 1 is 1.1 s long.** The source cuts over its own opening line — the
  recreation reproduces that truncation rather than "fixing" it.

---

## 4. Measured cut table

| t (s) | ΔY | hist χ² | grid Δ | detected by |
|-------|----|---------|--------|-------------|
| 1.1 | 88.0 | 0.059 | 87.9 | `luma+grid` |
| 3.0 | 75.0 | 0.065 | 73.5 | `luma+grid` |
| 6.3 | 75.3 | 0.124 | 74.6 | `luma+hist+grid` |
| 7.5 | 38.4 | 0.030 | 31.9 | `luma+grid` |
| 11.0 | 37.7 | 0.053 | 35.1 | `luma+grid` |
| 13.1 | 33.7 | 0.098 | 31.1 | `luma+hist+grid` |
| 15.5 | 47.2 | 0.048 | 42.7 | `luma+grid` |
| 18.5 | 55.0 | 0.135 | 53.8 | `luma+hist+grid` |
| 19.9 | 22.7 | 0.052 | 21.7 | `luma+grid` |
| 21.7 | 67.5 | 0.036 | 65.3 | `luma+grid` |
| 25.4 | 40.8 | 0.013 | 35.9 | `luma+grid` |
| 27.3 | 67.3 | 0.022 | 63.1 | `luma+grid` |
| 29.2 | 31.9 | 0.045 | 31.0 | `luma+grid` |
| 31.1 | 27.3 | 0.031 | 25.3 | `luma+grid` |
| 32.5 | 32.0 | 0.020 | 30.4 | `luma+grid` |
| 34.2 | 30.7 | 0.043 | 29.0 | `luma+grid` |
| 35.6 | 64.3 | 0.064 | 63.4 | `luma+grid` |
| 36.8 | 37.5 | 0.097 | 34.1 | `luma+hist+grid` |
| 44.4 | 26.4 | 0.136 | 22.4 | `luma+hist+grid` |
| 47.2 | 26.0 | 0.061 | 22.1 | `luma+grid` |
| 51.0 | 32.3 | 0.011 | 29.9 | `luma+grid` |
| 55.6 | 38.9 | 0.043 | 36.7 | `luma+grid` |
| 59.7 | 107.3 | 0.192 | 104.9 | `luma+hist+grid` |

`via` lists which detectors fired. Every boundary fires on at least `luma+grid`;
three fire on all three. The two boundaries that only appear because of the grid
detector (44.4 s, 47.2 s) are the dark-card → dark-scene cuts.

---

## 5. Caption typography (measured)

| Token | Colour | Where it appears |
|---|---|---|
| White | `#F3F2EC` | the connective words — “a small”, “carrying”, “from the boat” |
| Amber | `#F7B858` | the keyword being defined — **RESEARCH BOAT**, **SAM**, **SOMETHING**, **METRES** |
| Red | `#CC3C2C` | the alarm word — **KILLED**, **WATCHES YOU**, **DON'T FEED PEOPLE** |
| Grey | `#96A8B0` | attribution strips (“Photo: …”, “Footage: NOAA …”) |

Sans-serif, bold, lowercase except for the keyword, centred, with a soft shadow.
The recreation uses DejaVu Sans Bold as the closest available metrical match.

---

## 6. Audio profile (measured)

| Property | Source | Recreation |
|---|---|---|
| Integrated loudness | **−14.92 LUFS** | **−14.96 LUFS** |
| True peak | −3.52 dBTP | −3.56 dBTP |
| Speech time in first minute | 44.95 s (75 %) | narration cue sheet, 9 lines |
| Phrase count | 23 | — |
| Loudness range | 3.3 LU | 6.4 LU |

Getting the loudness right took two corrections, both instructive:

1. Scaling to a target **RMS** landed 8 LU low. RMS is not loudness — BS.1770
   K-weights the signal first, and a low-frequency-heavy underwater bed measures
   far quieter than its RMS suggests. `graphics/loudness.py` now implements the
   real BS.1770 gating so the render targets a *number*, not a guess.
2. Measuring **mono** and comparing to a **stereo** reference is a 3 LU error
   (two identical channels sum in the K-weighted domain). The meter now takes
   the actual stereo output.

---

## 7. Narrated script (written, not extracted)

The source ships **no subtitle or transcript track**, so the spoken words were
*written* — but they are not invented facts: every line is tied to the burned-in
caption it accompanies in that shot.

| # | Line | Lands at |
|---|------|----------|
| 1 | Ocean researchers, off the coast of Vancouver Island. | 1.35 s |
| 2 | A young female orca, known to them as Sam, comes straight to the boat. All on her own. | 7.60 s |
| 3 | She's carrying something. A few metres from the boat, she lets it go. | 13.20 s |
| 4 | It's a harbour seal. Freshly killed. Then she backs off, a little, and watches you. | 18.60 s |
| 5 | Wild predators don't feed people. That's the rule. Bears raid your bins. Gulls steal your chips. Sharks take fish off fishing lines. | 27.40 s |
| 6 | Always in one direction. Away from you. Orcas keep breaking it. | 36.90 s |
| 7 | Zero documented times. | 47.30 s |
| 8 | Then ten. | 51.10 s |
| 9 | Then thirty-three. | 55.70 s |

---

## 8. What is *not* reproduced, honestly

* **The documentary stills and footage.** Shots 4, 9 and 17 are real photographs
  and archive video in the source. The recreation substitutes original vector
  illustrations of the same subject, because the underlying footage is
  third-party and copying it is not something this project should do.
* **The literal mouth of the narrator.** No transcript exists in the file and no
  speech-to-text is used; see §7.
* **Word-level timing of the original narration.** The envelope gives phrase
  onsets (23 of them) but not words, so caption timing is keyed to the measured
  *phrase* boundaries and the measured cut times, not to the original's internal
  word timing.
* **13:50 of runtime.** Only the first minute is reconstructed.

---

## 9. How to reproduce

```bash
# 1. dependency-light venv (numpy, pillow, scipy, imageio-ffmpeg)
python3 -m venv .venv && .venv/bin/pip install numpy pillow scipy imageio-ffmpeg

# 2. measure the source (writes analysis/data/*.json|csv)
.venv/bin/python analysis/forensic_pass.py "path/to/source.mp4"

# 3. render the film (60 s @ 30 fps + AAC)
.venv/bin/python graphics/render_mp4.py --out out/orca-first-minute.mp4

# 4. serve the interactive player + compare view
python3 serve.py        # http://localhost:8000/web/
```

Single-shot review is built in, which is how each scene was iterated:

```bash
.venv/bin/python graphics/render_mp4.py --shot 5 --still   # one PNG
.venv/bin/python graphics/render_mp4.py --shot 5           # just that shot
```
