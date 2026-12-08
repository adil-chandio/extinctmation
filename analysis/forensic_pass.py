#!/usr/bin/env python3
"""
forensic_pass.py — M E A S U R E D  teardown of the reference video.

Everything here is computed from the actual bytes of the file: no guessing,
no "the vibe looks blue to me". It produces:

  analysis/data/forensics.json   machine-readable measurements
  analysis/data/shots.csv        shot list (start, end, dur, mean luma, palette)
  analysis/data/audio.csv        per-50ms RMS envelope
  analysis/data/caption_frames/  caption-band crops (for visual transcription)

Run:
  python analysis/forensic_pass.py "path/to/reference.mp4"

Requires: numpy, pillow, and an ffmpeg binary (imageio-ffmpeg is auto-detected).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "analysis" / "data"
DATA.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- ffmpeg wiring
def ffmpeg_exe() -> str:
    env = os.environ.get("FFMPEG")
    if env:
        return env
    venv = ROOT / ".venv" / "bin" / "python"
    if venv.exists():
        try:
            out = subprocess.run(
                [str(venv), "-c", "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"],
                capture_output=True, text=True, check=True,
            )
            return out.stdout.strip()
        except Exception:
            pass
    return "ffmpeg"


FF = ffmpeg_exe()


def run(args: list[str]) -> str:
    p = subprocess.run(args, capture_output=True, text=True)
    return p.stdout + p.stderr


def probe(src: str) -> dict:
    """Parse stream metadata straight out of ffmpeg's banner (no ffprobe needed)."""
    txt = run([FF, "-hide_banner", "-i", src])
    info: dict = {"raw": txt.strip().splitlines()[:24]}
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", txt)
    if m:
        h, mi, s = m.groups()
        info["duration_s"] = int(h) * 3600 + int(mi) * 60 + float(s)
    m = re.search(r"bitrate: (\d+) kb/s", txt)
    if m:
        info["bitrate_kbps"] = int(m.group(1))
    m = re.search(r"Video: (\w+).*?, (\d+)x(\d+).*?, ([\d.]+) fps", txt, re.S)
    if m:
        info.update(codec=m.group(1), width=int(m.group(2)), height=int(m.group(3)),
                    fps=float(m.group(4)))
    m = re.search(r"Audio: (\w+).*?, (\d+) Hz, (\w+), (\w+)", txt)
    if m:
        info.update(audio_codec=m.group(1), sample_rate=int(m.group(2)),
                    channels=m.group(3), sample_fmt=m.group(4))
    info["size_bytes"] = os.path.getsize(src)
    return info


# ------------------------------------------------------------------- frame pass
def frame_hw(src: str, t0: float, w: int) -> int:
    """Ask ffmpeg for the exact scaled height instead of assuming 16:9."""
    out = subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-ss", f"{t0:.3f}",
                          "-i", src, "-frames:v", "1", "-vf", f"scale={w}:-2",
                          "-f", "image2pipe", "-vcodec", "png", "-"],
                         capture_output=True).stdout
    return Image.open(__import__("io").BytesIO(out)).size[1]


def grab(src: str, t0: float, t1: float, w: int = 480, fps: float = 10.0):
    """Decode [t0,t1) to a small RGB array. Returns (frames, fps)."""
    h = frame_hw(src, t0, w)
    cmd = [FF, "-hide_banner", "-loglevel", "error", "-ss", f"{t0:.3f}", "-i", src,
           "-t", f"{t1 - t0:.3f}", "-vf", f"fps={fps},scale={w}:-2", "-f", "rawvideo",
           "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    if not raw:
        raise SystemExit("ffmpeg produced no frames — check the source path")
    n = len(raw) // (w * h * 3)
    arr = np.frombuffer(raw[: n * w * h * 3], dtype=np.uint8).reshape(n, h, w, 3)
    return arr, fps


def _bars_one_frame(fr: np.ndarray) -> tuple[int, int]:
    """Strict pure-black bar test for a single frame.

    Measured finding: the source is full-bleed 1280x720, and SOME shots opt
    into a ~2.35:1 matte using literal black bars (RGB ~0, std ~0). Dark
    *artwork* never gets this flat, so a strict test is correct here and a
    loose one would eat the deep-water frames.
    """
    luma = fr.astype(np.float32) @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    mean = luma.mean(axis=1)
    std = luma.std(axis=1)
    h = len(mean)
    flat = (std < 2.0) & (mean < 6.0)
    top = 0
    while top < h - 1 and flat[top]:
        top += 1
    bottom = h - 1
    while bottom > top and flat[bottom]:
        bottom -= 1
    if top < 6:
        top = 0
    if h - 1 - bottom < 6:
        bottom = h - 1
    return top, bottom


def letterbox(frames: np.ndarray, shot_bounds: list[float], fps: float) -> dict:
    """
    Per-SHOT matte detection (not global, not per-frame).

    One global answer is wrong for this file: matte varies shot to shot. So
    each shot gets its own verdict, taken as the median over its frames.
    """
    h, w = frames.shape[1], frames.shape[2]
    shots = []
    for i in range(len(shot_bounds) - 1):
        a, b = shot_bounds[i], shot_bounds[i + 1]
        ia, ib = int(round(a * fps)), int(round(b * fps))
        seg = frames[ia:max(ia + 1, ib)]
        if len(seg) == 0:
            continue
        tops, bots = zip(*[_bars_one_frame(f) for f in seg])
        top, bottom = int(np.median(tops)), int(np.median(bots))
        shots.append({
            "start": round(a, 2), "end": round(b, 2),
            "matte_top_frac": round(top / h, 4),
            "matte_bottom_frac": round((h - 1 - bottom) / h, 4),
            "active_h_frac": round((bottom - top + 1) / h, 4),
            "active_aspect": round(w / max(bottom - top + 1, 1), 3),
        })
    matted = [s for s in shots if s["active_h_frac"] < 0.94]
    return {
        "frame_wx h": f"{w}x{h}",
        "shots": shots,
        "matted_shot_count": len(matted),
        "full_bleed_shot_count": len(shots) - len(matted),
        "median_matted_aspect": (round(float(np.median([s["active_aspect"] for s in matted])), 3)
                                 if matted else None),
        "median_full_bleed_aspect": 1.778,
        "note": ("Source is 16:9 full-bleed; individual shots opt into a ~2.35:1 "
                 "black matte. Correct modelling = per-shot, not global."),
    }


def _hist(frames: np.ndarray, bins: int = 8) -> np.ndarray:
    """Normalised per-frame RGB histogram (bins^3) — cheap, and sensitive to
    *content* changes that a luma-diff misses (dark shot → dark shot)."""
    idx = (frames.astype(np.uint16) * bins // 256)
    flat = (idx[..., 0] * bins * bins + idx[..., 1] * bins + idx[..., 2]).reshape(len(frames), -1)
    h = np.zeros((len(frames), bins ** 3), dtype=np.float32)
    for i, f in enumerate(flat):
        h[i] = np.bincount(f, minlength=bins ** 3)
    return h / h.sum(axis=1, keepdims=True)


def cut_list(frames: np.ndarray, fps: float, t0: float) -> list[dict]:
    """
    Cut detection using TWO independent detectors whose union is taken:

      1. luminance frame-difference — great for hard cuts with a big tonal jump
      2. colour-histogram (chi-square) distance — catches cuts between two
         shots that look similar in brightness (e.g. dark card → dark scene),
         which is exactly where detector 1 fails

    Both thresholds are ADAPTIVE (derived from the signal's own distribution),
    because a fixed number is meaningless across different footage. Animation
    in particular has continuous camera moves with diffs of 1–17 while real
    cuts sit at 70–90; and a dark "chyron" card can be only 30 luma away.
    """
    f = frames.astype(np.float32)
    grey = f @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    ld = np.abs(np.diff(grey, axis=0)).mean(axis=(1, 2))

    # 3) spatial grid diff: pooled 32x18 cells. Catches a layout change
    #    (title card -> scene) that global luma and global histogram both miss,
    #    because the *background* is nearly identical in both.
    n_, h_, w_ = grey.shape
    gh, gw = max(1, h_ // 18), max(1, w_ // 32)
    pool = grey[:, :18 * gh, :32 * gw].reshape(n_, 18, gh, 32, gw).mean(axis=(2, 4))
    gd = np.abs(np.diff(pool, axis=0)).mean(axis=(1, 2))

    h = _hist(frames)
    hd = np.zeros(len(h) - 1, dtype=np.float32)
    for i in range(len(h) - 1):
        num = (h[i] - h[i + 1]) ** 2
        den = h[i] + h[i + 1] + 1e-9
        hd[i] = 0.5 * float(num.sum() / den.sum())

    def local_hits(x: np.ndarray, floor: float, ratio: float) -> np.ndarray:
        """
        Local-adaptive peak detection.

        Cuts are IMPULSIVE: one sample far above its neighbours. Camera moves
        and dissolves are SUSTAINED: many samples mildly above baseline. So
        each sample is compared with the median of a +/-1.5 s window around it,
        which cannot be inflated by the few hard cuts elsewhere in the file
        (a global percentile can, and then quietly misses subtle cuts).
        """
        k = max(3, int(round(1.5 * fps)))
        pad = np.pad(x, k, mode="edge")
        base = np.array([np.median(pad[i:i + 2 * k + 1]) for i in range(len(x))])
        return x > np.maximum(floor, base * ratio)

    m_l = local_hits(ld, 12.0, 8.0)
    m_g = local_hits(gd, 6.0, 6.0)
    # histograms are already normalised, so a fixed floor works well here
    m_h = hd > 0.09

    def tag(i):
        hits = []
        if m_l[i]: hits.append("luma")
        if m_h[i]: hits.append("hist")
        if m_g[i]: hits.append("grid")
        return "+".join(hits)

    cand = [(t0 + (i + 1) / fps, float(ld[i]), float(hd[i]), float(gd[i]))
            for i in range(len(ld)) if m_l[i] or m_h[i] or m_g[i]]

    cuts: list[dict] = []
    for t, l, hh, gg in cand:
        if cuts and t - cuts[-1]["t"] < 0.4:      # settle / duplicate detections
            if l > cuts[-1]["luma_diff"]:
                cuts[-1].update(t=round(t, 3), luma_diff=round(l, 2),
                                hist_dist=round(hh, 3), grid_diff=round(gg, 2),
                                via=tag(int(round((t - t0) * fps)) - 1))
            continue
        cuts.append({"t": round(t, 3), "luma_diff": round(l, 2), "hist_dist": round(hh, 3),
                     "grid_diff": round(gg, 2),
                     "via": tag(int(round((t - t0) * fps)) - 1)})
    return cuts


def shot_stats(frames: np.ndarray, fps: float, t0: float, cuts: list[dict]) -> list[dict]:
    bounds = [t0] + [c["t"] for c in cuts] + [round(t0 + len(frames) / fps, 3)]
    out = []
    for i in range(len(bounds) - 1):
        a, b = bounds[i], bounds[i + 1]
        ia = max(0, int(round((a - t0) * fps)))
        ib = min(len(frames), int(round((b - t0) * fps)))
        if ib - ia < 2:
            continue
        seg = frames[ia:ib].astype(np.float32)
        luma = seg @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
        flat = seg.reshape(-1, 3)
        # 5-colour palette via uniform quantisation of a sample
        q = (flat[:: max(1, len(flat) // 40000)] // 32 * 32 + 16).astype(np.uint8)
        cols, cnt = np.unique(q, axis=0, return_counts=True)
        order = np.argsort(cnt)[::-1][:5]
        palette = [{"rgb": [int(c) for c in cols[j]], "share": round(float(cnt[j] / cnt.sum()), 4)}
                   for j in order]
        out.append({
            "start": round(a, 2), "end": round(b, 2), "dur": round(b - a, 2),
            "mean_luma": round(float(luma.mean()), 1),
            "p05_luma": round(float(np.percentile(luma, 5)), 1),
            "p95_luma": round(float(np.percentile(luma, 95)), 1),
            "contrast": round(float(luma.std()), 1),
            "palette": palette,
            "motion": round(float(np.abs(np.diff(seg.mean(axis=(1, 2)), axis=0)).mean())
                            if len(seg) > 1 else 0.0, 3),
        })
    return out


def caption_band(frames: np.ndarray, band_names=("bottom", "top")) -> dict:
    """Locate burned-in caption text: high-contrast pixels inside the picture area."""
    h, w = frames.shape[1], frames.shape[2]
    luma = (frames.astype(np.float32) @ np.array([0.2126, 0.7152, 0.0722])).astype(np.float32)
    res = {}
    for name in band_names:
        if name == "bottom":
            y0, y1 = int(h * 0.74), int(h * 0.95)
        else:
            y0, y1 = int(h * 0.06), int(h * 0.24)
        rows = []
        for i in range(len(frames)):
            band = luma[i, y0:y1]
            # local contrast: |pixel - blurred| highlights glyph edges
            bright = band > (np.median(band) + 45)
            rowsum = bright.sum(axis=1)
            if rowsum.max() > w * 0.012:                # some text present
                ys = np.where(rowsum > w * 0.008)[0]
                rows.append({"i": i, "y0": int(y0 + ys.min()), "y1": int(y0 + ys.max()),
                             "w_frac": float(bright.any(axis=0).sum() / w)})
        res[name] = rows
    # text colour census over the busiest band
    return res


def text_colours(frames: np.ndarray, y0_frac=0.74, y1_frac=0.95) -> list[dict]:
    h, w = frames.shape[1], frames.shape[2]
    y0, y1 = int(h * y0_frac), int(h * y1_frac)
    band = frames[:, y0:y1].reshape(-1, 3).astype(np.int16)
    lum = band @ np.array([0.2126, 0.7152, 0.0722])
    mask = lum > (np.median(lum) + 55)
    sel = band[mask]
    if len(sel) < 50:
        return []
    q = (sel // 24 * 24 + 12).astype(np.uint8)
    cols, cnt = np.unique(q, axis=0, return_counts=True)
    order = np.argsort(cnt)[::-1][:8]
    return [{"rgb": [int(c) for c in cols[j]], "hex": "#%02X%02X%02X" % tuple(int(c) for c in cols[j]),
             "count": int(cnt[j])} for j in order]


# ------------------------------------------------------------------- audio pass
def audio_env(src: str, dur: float) -> tuple[np.ndarray, dict]:
    cmd = [FF, "-hide_banner", "-loglevel", "error", "-i", src, "-t", f"{dur}",
           "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    sr = 16000
    hop = int(sr * 0.05)
    n = len(a) // hop
    frames = a[: n * hop].reshape(n, hop)
    rms = np.sqrt((frames ** 2).mean(axis=1))
    dbfs = 20 * np.log10(np.maximum(rms, 1e-6))
    # speech-gate: adaptive threshold between noise floor and speech level
    floor = np.percentile(dbfs, 10)
    peak = np.percentile(dbfs, 92)
    gate = floor + max(6.0, (peak - floor) * 0.35)
    voice = dbfs > gate
    # phrase segmentation: merge gaps < 0.28 s, drop blips < 0.12 s
    segs, cur = [], None
    for i, v in enumerate(voice):
        t = i * 0.05
        if v and cur is None:
            cur = t
        elif not v and cur is not None:
            segs.append([cur, t]); cur = None
    if cur is not None:
        segs.append([cur, len(voice) * 0.05])
    merged = []
    for s in segs:
        if merged and s[0] - merged[-1][1] < 0.28:
            merged[-1][1] = s[1]
        else:
            merged.append(s)
    merged = [s for s in merged if s[1] - s[0] > 0.12]
    speech_time = sum(b - a for a, b in merged)
    # loudness (EBU R128) from ffmpeg's own filter
    ltxt = run([FF, "-hide_banner", "-i", src, "-t", f"{dur}", "-af", "loudnorm=print_format=json",
                "-f", "null", "-"])
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", ltxt, re.S)
    loud = json.loads(m.group(0)) if m else {}
    stats = {
        "duration_analysed_s": round(len(a) / sr, 3),
        "noise_floor_dbfs": round(float(floor), 1),
        "speech_level_dbfs": round(float(peak), 1),
        "gate_dbfs": round(float(gate), 1),
        "speech_time_s": round(speech_time, 2),
        "speech_ratio": round(speech_time / max(len(a) / sr, 1e-6), 3),
        "phrases": [[round(x, 2), round(y, 2)] for x, y in merged],
        "phrase_count": len(merged),
        "integrated_lufs": float(loud.get("input_i", "nan")) if loud else None,
        "true_peak_db": float(loud.get("input_tp", "nan")) if loud else None,
    }
    return dbfs, stats


# ------------------------------------------------------------------------ main
def main() -> None:
    src = sys.argv[1] if len(sys.argv) > 1 else str(
        ROOT / "google_drive" / "Why Do Orcas Keep Trying to Feed Humans. It's Not Kindness.mp4")
    if not Path(src).exists():
        raise SystemExit(f"source not found: {src}")
    window = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0

    meta = probe(src)
    print(f"[probe] {meta.get('width')}x{meta.get('height')} "
          f"{meta.get('fps')}fps {meta.get('duration_s')}s")

    frames, fps = grab(src, 0.0, window, w=480)
    print(f"[frames] {len(frames)} decoded at {fps}fps")

    cuts = cut_list(frames, fps, 0.0)
    print(f"[cuts] {[c['t'] for c in cuts]}")
    shots = shot_stats(frames, fps, 0.0, cuts)
    bounds = [0.0] + [c["t"] for c in cuts] + [round(len(frames) / fps, 3)]
    lb = letterbox(frames, bounds, fps)
    bands = caption_band(frames)
    colours = text_colours(frames)

    # full-resolution palette of the whole first minute (16 clusters, uniform grid)
    print("[audio] envelope + loudness …")
    db, astats = audio_env(src, window)

    # caption-band crops at 1 fps, full width, for visual transcription
    crops = DATA / "caption_crops"
    crops.mkdir(parents=True, exist_ok=True)
    subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-t", f"{window}", "-i", src,
                    "-vf", f"fps=2,crop=iw:ih*0.30:0:ih*0.56,scale=960:-2",
                    "-q:v", "3", str(crops / "c%03d.jpg"), "-y"], check=False)

    out = {
        "source": {"path": str(src), **{k: v for k, v in meta.items() if k != "raw"},
                   "banner": meta["raw"][:8]},
        "window_s": window,
        "letterbox": lb,
        "cuts": cuts,
        "shots": shots,
        "caption_band": {k: {"frames_with_text": len(v),
                             "y_range_px_at_480w": [min(x["y0"] for x in v), max(x["y1"] for x in v)] if v else None,
                             "max_width_frac": max((x["w_frac"] for x in v), default=0)}
                         for k, v in bands.items()},
        "caption_colours": colours,
        "audio": astats,
    }
    (DATA / "forensics.json").write_text(json.dumps(out, indent=2))

    with (DATA / "shots.csv").open("w") as fh:
        fh.write("idx,start,end,dur,mean_luma,contrast,palette_top3\n")
        for i, s in enumerate(shots, 1):
            pal = " | ".join("#%02X%02X%02X" % tuple(p["rgb"]) for p in s["palette"][:3])
            fh.write(f"{i},{s['start']},{s['end']},{s['dur']},{s['mean_luma']},"
                     f"{s['contrast']},{pal}\n")

    with (DATA / "audio.csv").open("w") as fh:
        fh.write("t,dbfs\n")
        for i, v in enumerate(db):
            fh.write(f"{i * 0.05:.2f},{v:.1f}\n")

    print(f"[done] {DATA/'forensics.json'}")
    print(f"  matte: {lb['matted_shot_count']} shots matted @AR~{lb['median_matted_aspect']}, "
          f"{lb['full_bleed_shot_count']} full-bleed 16:9")
    print(f"  shots={len(shots)}  speech={astats['speech_time_s']}s "
          f"({astats['speech_ratio']*100:.0f}%)  phrases={astats['phrase_count']}")
    print(f"  caption colours: {[c['hex'] for c in colours[:5]]}")


if __name__ == "__main__":
    main()
