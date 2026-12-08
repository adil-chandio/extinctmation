#!/usr/bin/env python3
"""
loudness.py — ITU-R BS.1770-4 loudness, implemented so the render can hit a
MEASURED target instead of a guessed one.

Why this exists: the first pass scaled the mix to a target RMS and landed at
-23.1 LUFS while the source measures -14.9. RMS is not loudness — BS.1770
K-weights the signal (a high shelf plus a high-pass) before gating, so a
low-frequency-heavy underwater bed measures far quieter than its RMS suggests.

What's here:
  k_weight(x, fs)      two biquad stages (shelving + RLB high-pass)
  integrated_lufs(x,fs) gated integrated loudness (400 ms blocks, 75% overlap,
                        absolute gate -70 LUFS, relative gate -10 LU)
  true_peak(x, fs)     4x oversampled peak (dBTP)
  normalize(x, fs, target_lufs, target_tp)  gain to target + peak-safe limiting
"""
from __future__ import annotations

import math

import numpy as np

try:                       # scipy is optional; fall back to a manual biquad
    from scipy.signal import lfilter
    def _lfilter(b, a, x):
        return lfilter(b, a, x)
except Exception:          # pragma: no cover
    def _lfilter(b, a, x):
        y = np.empty_like(x)
        x1 = x2 = y1 = y2 = 0.0
        b0, b1, b2 = b
        a1, a2 = a[1], a[2]
        for i, v in enumerate(x):
            o = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
            x2, x1 = x1, v
            y2, y1 = y1, o
            y[i] = o
        return y


def _shelf(fs: float):
    """Stage 1: +~4 dB high shelf above ~1.5 kHz."""
    f0 = 1681.974450955533
    G = 3.999843853973347
    Q = 0.7071752369554196
    K = math.tan(math.pi * f0 / fs)
    Vh = 10.0 ** (G / 20.0)
    Vb = Vh ** 0.4996667741545416
    a0 = 1.0 + K / Q + K * K
    b = [(Vh + Vb * K / Q + K * K) / a0,
         2.0 * (K * K - Vh) / a0,
         (Vh - Vb * K / Q + K * K) / a0]
    a = [1.0,
         2.0 * (K * K - 1.0) / a0,
         (1.0 - K / Q + K * K) / a0]
    return np.array(b), np.array(a)


def _highpass(fs: float):
    """Stage 2: RLB high-pass at ~38 Hz."""
    f0 = 38.13547087602444
    Q = 0.5003270373238773
    K = math.tan(math.pi * f0 / fs)
    a0 = 1.0 + K / Q + K * K
    b = np.array([1.0, -2.0, 1.0])
    a = np.array([1.0,
                  2.0 * (K * K - 1.0) / a0,
                  (1.0 - K / Q + K * K) / a0])
    return b, a


def k_weight(x: np.ndarray, fs: float) -> np.ndarray:
    """K-weighting filter bank (BS.1770-4 Annex 1)."""
    b1, a1 = _shelf(fs)
    b2, a2 = _highpass(fs)
    return _lfilter(b2, a2, _lfilter(b1, a1, x.astype(np.float64)))


def integrated_lufs(x: np.ndarray, fs: float) -> float:
    """
    Gated integrated loudness in LUFS. Accepts mono (n,) or (n, channels).

    Channels are summed with BS.1770 weights (1.0 for L/R), which is why the
    same programme measures ~+3 LU in stereo as in mono — measuring mono and
    comparing it to a stereo reference is a 3 LU error, and was in the first
    pass of this render.
    """
    if len(x) == 0:
        return -70.0
    x = np.atleast_2d(np.asarray(x, dtype=np.float64).T).T if x.ndim > 1 else x
    if x.ndim > 1:
        chans = [k_weight(x[:, c], fs) for c in range(x.shape[1])]
    else:
        chans = [k_weight(x, fs)]
    y = sum(ch ** 2 for ch in chans)          # weighted sum of squares
    if not isinstance(y, np.ndarray):
        y = np.asarray(y)
    block = int(0.4 * fs)
    step = int(0.1 * fs)
    if len(y) < block:
        return 20.0 * math.log10(max(math.sqrt(y.mean()), 1e-12)) - 0.691
    n = 1 + (len(y) - block) // step
    ms = np.empty(n)
    for i in range(n):
        ms[i] = y[i * step: i * step + block].mean()
    with np.errstate(divide="ignore"):
        lk = -0.691 + 10.0 * np.log10(np.maximum(ms, 1e-20))
    keep = lk > -70.0
    if not keep.any():
        return -70.0
    rel = -0.691 + 10.0 * math.log10(max(ms[keep].mean(), 1e-20)) - 10.0
    keep2 = keep & (lk > rel)
    if not keep2.any():
        return float(lk[keep].mean())
    return float(-0.691 + 10.0 * math.log10(max(ms[keep2].mean(), 1e-20)))


def true_peak_db(x: np.ndarray, fs: float, factor: int = 4) -> float:
    """Approximate true peak (dBTP) across channels, oversampled 4x."""
    if len(x) == 0:
        return -120.0
    x = np.asarray(x)
    chans = [x] if x.ndim == 1 else [x[:, c] for c in range(x.shape[1])]
    peak = 0.0
    for ch in chans:
        n = len(ch)
        idx = np.arange(0, n - 1, 1.0 / factor)
        up = np.interp(idx, np.arange(n), ch)
        peak = max(peak, float(np.abs(up).max()), float(np.abs(ch).max()))
    return 20.0 * math.log10(max(peak, 1e-12))


def normalize(x: np.ndarray, fs: float, target_lufs: float, target_tp: float,
              verbose: bool = True) -> np.ndarray:
    """
    Drive `x` to `target_lufs` while keeping the true peak under `target_tp`.

    One gain step is enough for LUFS (loudness is linear in gain); the peak is
    then enforced by a soft-knee limiter so transients stay clean instead of
    clipping.
    """
    l0 = integrated_lufs(x, fs)
    y = (x * 10.0 ** ((target_lufs - l0) / 20.0)).astype(np.float64)

    # limiting pulls transients down, which drags the integrated value with it,
    # so converge: two corrective passes are enough for < 0.15 LU error.
    for _ in range(2):
        y = _limit(y, fs, target_tp)
        err = target_lufs - integrated_lufs(y, fs)
        if abs(err) < 0.12:
            break
        y = (y * 10.0 ** (err / 20.0)).astype(np.float64)
    y = _limit(y, fs, target_tp)
    if verbose:
        print(f"  [loudness] {l0:.2f} -> {integrated_lufs(y, fs):.2f} LUFS "
              f"(target {target_lufs}), TP {true_peak_db(y, fs):.2f} dBTP "
              f"(target {target_tp})")
    return y.astype(np.float32)


def _limit(y: np.ndarray, fs: float, target_tp: float) -> np.ndarray:
    """Soft-knee peak ceiling — keeps transients clean instead of clipping."""
    tp = true_peak_db(y, fs)
    if tp > target_tp:
        # soft-knee: piecewise-linear compression of the top 6 dB
        knee = 10.0 ** ((target_tp - 6.0) / 20.0)
        ceil = 10.0 ** (target_tp / 20.0)
        a = np.abs(y)
        over = a > knee
        if over.any():
            comp = knee + (ceil - knee) * np.tanh((a[over] - knee) / (ceil - knee))
            y[over] = np.sign(y[over]) * comp
        hard = true_peak_db(y, fs)
        if hard > target_tp:
            y *= 10.0 ** ((target_tp - hard) / 20.0)
    return y
