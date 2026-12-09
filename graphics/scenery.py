#!/usr/bin/env python3
"""
scenery.py — reusable set pieces for the recreation.

The reference mixes four visual worlds:
  * abyssal underwater (dark teal water, god rays, bubbles)
  * the grey Pacific surface (misty hills, cold sea, a small research boat)
  * diagram / card graphics on near-black
  * documentary photo & footage frames (polaroid, film border)
These builders are shared by every shot so the world stays consistent.
"""
from __future__ import annotations

import math

import numpy as np

from vcanvas import Canvas, catmull
from palette import *

_ABYSS: dict = {}


# ------------------------------------------------------------------ underwater
def abyss(c: Canvas, t: float, depth=1.0, shafts=4, shaft_alpha=0.10, seed=0,
          surface=True, bottom=True):
    """Layered abyssal water: gradient planes, god rays, drifting marine snow."""
    shallow, deep = (26, 56, 62), (2, 3, 4)
    mid = (14, 34, 46)
    # The water column and the sea floor never change: build them once per
    # (size, depth) and restore the snapshot. Only the rays animate.
    key = (c.w, c.h, round(depth, 3), bottom, surface)
    bank = _ABYSS.setdefault(key, {})
    snap = bank.get("base")
    if snap is None:
        c.vgradient(0, int(c.h * 0.45), shallow, mid)
        c.vgradient(int(c.h * 0.45), c.h, mid, deep)
        if bottom:
            d = catmull([(-60, c.h * 0.995), (c.w * 0.3, c.h * 0.96),
                         (c.w * 0.62, c.h * 1.0), (c.w + 60, c.h * 0.97)], False, 6)
            c.poly(d + [(c.w + 60, c.h + 10), (-60, c.h + 10)], (3, 6, 8), 0.9)
        bank["base"] = c.snapshot()
    else:
        c.restore(snap)

    # god rays: soft wedges slanting from the surface
    if shafts:
        for i in range(shafts):
            x = (i * 1.7 + 0.35) % 1.0
            x0 = x * c.w
            drift = 26 * math.sin(t * 0.22 + i)
            w0, w1 = 26 + 12 * i, 150 + 60 * i
            top = -40
            bot = int(c.h * (0.85 + 0.05 * i))
            pts = [(x0 - w0 / 2 + drift, top), (x0 + w0 / 2 + drift, top),
                   (x0 + w1 / 2 + drift, bot), (x0 - w1 / 2 + drift, bot)]
            c.poly(pts, SHAFT, shaft_alpha * (0.7 + 0.3 * math.sin(t * 0.5 + i)))



def marine_snow(c: Canvas, t: float, n=46, seed=7, speed=9.0, alpha=0.5):
    rng = np.random.default_rng(seed)
    for i in range(n):
        x0 = rng.uniform(0, 1) * c.w
        y0 = rng.uniform(0, 1) * c.h
        sp = speed * rng.uniform(0.5, 1.4)
        y = (y0 + t * sp) % (c.h + 30) - 15
        x = x0 + 12 * math.sin(t * 0.35 + i)
        r = rng.uniform(0.8, 2.1)
        c.ellipse(x, y, r, r, (188, 212, 216), alpha * rng.uniform(0.25, 0.7))


def bubbles(c: Canvas, t: float, x0, y0, n=10, spread=40, rise=60, seed=2, alpha=0.55):
    rng = np.random.default_rng(seed)
    for i in range(n):
        ph = rng.uniform(0, 1)
        y = y0 - ((t * rise + ph * 200) % 240)
        x = x0 + rng.uniform(-spread, spread) + 7 * math.sin(t * 2.0 + i)
        r = rng.uniform(1.6, 4.2)
        c.ellipse(x, y, r, r, BUBBLE, alpha * rng.uniform(0.4, 0.9))


# ---------------------------------------------------------------- surface view
def surface(c: Canvas, t: float, horizon=0.52, mist=1.0, sun=None, sea_t=(0, 0, 0)):
    """Cold, misty Pacific: graded sky, layered forested hills, flat metal sea."""
    hz = int(c.h * horizon)
    c.vgradient(0, hz, SKY_TOP, SKY_HAZE, gamma=1.25)

    if sun is not None:
        c.radial(sun[0], sun[1], c.w * 0.55, (58, 40, 18), 0.55, power=2.0)
        c.radial(sun[0], sun[1], c.w * 0.18, (150, 96, 40), 0.5, power=2.4)

    # hills — three parallax layers, drifting very slowly
    layers = [(-0.10, HILL_FAR, 0.30, 46), (-0.03, HILL_MID, 0.16, 34), (0.05, HILL_NEAR, 0.06, 22)]
    for i, (ph, col, drift, amp) in enumerate(layers):
        ybase = hz + ph * c.h
        pts = []
        for k in range(9):
            u = k / 8
            x = -40 + u * (c.w + 80)
            y = ybase - amp * (0.55 + 0.45 * math.sin(u * 6.1 + i * 2.0 + t * 0.05))
            pts.append((x, y))
        poly = [(-40, hz + 10)] + catmull(pts, False, 6) + [(c.w + 40, hz + 10)]
        c.poly(poly, col)
        # treeline spikes on the nearest layer
        if i == 2:
            # 52 separate composites cost ~2 ms; batched into one mask it is
            # ~0.15 ms and pixel-identical.
            trees = []
            for k in range(52):
                u = k / 51
                x = -20 + u * (c.w + 40)
                y = ybase - 34 * (0.55 + 0.45 * math.sin(u * 6.1 + i * 2.0 + t * 0.05))
                trees.append([(x, y + 4), (x + 3, y - 7), (x + 6, y + 4)])
            c.polys(trees, (44, 58, 54))

    # horizontal mist band at the waterline
    c.vgradient(hz - int(22 * mist), hz + int(10 * mist), SKY_HAZE, (150, 168, 172), gamma=0.7)

    # the sea
    c.vgradient(hz, c.h, SEA_NEAR, SEA_DEEP, gamma=0.85)
    # a couple of calm highlight bands
    for i in range(3):
        yy = hz + 12 + i * 26
        c.hgradient(yy, yy + 2, (70, 116, 122), (58, 96, 104), 0, c.w, 1.0)


def waterline(c: Canvas, y, t, colour=(214, 236, 236), alpha=0.5, n=26):
    """The thin bright waterline that reads as 'surface' in every boat shot."""
    rng = np.random.default_rng(11)
    for i in range(n):
        x0 = i * (c.w / n) + rng.uniform(-6, 6)
        w = rng.uniform(20, 70)
        dy = 1.6 * math.sin(t * 1.4 + i * 0.9)
        c.line([(x0, y + dy), (x0 + w, y + dy + 1.2)], colour, 1.6, alpha)


def boat(c: Canvas, x, y, s, t, crew=True, wake=True, alpha=1.0, bob=1.0):
    """The small research boat: dark hull, three orange-vested researchers."""
    dy = math.sin(t * 1.1) * 2.0 * bob
    y += dy
    # hull
    hull = [(-52, -4), (48, -6), (54, 4), (44, 12), (-44, 12), (-54, 6)]
    c.poly([(x + px * s, y + py * s) for px, py in hull], BOAT_HULL, alpha)
    # shadowed underside
    c.poly([(x + px * s, y + py * s) for px, py in [(-50, 6), (50, 6), (44, 12), (-44, 12)]],
           BOAT_DARK, alpha)
    # gunwale highlight
    c.line([(x - 52 * s, y - 4 * s), (x + 48 * s, y - 6 * s)], BOAT_TRIM, max(1.2, 2.0 * s), alpha)
    # console / motor at the stern
    c.rect(x + 40 * s, y - 18 * s, x + 52 * s, y - 3 * s, BOAT_DARK, alpha)
    if crew:
        for i, ox in enumerate((-18, -4, 10)):
            cx = x + ox * s
            cy = y - 10 * s
            c.ellipse(cx, cy - 7 * s, 5.2 * s, 5.6 * s, HAIR, alpha)          # head
            c.poly([(cx - 6 * s, cy + 9 * s), (cx - 5 * s, cy - 1 * s),
                    (cx + 5 * s, cy - 1 * s), (cx + 6 * s, cy + 9 * s)], VEST, alpha)
    if wake:
        for i in range(4):
            c.line([(x - 56 * s - i * 9 * s, y + 8 * s + i * 1.5 * s),
                    (x - 30 * s - i * 6 * s, y + 9 * s + i * 1.2 * s)],
                   (176, 206, 208), max(1.0, 1.6 * s), 0.16 * alpha)


# ---------------------------------------------------------------------- props
def polaroid(c: Canvas, x, y, w, h, rot, content, t, caption="", alpha=1.0):
    """Instant-photo frame with a white border and a handwritten caption strip."""
    import math as _m
    cs, sn = _m.cos(rot), _m.sin(rot)

    def P(px, py):
        return (x + px * cs - py * sn, y + px * sn + py * cs)

    bw = w * 0.055
    frame = [P(-w / 2, -h / 2), P(w / 2, -h / 2), P(w / 2, h / 2), P(-w / 2, h / 2)]
    c.poly(frame, (247, 247, 242), alpha)
    # inner photo (slightly darker border inside)
    ix0, iy0, ix1, iy1 = P(-w / 2 + bw, -h / 2 + bw), None, None, None
    ip = [P(-w / 2 + bw, -h / 2 + bw), P(w / 2 - bw, -h / 2 + bw),
          P(w / 2 - bw, h / 2 - bw * 2.2), P(-w / 2 + bw, h / 2 - bw * 2.2)]
    c.poly(ip, (18, 26, 30), alpha)
    content(c, P, w - 2 * bw, (h - bw * 3.2))
    if caption:
        cx, cy = P(0, h / 2 - bw * 1.1)
        c.text(cx, cy, caption, max(9, int(h * 0.055)), (60, 62, 66), True, "mm", alpha)


def film_frame(c: Canvas, x0, y0, x1, y1, content, t, source="", alpha=1.0):
    """A documentary still: thin bright frame, dark surround, source attribution."""
    c.rect(x0 - 4, y0 - 4, x1 + 4, y1 + 4, FILM_FRAME, alpha)
    prev = getattr(c, "grain_box", None)
    c.grain_box = (x0, y0, x1, y1)      # stills grain only their own frame
    # A documentary still paints INSIDE its frame only. Without this the
    # painter's own full-width / full-height gradients repainted the picture
    # (visible as a black band swallowing the film frame in shot 4).
    c.push_clip((x0, y0, x1, y1))
    try:
        content(c, x0, y0, x1, y1)
    finally:
        c.pop_clip()
        c.grain_box = prev
    if source:
        c.text(x0 + 3, y1 + 15, source, 11, (150, 160, 160), False, "ls", 0.85 * alpha)


def tally(c: Canvas, x, y, s, n, colour=CARD_LINE, alpha=1.0, per_row=14, gap=None):
    """Tally marks — the reference counts documented cases in fives."""
    gap = gap or s * 1.05
    lw = max(2.0, s * 0.13)
    for i in range(n):
        row, k = divmod(i, per_row)
        gx = x + k * gap
        gy = y + row * s * 2.0
        if k % 5 == 4:
            # the diagonal that closes a group of five
            c.line([(gx - gap * 1.05, gy - s * 0.72), (gx + s * 0.10, gy + s * 0.72)],
                   colour, lw, alpha)
        else:
            c.line([(gx, gy - s * 0.62), (gx + s * 0.13, gy + s * 0.62)], colour, lw, alpha)


def sun_disc(c, x, y, r, inner=(238, 196, 138), outer=(214, 150, 96)):
    c.radial(x, y, r * 5.0, (44, 26, 12), 0.55, 2.2)
    c.radial(x, y, r * 2.0, (96, 58, 26), 0.45, 2.0)
    c.ellipse(x, y, r, r, outer)
    c.ellipse(x, y, r * 0.82, r * 0.82, inner)
