#!/usr/bin/env python3
"""
palette.py — colours MEASURED from the reference video, not eyeballed.

Every value here was sampled from decoded frames by analysis/forensic_pass.py
(see analysis/data/forensics.json + analysis/data/palette.json) or by direct
pixel probes recorded in analysis/FORENSIC_REPORT.md. Keeping them in one place
means the recreation cannot drift away from the source's look.
"""

# --- caption typography (measured) -------------------------------------------
CAP_WHITE = (243, 242, 236)     # "a small" / "carrying" — #F3F2EC, slight cream
CAP_AMBER = (247, 184, 88)      # #F7B858 — the keyword colour, used constantly
CAP_RED = (204, 60, 44)         # #CC3C2C — alarm keywords: KILLED, NOT A GIFT
CAP_GREY = (150, 168, 176)      # secondary/attribution lines

# --- underwater planes (probes at 0.5 s / 8 s / 45 s) ------------------------
ABYSS_TOP = (30, 58, 62)        # #1E3A3E near the surface, dark teal
ABYSS_MID = (20, 42, 53)        # #142A35
ABYSS_DEEP = (2, 3, 4)          # near-black at the bottom
SHAFT = (96, 148, 158)          # god-ray tint
BUBBLE = (200, 224, 228)

# --- surface / boat scene (probe at 2 s) ------------------------------------
SKY_TOP = (169, 188, 195)       # #A9BCC3
SKY_HAZE = (191, 206, 211)      # #BFCED3
HILL_FAR = (146, 160, 156)
HILL_MID = (104, 120, 116)
HILL_NEAR = (58, 72, 68)
SEA_NEAR = (83, 132, 139)       # #53848B
SEA_DEEP = (43, 99, 112)        # #2B6370
SEA_GLINT = (206, 230, 231)

# --- boat / props -----------------------------------------------------------
BOAT_HULL = (86, 92, 97)
BOAT_DARK = (54, 59, 64)
BOAT_TRIM = (140, 148, 152)
VEST = (233, 150, 44)           # the orange PFDs of the researchers
SKIN = (92, 74, 64)
HAIR = (36, 30, 28)

# --- animals ----------------------------------------------------------------
ORCA_BLACK = (10, 11, 13)
ORCA_WHITE = (238, 238, 234)
ORCA_GREY = (150, 160, 162)     # saddle patch
SEAL_BODY = (196, 202, 200)
SEAL_SPOT = (90, 96, 98)
SHARK_BODY = (120, 136, 150)
SHARK_BELLY = (214, 220, 222)
GULL = (232, 234, 232)
BEAR = (16, 18, 20)

# --- cards / graphics -------------------------------------------------------
CARD_BG = (11, 20, 26)
CARD_PANEL = (17, 30, 38)
CARD_LINE = (58, 84, 96)
YELLOW_ARROW = (226, 176, 72)
RED_ARROW = (196, 74, 60)
FILM_FRAME = (245, 245, 240)

# --- measured timing (analysis/data/forensics.json) -------------------------
CUTS = [1.1, 3.0, 6.3, 7.5, 11.0, 13.1, 15.5, 18.5, 19.9, 21.7, 25.4, 27.3,
        29.2, 31.1, 32.5, 34.2, 35.6, 36.8, 44.4, 47.2, 51.0, 55.6, 59.7]
LOUDNESS_LUFS = -14.9
TRUE_PEAK_DB = -3.5
