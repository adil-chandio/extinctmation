#!/usr/bin/env python3
"""
vcanvas.py — a small, dependency-light 2D VECTOR rasteriser (PIL + numpy + scipy).

Why this exists
---------------
The reference video is flat 2D vector animation. The honest way to reproduce
that is to *draw vector shapes and animate them*, not to hand-place sprites.
PIL's ImageDraw has no polygon antialiasing, so this module rasterises every
shape at SS× and box-downsamples — which yields real coverage antialiasing —
and composites only inside each shape's bounding box so a moving flipper costs
a few milliseconds instead of a full frame.

Everything is float32 RGB in memory; frames are converted to uint8 once per
save/pipe.

Coordinate system: y grows DOWN (screen space), x grows right. All drawing
helpers take plain float coordinates in output pixels.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFont

F32 = np.float32


def _rgba(c) -> np.ndarray:
    c = np.asarray(c, dtype=F32).reshape(-1)
    if c.size == 3:
        c = np.append(c, 1.0)
    return c[:4]


class Canvas:
    """A float32 RGB raster with antialiased vector drawing primitives."""

    def __init__(self, w: int, h: int, bg=(0, 0, 0), ss: int = 2):
        self.w, self.h, self.ss = int(w), int(h), int(ss)
        self.buf = np.empty((self.h, self.w, 3), dtype=F32)
        self.buf[...] = np.asarray(bg, dtype=F32)[:3]
        self._font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}

    # ------------------------------------------------------------------ masks
    def mask(self, shapes, box, ss: int | None = None) -> np.ndarray:
        """
        Rasterise a batch of shapes into an antialiased coverage mask.

        `shapes` is a list of ("poly", pts) | ("ellipse", x0,y0,x1,y1) |
        ("rect", x0,y0,x1,y1) | ("line", pts, width)
        `box` = (x0,y0,x1,y1) integer pixel bounds — the mask covers only this.
        """
        ss = ss or self.ss
        x0, y0, x1, y1 = box
        bw, bh = int(x1 - x0), int(y1 - y0)
        if bw <= 0 or bh <= 0:
            return np.zeros((max(bh, 0), max(bw, 0)), dtype=F32)
        im = Image.new("L", (bw * ss, bh * ss), 0)
        d = ImageDraw.Draw(im)
        ox, oy = -x0 * ss, -y0 * ss
        for s in shapes:
            kind = s[0]
            if kind == "poly":
                pts = [(px * ss + ox, py * ss + oy) for px, py in s[1]]
                if len(pts) >= 3:
                    d.polygon(pts, fill=255)
            elif kind == "ellipse":
                a, b, c, e = s[1], s[2], s[3], s[4]
                d.ellipse([a * ss + ox, b * ss + oy, c * ss + ox, e * ss + oy], fill=255)
            elif kind == "rect":
                a, b, c, e = s[1], s[2], s[3], s[4]
                d.rectangle([a * ss + ox, b * ss + oy, c * ss + ox, e * ss + oy], fill=255)
            elif kind == "line":
                pts = [(px * ss + ox, py * ss + oy) for px, py in s[1]]
                if len(pts) >= 2:
                    d.line(pts, fill=255, width=max(1, int(round(s[2] * ss))),
                           joint="curve")
        if ss != 1:
            im = im.resize((bw, bh), Image.BOX)
        return np.asarray(im, dtype=F32) * (1.0 / 255.0)

    @staticmethod
    def _bbox_of(shapes, pad: int = 2):
        xs, ys = [], []
        for s in shapes:
            if s[0] in ("poly", "line"):
                for px, py in s[1]:
                    xs.append(px); ys.append(py)
                if s[0] == "line":
                    pad = max(pad, int(s[2]) + 1)
            else:
                xs += [s[1], s[3]]; ys += [s[2], s[4]]
        if not xs:
            return None
        return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)

    # ---------------------------------------------------------------- compose
    def composite(self, mask: np.ndarray, box, colour, alpha: float = 1.0,
                  clip: np.ndarray | None = None) -> None:
        """src-over one colour through `mask` inside `box`, clipped to canvas.

        `clip` is an optional same-sized mask (e.g. the animal's body) so that
        patterns can never spill outside the silhouette — the bug you get when
        you place a marking by hand and the outline shifts.
        """
        x0, y0, x1, y1 = box
        cx0, cy0 = max(0, int(x0)), max(0, int(y0))
        cx1, cy1 = min(self.w, int(x1)), min(self.h, int(y1))
        if cx1 <= cx0 or cy1 <= cy0:
            return
        m = mask[int(cy0 - y0):int(cy1 - y0), int(cx0 - x0):int(cx1 - x0)]
        if clip is not None:
            m = m * clip[int(cy0 - y0):int(cy1 - y0), int(cx0 - x0):int(cx1 - x0)]
        rgba = _rgba(colour)
        a = m * (rgba[3] * alpha)
        if a.max() <= 0:
            return
        dst = self.buf[cy0:cy1, cx0:cx1]
        a3 = a[..., None]
        dst *= (1.0 - a3)
        dst += a3 * rgba[:3]
        self.buf[cy0:cy1, cx0:cx1] = dst

    # ------------------------------------------------------------- primitives
    def shape(self, shapes, colour, alpha: float = 1.0, box=None, clip=None) -> None:
        if box is None:
            box = self._bbox_of(shapes) if clip is None else None
            if box is None and clip is not None:
                box = (-1, -1, self.w + 1, self.h + 1) if clip is not Ellipsis else None
        if box is None:
            return
        box = (int(np.floor(box[0])), int(np.floor(box[1])),
               int(np.ceil(box[2])), int(np.ceil(box[3])))
        self.composite(self.mask(shapes, box), box, colour, alpha, clip)

    def poly(self, pts, colour, alpha: float = 1.0) -> None:
        self.shape([("poly", pts)], colour, alpha)

    def ellipse(self, cx, cy, rx, ry, colour, alpha: float = 1.0) -> None:
        self.shape([("ellipse", cx - rx, cy - ry, cx + rx, cy + ry)], colour, alpha)

    def rect(self, x0, y0, x1, y1, colour, alpha: float = 1.0) -> None:
        self.shape([("rect", x0, y0, x1, y1)], colour, alpha)

    def line(self, pts, colour, width=2.0, alpha: float = 1.0) -> None:
        self.shape([("line", pts, width)], colour, alpha)

    # ---------------------------------------------------------------- effects
    def vgradient(self, y0, y1, c0, c1, x0=None, x1=None, gamma: float = 1.0) -> None:
        """Vertical gradient fill — the backbone of every sky and water plane."""
        x0 = 0 if x0 is None else int(x0)
        x1 = self.w if x1 is None else int(x1)
        y0, y1 = int(max(0, y0)), int(min(self.h, y1))
        if y1 <= y0:
            return
        t = np.linspace(0.0, 1.0, y1 - y0, dtype=F32) ** gamma
        a, b = np.asarray(c0, F32)[:3], np.asarray(c1, F32)[:3]
        ramp = a[None, :] * (1.0 - t[:, None]) + b[None, :] * t[:, None]
        self.buf[y0:y1, x0:x1] = ramp[:, None, :]

    def hgradient(self, y0, y1, c_lo, c_hi, x0, x1, gamma=1.0):
        t = np.linspace(0, 1, int(x1 - x0), dtype=F32) ** gamma
        a, b = np.asarray(c_lo, F32)[:3], np.asarray(c_hi, F32)[:3]
        ramp = a[None, :] * (1 - t[:, None]) + b[None, :] * t[:, None]
        self.buf[int(y0):int(y1), int(x0):int(x1)] = ramp[None, :, :]

    def radial(self, cx, cy, r, colour, strength=1.0, power=2.2) -> None:
        """Soft radial glow, added in-light (screen-ish)."""
        x0, y0 = max(0, int(cx - r)), max(0, int(cy - r))
        x1, y1 = min(self.w, int(cx + r)), min(self.h, int(cy + r))
        if x1 <= x0 or y1 <= y0:
            return
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(F32)
        d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / max(r, 1e-3)
        f = np.clip(1.0 - d, 0.0, 1.0) ** power * strength
        dst = self.buf[y0:y1, x0:x1]
        self.buf[y0:y1, x0:x1] = np.clip(dst + f[..., None] * np.asarray(colour, F32)[:3], 0, 255)

    def shade_radial(self, cx, cy, r, strength=0.6, power=1.8) -> None:
        """Darken outward from (cx,cy) — used for terminator/shadow shading."""
        x0, y0 = max(0, int(cx - r)), max(0, int(cy - r))
        x1, y1 = min(self.w, int(cx + r)), min(self.h, int(cy + r))
        if x1 <= x0 or y1 <= y0:
            return
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(F32)
        d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / max(r, 1e-3)
        f = 1.0 - strength * np.clip(1.0 - d, 0.0, 1.0) ** power
        self.buf[y0:y1, x0:x1] *= np.clip(f, 0, 1)[..., None]

    def vignette(self, strength=0.45, power=2.0) -> None:
        yy, xx = np.mgrid[0:self.h, 0:self.w].astype(F32)
        nx = (xx / self.w - 0.5) * 2
        ny = (yy / self.h - 0.5) * 2
        r = np.sqrt(nx ** 2 + ny ** 2) / 1.4142
        f = 1.0 - strength * (r ** power)
        self.buf *= np.clip(f, 0, 1)[..., None]

    def grain(self, amount=3.0, seed=0) -> None:
        rng = np.random.default_rng(seed)
        self.buf += rng.normal(0, amount, (self.h, self.w, 1)).astype(F32)

    # ------------------------------------------------------------------- text
    def font(self, size: int, bold=True, path: str | None = None):
        key = (path or ("b" if bold else "r"), int(size))
        if key in self._font_cache:
            return self._font_cache[key]
        candidates = [path] if path else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
        f = None
        for c in candidates:
            if c:
                try:
                    f = ImageFont.truetype(c, int(size))
                    break
                except Exception:
                    continue
        if f is None:
            f = ImageFont.load_default()
        self._font_cache[key] = f
        return f

    def _text_width(self, s: str, size: int, bold=True) -> float:
        """Advance width of `s` in output pixels (cached text measurement)."""
        key = ("w", size, bold, s)
        cache = getattr(self, "_wcache", None)
        if cache is None:
            cache = self._wcache = {}
        if key in cache:
            return cache[key]
        f = self.font(size, bold)
        w = ImageDraw.Draw(Image.new("L", (1, 1))).textlength(s, font=f)
        cache[key] = float(w)
        return float(w)

    def text(self, x, y, s: str, size=28, colour=(255, 255, 255), bold=True,
             anchor="ls", alpha=1.0, tracking=0.0, path=None) -> tuple[float, float]:
        """
        Draw text at supersampled resolution then downsample for AA.
        anchor: PIL anchor "ls" (left baseline), "ms" (centred baseline),
                "mm" (centred middle), "lm", "rm" …
        Returns (width, height) of the drawn text.
        """
        ss = self.ss
        f = self.font(size * ss, bold, path)
        tmp = Image.new("L", (1, 1))
        d = ImageDraw.Draw(tmp)
        if tracking:
            widths = [d.textlength(ch, font=f) for ch in s]
            total = sum(widths) + tracking * ss * (len(s) - 1)
            bbox = (0, -size * ss, total + size * ss, size * ss * 2)
        else:
            bbox = d.textbbox((0, 0), s, font=f, anchor=anchor)
            total = bbox[2] - bbox[0]
        pad = int(size * ss * 0.6) + 4
        W = int(total) + 2 * pad
        H = int(bbox[3] - bbox[1]) + 2 * pad
        im = Image.new("L", (max(W, 1), max(H, 1)), 0)
        dd = ImageDraw.Draw(im)
        if tracking:
            cx = pad - bbox[0]
            for ch in s:
                dd.text((cx, pad - bbox[1]), ch, font=f, fill=255, anchor="ls")
                cx += dd.textlength(ch, font=f) + tracking * ss
            tw, th = total / ss, H / ss
        else:
            dd.text((pad - bbox[0], pad - bbox[1]), s, font=f, fill=255, anchor=anchor)
            tw, th = (bbox[2] - bbox[0]) / ss, (bbox[3] - bbox[1]) / ss
        im = im.resize((max(1, im.width // ss), max(1, im.height // ss)), Image.BOX)
        m = np.asarray(im, dtype=F32) * (1.0 / 255.0)

        # translate so that (x,y) lands on the same anchor point in output space
        ax = {"l": 0.0, "m": 0.5, "r": 1.0}.get(anchor[0], 0.0)
        ay = 1.0 if anchor.endswith("s") else (0.5 if anchor.endswith("m") else 0.0)
        ox = x - (pad / ss) - (bbox[0] / ss) - (bbox[2] - bbox[0]) / ss * ax
        oy = y - (pad / ss) - (bbox[1] / ss) - (bbox[3] - bbox[1]) / ss * ay
        box = (int(round(ox)), int(round(oy)), int(round(ox)) + m.shape[1],
               int(round(oy)) + m.shape[0])
        self.composite(m, box, colour, alpha)
        return tw, th

    # ------------------------------------------------------------------ output
    def to_uint8(self) -> np.ndarray:
        return np.clip(self.buf, 0, 255).astype(np.uint8)

    def image(self) -> Image.Image:
        return Image.fromarray(self.to_uint8())

    def save(self, path: str) -> None:
        self.image().save(path)


# --------------------------------------------------------------------- helpers
def lerp(a, b, t):
    return a + (b - a) * t


def clamp01(t):
    return min(1.0, max(0.0, t))


def ease(t: float, kind="inout") -> float:
    t = clamp01(t)
    if kind == "inout":
        return t * t * (3 - 2 * t)
    if kind == "out":
        return 1 - (1 - t) ** 3
    if kind == "in":
        return t ** 3
    if kind == "hold":
        return 0.0 if t < 1 else 1.0
    return t


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / max(e1 - e0, 1e-9), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def shape_bbox(polys, pad=3):
    xs, ys = [], []
    for p in polys:
        for x, y in p:
            xs.append(x); ys.append(y)
    if not xs:
        return (0, 0, 1, 1)
    return (int(min(xs)) - pad, int(min(ys)) - pad, int(max(xs)) + pad + 1, int(max(ys)) + pad + 1)


def catmull(pts, closed=False, n=8):
    """Smooth a control polygon into a dense polyline (Catmull-Rom)."""
    P = np.asarray(pts, dtype=float)
    if closed:
        P = np.vstack([P[-1], P, P[0], P[1]])
    else:
        P = np.vstack([P[0], P, P[-1]])
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for j in range(n):
            t = j / n
            t2, t3 = t * t, t * t * t
            pt = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                        + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
            out.append((float(pt[0]), float(pt[1])))
    out.append((float(P[-2][0]), float(P[-2][1])))
    return out
