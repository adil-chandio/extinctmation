#!/usr/bin/env python3
"""
orca.py — an ARTICULATED, procedurally-drawn orca.

The reference animates real cartoon anatomy rather than a single silhouette:
an orca from BELOW (pectoral flippers spread wide, white chin, spotted white
belly), from the SIDE (white chin band, eye patch, grey saddle, tall dorsal,
two-lobe flukes) and from ABOVE. So this module draws from a *pose*:

    draw_orca(c, {"view":"side", "curl":0.05, "dorsal_h":0.55}, x, y, scale, rot)

Two mechanics make it look right:
  * every marking is CLIPPED to the body mask, so a pattern can never spill
    outside the silhouette when the spine bends
  * every fin is its own bezier with its own phase, so the fins can be animated
    independently of the body (that's what sells "swimming" vs "sliding")

Local model space is x in [-1, 1], y in [-0.5, 0.5], with the snout at -1 and
the fluke tips at +1.3; `scale` converts to pixels, so the same rig serves a
40 px background orca and a 900 px hero close-up.
"""
from __future__ import annotations

import math

import numpy as np

from vcanvas import Canvas, catmull
from palette import ORCA_BLACK, ORCA_WHITE, ORCA_GREY, SEAL_BODY, SEAL_SPOT


def _bez(p0, p1, p2, p3, n=10):
    P = np.asarray([p0, p1, p2, p3], dtype=float)
    t = np.linspace(0, 1, n)[:, None]
    return list(map(tuple, ((1 - t) ** 3 * P[0] + 3 * (1 - t) ** 2 * t * P[1]
                            + 3 * (1 - t) * t ** 2 * P[2] + t ** 3 * P[3])))


def blade(spine, widths, n=8):
    """
    A swept blade: a spine curve widened by a half-width profile.

    Fins are NOT two coincident beziers — that produces a spike. Offsetting the
    spine along its normal by a varying width produces a real paddle/propeller
    shape with a broad middle and a pointed tip, which is what an orca's
    pectoral flipper, dorsal and flukes actually look like.
    """
    pts = catmull(spine, False, n)
    m = len(pts)
    if len(widths) != m:
        t = np.linspace(0, 1, len(widths))
        tt = np.linspace(0, 1, m)
        widths = np.interp(tt, t, widths)
    left, right = [], []
    for i, (x, y) in enumerate(pts):
        i0, i1 = max(0, i - 1), min(m - 1, i + 1)
        dx, dy = pts[i1][0] - pts[i0][0], pts[i1][1] - pts[i0][1]
        L = math.hypot(dx, dy) or 1e-6
        nx, ny = -dy / L, dx / L
        w = widths[i]
        left.append((x + nx * w, y + ny * w))
        right.append((x - nx * w, y - ny * w))
    return left + right[::-1]


class Xf:
    """Local model space -> canvas space."""

    def __init__(self, x, y, scale, rot=0.0, sx=1.0, sy=1.0):
        self.x, self.y, self.s = x, y, float(scale)
        self.sx, self.sy = sx, sy
        self.c, self.sn = math.cos(rot), math.sin(rot)

    def __call__(self, pts):
        out = []
        for px, py in pts:
            qx, qy = px * self.sx, py * self.sy
            rx = qx * self.c - qy * self.sn
            ry = qx * self.sn + qy * self.c
            out.append((self.x + rx * self.s, self.y + ry * self.s))
        return out

    def bbox(self, pts, pad=4):
        P = self(pts)
        xs = [p[0] for p in P]; ys = [p[1] for p in P]
        return (int(min(xs)) - pad, int(min(ys)) - pad, int(max(xs)) + pad + 1, int(max(ys)) + pad + 1)


# ------------------------------------------------------------------ outlines
def _side_body(pose) -> list[tuple[float, float]]:
    """
    Side profile built from a spine + a per-station half-thickness.

    Stations run snout -> tail stock. The thickness profile peaks just behind
    the head (the animal's deepest point) and narrows to a thin caudal peduncle,
    which is what separates an orca from a fish shape.
    """
    curl = pose.get("curl", 0.0)
    hgt = pose.get("body_h", 1.0)
    stations = [(-0.94, 0.075), (-0.88, 0.155), (-0.78, 0.235), (-0.62, 0.285),
                (-0.40, 0.305), (-0.16, 0.295), (0.08, 0.255), (0.28, 0.190),
                (0.44, 0.112), (0.55, 0.055)]
    top, bot = [], []
    for i, (x, th) in enumerate(stations):
        u = i / (len(stations) - 1)
        bend = math.sin(u * math.pi) * curl * 0.16
        top.append((x, bend - th * hgt))
        bot.append((x, bend + th * hgt * 1.02))
    return catmull(top, False, 4) + catmull(bot[::-1], False, 4)


def _belly_body(pose) -> list[tuple[float, float]]:
    """Underside/topside outline: a tapered oval, widest at the shoulders."""
    w = pose.get("body_w", 1.0)
    wob = 0.05 * math.sin(pose.get("tail_phase", 0.0))
    pts = [(-0.92, 0.00), (-0.82, -0.20 * w), (-0.58, -0.40 * w), (-0.24, -0.50 * w),
           (0.12, -0.48 * w), (0.40, -0.34 * w), (0.58, -0.14 * w),
           (0.66, 0.00 + wob),
           (0.58, 0.13 * w), (0.38, 0.32 * w), (0.10, 0.45 * w),
           (-0.26, 0.47 * w), (-0.60, 0.37 * w), (-0.84, 0.18 * w)]
    return catmull(pts, True, 6)


# --------------------------------------------------------------------- fins
def _dorsal(c, xf, pose, clip=None):
    """Tall, triangular, swept slightly back — a male's signature fin."""
    hgt = pose.get("dorsal_h", 1.0)
    lean = pose.get("dorsal_lean", 0.0)
    spine = [(-0.05, -0.14),
             (0.00, -0.14 - 0.20 * hgt),
             (0.05 + 0.03 * lean, -0.14 - 0.38 * hgt),
             (0.11 + 0.06 * lean, -0.14 - 0.52 * hgt)]
    widths = [0.115, 0.088, 0.048, 0.004]
    c.poly(xf(blade(spine, widths, n=9)), ORCA_BLACK)


def _flukes(c, xf, pose, alpha=1.0):
    """
    Tail flukes. In the belly/top view they are drawn as two lobes swept BACK
    in a shallow V, in the pale underside colour — viewed from below a real
    orca's flukes show white, and a dark wide wedge simply reads as an artifact.
    """
    spread = pose.get("fluke_spread", 1.0)
    ph = pose.get("tail_phase", 0.0)
    # Seen head-on from below, the flukes are edge-on and hidden behind the
    # body — drawing them produces a white plank sticking out sideways, so
    # they are simply not drawn in that view.
    if pose.get("view") == "belly":
        return
    col = ORCA_BLACK
    w = [0.052, 0.105, 0.070, 0.004]
    for sgn in (-1, 1):
        spine = [(0.53, 0.0),
                 (0.66, sgn * 0.12 * spread),
                 (0.80, sgn * 0.24 * spread + ph * 0.03),
                 (0.90, sgn * 0.30 * spread + ph * 0.05)]
        c.poly(xf(blade(spine, w, n=8)), col, alpha)


def _flippers(c, xf, pose, alpha=1.0):
    spread = pose.get("flipper_spread", 0.6)
    ph = pose.get("flipper_phase", 0.0)
    side = pose.get("view", "side")
    for sgn in (-1, 1):
        if side == "side":
            # short paddle, swept back along the flank, mostly hidden by the body
            # swept back along the flank, BELOW the chin band: placing it under
            # the head puts it on top of the white chin and reads as a mouth
            # just BEHIND the head (x > 0.0). Anywhere under the head lands on
            # the white chin band and reads as a mouth, not a fin.
            spine = [(0.08, sgn * 0.175),
                     (0.18, sgn * (0.215 + 0.06 * spread)),
                     (0.27, sgn * (0.250 + 0.12 * spread))]
            widths = [0.038, 0.030, 0.003]
        else:
            # belly/top: two big paddles spread wide — this is the pose that
            # makes the "gift" frames read, so they are deliberately generous
            spine = [(-0.16, sgn * 0.24),
                     (-0.28, sgn * (0.40 + 0.26 * spread)),
                     (-0.40 - 0.02 * math.sin(ph), sgn * (0.48 + 0.44 * spread))]
            widths = [0.085, 0.115, 0.004]
        c.poly(xf(blade(spine, widths, n=7)), ORCA_BLACK, alpha)


# ------------------------------------------------------------------ markings
def _markings_side(c, xf, body_pts, box):
    """White chin band, eye patch, grey saddle — all clipped to the body."""
    clip = c.mask([("poly", xf(body_pts))], box)

    # the white chin band: a STRAIGHT upper edge with a curved lower edge.
    # Earlier versions built this from two curved edges, and wherever the two
    # curves crossed the fill self-intersected into a black wedge — which read
    # as a grin. One straight edge cannot cross anything.
    lower = catmull([(-0.885, 0.085), (-0.78, 0.175), (-0.60, 0.245), (-0.40, 0.275),
                     (-0.20, 0.280), (-0.02, 0.250)], False, 6)
    # the top edge tapers into the tail of the band, so the patch ends in a
    # point rather than a vertical wall
    band = [(-0.885, 0.030), (-0.10, 0.150)] + lower[::-1]
    c.shape([("poly", xf(band))], ORCA_WHITE, box=box, clip=clip)

    # eye patch — the single most identifiable orca marking
    ex, ey = -0.295, -0.080
    # an ELLIPSE, not a hand-looped polygon: the patch is an oval in the source,
    # and a closed Catmull through six unevenly spaced points self-intersects
    cx, cy = xf([(ex, ey)])[0]
    c.shape([("ellipse", cx - 0.098 * xf.s, cy - 0.030 * xf.s,
              cx + 0.098 * xf.s, cy + 0.030 * xf.s)], ORCA_WHITE, box=box, clip=clip)

    # pupil
    px_, py_ = xf([(ex + 0.020, ey + 0.002)])[0]
    c.ellipse(px_, py_, 0.013 * xf.s, 0.012 * xf.s, ORCA_BLACK)

    # grey saddle behind the fin
    sad = catmull([(0.15, -0.14), (0.22, -0.23), (0.32, -0.19), (0.31, -0.09),
                   (0.22, -0.06)], True, 5)
    c.shape([("poly", xf(sad))], ORCA_GREY, 0.85, box=box, clip=clip)


def _markings_belly(c, xf, body_pts, box, rng=None, scale=None):
    clip = c.mask([("poly", xf(body_pts))], box)
    # white chin: a broad U under the jaw, narrower than the body so a black
    # flank stays visible on both sides (a full-width blob reads as a cartoon egg)
    chin = catmull([(-0.97, 0.00), (-0.92, -0.13), (-0.80, -0.20), (-0.64, -0.19),
                    (-0.54, -0.10), (-0.52, 0.04), (-0.63, 0.15), (-0.78, 0.16),
                    (-0.92, 0.10)], True, 6)
    c.shape([("poly", xf(chin))], ORCA_WHITE, box=box, clip=clip)
    # pale belly continuing back, a touch greyer than the chin
    belly = catmull([(-0.38, -0.10), (-0.16, -0.16), (0.06, -0.16), (0.22, -0.10),
                     (0.28, 0.00), (0.20, 0.11), (0.0, 0.13), (-0.20, 0.12),
                     (-0.36, 0.02)], True, 6)
    c.shape([("poly", xf(belly))], (206, 206, 200), box=box, clip=clip)
    # spotting on the white — visible in the source at close range
    if rng is not None and (scale or xf.s) > 150:
        pts = []
        for i in range(20):
            px = -0.22 + rng.uniform(0, 0.56)
            py = rng.uniform(-0.18, 0.14)
            pts.append(("ellipse", px, py, px, py))
        r = (scale or xf.s)
        for i, (_, px, py, _, _) in enumerate(pts):
            c.ellipse(*xf([(px, py)])[0], max(0.9, 0.011 * r), max(0.7, 0.008 * r),
                      (168, 170, 166), 0.5)
    # genital slit + navel: tiny details that make it read as anatomy
    c.line(xf([(0.16, 0.30), (0.24, 0.30)]), ORCA_BLACK, max(1.2, 0.006 * xf.s), 0.7)


# --------------------------------------------------------------------- main
def draw_orca(c: Canvas, pose=None, x=None, y=None, scale=1.0, rot=0.0,
              sx=1.0, sy=1.0, rng=None, alpha=1.0, detail=None):
    pose = dict({"view": "side", "body_h": 1.0, "body_w": 1.0, "curl": 0.0,
                 "dorsal_h": 0.55, "dorsal_lean": 0.0, "flipper_spread": 0.6,
                 "flipper_phase": 0.0, "tail_phase": 0.0, "fluke_spread": 1.0,
                 "open_mouth": 0.0, "rim": 0.0}, **(pose or {}))
    xf = Xf(c.w / 2 if x is None else x, c.h / 2 if y is None else y,
            scale, rot, sx, sy)
    view = pose["view"]
    body_pts = _side_body(pose) if view == "side" else _belly_body(pose)
    box = xf.bbox(body_pts, pad=6)

    _flukes(c, xf, pose, alpha)
    if view == "side":
        _dorsal(c, xf, pose)

    # rim light: an expanded copy of the outline, drawn UNDER the body, so a thin
    # lit edge separates an almost-black animal from almost-black water. Without
    # this the orca reads as a hole in the frame.
    rim = pose.get("rim", 0.0)
    if rim > 0:
        cx0 = sum(p[0] for p in body_pts) / len(body_pts)
        cy0 = sum(p[1] for p in body_pts) / len(body_pts)
        grow = 1.028
        rim_pts = [(cx0 + (p[0] - cx0) * grow, cy0 + (p[1] - cy0) * grow) for p in body_pts]
        c.shape([("poly", xf(rim_pts))], pose.get("rim_colour", (86, 132, 146)),
                rim * 0.7, box=(box[0] - 8, box[1] - 8, box[2] + 8, box[3] + 8))

    c.shape([("poly", xf(body_pts))], ORCA_BLACK, alpha)

    if scale >= 34:          # below this the markings are sub-pixel noise
        if view == "side":
            _markings_side(c, xf, body_pts, box)
        else:
            _markings_belly(c, xf, body_pts, box, rng, scale)

    _flippers(c, xf, pose, alpha)

    if pose.get("open_mouth", 0) > 0.01:
        m = pose["open_mouth"]
        jaw = [(-0.985, 0.02), (-0.92, 0.06 + 0.05 * m), (-0.86, 0.14 + 0.09 * m),
               (-0.96, 0.13)]
        c.shape([("poly", xf(jaw))], ORCA_WHITE, 0.85, box=box,
                clip=c.mask([("poly", xf(body_pts))], box))
    return box


# ---------------------------------------------------------------------- seal
def draw_seal(c: Canvas, x, y, scale=1.0, rot=0.0, alpha=1.0, rng=None, limp=1.0):
    """A grey seal (the gift). `limp` bows the body for the 'carried' look."""
    xf = Xf(x, y, scale, rot)
    b = 0.09 * limp
    body = catmull([(-0.95, 0.00), (-0.80, -0.09), (-0.50, -0.15 + b * 0.4),
                    (-0.10, -0.16), (0.30, -0.14 - b * 0.4), (0.62, -0.09),
                    (0.88, -0.02), (1.00, 0.02), (0.86, 0.07), (0.60, 0.13),
                    (0.28, 0.15 - b * 0.3), (-0.12, 0.16), (-0.52, 0.13 + b * 0.5),
                    (-0.82, 0.08)], True, 6)
    box = xf.bbox(body, pad=4)
    c.poly(xf(body), SEAL_BODY, alpha)
    # muzzle
    c.poly(xf(catmull([(-1.00, -0.02), (-0.94, -0.07), (-0.86, -0.06), (-0.84, 0.0),
                       (-0.90, 0.04), (-0.99, 0.03)], True, 5)), SEAL_BODY, alpha)
    if rng is not None:
        for i in range(30):
            px = -0.78 + rng.uniform(0, 1.6)
            py = rng.uniform(-0.12, 0.12)
            c.ellipse(*xf([(px, py)])[0], 0.013 * scale, 0.009 * scale, SEAL_SPOT, 0.5 * alpha)
    # fore flipper
    c.poly(xf(catmull([(-0.34, 0.12), (-0.24, 0.26), (-0.08, 0.27), (-0.10, 0.14)], True, 4)),
           (148, 154, 152), alpha)
    # whiskers
    for i in range(3):
        c.line(xf([(-0.94, 0.005 + i * 0.010), (-1.05, 0.015 + i * 0.020)]),
               (224, 228, 226), max(1.0, 0.9 * scale / 100), alpha)
