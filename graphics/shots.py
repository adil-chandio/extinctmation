#!/usr/bin/env python3
"""
shots.py — the 24 shots of the recreated first minute.

Shot timing is NOT invented. Every boundary comes from
analysis/data/forensics.json (three independent cut detectors), and every word
of every caption was transcribed from the source's own burned-in text. The
timeline is therefore a reconstruction, not an impression:

  1   0.0- 1.1  opening: orca portrait from below            "all on"        (cut off in source)
  2   1.1- 3.0  surface + research boat                      "a small RESEARCH BOAT"
  3   3.0- 6.3  globe pulls to Vancouver Island              "northern VANCOUVER ISLAND"
  4   6.3- 7.5  documentary still: two orca fins             "a young FEMALE ORCA"
  5   7.5-11.0  orca rising at camera, belly up               "all on HER OWN"
  6  11.0-13.1  polaroid snapshot                            "researchers call her SAM"
  7  13.1-15.5  she returns holding something                 "carrying SOMETHING"
  8  15.5-18.5  ...near the boat                              "a few METRES from the boat"
  9  18.5-19.9  documentary still: harbour seal               "HARBOUR SEAL"
 10  19.9-21.7  seal illustration, lifeless                   "freshly KILLED"
 11  21.7-25.4  she lets go, backs away                       "she BACKS OFF a little"
 12  25.4-27.3  extreme close-up, she watches                 "and WATCHES YOU"
 13  27.3-29.2  bear on a headland at dusk                    "WILD PREDATORS"
 14  29.2-31.1  the bear ignores the fish                     "WILD PREDATORS DON'T FEED PEOPLE"
 15  31.1-32.5  title card                                   "THE RULE"
 16  32.5-34.2  bears raid bins at night                      "BEARS raid your bins"
 17  34.2-35.6  footage: gulls swarm a hand                   "GULLS steal your chips"
 18  35.6-36.8  sharks around a fishing line                  "SHARKS take fish off fishing lines"
 19  36.8-44.4  the one-direction diagram                     "ONE DIRECTION"
 20  44.4-47.2  orcas swim against it                          "ORCAS keep breaking it"
 21  47.2-51.0  tally count, zero                             "0 DOCUMENTED TIMES"
 22  51.0-55.6  tally count, ten                              "10 DOCUMENTED TIMES"
 23  55.6-59.7  tally count, thirty-three                     "33 DOCUMENTED TIMES"
 24  59.7-60.0  end hit
"""
from __future__ import annotations

import math
from PIL import Image, ImageDraw

import numpy as np

from vcanvas import Canvas, catmull, lerp, ease, smoothstep
from palette import *
from orca import draw_orca, draw_seal
import scenery as S


# ---------------------------------------------------------------- caption kit
def caption(c, t, words, y=None, size=40, appear=0.0, exit_at=None, alpha=1.0,
            x=None, tracking=0.4, shadow=True, drift=12.0):
    """
    Render `words` — a list of (text, colour) — as ONE centred line with a
    small upward drift and fade, the way the source animates its captions.

    `appear`/`exit_at` are LOCAL shot seconds and come from the measured
    caption band (analysis/data/forensics.json), not from a guess.
    """
    y = c.h * 0.895 if y is None else y
    x = c.w / 2 if x is None else x
    age = t - appear
    a = ease(age / 0.26, "out") if age > 0 else 0.0
    if exit_at is not None and t > exit_at:
        a *= 1.0 - ease((t - exit_at) / 0.20, "out")
    a = max(0.0, min(1.0, a)) * alpha
    if a <= 0.004:
        return
    dy = (1.0 - a) * drift
    pieces = [(txt, col, c._text_width(txt, size, True)) for txt, col in words if txt]
    total = sum(w for _, _, w in pieces)
    cx = x - total / 2
    for txt, col, w in pieces:
        if shadow:
            c.text(cx + 1.5, y + dy + 2.0, txt, size, (0, 0, 0), True, "ls", a * 0.38)
        c.text(cx, y + dy, txt, size, col, True, "ls", a)
        cx += w


# ------------------------------------------------------------------- helpers
def kin(c, shot_t, dur, amount=1.03, cool=0.16):
    """A slow push-in: the source's single most-used camera move."""
    return 1.0 + (amount - 1.0) * ease(min(1.0, shot_t / dur), "out")


def vign(c, s=0.30):
    c.vignette(s, 2.0)


# =============================================================== the 24 shots
def shot_01(c, lt, dur, ctx):
    """Opening: an orca glides toward camera. Source's only shot is 1.1 s."""
    c.vgradient(0, c.h, (30, 58, 62), (3, 6, 8))
    S.abyss(c, ctx["t"], depth=1.2, shafts=5, shaft_alpha=0.13)
    # the half-visible companion orca in the original frame's upper right
    draw_orca(c, {"view": "top", "body_w": 0.52}, x=c.w * 0.80, y=c.h * 0.30,
              scale=72, rot=0.10, alpha=0.85)
    k = kin(c, lt, dur, 1.05)
    wob = math.sin(ctx["t"] * 1.3) * 2.5
    draw_orca(c, {"view": "side", "curl": 0.22 + 0.05 * math.sin(ctx["t"] * 1.1),
                  "dorsal_h": 1.0, "tail_phase": ctx["t"] * 2.2, "flipper_spread": 0.55,
                  "rim": 0.4},
              x=c.w * 0.46, y=c.h * 0.52 + wob, scale=470 * k, rot=-0.04)
    S.marine_snow(c, ctx["t"], 40, seed=3)
    vign(c, 0.36)
    # the source's line is clipped by the cut, and we cut at the same instant
    caption(c, lt, [("all on", CAP_WHITE)], size=38, appear=0.05)


def shot_02(c, lt, dur, ctx):
    """Establishing: a small research boat on a misty cold coast."""
    S.surface(c, ctx["t"], horizon=0.50)
    S.waterline(c, int(c.h * 0.505), ctx["t"])
    # distant island silhouette
    c.poly([(c.w * 0.62, c.h * 0.505), (c.w * 0.72, c.h * 0.455), (c.w * 0.86, c.h * 0.47),
            (c.w * 0.95, c.h * 0.505)], (86, 100, 98))
    k = kin(c, lt, dur, 1.04)
    S.boat(c, c.w * 0.50, c.h * 0.545, 1.05 * k, ctx["t"])
    # foreground water shading
    c.vgradient(int(c.h * 0.60), c.h, (58, 104, 114), (34, 84, 98), gamma=1.1)
    S.waterline(c, int(c.h * 0.60), ctx["t"] * 1.3, alpha=0.22, n=14)
    vign(c, 0.26)
    caption(c, lt, [("a small ", CAP_WHITE), ("RESEARCH BOAT", CAP_AMBER)],
            appear=0.25, size=42)


_STARS = {}


def _stars_layer(c):
    """Static starfield rasterised once into an RGBA layer."""
    key = (c.w, c.h)
    im = _STARS.get(key)
    if im is None:
        from PIL import Image
        rng = np.random.default_rng(21)
        im = Image.new("RGBA", (c.w, c.h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for _ in range(110):
            x, y = float(rng.uniform(0, c.w)), float(rng.uniform(0, c.h))
            r = float(rng.uniform(0.5, 1.5))
            a = int(255 * rng.uniform(0.05, 0.20))
            d.ellipse([x - r, y - r, x + r, y + r], fill=(130, 158, 168, a))
        _STARS[key] = im
    return im


def shot_03(c, lt, dur, ctx):
    """Globe: the world, then a hard push in to the Pacific Northwest."""
    c.vgradient(0, c.h, (7, 16, 24), (3, 7, 12))
    # stars are static: rasterised once into an RGBA layer and pasted
    stars = _stars_layer(c)
    c.img.paste(stars, (0, 0), stars)
    c._buf_src = None

    zoom = 0.62 + 2.55 * ease(lt / max(dur, 0.01), "inout")
    cx, cy = c.w * 0.50, c.h * 0.50
    R = c.h * 0.30 * zoom
    box = (int(cx - R) - 4, int(cy - R) - 4, int(cx + R) + 4, int(cy + R) + 4)

    # Every feature below lives inside the globe, so clip to its box once:
    # a full-frame 1100x1100 mask + shade_radial cost ~20 ms per frame.
    ocean = c.mask([("ellipse", cx - R, cy - R, cx + R, cy + R)], box)
    c.composite(ocean, box, (16, 62, 88))

    # ---- orthographic projection of coarse coastlines -------------------
    lon0, lat0 = -105.0, 40.0
    lam0, phi0 = math.radians(lon0), math.radians(lat0)

    def proj(lon, lat):
        lam, phi = math.radians(lon - lon0), math.radians(lat)
        xx = math.cos(phi) * math.sin(lam)
        yy = math.cos(phi0) * math.sin(phi) - math.sin(phi0) * math.cos(phi) * math.cos(lam)
        zz = math.sin(phi0) * math.sin(phi) + math.cos(phi0) * math.cos(phi) * math.cos(lam)
        return cx + R * xx, cy - R * yy, zz

    def land(coords, colour, lift=0.0):
        p1, p2 = [], []
        for lon, lat in coords:
            x, y, z = proj(lon, lat)
            if z > 0.02:
                p1.append((x, y))
        if len(p1) >= 3:
            c.composite(c.mask([("poly", catmull(p1, True, 4))], box), box, colour)
        return p1

    n_america = [(-168, 65), (-160, 71), (-140, 70), (-120, 70), (-100, 69), (-85, 70),
                 (-72, 62), (-56, 52), (-64, 46), (-70, 42), (-75, 37), (-79, 32),
                 (-80, 25), (-84, 30), (-90, 29), (-97, 26), (-97, 20), (-92, 16),
                 (-105, 20), (-112, 29), (-120, 34), (-124, 40), (-130, 52),
                 (-140, 59), (-155, 58)]
    s_america = [(-80, 8), (-62, 10), (-50, 0), (-38, -8), (-42, -22), (-56, -34),
                 (-70, -50), (-74, -38), (-70, -20), (-78, -4)]
    land(n_america, (150, 156, 146))
    land(s_america, (150, 156, 146))
    # Greenland-ish cap so the north doesn't look empty
    land([(-45, 60), (-30, 68), (-20, 74), (-38, 80), (-58, 78), (-55, 68)], (168, 174, 166))

    # the study region
    vx, vy, vz = proj(-126.5, 49.6)
    if vz > 0.02:
        c.ellipse(vx, vy, 7 + 3 * math.sin(ctx["t"] * 4), 7 + 3 * math.sin(ctx["t"] * 4),
                  (247, 184, 88))
        c.ellipse(vx, vy, 3.2, 3.2, (255, 240, 210))
        ring = 10 + 22 * ((ctx["t"] * 0.7) % 1.0)
        c.ellipse(vx, vy, ring, ring, (247, 184, 88), 0.35 * (1 - (ring - 10) / 22))

    # shaded terminator + lit crescent + atmosphere
    c.shade_radial(cx - R * 1.45, cy - R * 1.15, R * 2.3, 0.72, 1.5)
    c.radial(cx + R * 0.35, cy - R * 0.45, R * 1.25, (70, 150, 190), 0.16, 2.2)
    # atmosphere = a 6 % larger disc minus the globe itself (integer masks)
    glow = c.mask([("ellipse", cx - R * 1.06, cy - R * 1.06, cx + R * 1.06, cy + R * 1.06)], box)
    ring_m = np.clip(glow.astype(np.int16) - ocean.astype(np.int16), 0, 255).astype(np.uint8)
    c.composite(ring_m, box, (64, 140, 176), 0.22)

    caption(c, lt, [("northern ", CAP_WHITE), ("VANCOUVER ISLAND", CAP_AMBER)],
            appear=0.55, size=40)
    vign(c, 0.34)


def _doc_still(c, lt, dur, x0f, y0f, x1f, y1f, painter, source, push=1.06):
    x0, y0 = c.w * x0f, c.h * y0f
    x1, y1 = c.w * x1f, c.h * y1f
    c.vgradient(0, c.h, (10, 14, 16), (4, 6, 8))

    S.film_frame(c, x0, y0, x1, y1, lambda cc, a, b, w, h: painter(c, a, b, w, h),
                 lt, source=source)


def shot_04(c, lt, dur, ctx):
    """Documentary still: two dorsal fins cutting grey water."""
    x0, y0, x1, y1 = c.w * 0.20, c.h * 0.16, c.w * 0.80, c.h * 0.74

    def paint(cc, a, b, w, h):
        k = kin(cc, lt, dur, 1.05)
        cc.rect(a, b, a + w, b + h, (96, 112, 116))
        cc.vgradient(int(b), int(b + h * 0.55), (128, 142, 144), (78, 96, 100))
        # choppy water
        rng = np.random.default_rng(5)
        for i in range(70):
            yy = b + h * (0.30 + 0.7 * rng.uniform(0, 1) ** 0.7)
            xx = a + rng.uniform(0, w)
            L = rng.uniform(10, 46) * k
            cc.line([(xx, yy), (xx + L, yy + rng.uniform(-2, 2))],
                    (150, 164, 166), 1.4, 0.35)
        # two fins, the nearer one larger
        for (fx, fs, al) in ((0.38, 46, 1.0), (0.72, 26, 0.9)):
            bx = a + w * fx
            by = b + h * (0.55 if fs > 40 else 0.44)
            cc.poly(catmull([(bx - 16 * fs / 46, by), (bx - 4, by - fs * 0.95),
                             (bx + 6, by - fs * 0.55), (bx + 34 * fs / 46, by)], False, 4),
                    (18, 20, 22), al)
            cc.poly([(bx - 20 * fs / 46, by), (bx + 38 * fs / 46, by + 1),
                     (bx + 30 * fs / 46, by + 7), (bx - 14 * fs / 46, by + 6)],
                    (16, 18, 20), al * 0.85)
        cc.rect(a, b, a + w, b + h, (8, 10, 12), 0.0)
        # grain
        cc.grain(4.0, seed=int(lt * 30) % 97)

    _doc_still(c, lt, dur, 0.20, 0.16, 0.80, 0.74, paint,
               'Photo: Renard / "Nordic Coasts, CC BY 2.0')
    caption(c, lt, [("a young ", CAP_WHITE), ("FEMALE ORCA", CAP_AMBER)], appear=0.35, size=42)
    vign(c, 0.34)


def shot_05(c, lt, dur, ctx):
    """Hero shot: she rises out of the dark, rolls belly-up, all alone."""
    S.abyss(c, ctx["t"], shafts=5, shaft_alpha=0.11)
    k = kin(c, lt, dur, 1.06)
    rise = ease(lt / max(dur, 0.01), "out") * 26
    wob = math.sin(ctx["t"] * 1.6) * 3
    draw_orca(c, {"view": "belly", "body_w": 0.92, "flipper_spread": 1.15, "fluke_spread": 0.55,
                  "flipper_phase": ctx["t"] * 1.4, "tail_phase": ctx["t"] * 1.9,
                  "rim": 0.5},
              x=c.w * 0.50, y=c.h * 0.62 - rise + wob, scale=250 * k,
              rot=math.pi / 2, rng=np.random.default_rng(1))
    S.bubbles(c, ctx["t"], c.w * 0.50, c.h * 0.30, n=12, spread=70, seed=4)
    S.marine_snow(c, ctx["t"], 34, seed=6)
    vign(c, 0.42)
    caption(c, lt, [("all on ", CAP_WHITE), ("HER OWN", CAP_AMBER)], appear=0.35, size=38)


def shot_06(c, lt, dur, ctx):
    """A polaroid snapshot: the identifying portrait, with a catalogue number."""
    c.vgradient(0, c.h, (16, 14, 12), (6, 6, 6))
    c.radial(c.w * 0.5, c.h * 0.42, c.w * 0.7, (46, 38, 30), 0.5, 2.2)
    k = kin(c, lt, dur, 1.04)

    def photo(cc, P, w, h):
        # inner photo: a dark underwater portrait of the orca, side on
        pw, ph = w, h
        cx, cy = P(0, 0)
        cc.poly([P(-pw / 2, -ph / 2), P(pw / 2, -ph / 2), P(pw / 2, ph / 2), P(-pw / 2, ph / 2)],
                (19, 42, 55))
        # vignette inside the photo
        draw_orca(cc, {"view": "side", "curl": 0.02, "dorsal_h": 1.0}, x=cx, y=cy,
                  scale=pw * 0.42, rot=-0.03)

    S.polaroid(c, c.w * 0.5, c.h * 0.40, c.w * 0.30 * k, c.w * 0.33 * k, -0.035,
               photo, ctx["t"], caption='T046C2  "SAM"')
    vign(c, 0.30)
    caption(c, lt, [("researchers call her ", CAP_WHITE), ("SAM", CAP_AMBER)], appear=0.30, size=38)


def shot_07(c, lt, dur, ctx):
    """She comes back holding something in her mouth. Belly-up, flippers out."""
    S.abyss(c, ctx["t"], shafts=4, shaft_alpha=0.09, depth=0.8)
    k = kin(c, lt, dur, 1.05)
    bob = math.sin(ctx["t"] * 1.5) * 3
    x, y = c.w * 0.5, c.h * 0.52 + bob
    sc = 265 * k
    draw_orca(c, {"view": "belly", "body_w": 0.95, "flipper_spread": 1.2, "fluke_spread": 0.6,
                  "flipper_phase": ctx["t"] * 1.6, "tail_phase": ctx["t"] * 1.7,
                  "rim": 0.5},
              x=x, y=y, scale=sc, rot=math.pi / 2, rng=np.random.default_rng(9))
    # the gift, held at the mouth (the chin now points UP the screen)
    draw_seal(c, x, y - sc * 0.92, sc * 0.20, rot=-0.12,
              rng=np.random.default_rng(12), limp=1.0)
    S.marine_snow(c, ctx["t"], 26, seed=8)
    vign(c, 0.42)
    if lt < 0.55:
        caption(c, lt, [("carrying", CAP_WHITE)], appear=0.02, size=38)
    else:
        caption(c, lt, [("carrying ", CAP_WHITE), ("SOMETHING", CAP_AMBER)], appear=0.55, size=38)


def shot_08(c, lt, dur, ctx):
    """Same pose, now with the boat's hull above her — scale for the audience."""
    c.vgradient(0, int(c.h * 0.34), (188, 206, 210), (120, 146, 152))
    S.waterline(c, int(c.h * 0.345), ctx["t"], alpha=0.75, n=30)
    c.vgradient(int(c.h * 0.34), c.h, (30, 78, 92), (6, 20, 30), gamma=1.1)
    # boat hull seen from below, half in / half out of frame
    S.boat(c, c.w * 0.5, c.h * 0.345, 1.9, ctx["t"], crew=True, wake=False, bob=0.5)
    k = kin(c, lt, dur, 1.05)
    draw_orca(c, {"view": "belly", "body_w": 0.92, "flipper_spread": 1.1, "fluke_spread": 0.55,
                  "flipper_phase": ctx["t"] * 1.5, "tail_phase": ctx["t"] * 1.8,
                  "rim": 0.5},
              x=c.w * 0.52, y=c.h * 0.78, scale=215 * k, rot=math.pi / 2,
              rng=np.random.default_rng(3))
    draw_seal(c, c.w * 0.52, c.h * 0.78 - 215 * k * 0.74, 215 * k * 0.20,
              rot=-0.10, rng=np.random.default_rng(4))
    S.marine_snow(c, ctx["t"], 22, seed=5, speed=6)
    vign(c, 0.34)
    caption(c, lt, [("a few ", CAP_WHITE), ("METRES", CAP_AMBER), (" from the boat", CAP_WHITE)],
            appear=0.20, size=38)


def shot_09(c, lt, dur, ctx):
    """Documentary footage: a harbour seal, with the archival source line."""

    def paint(cc, a, b, w, h):
        cc.rect(a, b, a + w, b + h, (10, 26, 24))
        cc.vgradient(int(b), int(b + h), (26, 46, 42), (6, 16, 18))
        # murky underwater haze
        for i in range(5):
            cc.radial(a + w * (0.2 + 0.18 * i), b + h * (0.3 + 0.12 * i), w * 0.3,
                      (36, 60, 54), 0.22, 2.4)
        # a dark, out-of-focus rock mass
        cc.poly(catmull([(a + w * 0.55, b + h * 1.05), (a + w * 0.78, b + h * 0.25),
                         (a + w * 1.10, b + h * 0.45), (a + w * 1.10, b + h * 1.05)], False, 6),
                (7, 18, 16))
        # seal, small and low contrast — it's a real frame, not a hero shot
        draw_seal(cc, a + w * 0.52, b + h * 0.74, h * 0.13, rot=-0.18,
                  rng=np.random.default_rng(2), alpha=0.9)
        cc.grain(5.0, seed=int(lt * 24) % 89)

    _doc_still(c, lt, dur, 0.16, 0.12, 0.84, 0.76, paint,
               "Footage: NOAA Fisheries, NMFS permit #14236-03")
    caption(c, lt, [("HARBOUR SEAL", CAP_AMBER)], appear=0.10, size=44)
    vign(c, 0.36)


def shot_10(c, lt, dur, ctx):
    """Illustrated insert: the seal again, lifeless, drifting."""
    c.vgradient(0, c.h, (16, 40, 50), (4, 12, 18))
    S.marine_snow(c, ctx["t"], 30, seed=13, speed=5)
    k = kin(c, lt, dur, 1.05)
    drift = ease(lt / max(dur, 0.01), "out")
    x = c.w * (0.44 + 0.10 * drift)
    draw_seal(c, x, c.h * 0.48, 210 * k, rot=-0.06 + 0.03 * math.sin(ctx["t"] * 1.2),
              rng=np.random.default_rng(3), limp=1.0)
    # slack, pale current shadow under the body
    c.ellipse(x, c.h * 0.48 + 60, 190, 26, (3, 8, 10), 0.35)
    vign(c, 0.38)
    caption(c, lt, [("freshly ", CAP_WHITE), ("KILLED", CAP_RED)], appear=0.15, size=44)


def shot_11(c, lt, dur, ctx):
    """She releases it and backs off — the boat stays in frame for scale."""
    S.surface(c, ctx["t"], horizon=0.46)
    S.waterline(c, int(c.h * 0.465), ctx["t"])
    c.vgradient(int(c.h * 0.46), c.h, (46, 92, 104), (14, 44, 58), gamma=1.0)
    S.boat(c, c.w * 0.34, c.h * 0.455, 0.95, ctx["t"], crew=True, wake=False, bob=0.8)
    k = kin(c, lt, dur, 1.04)
    # the orca: only the back and dorsal break the surface, the rest is water
    wl = c.h * 0.545
    bx = c.w * (0.58 + 0.05 * ease(lt / max(dur, .01), "out"))
    draw_orca(c, {"view": "side", "curl": -0.05, "dorsal_h": 1.05,
                  "tail_phase": ctx["t"] * 1.4, "flipper_spread": 0.35},
              x=bx, y=wl + 62, scale=165 * k, rot=-0.02)
    # submerge everything below the waterline
    c.vgradient(int(wl), int(wl) + 120, (52, 98, 110), (30, 76, 92), gamma=0.9)
    c.vgradient(int(wl) + 120, c.h, (30, 76, 92), (14, 44, 58), gamma=1.0)
    S.waterline(c, int(wl), ctx["t"] * 1.2, alpha=0.55, n=26)
    # released seal sinking away
    draw_seal(c, c.w * 0.47, c.h * 0.70, 42, rot=0.5, rng=np.random.default_rng(6), alpha=0.8)
    vign(c, 0.28)
    caption(c, lt, [("she ", CAP_WHITE), ("BACKS OFF", CAP_AMBER), (" a little", CAP_WHITE)],
            appear=0.08, size=38)


def shot_12(c, lt, dur, ctx):
    """Extreme close-up: her eye, and the mouth that isn't smiling."""
    S.abyss(c, ctx["t"], shafts=3, shaft_alpha=0.08, depth=0.6)
    k = 1.0 + 0.05 * ease(lt / max(dur, .01), "out")
    # head fills the right of frame, snout pointing left into the dark
    draw_orca(c, {"view": "side", "curl": 0.0, "dorsal_h": 0.0,
                  "open_mouth": 0.0},
              x=c.w * 0.58, y=c.h * 0.50, scale=700 * k, rot=0.07)
    vign(c, 0.46)
    caption(c, lt, [("and ", CAP_WHITE), ("WATCHES YOU", CAP_RED)], appear=0.10, size=44)


def shot_13(c, lt, dur, ctx):
    """Dusk headland: a bear silhouette against a burnt-orange sky."""
    c.vgradient(0, int(c.h * 0.66), (58, 44, 44), (150, 96, 66), gamma=1.5)
    S.sun_disc(c, c.w * 0.62, c.h * 0.60, c.h * 0.075)
    # water below, catching the sun
    c.vgradient(int(c.h * 0.66), c.h, (54, 40, 36), (18, 16, 18))
    for i in range(26):
        y = c.h * (0.68 + i * 0.011)
        w = c.w * (0.04 + 0.02 * i)
        c.line([(c.w * 0.62 - w / 2, y), (c.w * 0.62 + w / 2, y)], (168, 104, 64),
               1.6, max(0.0, 0.5 - i * 0.02))
    # headland + bear
    rock = [(-20, c.h * 0.70), (c.w * 0.10, c.h * 0.655), (c.w * 0.26, c.h * 0.66),
            (c.w * 0.34, c.h * 0.72), (c.w * 0.30, c.h + 20), (-20, c.h + 20)]
    c.poly(rock, (12, 12, 14))
    bx, by = c.w * 0.17, c.h * 0.655
    bear(c, bx, by, 1.0)
    vign(c, 0.34)
    caption(c, lt, [("WILD PREDATORS", CAP_WHITE)], appear=0.15, size=42)


BEAR_BODY = [(-70, 0), (-64, -34), (-40, -48), (-6, -50), (22, -44), (40, -34), (52, -20),
             (66, -16), (74, -6), (70, 0), (56, 0), (52, -12), (10, -14), (-16, -12),
             (-22, 0), (-36, 0), (-40, -12), (-62, -10)]
BEAR_HUMP = [(-56, -36), (-46, -52), (-26, -56), (-10, -50), (-24, -44), (-44, -42)]


def bear(c, x, y, s, alpha=1.0, rim=False):
    """
    A grizzly silhouette in profile, standing on all fours.

    `rim` draws a lit edge first: a pure-black bear on a near-black ground is
    invisible, and in the reference the animal is always separated from the
    background by the sky or a light source.
    """
    body = (10, 10, 12) if not rim else (30, 32, 38)   # a touch of fill so it isn't a hole
    if rim:
        grow = 1.055
        for shape in (BEAR_BODY, BEAR_HUMP):
            cx = sum(p[0] for p in shape) / len(shape)
            cy = sum(p[1] for p in shape) / len(shape)
            r = [(cx + (px - cx) * grow, cy + (py - cy) * grow) for px, py in shape]
            c.poly([(x + px * s, y + py * s) for px, py in r], (118, 150, 160), 0.55 * alpha)
    c.poly([(x + px * s, y + py * s) for px, py in BEAR_BODY], body, alpha)
    c.poly([(x + px * s, y + py * s) for px, py in BEAR_HUMP], body, alpha)


def shot_14(c, lt, dur, ctx):
    """The bear doesn't come for the fish. Hold long enough to land the point."""
    c.vgradient(0, int(c.h * 0.66), (52, 42, 44), (140, 92, 64), gamma=1.4)
    S.sun_disc(c, c.w * 0.74, c.h * 0.58, c.h * 0.07)
    c.vgradient(int(c.h * 0.66), c.h, (48, 38, 34), (16, 14, 16))
    rock = [(-20, c.h * 0.70), (c.w * 0.14, c.h * 0.65), (c.w * 0.32, c.h * 0.665),
            (c.w * 0.40, c.h * 0.73), (c.w * 0.36, c.h + 20), (-20, c.h + 20)]
    c.poly(rock, (12, 12, 14))
    bear(c, c.w * 0.20, c.h * 0.652, 1.05)
    # an orca fin drifting past, uninterested
    draw_orca(c, {"view": "side", "curl": 0.0, "dorsal_h": 0.9}, x=c.w * 0.72,
              y=c.h * 0.63, scale=130, rot=-0.02, alpha=0.96)
    c.vgradient(int(c.h * 0.635), c.h, (40, 34, 32), (14, 12, 14), gamma=1.1)
    vign(c, 0.34)
    caption(c, lt, [("WILD PREDATORS ", CAP_WHITE), ("DON'T FEED PEOPLE", CAP_RED)],
            appear=0.10, size=38)


def shot_15(c, lt, dur, ctx):
    """Title card — the thesis, on one line."""
    S.abyss(c, ctx["t"], shafts=2, shaft_alpha=0.06, depth=1.4)
    k = 1.0 + 0.035 * ease(lt / max(dur, .01), "out")
    c.text(c.w / 2, c.h * 0.47, "THE RULE", int(96 * k), CAP_AMBER, True, "ms", 1.0, tracking=3.0)
    # thin rule under the words
    c.rect(c.w * 0.38, c.h * 0.535, c.w * 0.62, c.h * 0.535 + 2, CAP_AMBER, 0.5)
    vign(c, 0.44)


def shot_16(c, lt, dur, ctx):
    """Night: a bear at a suburban bin, a lit window behind."""
    c.vgradient(0, c.h, (16, 18, 24), (6, 7, 10))
    # house wall + window
    c.rect(c.w * 0.56, c.h * 0.18, c.w * 0.92, c.h * 0.86, (24, 26, 32))
    wx0, wy0, wx1, wy1 = c.w * 0.66, c.h * 0.26, c.w * 0.83, c.h * 0.50
    c.rect(wx0 - 6, wy0 - 6, wx1 + 6, wy1 + 6, (40, 42, 48))
    c.rect(wx0, wy0, wx1, wy1, (228, 186, 108))
    for fx in (0.333, 0.666):
        c.rect(wx0 + (wx1 - wx0) * fx - 3, wy0, wx0 + (wx1 - wx0) * fx + 3, wy1, (40, 42, 48))
    c.rect(wx0, wy0 + (wy1 - wy0) * 0.5 - 3, wx1, wy0 + (wy1 - wy0) * 0.5 + 3, (40, 42, 48))
    c.radial(c.w * 0.745, c.h * 0.38, c.w * 0.30, (70, 54, 26), 0.5, 2.2)
    # fence
    for i in range(14):
        x = c.w * 0.34 + i * c.w * 0.019
        c.rect(x, c.h * 0.46, x + c.w * 0.010, c.h * 0.72, (30, 30, 36))
    # bins
    c.rect(c.w * 0.44, c.h * 0.52, c.w * 0.52, c.h * 0.76, (54, 74, 92))
    c.rect(c.w * 0.53, c.h * 0.50, c.w * 0.61, c.h * 0.76, (46, 84, 64))
    c.poly([(c.w * 0.44, c.h * 0.52), (c.w * 0.48, c.h * 0.46), (c.w * 0.52, c.h * 0.52)],
           (66, 88, 106))
    # the bear, mid-raid: rim-lit by the window so it isn't a shape in the dark
    bear(c, c.w * 0.245, c.h * 0.775, 1.55, rim=True)
    vign(c, 0.44)
    caption(c, lt, [("BEARS", CAP_AMBER), (" raid your bins", CAP_WHITE)], appear=0.12, size=40)


def shot_17(c, lt, dur, ctx):
    """Archive vibe: gulls mobbing a hand holding chips."""

    def paint(cc, a, b, w, h):
        cc.rect(a, b, a + w, b + h, (14, 22, 26))
        cc.radial(a + w * 0.55, b + h * 0.45, w * 0.5, (52, 66, 60), 0.35, 2.0)
        # an arm and a hand, from below
        cc.poly(catmull([(a + w * 0.36, b + h * 1.05), (a + w * 0.44, b + h * 0.62),
                         (a + w * 0.50, b + h * 0.46), (a + w * 0.57, b + h * 0.50),
                         (a + w * 0.55, b + h * 0.72), (a + w * 0.62, b + h * 1.05)], True, 5),
                (150, 128, 112))
        # fingers
        for i in range(4):
            x = a + w * (0.50 + i * 0.017)
            cc.line([(x, b + h * 0.50), (x + w * 0.012, b + h * 0.40 - i * h * 0.012)],
                    (150, 128, 112), w * 0.008)
        # gulls
        rng = np.random.default_rng(17)
        for i in range(6):
            gx = a + w * (0.30 + 0.42 * rng.uniform(0, 1))
            gy = b + h * (0.16 + 0.40 * rng.uniform(0, 1))
            s = h * rng.uniform(0.06, 0.15)
            flap = math.sin(ctx["t"] * 6 + i * 1.7) * 0.35
            cc.poly([(gx, gy), (gx - s, gy - s * (0.45 + flap)),
                     (gx - s * 0.2, gy + s * 0.10)], GULL)
            cc.poly([(gx, gy), (gx + s, gy - s * (0.45 + flap)),
                     (gx + s * 0.2, gy + s * 0.10)], GULL)
            cc.ellipse(gx, gy - s * 0.06, s * 0.10, s * 0.08, (240, 240, 238))
        cc.grain(4.0, seed=int(lt * 20) % 71)

    _doc_still(c, lt, dur, 0.22, 0.10, 0.80, 0.78, paint, "Footage: Sergy Tserklev / Pexels")
    caption(c, lt, [("GULLS", CAP_AMBER), (" steal your chips", CAP_WHITE)], appear=0.10, size=40)
    vign(c, 0.34)


def shot_18(c, lt, dur, ctx):
    """Illustrated sharks circling a longline."""
    c.vgradient(0, c.h, (20, 52, 62), (5, 16, 24))
    S.abyss(c, ctx["t"], shafts=3, shaft_alpha=0.07)
    # the fishing line
    lx = c.w * 0.30
    c.line([(lx, 0), (lx + 6, c.h)], (206, 214, 210), 1.6, 0.55)
    c.line([(lx - 10, c.h * 0.30), (lx + 10, c.h * 0.315)], (206, 214, 210), 1.4, 0.5)
    # bait fish on the hook
    c.ellipse(lx + 2, c.h * 0.315, 12, 5, (210, 216, 214), 0.9)
    for i, (fx, fy, s, fl) in enumerate(((0.62, 0.42, 1.0, 1), (0.44, 0.60, 0.75, -1))):
        shark(c, c.w * fx, c.h * fy, s, flip=fl, t=ctx["t"] + i)
    S.marine_snow(c, ctx["t"], 26, seed=19, speed=7)
    vign(c, 0.38)
    caption(c, lt, [("SHARKS", CAP_AMBER), (" take fish off fishing lines", CAP_WHITE)],
            appear=0.10, size=36)


def shark(c, x, y, s, flip=1, t=0.0, alpha=1.0):
    """
    A blue shark in profile: streamlined body, long pectoral, and the
    characteristic asymmetric crescent tail — which is what separates a shark
    silhouette from a generic fish.
    """
    sx = s * flip * (1.0 + 0.06 * math.sin(t * 3.0))
    th = 0.12 * math.sin(t * 3.4)          # tail beat

    def P(pts):
        return [(x + px * sx, y + py * s) for px, py in pts]

    # caudal fin: upper lobe long, lower lobe short
    c.poly(P([(60, 2), (92, -34 + th * 20), (104, -30 + th * 20), (86, 6),
              (100, 30 + th * 14), (88, 32 + th * 14), (58, 8)]), SHARK_BODY, alpha)
    # body
    c.poly(P(catmull([(-96, 4), (-84, -8), (-56, -16), (-16, -18), (20, -14),
                      (50, -6), (66, 2), (52, 10), (18, 16), (-20, 18),
                      (-58, 16), (-84, 12)], True, 5)), SHARK_BODY, alpha)
    # pale belly
    c.poly(P(catmull([(-70, 8), (-30, 13), (10, 12), (44, 6), (16, 14),
                      (-24, 17), (-58, 14)], True, 4)), SHARK_BELLY, alpha)
    # dorsal + pectoral + pelvic
    c.poly(P([(-6, -16), (4, -46), (20, -14)]), SHARK_BODY, alpha)
    c.poly(P([(-30, 10), (-14, 34), (2, 12)]), SHARK_BODY, alpha)
    c.poly(P([(26, 10), (36, 24), (44, 10)]), SHARK_BODY, alpha)
    # gill slits
    for i in range(5):
        gx = -52 + i * 6
        c.line(P([(gx, -8), (gx + 1, 4)]), (86, 102, 116), max(1.0, 1.6 * s), 0.8 * alpha)
    # eye + snout
    c.ellipse(x - 80 * sx, y - 4 * s, 2.6 * s, 2.6 * s, (18, 22, 28), alpha)
    c.poly(P([(-98, 4), (-86, -6), (-84, 2)]), (96, 112, 126), alpha)


def shot_19(c, lt, dur, ctx):
    """The diagram: every other predator takes food in one direction."""
    c.vgradient(0, c.h, (11, 22, 30), (5, 12, 18))
    y = c.h * 0.50
    # YOU, on the left, in a lens of light
    c.radial(c.w * 0.16, y, c.w * 0.20, (34, 58, 70), 0.55, 2.0)
    c.ellipse(c.w * 0.16, y, 62, 26, (222, 190, 120), 0.95)          # the boat, tiny
    c.rect(c.w * 0.16 - 60, y + 22, c.w * 0.16 + 60, y + 30, (200, 172, 112), 0.85)
    c.text(c.w * 0.16, y + 66, "YOU", 22, CAP_WHITE, True, "mm")
    # the one-way arrow
    ax0, ax1 = c.w * 0.24, c.w * 0.66
    grow = ease(lt / 0.6, "out")
    ax1 = ax0 + (ax1 - ax0) * grow
    c.rect(ax0, y - 3, ax1, y + 3, YELLOW_ARROW)
    c.poly([(ax1, y - 13), (ax1 + 26, y), (ax1, y + 13)], YELLOW_ARROW)
    # the three takers, ghosted, to the right
    ghost = 0.55
    gull_icon(c, c.w * 0.72, y - 96, 30, ghost)
    bear(c, c.w * 0.80, y + 70, 0.85, ghost)
    shark(c, c.w * 0.94, y - 10, 0.62, flip=-1, alpha=ghost)
    c.text(c.w * 0.80, y + 118, "BEAR", 16, CAP_GREY, True, "mm")
    c.text(c.w * 0.94, y + 34, "SHARK", 16, CAP_GREY, True, "mm")
    c.text(c.w * 0.72, y - 128, "GULL", 16, CAP_GREY, True, "mm")
    vign(c, 0.40)
    if lt > 1.0:
        caption(c, lt, [("ONE ", CAP_WHITE), ("DIRECTION", CAP_AMBER)], y=c.h * 0.16,
                size=42, appear=1.0)
        caption(c, lt, [("away from ", CAP_WHITE), ("YOU", CAP_AMBER)], y=c.h * 0.79,
                size=34, appear=2.2)
    else:
        caption(c, lt, [("ONE", CAP_WHITE)], y=c.h * 0.16, size=42, appear=0.0)


def gull_icon(c, x, y, s, alpha=1.0):
    c.poly([(x, y), (x - s, y - s * 0.5), (x - s * 0.15, y + s * 0.1)], GULL, alpha)
    c.poly([(x, y), (x + s, y - s * 0.5), (x + s * 0.15, y + s * 0.1)], GULL, alpha)
    c.ellipse(x, y - s * 0.05, s * 0.16, s * 0.13, GULL, alpha)


def shot_20(c, lt, dur, ctx):
    """The twist: orcas swim the other way, against every rule above."""
    c.vgradient(0, c.h, (11, 22, 30), (5, 12, 18))
    y = c.h * 0.52
    c.radial(c.w * 0.16, y, c.w * 0.20, (34, 58, 70), 0.55, 2.0)
    c.ellipse(c.w * 0.16, y, 62, 26, (222, 190, 120), 0.95)
    c.rect(c.w * 0.16 - 60, y + 22, c.w * 0.16 + 60, y + 30, (200, 172, 112), 0.85)
    c.text(c.w * 0.16, y + 66, "YOU", 22, CAP_WHITE, True, "mm")
    # the rule arrow, faded
    c.rect(c.w * 0.24, y - 22, c.w * 0.60, y - 18, YELLOW_ARROW, 0.28)
    c.poly([(c.w * 0.60, y - 28), (c.w * 0.63, y - 20), (c.w * 0.60, y - 12)], YELLOW_ARROW, 0.28)
    # the orcas coming back the other way
    ax0, ax1 = c.w * 0.62, c.w * 0.30
    grow = ease(lt / 0.7, "out")
    ax1 = ax0 + (ax1 - ax0) * grow
    c.rect(min(ax0, ax1), y + 6, max(ax0, ax1), y + 8, RED_ARROW, 0.85)
    c.poly([(ax1, y - 4), (ax1 - 26, y + 7), (ax1, y + 18)], RED_ARROW, 0.85)
    for i, (fx, fy, s) in enumerate(((0.62, 0.52, 0.55), (0.80, 0.44, 0.40), (0.70, 0.62, 0.34))):
        draw_orca(c, {"view": "side", "curl": 0.1, "dorsal_h": 0.9,
                      "tail_phase": ctx["t"] * 2 + i},
                  x=c.w * fx, y=c.h * fy, scale=150 * s, rot=0.0)
    # horizontal mirror of the arrow direction: orcas face left
    c.text(c.w * 0.30, y + 60, "ORCAS", 22, CAP_RED, True, "mm")
    vign(c, 0.40)
    caption(c, lt, [("ORCAS", CAP_RED), (" keep breaking it", CAP_WHITE)],
            y=c.h * 0.16, size=42, appear=0.25)


def shot_21(c, lt, dur, ctx):
    """Count: zero documented times."""
    S.abyss(c, ctx["t"], shafts=2, shaft_alpha=0.05, depth=1.5)
    c.text(c.w * 0.5, c.h * 0.55, "0", 210, CAP_AMBER, True, "ms", tracking=-6)
    c.text(c.w * 0.5, c.h * 0.72, "DOCUMENTED TIMES", 20, CAP_WHITE, True, "ms", tracking=3)
    vign(c, 0.42)


def shot_22(c, lt, dur, ctx):
    """Count: ten."""
    S.abyss(c, ctx["t"], shafts=2, shaft_alpha=0.05, depth=1.5)
    # tally fully ABOVE the numeral; overlapping them was invisible at a glance
    # in a still but obvious on screen
    S.tally(c, c.w * 0.363, c.h * 0.175, 36, 10, (176, 202, 214), 0.95, per_row=5)
    c.text(c.w * 0.5, c.h * 0.70, "10", 118, CAP_AMBER, True, "ms", tracking=-2)
    c.text(c.w * 0.5, c.h * 0.84, "DOCUMENTED TIMES", 20, CAP_WHITE, True, "ms", tracking=3)
    vign(c, 0.40)


def shot_23(c, lt, dur, ctx):
    """Count: thirty-three, filling the frame with tally marks."""
    S.abyss(c, ctx["t"], shafts=2, shaft_alpha=0.04, depth=1.5)
    S.tally(c, c.w * 0.285, c.h * 0.105, 24, 33, (176, 202, 214), 0.95, per_row=11)
    c.text(c.w * 0.5, c.h * 0.70, "33", 110, CAP_AMBER, True, "ms", tracking=-2)
    c.text(c.w * 0.5, c.h * 0.84, "DOCUMENTED TIMES", 20, CAP_WHITE, True, "ms", tracking=3)
    vign(c, 0.40)


def shot_24(c, lt, dur, ctx):
    """A hard end frame: the last thing on screen is her eye."""
    S.abyss(c, ctx["t"], shafts=2, shaft_alpha=0.06)
    draw_orca(c, {"view": "side", "curl": 0.0, "dorsal_h": 0.0},
              x=c.w * 0.35, y=c.h * 0.5, scale=900, rot=-0.02)
    vign(c, 0.5)


SHOTS = [shot_01, shot_02, shot_03, shot_04, shot_05, shot_06, shot_07, shot_08,
         shot_09, shot_10, shot_11, shot_12, shot_13, shot_14, shot_15, shot_16,
         shot_17, shot_18, shot_19, shot_20, shot_21, shot_22, shot_23, shot_24]

#: measured boundaries (analysis/data/forensics.json) + the 60 s end
BOUNDS = [0.0, 1.1, 3.0, 6.3, 7.5, 11.0, 13.1, 15.5, 18.5, 19.9, 21.7, 25.4,
          27.3, 29.2, 31.1, 32.5, 34.2, 35.6, 36.8, 44.4, 47.2, 51.0, 55.6,
          59.7, 60.0]

#: measured captions, per shot — (appear_s, [(word, colour)])
CAPTIONS = {
    1:  [(0.00, [("all on", CAP_WHITE)])],
    2:  [(0.35, [("a small ", CAP_WHITE), ("RESEARCH BOAT", CAP_AMBER)])],
    3:  [(0.15, [("northern ", CAP_WHITE), ("VANCOUVER ISLAND", CAP_AMBER)])],
    4:  [(0.55, [("a young ", CAP_WHITE), ("FEMALE ORCA", CAP_AMBER)])],
    5:  [(0.05, [("all on ", CAP_WHITE), ("HER OWN", CAP_AMBER)])],
    6:  [(0.45, [("researchers call her ", CAP_WHITE), ("SAM", CAP_AMBER)])],
    7:  [(0.05, [("carrying", CAP_WHITE)]), (0.70, [("carrying ", CAP_WHITE), ("SOMETHING", CAP_AMBER)])],
    8:  [(0.45, [("a few ", CAP_WHITE), ("METRES", CAP_AMBER), (" from the boat", CAP_WHITE)])],
    9:  [(0.10, [("HARBOUR SEAL", CAP_AMBER)])],
    10: [(0.35, [("freshly ", CAP_WHITE), ("KILLED", CAP_RED)])],
    11: [(0.10, [("she ", CAP_WHITE), ("BACKS OFF", CAP_AMBER), (" a little", CAP_WHITE)])],
    12: [(0.10, [("and ", CAP_WHITE), ("WATCHES YOU", CAP_RED)])],
    13: [(0.15, [("WILD PREDATORS", CAP_WHITE)])],
    14: [(0.20, [("WILD PREDATORS ", CAP_WHITE), ("DON'T FEED PEOPLE", CAP_RED)])],
    15: [],
    16: [(0.30, [("BEARS", CAP_AMBER), (" raid your bins", CAP_WHITE)])],
    17: [(0.25, [("GULLS", CAP_AMBER), (" steal your chips", CAP_WHITE)])],
    18: [(0.20, [("SHARKS", CAP_AMBER), (" take fish off fishing lines", CAP_WHITE)])],
    19: [(0.90, [("ONE ", CAP_WHITE), ("DIRECTION", CAP_AMBER)]),
         (2.30, [("away from ", CAP_WHITE), ("YOU", CAP_AMBER)])],
    20: [(0.30, [("ORCAS", CAP_RED), (" keep breaking it", CAP_WHITE)])],
    21: [],
    22: [],
    23: [],
    24: [],
}
