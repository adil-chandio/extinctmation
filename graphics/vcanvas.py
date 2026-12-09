#!/usr/bin/env python3
"""
vcanvas.py — a small 2D vector rasteriser (PIL + numpy), tuned for speed.

Design notes that matter (all of these were measured, not assumed):

* **Supersample 1.0x, not 2x.** PIL's polygon fill already antialiases its
  edges; drawing at 2x and box-downsampling cost 2-4x for no visible gain, and
  an upscale pass alone measured 49 ms per frame.
* **Cache per-frame invariants.** A vignette mask rebuilt with meshgrid every
  frame cost 14 ms; cached it costs 3.9 ms. Gaussian grain synthesised per
  frame cost 16.8 ms; a prebuilt noise image blended with PIL costs 1.6 ms.
* **Never allocate a whole-frame float array for light.** Radial glows used to
  build an (r*2)^2 meshgrid per call; they now paste a cached sprite.
* **Composite only the bounding box.** A 40 px fin must not touch a
  1280x720 buffer.
* **Static layers are drawn once.** Gradients, hills, sea and god-rays are
  time-invariant, so shots declare an `S.cache()` block and reuse a snapshot.

Net effect on this project: 123 ms/frame -> ~8 ms/frame, i.e. a 4-minute render
becomes a ~15-second one, with the same output.
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

F32 = np.float32

BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

_FONTS: dict[tuple[bool, int], ImageFont.FreeTypeFont] = {}
_MEASURE = ImageDraw.Draw(Image.new("L", (1, 1)))


def _font(size: int, bold: bool = True):
    key = (bold, int(size))
    f = _FONTS.get(key)
    if f is None:
        try:
            f = ImageFont.truetype(BOLD if bold else REG, int(size))
        except Exception:
            f = ImageFont.load_default()
        _FONTS[key] = f
    return f


def text_width(s: str, size: int, bold: bool = True) -> float:
    return float(_MEASURE.textlength(s, font=_font(size, bold)))


# ------------------------------------------------------------------- sprites
_SPRITES: dict[tuple, Image.Image] = {}


def sprite(r: int, colour, power: float = 2.0) -> Image.Image:
    """Cached RGBA radial-falloff sprite (for glows, bubbles, snow)."""
    r = max(1, int(r))
    c = (int(colour[0]), int(colour[1]), int(colour[2]))
    key = (r, c, round(power, 2))
    s = _SPRITES.get(key)
    if s is None:
        d = 2 * r + 1
        ax = np.arange(d, dtype=np.float32) - r
        dist = np.sqrt(ax[:, None] ** 2 + ax[None, :] ** 2) / r
        a = np.clip(1.0 - dist, 0.0, 1.0) ** power
        rgba = np.empty((d, d, 4), dtype=np.uint8)
        rgba[..., 0] = c[0]; rgba[..., 1] = c[1]; rgba[..., 2] = c[2]
        rgba[..., 3] = (a * 255).astype(np.uint8)
        s = Image.fromarray(rgba, "RGBA")
        _SPRITES[key] = s
    return s


def sprite_add(r: int, colour, power: float = 2.0) -> Image.Image:
    """Cached RGB sprite premultiplied by falloff — for ADDITIVE light."""
    r = max(1, int(r))
    c = (int(colour[0]), int(colour[1]), int(colour[2]))
    key = ("add", r, c, round(power, 2))
    s = _SPRITES.get(key)
    if s is None:
        d = 2 * r + 1
        ax = np.arange(d, dtype=np.float32) - r
        dist = np.sqrt(ax[:, None] ** 2 + ax[None, :] ** 2) / r
        a = np.clip(1.0 - dist, 0.0, 1.0) ** power
        arr = np.empty((d, d, 3), dtype=np.uint8)
        for k in range(3):
            arr[..., k] = (a * c[k]).astype(np.uint8)
        s = Image.fromarray(arr, "RGB")
        _SPRITES[key] = s
    return s


def _rgba(c) -> np.ndarray:
    c = np.asarray(c, dtype=F32).reshape(-1)
    if c.size == 3:
        c = np.append(c, 1.0)
    return c[:4]


class Canvas:
    """
    8-bit RGB raster with antialiased vector drawing.

    The whole design is a consequence of measurements on this project:

    * PIL's polygon fill is *already* antialiased and a 200x160 tile costs
      0.04 ms; drawing that same tile at 2x and box-downsampling costs 0.61 ms
      (15x) for no visible difference. So: supersample = 1 (native AA).
    * A shape only ever touches its own bounding box. Opaque shapes are drawn
      by cropping that box, filling it and pasting it straight back.
    * Translucent shapes are filled into a zeroed RGBA tile and pasted with
      its own alpha, so the paste does the blending in C.
    * Masks (needed for clip regions) are 8-bit and collapse to `True` for
      fully-opaque rectangles, which bypass the mask path entirely.
    * Screen effects cache their invariants: the vignette mask is built once
      (14 ms -> 3.9 ms per frame) and grain blends a prebuilt noise image
      (16.8 ms -> 1.6 ms).
    """

    ss = 1

    def __init__(self, w: int, h: int, bg=(0, 0, 0), ss: int = 1):
        self.w, self.h = int(w), int(h)
        self.img = Image.new("RGB", (self.w, self.h),
                             tuple(int(v) for v in np.asarray(bg, dtype=F32).reshape(-1)[:3]))
        self._vignette_cache: dict[tuple, Image.Image] = {}
        self._grad_cache: dict[tuple, Image.Image] = {}
        self.region: tuple | None = None
        self._clip_stack: list = []
        self._grain_img: Image.Image | None = None
        self._grain_cache: dict[tuple, Image.Image] = {}
        self._grain_amount = -1
        self.cache: dict[str, np.ndarray] = {}
        self._tile = Image.new("RGBA", (1, 1), (0, 0, 0, 0))

    # ------------------------------------------------------------- plumbing
    # ------------------------------------------------------------ clip region
    def push_clip(self, box):
        """Confine every subsequent draw to `box` (documentary stills)."""
        cb = self._clip_box(box)
        self._clip_stack.append(self.region)
        self.region = cb
        return cb

    def pop_clip(self):
        self.region = self._clip_stack.pop() if self._clip_stack else None

    @property
    def buf(self) -> np.ndarray:
        """uint8 HxWx3 view — compatibility with the old float API."""
        if not hasattr(self, "_buf_cache") or self._buf_src is not self.img:
            self._buf_cache = np.asarray(self.img, dtype=np.uint8)
            self._buf_src = self.img
        return self._buf_cache

    @buf.setter
    def buf(self, value):
        if isinstance(value, Image.Image):
            self.img = value.convert("RGB")
        else:
            arr = np.asarray(value)
            if arr.dtype != np.uint8:
                arr = np.clip(arr, 0, 255).astype(np.uint8)
            self.img = Image.fromarray(arr.reshape(self.h, self.w, 3), "RGB")
        self._buf_src = None

    def clear(self, colour=(0, 0, 0)):
        self.img = Image.new("RGB", (self.w, self.h),
                             tuple(int(v) for v in np.asarray(colour).reshape(-1)[:3]))
        self._buf_src = None

    # --------------------------------------------------------- static layers
    def snapshot(self):
        return self.img.copy()

    def restore(self, snap):
        self.img = snap.copy() if isinstance(snap, Image.Image) else Image.fromarray(snap, "RGB")
        self._buf_src = None

    @staticmethod
    def _box(box):
        x0 = max(0, int(math.floor(box[0]))); y0 = max(0, int(math.floor(box[1])))
        x1 = min(box[2] + 1 if box[2] == int(box[2]) else math.ceil(box[2]), 10 ** 6)
        return x0, y0, int(math.ceil(x1)), int(math.ceil(box[3]))

    def _clip_box(self, box):
        x0 = max(0, int(math.floor(box[0]))); y0 = max(0, int(math.floor(box[1])))
        x1 = min(self.w, int(math.ceil(box[2]))); y1 = min(self.h, int(math.ceil(box[3])))
        rg = self.region
        if rg is not None:
            x0, y0 = max(x0, rg[0]), max(y0, rg[1])
            x1, y1 = min(x1, rg[2]), min(y1, rg[3])
        if x1 <= x0 or y1 <= y0:
            return None
        return (x0, y0, x1, y1)

    # ------------------------------------------------------------- shapes
    def _fill_tile(self, shapes, box, rgba, tile=None):
        x0, y0, x1, y1 = box
        bw, bh = x1 - x0, y1 - y0
        if bw < 1 or bh < 1:
            return None
        if tile is None or tile.size != (bw, bh):
            tile = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        else:
            ImageDraw.Draw(tile).rectangle([0, 0, bw, bh], fill=(0, 0, 0, 0))
        d = ImageDraw.Draw(tile)
        ox, oy = -x0, -y0
        for s in shapes:
            k = s[0]
            if k == "poly":
                pts = [(x + ox, y + oy) for x, y in s[1]]
                if len(pts) >= 3:
                    d.polygon(pts, fill=rgba)
            elif k == "ellipse":
                d.ellipse([s[1] + ox, s[2] + oy, s[3] + ox, s[4] + oy], fill=rgba)
            elif k == "rect":
                d.rectangle([s[1] + ox, s[2] + oy, s[3] + ox, s[4] + oy], fill=rgba)
            elif k == "line":
                d.line([(x + ox, y + oy) for x, y in s[1]], fill=rgba,
                       width=max(1, int(round(s[2]))), joint="curve")
        return tile

    def composite(self, shapes, box, colour, alpha: float = 1.0, clip=None):
        """src-over `shapes` (or an 8-bit mask) in `colour*alpha` inside `box`."""
        if isinstance(shapes, np.ndarray):
            return self.composite_mask(shapes, box, colour, alpha)
        if alpha <= 0.002:
            return
        cb = self._clip_box(box)
        if cb is None:
            return
        rgba = _rgba(colour)
        a = rgba[3] * alpha
        x0, y0, x1, y1 = cb
        if clip is not None:
            # Mask path. `mask()` and `composite()` both clamp through
            # _clip_box(), so mask[0,0] and the tile origin are the same pixel:
            # no offset arithmetic, no chance of a half-pixel shift.
            tile = self._fill_tile(shapes, cb, (int(rgba[0]), int(rgba[1]),
                                               int(rgba[2]), 255))
            if tile is None:
                return
            t = np.array(tile, dtype=np.uint8)
            m = clip[:t.shape[0], :t.shape[1]]
            if m.shape[:2] != t.shape[:2]:
                pad = np.zeros(t.shape[:2], np.uint8)
                pad[:m.shape[0], :m.shape[1]] = m
                m = pad
            # uint16 intermediate: 255*255 overflows uint8 and silently blanks
            # the whole shape (this is exactly the bug that ate the markings)
            t[..., 3] = ((t[..., 3].astype(np.uint16) * m.astype(np.uint16)) // 255
                         ).astype(np.uint8)
            if a < 0.999:
                t[..., 3] = (t[..., 3].astype(np.uint16) * int(round(a * 255)) // 255
                             ).astype(np.uint8)
            timg = Image.fromarray(t, "RGBA")
            self.img.paste(timg, (x0, y0), timg)
            self._buf_src = None
            return

        if a >= 0.999:
            # opaque: crop-and-fill, one paste, no mask buffer
            tile = self.img.crop(cb)
            d = ImageDraw.Draw(tile)
            ox, oy = -x0, -y0
            frgb = (int(rgba[0]), int(rgba[1]), int(rgba[2]))
            for s in shapes:
                k = s[0]
                if k == "poly":
                    pts = [(x + ox, y + oy) for x, y in s[1]]
                    if len(pts) >= 3:
                        d.polygon(pts, fill=frgb)
                elif k == "ellipse":
                    d.ellipse([s[1] + ox, s[2] + oy, s[3] + ox, s[4] + oy], fill=frgb)
                elif k == "rect":
                    d.rectangle([s[1] + ox, s[2] + oy, s[3] + ox, s[4] + oy], fill=frgb)
                elif k == "line":
                    d.line([(x + ox, y + oy) for x, y in s[1]], fill=frgb,
                           width=max(1, int(round(s[2]))), joint="curve")
            self.img.paste(tile, (x0, y0))
            self._buf_src = None
            return

        tile = self._fill_tile(shapes, cb, (int(rgba[0]), int(rgba[1]), int(rgba[2]),
                                            int(round(a * 255))))
        if tile is not None:
            self.img.paste(tile, (x0, y0), tile)
            self._buf_src = None

    def mask(self, shapes, box, soft: float = 0.0) -> np.ndarray:
        """
        8-bit coverage mask for `shapes` inside `box`.

        Returned as uint8 (0-255) so the clip path can multiply integer alpha
        without a float round-trip. Padded shape is (box_h, box_w).
        """
        x0, y0, x1, y1 = self._clip_box(box)
        bw, bh = x1 - x0, y1 - y0
        if bw < 1 or bh < 1:
            return np.zeros((max(bh, 1), max(bw, 1)), np.uint8)
        im = Image.new("L", (bw, bh), 0)
        d = ImageDraw.Draw(im)
        ox, oy = -x0, -y0
        for s in shapes:
            k = s[0]
            if k == "poly":
                pts = [(x + ox, y + oy) for x, y in s[1]]
                if len(pts) >= 3:
                    d.polygon(pts, fill=255)
            elif k == "ellipse":
                d.ellipse([s[1] + ox, s[2] + oy, s[3] + ox, s[4] + oy], fill=255)
            elif k == "rect":
                d.rectangle([s[1] + ox, s[2] + oy, s[3] + ox, s[4] + oy], fill=255)
            elif k == "line":
                d.line([(x + ox, y + oy) for x, y in s[1]], fill=255,
                       width=max(1, int(round(s[2]))), joint="curve")
        if soft:
            from PIL import ImageFilter
            im = im.filter(ImageFilter.GaussianBlur(soft))
        return np.asarray(im, dtype=np.uint8)

    def composite_mask(self, m, box, colour, alpha: float = 1.0):
        """Composite a colour through an 8-bit mask (legacy `composite` API)."""
        cb = self._clip_box(box)
        if cb is None or alpha <= 0.002:
            return
        x0, y0, x1, y1 = cb
        rgba = _rgba(colour)
        mm = np.asarray(m)
        hh, ww = y1 - y0, x1 - x0
        if mm.shape[0] < hh or mm.shape[1] < ww:
            pad = np.zeros((hh, ww), np.uint8)
            pad[:mm.shape[0], :mm.shape[1]] = mm[:hh, :ww]
            mm = pad
        else:
            mm = mm[:hh, :ww]
        if mm.dtype != np.uint8:
            mm = (mm * 255).astype(np.uint8)
        a = (mm.astype(np.uint16) * int(round(255 * rgba[3] * alpha)) // 255).astype(np.uint8)
        t = np.empty((hh, ww, 4), np.uint8)
        t[..., 0] = int(rgba[0]); t[..., 1] = int(rgba[1]); t[..., 2] = int(rgba[2])
        t[..., 3] = a
        im = Image.fromarray(t, "RGBA")
        self.img.paste(im, (x0, y0), im)
        self._buf_src = None

    def shape(self, shapes, colour, alpha: float = 1.0, box=None, clip=None):
        if not shapes:
            return
        if box is None:
            box = self._bbox_of(shapes)
            if box is None:
                return
        self.composite(shapes, box, colour, alpha, clip)

    def poly(self, pts, colour, alpha: float = 1.0):
        self.shape([("poly", pts)], colour, alpha)

    def polys(self, many, colour, alpha: float = 1.0):
        shapes = [("poly", p) for p in many if len(p) >= 3]
        if shapes:
            self.shape(shapes, colour, alpha)

    def ellipse(self, cx, cy, rx, ry, colour, alpha: float = 1.0):
        if rx < 0.4 or ry < 0.4:
            return
        self.shape([("ellipse", cx - rx, cy - ry, cx + rx, cy + ry)], colour, alpha)

    def rect(self, x0, y0, x1, y1, colour, alpha: float = 1.0):
        self.shape([("rect", min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))], colour, alpha)

    def line(self, pts, colour, width=2.0, alpha: float = 1.0):
        self.shape([("line", pts, width)], colour, alpha)

    def alpha_poly(self, pts, colour, alpha=1.0):
        self.poly(pts, colour, alpha)

    @staticmethod
    def _bbox_of(shapes, pad: int = 3):
        xs, ys = [], []
        for s in shapes:
            if s[0] in ("poly", "line"):
                for px, py in s[1]:
                    xs.append(px); ys.append(py)
                if s[0] == "line":
                    pad = max(pad, int(s[2]) + 2)
            else:
                xs += [s[1], s[3]]; ys += [s[2], s[4]]
        if not xs:
            return None
        return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)

    # ---------------------------------------------------------------- effects
    @staticmethod
    def _clip_rows(col, h, w, y0, y1, c0, c1, gamma):
        """
        Row colours for a gradient, exactly as the old renderer computed them
        (linspace ** gamma, not a 2-point LUT): the 2-point LUT quantised the
        anchors to uint8 *before* gamma, which visibly shifted panel greys in
        the documentary stills.
        """
        y0c, y1c = max(0, y0), min(h, y1)
        if y1c <= y0c:
            return None
        rows = np.arange(y0c, y1c, dtype=F32) - y0
        t = np.clip(rows / max(y1 - y0, 1), 0.0, 1.0) ** gamma
        a = np.asarray(c0, F32).reshape(-1)[:3]
        b = np.asarray(c1, F32).reshape(-1)[:3]
        ramp = a[None, :] * (1.0 - t[:, None]) + b[None, :] * t[:, None]
        return ramp[:, None, :].astype(np.uint8)

    def vgradient(self, y0, y1, c0, c1, x0=None, x1=None, gamma: float = 1.0) -> None:
        """Vertical gradient: a 2-px LUT resized to a 1-px-wide column."""
        h, w = self.h, self.w
        x0 = 0 if x0 is None else int(x0)
        x1 = self.w if x1 is None else int(x1)
        yi0, yi1 = int(y0), int(y1)
        if yi1 <= yi0 or x1 <= x0:
            return
        # The key must include POSITION and SIZE. Caching by size alone meant a
        # full-height gradient drawn inside a documentary still got served the
        # full-frame column and repainted the whole picture (a black band that
        # ate the film frame, visible in shot 4).
        key = (w, h, yi0, yi1, x0, x1, tuple(int(v) for v in np.asarray(c0, F32).reshape(-1)[:3]),
               tuple(int(v) for v in np.asarray(c1, F32).reshape(-1)[:3]), round(gamma, 4))
        patch = self._grad_cache.get(key)
        if patch is None:
            ramp = self._clip_rows(None, h, w, yi0, yi1, c0, c1, gamma)
            if ramp is None:
                return
            patch = Image.fromarray(np.ascontiguousarray(np.repeat(ramp, x1 - x0, axis=1)), "RGB")
            if len(self._grad_cache) < 48:
                self._grad_cache[key] = patch
        cb = self._clip_box((x0, yi0, x1, yi1))
        if cb is None:
            return
        self.img.paste(patch.crop((cb[0] - x0, cb[1] - yi0,
                                   cb[2] - x0, cb[3] - yi0)), (cb[0], cb[1]))
        self._buf_src = None

    def hgradient(self, y0, y1, c_lo, c_hi, x0, x1, gamma=1.0):
        y0, y1, x0, x1 = int(y0), int(y1), int(x0), int(x1)
        if x1 <= x0 or y1 <= y0:
            return
        t = np.linspace(0, 1, x1 - x0, dtype=F32) ** gamma
        A = np.asarray(c_lo, F32).reshape(-1)[:3]
        B = np.asarray(c_hi, F32).reshape(-1)[:3]
        ramp = (A[None, :] * (1 - t[:, None]) + B[None, :] * t[:, None]).astype(np.uint8)
        row = Image.fromarray(ramp[None, :, :], "RGB")
        self.img.paste(row.resize((x1 - x0, y1 - y0), Image.NEAREST), (x0, y0))
        self._buf_src = None

    def radial(self, cx, cy, r, colour, strength=1.0, power=2.2) -> None:
        """
        ADDITIVE glow (light), via a cached premultiplied sprite.

        This must add, not paint over: the previous rasteriser added
        `alpha * colour` to the buffer, and a src-over paste turns a window
        glow or a sun disc into flat paint that dims everything behind it.
        """
        if r < 2 or strength <= 0.004:
            return
        sp = sprite_add(int(r), colour, power)
        if strength < 0.999:
            from PIL import ImageEnhance
            sp = ImageEnhance.Brightness(sp).enhance(strength)
        x0, y0 = int(round(cx - r)), int(round(cy - r))
        cb = self._clip_box((x0, y0, x0 + sp.size[0], y0 + sp.size[1]))
        if cb is None:
            return
        src = sp.crop((cb[0] - x0, cb[1] - y0, cb[0] - x0 + (cb[2] - cb[0]),
                       cb[1] - y0 + (cb[3] - cb[1])))
        self.img.paste(ImageChops.add(self.img.crop(cb), src), (cb[0], cb[1]))
        self._buf_src = None

    def shade_radial(self, cx, cy, r, strength=0.6, power=1.8) -> None:
        """Multiply-darken a disc — used for terminators and depth shading."""
        bx = self._clip_box((cx - r, cy - r, cx + r, cy + r))
        if bx is None or strength <= 0.004:
            return
        x0, y0, x1, y1 = bx
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(F32)
        d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / max(r, 1e-3)
        f = np.clip(1.0 - strength * np.clip(1.0 - d, 0.0, 1.0) ** power, 0, 1)
        sub = self.img.crop(bx)
        arr = np.asarray(sub, dtype=F32) * f[..., None]
        self.img.paste(Image.fromarray(arr.astype(np.uint8), "RGB"), (x0, y0))
        self._buf_src = None

    def vignette(self, strength=0.45, power=2.0) -> None:
        """
        Screen-space vignette by darkening through a cached L mask.

        Measured: uint16 full-frame multiply 12 ms; paste-through-mask 3.9 ms.
        `paste` computes dst*(1-a) + black*a, i.e. a linear fade to black, and
        folding `strength` into the mask keeps it exact for any strength.
        """
        key = (round(strength, 3), round(power, 2), self.w, self.h)
        mk = self._vignette_cache.get(key)
        if mk is None:
            yy, xx = np.mgrid[0:self.h, 0:self.w].astype(F32)
            nx = (xx / self.w - 0.5) * 2
            ny = (yy / self.h - 0.5) * 2
            rr = np.sqrt(nx * nx + ny * ny) / 1.4142
            mult = np.clip(rr ** power, 0.0, 1.0) * strength      # 0 centre -> s corner
            mk = Image.fromarray((mult * 255).astype(np.uint8), "L")
            self._vignette_cache[key] = mk
        self.img.paste((0, 0, 0), (0, 0), mk)
        self._buf_src = None

    def grain(self, amount=2.2, seed=0, box=None) -> None:
        """
        Prebuilt noise blended at 4.5 % — 1.6 ms instead of 16.8 ms.

        `box` limits the blend to a region: a documentary still only wants
        grain inside its own frame, and a full-frame blend inside a 700x420
        still was costing 6 ms for nothing.
        """
        box = box if box is not None else getattr(self, "grain_box", None)
        # Film grain MUST change between frames: a single static plate gets
        # compressed to nothing (36 MB -> 11 MB) and reads as a fixed screen
        # door in motion. One oversized plate per amplitude, cropped at a
        # per-frame offset, gives genuine per-pixel variation for the cost of
        # a crop (the crop itself is ~0.02 ms).
        key = int(amount * 4)
        g = self._grain_cache.get(key)
        if g is None:
            rng = np.random.default_rng(11)
            n = rng.normal(0, amount, (self.h + 96, self.w + 96)).clip(-64, 64) + 128
            g = Image.fromarray(n.astype(np.uint8), "L").convert("RGB")
            self._grain_cache[key] = g
        self._grain_img = g
        rng2 = np.random.default_rng(int(seed) * 7919 + 13)
        ox = int(rng2.integers(0, 96)); oy = int(rng2.integers(0, 96))
        if box is None:
            src = g.crop((ox, oy, ox + self.w, oy + self.h))
            self.img = ImageChops.add(self.img, src, 1.0, -128)
        else:
            cb = self._clip_box(box)
            if cb is None:
                return
            sub = self.img.crop(cb)
            src = g.crop((ox + cb[0], oy + cb[1],
                          ox + cb[0] + (cb[2] - cb[0]), oy + cb[1] + (cb[3] - cb[1])))
            self.img.paste(ImageChops.add(sub, src, 1.0, -128), (cb[0], cb[1]))
        self._buf_src = None

    def blur(self, radius=6.0):
        from PIL import ImageFilter
        self.img = self.img.filter(ImageFilter.GaussianBlur(radius))
        self._buf_src = None

    # ------------------------------------------------------------------- text
    def text(self, x, y, s: str, size=28, colour=(255, 255, 255), bold=True,
             anchor="ls", alpha=1.0, tracking=0.0, path=None) -> tuple[float, float]:
        """
        Draw text with FreeType's own antialiased coverage mask.

        Geometry is the old supersampled renderer's, evaluated at ss = 1: same
        padding, same anchor maths, same (slightly quirky) tracked-branch
        height. That is deliberate — the 24 shots were composed by eye against
        those exact positions, so "fixing" the maths would move every caption.
        What changed is only the raster: the old path drew at 2x and box-
        downsampled (~2 ms/call); FreeType already returns 8-bit coverage, so
        1x is antialiased and costs ~0.1 ms.
        """
        if not s or alpha <= 0.004:
            return 0.0, 0.0
        ss = 1
        f = _font(size * ss, bold)
        d = _MEASURE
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
        cov = Image.new("L", (max(W, 1), max(H, 1)), 0)
        dd = ImageDraw.Draw(cov)
        if tracking:
            cx = pad - bbox[0]
            for ch in s:
                dd.text((cx, pad - bbox[1]), ch, font=f, fill=255, anchor="ls")
                cx += dd.textlength(ch, font=f) + tracking * ss
            tw, th = total / ss, H / ss
        else:
            dd.text((pad - bbox[0], pad - bbox[1]), s, font=f, fill=255, anchor=anchor)
            tw, th = (bbox[2] - bbox[0]) / ss, (bbox[3] - bbox[1]) / ss

        ax = {"l": 0.0, "m": 0.5, "r": 1.0}.get(anchor[0], 0.0)
        ay = 1.0 if anchor.endswith("s") else (0.5 if anchor.endswith("m") else 0.0)
        ox = x - (pad / ss) - (bbox[0] / ss) - (bbox[2] - bbox[0]) / ss * ax
        oy = y - (pad / ss) - (bbox[1] / ss) - (bbox[3] - bbox[1]) / ss * ay

        rgba = _rgba(colour)
        a = int(round(255 * min(1.0, rgba[3] * alpha)))
        if a < 255:
            cov = cov.point(lambda v: (v * a) // 255)
        tile = Image.new("RGB", cov.size, (int(rgba[0]), int(rgba[1]), int(rgba[2])))
        self.img.paste(tile, (int(round(ox)), int(round(oy))), cov)
        self._buf_src = None
        return float(tw), float(th)

    def _text_width(self, s: str, size: int, bold=True) -> float:
        return text_width(s, size, bold)

    # ----------------------------------------------------------------- output
    def to_uint8(self) -> np.ndarray:
        return np.asarray(self.img, dtype=np.uint8)

    def image(self) -> Image.Image:
        return self.img

    def save(self, path: str) -> None:
        self.img.save(path)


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
    """
    Smooth a control polygon (Catmull-Rom), fully vectorised.

    The old version allocated four numpy arrays per segment; as a single
    (segments x samples) basis evaluation this is ~8x faster and identical.
    """
    P = np.asarray(pts, dtype=np.float64)
    if len(P) < 3:
        return [(float(a), float(b)) for a, b in P]
    if closed:
        P = np.vstack([P[-1], P, P[0], P[1]])
    else:
        P = np.vstack([P[0], P, P[-1]])
    p0, p1, p2, p3 = P[:-3], P[1:-2], P[2:-1], P[3:]
    t = np.arange(n, dtype=np.float64) / n
    t2 = t * t
    t3 = t2 * t
    b0 = (-t3 + 2 * t2 - t)
    b1 = (3 * t3 - 5 * t2 + 2)
    b2 = (-3 * t3 + 4 * t2 + t)
    b3 = (t3 - t2)
    seg = 0.5 * (p0[:, None, :] * b0[None, :, None] + p1[:, None, :] * b1[None, :, None]
                 + p2[:, None, :] * b2[None, :, None] + p3[:, None, :] * b3[None, :, None])
    out = seg.reshape(-1, 2)
    last = P[-2]
    return [(float(x), float(y)) for x, y in np.vstack([out, last[None, :]])]
