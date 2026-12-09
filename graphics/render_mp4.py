#!/usr/bin/env python3
"""
render_mp4.py — render the recreated first minute to H.264 + AAC.

    python graphics/render_mp4.py                     # full 60 s
    python graphics/render_mp4.py --fps 30 --out out/orca.mp4
    python graphics/render_mp4.py --shot 5 --still    # one frame, for review

Design decisions that matter
----------------------------
* Timing is data, not code: shot bounds come from analysis/data/forensics.json
  (24 shots, 23 detected cuts). The recreation therefore cuts where the source
  cuts.
* Every cut gets a 1-frame zoom punch (1.035x, easing out over 0.45 s) — the
  reference's edits land harder than a plain hard cut, and this is why.
* Audio is synthesised to match MEASURED loudness: -14.9 LUFS integrated,
  -3.5 dBTP (both read off the source by forensics). Ambience is a
  brown-noise underwater bed with a low drone and bubble blips; narration is
  spoken separately and mixed at dialogue level.
* Video is piped straight into ffmpeg as raw RGB, so there are no intermediate
  PNGs to clean up.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "graphics"))

from vcanvas import Canvas, ease  # noqa: E402
import loudness  # noqa: E402
import shots as SHOTS_MOD  # noqa: E402


def ffmpeg_exe() -> str:
    venv = ROOT / ".venv" / "bin" / "python"
    try:
        out = subprocess.run([str(venv), "-c", "import imageio_ffmpeg;"
                              "print(imageio_ffmpeg.get_ffmpeg_exe())"],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except Exception:
        return "ffmpeg"


def load_timeline() -> tuple[list[float], dict]:
    """Use the MEASURED shot list; fall back to the baked-in copy if absent."""
    f = ROOT / "analysis" / "data" / "forensics.json"
    if f.exists():
        d = json.loads(f.read_text())
        bounds = [0.0] + [c["t"] for c in d["cuts"]] + [60.0]
        if len(bounds) == len(SHOTS_MOD.SHOTS) + 1:
            return bounds, d
    return SHOTS_MOD.BOUNDS, {}


# ------------------------------------------------------------------ video pass
def render_frame(c: Canvas, t: float, bounds: list[float], shots: list) -> None:
    # locate the shot
    i = 0
    while i + 1 < len(bounds) - 1 and t >= bounds[i + 1]:
        i += 1
    i = min(i, len(shots) - 1)
    a, b = bounds[i], bounds[i + 1]
    lt = t - a
    dur = max(b - a, 1e-3)

    ctx = {"t": t, "shot": i, "dur": dur, "bounds": bounds}
    shots[i](c, lt, dur, ctx)

    # 1-frame zoom punch on every cut (the reference's edits have snap)
    if lt < 0.45:
        z = 1.0 + 0.035 * (1.0 - ease(lt / 0.45, "out"))
        punch(c, z, 0.5 + 0.012, 0.5)

    # a touch of film grain keeps flat vector art from looking plastic
    c.grain(2.2, seed=int(t * 24))


def punch(c: Canvas, z: float, cx: float, cy: float) -> None:
    """Zoom about (cx,cy) by resampling from the existing buffer."""
    from PIL import Image
    img = Image.fromarray(np.clip(c.buf, 0, 255).astype(np.uint8))
    w, h = img.size
    nw, nh = int(w / z), int(h / z)
    ox, oy = int(cx * w - nw / 2), int(cy * h - nh / 2)
    ox = max(0, min(w - nw, ox)); oy = max(0, min(h - nh, oy))
    crop = img.crop((ox, oy, ox + nw, oy + nh)).resize((w, h), Image.BICUBIC)
    c.buf = np.asarray(crop, dtype=np.float32)


# ------------------------------------------------------------------ audio pass
TARGET_LUFS = -14.9      # measured on the source
TARGET_TP = -3.5         # measured true peak


def _read_wav(wav: Path, sr: int) -> np.ndarray:
    """Read a 16-bit WAV as mono float32 at `sr` (resampling if needed)."""
    with wave.open(str(wav), "rb") as w:
        nch, sw, wsr = w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(w.getnframes())
    if sw != 2:
        return np.zeros(0, dtype=np.float32)
    v = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if nch > 1:
        v = v.reshape(-1, nch).mean(axis=1)
    if wsr != sr and len(v) > 1:
        idx = np.linspace(0, len(v) - 1, int(len(v) * sr / wsr))
        v = np.interp(idx, np.arange(len(v)), v).astype(np.float32)
    return v


#: narration cue sheet — each line is placed at a MEASURED shot boundary so the
#: words land on the visuals that illustrate them, the same edit structure the
#: source uses. Files live in audio/wav/ (written by the speech generator).
VOICE_CUES = [
    ("vo_01.wav", 1.35),    # "Ocean researchers, off the coast of Vancouver Island."
    ("vo_02.wav", 7.60),    # "...known to them as Sam... all on her own."
    ("vo_03.wav", 13.20),   # "She's carrying something..."
    ("vo_04.wav", 18.60),   # "...a harbour seal. Freshly killed..."
    ("vo_05.wav", 27.40),   # "Wild predators don't feed people..."
    ("vo_06.wav", 36.90),   # "Always in one direction..."
    ("vo_08.wav", 47.30),   # "Zero documented times."
    ("vo_09.wav", 51.10),   # "Then ten."
    ("vo_10.wav", 55.70),   # "Then thirty-three."
]


def build_voice(dur: float, sr: int) -> np.ndarray:
    """Lay the cue sheet onto one continuous mono voice track."""
    n = int(dur * sr)
    track = np.zeros(n, dtype=np.float32)
    vdir = ROOT / "audio" / "wav"
    if not vdir.exists():
        return track
    for name, at in VOICE_CUES:
        f = vdir / name
        if not f.exists():
            continue
        v = _read_wav(f, sr)
        if len(v) == 0:
            continue
        i0 = int(at * sr)
        m = min(len(v), n - i0)
        if m > 0:
            track[i0:i0 + m] += v[:m]
    return track


def make_audio(dur: float, sr: int = 48000, narration: Path | None = None) -> np.ndarray:
    """
    Synthesise the bed: brown-noise water, a low drone, bubble blips, and a
    soft hit on each measured cut. Returns float32 stereo at `sr`.
    """
    n = int(dur * sr)
    rng = np.random.default_rng(4)
    t = np.arange(n) / sr

    # --- brown noise bed (integrating white noise), gently band-shaped
    white = rng.normal(0, 1, n).astype(np.float32)
    brown = np.cumsum(white)
    brown -= np.linspace(brown[0], brown[-1], n)          # remove DC drift
    brown /= (np.abs(brown).max() + 1e-9)
    # simple one-pole lowpass to soften it further
    k = 0.0016
    lp = np.empty_like(brown)
    acc = 0.0
    for i in range(0, n, 4096):
        blk = brown[i:i + 4096]
        out = np.empty_like(blk)
        for j, v in enumerate(blk):
            acc += k * (v - acc)
            out[j] = acc
        lp[i:i + 4096] = out
    bed = lp / (np.abs(lp).max() + 1e-9)

    # --- low drone: two detuned sines, slow swell
    drone = (0.55 * np.sin(2 * np.pi * 48.0 * t) + 0.30 * np.sin(2 * np.pi * 72.4 * t)
             + 0.18 * np.sin(2 * np.pi * 96.7 * t))
    swell = 0.60 + 0.40 * np.sin(2 * np.pi * 0.045 * t - 1.2)
    drone *= swell

    mix = 0.55 * bed + 0.030 * drone

    # --- bubble blips at pseudo-random times
    for _ in range(int(dur * 3.2)):
        t0 = rng.uniform(0.2, dur - 0.4)
        f0 = rng.uniform(320, 900)
        ln = 0.045
        i0 = int(t0 * sr)
        m = int(ln * sr)
        if i0 + m >= n:
            continue
        tt = np.arange(m) / sr
        env = np.exp(-tt * 70)
        blip = np.sin(2 * np.pi * f0 * tt * (1 + 2.2 * tt)) * env
        mix[i0:i0 + m] += 0.045 * blip

    # --- a soft sub hit on each detected cut
    bounds, _ = load_timeline()
    for bt in bounds[1:-1]:
        i0 = int(bt * sr)
        m = int(0.18 * sr)
        if i0 + m >= n:
            continue
        tt = np.arange(m) / sr
        env = np.exp(-tt * 26)
        hit = np.sin(2 * np.pi * 62 * tt * np.exp(-tt * 8)) * env
        mix[i0:i0 + m] += 0.16 * hit

    # --- fade in/out
    fi = int(0.35 * sr)
    mix[:fi] *= np.linspace(0, 1, fi)
    fo = int(0.8 * sr)
    mix[-fo:] *= np.linspace(1, 0, fo)

    voice = build_voice(dur, sr)
    if voice.any():
        mix = mix_voice(mix, voice, sr, dur)

    # --- loudness: measured, not assumed. The source measures -14.9 LUFS /
    # -3.5 dBTP (BS.1770, from forensics); drive the mix onto those numbers.
    # normalise the ACTUAL stereo output, so the measurement is of what ships
    stereo = np.stack([mix, mix * 0.985], axis=1)       # a hair of width
    stereo = loudness.normalize(stereo, sr, TARGET_LUFS, TARGET_TP)
    return np.clip(stereo, -1, 1).astype(np.float32)


def mix_voice(bed: np.ndarray, v: np.ndarray, sr: int, dur: float) -> np.ndarray:
    """
    Mix the narration over the ambience at dialogue level, ducking the bed under
    speech so the words stay intelligible without burying the underwater world.
    """
    n = len(bed)
    out = bed.copy()
    m = min(len(v), n)
    vrms = float(np.sqrt((v[:m] ** 2).mean())) or 1e-6
    v *= 0.150 / vrms                     # dialogue sits clearly above the bed
    # duck the bed under the voice using a smoothed envelope
    env = np.abs(v[:m])
    win = int(0.25 * sr)
    if win > 1:
        env = np.convolve(env, np.ones(win) / win, mode="same")
    env = np.clip(env / (env.max() + 1e-9), 0, 1)
    out[:m] = out[:m] * (1.0 - 0.55 * env) + v
    return out


# ------------------------------------------------------------------- pipeline
# ------------------------------------------------------------ timeline sheet
def timeline_sheet(path, bounds: list[float], labelled: bool = True) -> None:
    """
    Render ONE figure showing all 24 shots, named and timed.

    A contact sheet answers "what does the film look like"; it cannot answer
    "at what second does shot 17 start". This draws each shot's midpoint once
    and lays it out on a flat strip with its measured in/out times.
    """
    from PIL import Image, ImageDraw
    from vcanvas import _font
    n = len(bounds) - 1
    cols, cw, ch = 4, 380, 226
    rows = (n + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cw + 20, rows * ch + 64), (9, 12, 14))
    dr = ImageDraw.Draw(sheet)
    c = Canvas(1280, 720)
    shots = SHOTS_MOD.SHOTS
    for i in range(n):
        t = bounds[i] + 0.5 * (bounds[i + 1] - bounds[i])
        c.clear((0, 0, 0))
        render_frame(c, t, bounds, shots)
        thumb = c.image().resize((cw - 16, (cw - 16) * 9 // 16), Image.LANCZOS)
        r, k = divmod(i, cols)
        x, y = 10 + k * cw, 56 + r * ch
        dr.rectangle([x - 2, y - 2, x + thumb.width + 2, y + thumb.height + 26],
                     fill=(22, 28, 32))
        sheet.paste(thumb, (x, y))
        if labelled:
            dr.text((x + 1, y + thumb.height + 6),
                    f"{i + 1:02d}   {bounds[i]:5.1f}-{bounds[i + 1]:5.1f} s",
                    font=_font(14, True), fill=(236, 232, 220))
            txt = f"{bounds[i + 1] - bounds[i]:4.1f}s"
            w = dr.textlength(txt, font=_font(14, True))
            dr.text((x + thumb.width - w, y + thumb.height + 6), txt,
                    font=_font(14, True), fill=(247, 184, 88))
    dr.text((12, 20), "ORCA FIRST MINUTE  -  24 SHOTS  -  23 MEASURED CUTS",
            font=_font(21, True), fill=(247, 184, 88))
    r2 = "rebuilt from analysis/data/forensics.json"
    dr.text((cols * cw + 8 - dr.textlength(r2, font=_font(14, False)), 26), r2,
            font=_font(14, False), fill=(150, 168, 176))
    sheet.save(path)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--dur", type=float, default=60.0)
    ap.add_argument("--out", default=str(ROOT / "out" / "orca-first-minute.mp4"))
    ap.add_argument("--crf", type=int, default=19)
    ap.add_argument("--preset", default="veryfast",
                    help="x264 speed/size preset: ultrafast … veryslow")
    ap.add_argument("--shot", type=int, default=None, help="render a single shot")
    ap.add_argument("--still", action="store_true", help="write a PNG, no video")
    ap.add_argument("--voice", default=None, help="narration wav to mix in")
    ap.add_argument("--timeline", metavar="PNG",
                    help="render a labelled contact sheet of all 24 shots and exit")
    args = ap.parse_args()

    bounds, forensic = load_timeline()
    if args.shot is not None:
        i = args.shot - 1
        a, b = bounds[i], bounds[i + 1]
        bounds = [a, b]
        shots = [SHOTS_MOD.SHOTS[i]]
        args.dur = b - a
        t0 = a
    else:
        shots = SHOTS_MOD.SHOTS
        t0 = 0.0

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    c = Canvas(1280, 720)

    if args.still:
        want = float(args.dur) * 0.5
        if args.shot is not None:
            want = (bounds[0] + bounds[1]) / 2
        render_frame(c, want, bounds, shots)
        p = Path(args.out).with_suffix(".png")
        c.save(str(p))
        print(f"still -> {p}")
        return

    n = int(round(args.dur * args.fps))
    if args.timeline:
        timeline_sheet(args.timeline, bounds)
        print(f"  -> {args.timeline}")
        return

    audio = make_audio(args.dur, narration=Path(args.voice) if args.voice else None)

    tmp_audio = ROOT / "out" / ".bed.wav"
    tmp_audio.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(tmp_audio), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes((audio * 32767).astype(np.int16).tobytes())

    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1280x720", "-r", str(args.fps),
           "-i", "pipe:0",
           "-i", str(tmp_audio),
           "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf),
           "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
           "-shortest", args.out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE)
    assert proc.stdin is not None
    for i in range(n):
        t = t0 + i / args.fps
        c.clear((0, 0, 0))      # canvas state must not leak between frames
        render_frame(c, t, bounds, shots)
        proc.stdin.write(c.to_uint8().tobytes())
        if i % 30 == 0 or i == n - 1:
            pct = 100 * (i + 1) / n
            print(f"\r  frame {i + 1}/{n}  {pct:5.1f}%", end="", flush=True)
    proc.stdin.close()
    err = proc.stderr.read().decode() if proc.stderr else ""
    rc = proc.wait()
    print()
    if rc != 0:
        print(err[-3000:])
        raise SystemExit(f"ffmpeg failed ({rc})")
    size = Path(args.out).stat().st_size / 1e6
    print(f"\n  -> {args.out}  ({size:.1f} MB, {args.dur:.1f}s @ {args.fps}fps)")
    tmp_audio.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
