#!/usr/bin/env python3
"""ASCII waterfall through the seasons, for the terminal (truecolor, no dependencies).

Run:       python3 waterfall.py [--time auto|day|night]
Snapshot:  python3 waterfall.py --at 40 [--time night]   (one plain-text frame at t = 40 s, then exit)
           The frame is sized to the terminal; set COLUMNS and LINES to pick a size.

Keys:  N next season · D day / night / auto · Space pause · R restart · Q/Esc quit
Mouse: click: a gust of wind blows the petals, leaves or snow aside and scatters butterflies and fireflies.

The simulation (from TAU down to status_text) is a line-for-line port of the SIM-START ... SIM-END block in the
three.js page (ThreeJSASCIIWaterfallSeasons/index.html), so both give the same numbers. Keep the two in step.
The scene painting follows the page's shader; everything that does not move is worked out once per terminal size.
"""
import argparse
import math
import os
import re
import select
import shutil
import sys
import time

try:
    import termios
    import tty
except ImportError:  # non-POSIX: run without keyboard or mouse controls
    termios = tty = None

# ---------- simulation (port of the page's SIM block) ----------
TAU = math.tau
CYCLE = 48                                    # one loop through the four seasons, in seconds
SEASONS = ["spring", "summer", "autumn", "winter"]
SEASON_MARKS = (9, 21, 33, 45, 57)            # a season's name and its 2.5 s change start here; N jumps to the next
SEASON_START = {"spring": 0, "summer": 12, "autumn": 24, "winter": 36}
TIME_MODES = ["auto", "day", "night"]
WORLD_H = 100                                 # the scene is 100 units tall; its width follows the terminal
LIP, POOL_Y, POOL_RY, BANK_Y = 74, 30, 5.5, 36
STEP_DT, WARM_STEPS, PREFILL = 1 / 30, 90, 8
SPRAY_RATE, SPRAY_LIFE, GRAVITY = 45, 1.3, 24
FALL_RATE = {"petal": 10, "leaf": 14, "flake": 24}   # per second for every 100 units of width, at full season weight
MAX_PARTS, MAX_PINES, MAX_HEAPS, MAX_GUSTS = 1500, 64, 5, 8
BUTTERFLIES, FIREFLIES = 6, 40
GUST_RADIUS, GUST_POWER, GUST_LIFE, SCARE_TIME = 24, 28, 1.2, 1.6
M32 = 0xFFFFFFFF


def imul(a, b):
    return (a * b) & M32


class Rng:
    """mulberry32, bit for bit the same as the page's rng()."""

    def __init__(self, seed):
        self.a = seed & M32

    def __call__(self):
        self.a = (self.a + 0x6D2B79F5) & M32
        t = self.a
        t = imul(t ^ (t >> 15), t | 1)
        t ^= (t + imul(t ^ (t >> 7), t | 61)) & M32
        return ((t ^ (t >> 14)) & M32) / 4294967296

    def uniform(self, lo, hi):
        return lo + (hi - lo) * self()


def clamp(x, lo, hi):
    return min(hi, max(lo, x))


def ss(a, b, x):
    t = min(1, max(0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def wrap_t(t):
    return math.fmod(math.fmod(t, CYCLE) + CYCLE, CYCLE)     # JS ((t % CYCLE) + CYCLE) % CYCLE


def season_params(t):
    """Season weights (spring + summer + autumn + winter = 1) and the slower covers, at any time t."""
    c = wrap_t(t)
    summer = ss(9, 11.5, c) * (1 - ss(21, 23.5, c))
    autumn = ss(21, 23.5, c) * (1 - ss(33, 35.5, c))
    winter = ss(33, 35.5, c) * (1 - ss(45, 47.5, c))
    spring = max(0, 1 - summer - autumn - winter)
    snow = ss(34, 36.5, c) * (1 - ss(45.5, 48, c))
    ice = ss(35, 38, c) * (1 - ss(44.5, 47, c))
    litter = ss(23, 27, c) * (1 - ss(34, 36, c))
    name = "spring" if c < 9 or c >= 45 else "summer" if c < 21 else "autumn" if c < 33 else "winter"
    return {"c": c, "spring": spring, "summer": summer, "autumn": autumn, "winter": winter,
            "snow": snow, "ice": ice, "litter": litter, "name": name}


def night_auto(t):
    """Each season block starts by day, dusk from 6.5 s, night 8 to 10.5 s, dawn ends at the next mark."""
    p = math.fmod(math.fmod(wrap_t(t) - 9, 12) + 12, 12)
    return ss(6.5, 8, p) * (1 - ss(10.5, 12, p))


def night_level(t, mode):
    return 1 if mode == "night" else 0 if mode == "day" else night_auto(t)


def next_season_time(t):
    c = wrap_t(t)
    return t + next(m for m in SEASON_MARKS if m > c + 0.01) - c


def kind_weight(s, kind):
    return s["spring"] if kind == "petal" else s["autumn"] if kind == "leaf" else s["winter"]


# ---- layout
def cliff_top(x, L):
    d = abs(x - L.cx) - L.fall
    return LIP + 4 + 12 * clamp(d / 40, 0, 1) + 1.6 * math.sin(x * 0.33 + 1.3) + 0.9 * math.sin(x * 0.91 + 0.4) + 0.5 * math.sin(x * 2.3 + 2.1)


def stream_x(y, L):
    return L.cx + L.wind * math.sin((POOL_Y - POOL_RY - y) * 0.12)


def stream_w(y):
    return 2 + (POOL_Y - y) * 0.14


class Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def layout(Wu):
    L = Obj(Wu=Wu, cx=Wu / 2, fall=clamp(Wu * 0.045, 3, 6), poolRx=clamp(Wu * 0.2, 11, 30), wind=clamp(Wu * 0.12, 5, 22))
    L.treeX = clamp(Wu * 0.17, 9, 30)
    L.crownX, L.crownY, L.crownRx, L.crownRy = L.treeX + 1.5, 33, clamp(Wu * 0.17, 10, 20), 11
    L.benchY, L.benchLen = 11, 8
    L.benchX = min(Wu - L.benchLen - 2, stream_x(L.benchY, L) + stream_w(L.benchY) + 3)
    r = Rng(5)
    L.pines = []
    x = 1 + 4 * r()
    while x < Wu - 1 and len(L.pines) < MAX_PINES:
        if abs(x - L.cx) > L.fall + 4:
            L.pines.append((x, cliff_top(x, L) - 1, 7 + 6 * r()))
        x += 4.5 + 4 * r()
    L.heaps = []
    k = 0
    while k < 40 and len(L.heaps) < MAX_HEAPS:
        hy = 3 + 18 * r()
        hx = 2 + (Wu - 4) * r()
        rx = 2.5 + 2.5 * r()
        ry = 1.2 + 0.8 * r()
        if abs(hx - stream_x(hy, L)) > stream_w(hy) + rx + 1:
            L.heaps.append((hx, hy, rx, ry))
        k += 1
    return L


# ---- particles
def make_sim(aspect, t0=0, mode="auto", seed=1):
    Wu = WORLD_H * aspect
    sim = Obj(Wu=Wu, Hu=WORLD_H, L=layout(Wu), t=wrap_t(t0), mode=mode, parts=[], flyers=[], gusts=[], blown=0,
              acc={"spray": 0, "petal": 0, "leaf": 0, "flake": 0}, r=Rng(seed * 101 + 7))
    s = season_params(sim.t)
    for kind in ("petal", "leaf", "flake"):
        n = math.floor(FALL_RATE[kind] * Wu / 100 * kind_weight(s, kind) * PREFILL)
        i = 0
        while i < n and len(sim.parts) < MAX_PARTS:
            p = spawn_part(sim, kind)
            p.y = sim.r.uniform(p.land, sim.Hu)
            sim.parts.append(p)
            i += 1
    for _ in range(WARM_STEPS):
        step_sim(sim, STEP_DT, False)
    return sim


def spawn_part(sim, kind):
    r, L = sim.r, sim.L
    ph = r() * TAU
    p = Obj(kind=kind, x=0, y=0, vx=0, vy=0, age=0, life=0, fall=0, land=0, landed=False, ph=ph, tone=r())
    if kind == "spray":
        half = L.fall * 1.35
        u = r() * 2 - 1
        p.x = L.cx + u * half
        p.y = POOL_Y + r() * 1.5
        p.vx = u * r.uniform(3, 10)
        p.vy = r.uniform(7, 17)
        p.life = SPRAY_LIFE * r.uniform(0.6, 1)
        return p
    if kind != "flake" and r() < (0.8 if kind == "leaf" else 0.75):
        a = r() * TAU
        k = math.sqrt(r())
        p.x = L.crownX + math.cos(a) * k * L.crownRx
        p.y = L.crownY + math.sin(a) * k * L.crownRy
    else:
        p.x = r.uniform(-8, sim.Wu + 2)
        p.y = sim.Hu + r() * 4
    p.fall = r.uniform(5, 9) if kind == "flake" else r.uniform(3.5, 6) if kind == "leaf" else r.uniform(2.5, 4.5)
    p.vy = -p.fall
    p.vx = r.uniform(-0.5, 1.5)
    p.land = r.uniform(1, BANK_Y - 6)
    p.life = 40
    return p


def spawn_kind(sim, kind, rate, dt):
    sim.acc[kind] += rate * dt
    while sim.acc[kind] >= 1:
        sim.acc[kind] -= 1
        if len(sim.parts) < MAX_PARTS:
            sim.parts.append(spawn_part(sim, kind))


def step_part(p, sim, dt, breeze):
    p.age += dt
    if p.kind == "spray":
        p.vy -= GRAVITY * dt
        p.x += p.vx * dt
        p.y += p.vy * dt
        if p.y < POOL_Y - 2:
            p.age = p.life
        return
    if p.landed:
        p.vx *= max(0, 1 - dt * 4)
        p.x += p.vx * dt
        return
    flake = p.kind == "flake"
    sway = (0.8 if flake else 2.2) * math.sin(p.age * (2.6 if p.kind == "leaf" else 1.7) + p.ph)
    k = min(1, dt * (1.2 if flake else 0.8))
    p.vx += (breeze + sway - p.vx) * k
    p.vy += (-p.fall - p.vy) * k
    p.x += p.vx * dt
    p.y += p.vy * dt
    if p.y <= p.land:
        p.landed = True
        p.vy = 0
        p.life = p.age + (1.5 if flake else 3)
    if p.x < -12 or p.x > sim.Wu + 12:
        p.age = p.life


def spawn_flyer(sim, kind):
    r = sim.r
    x = r.uniform(4, sim.Wu - 4)
    y = r.uniform(4, 40)
    ph = r() * TAU
    seed = r() * 100
    flap = r() * TAU
    period = r.uniform(1.8, 3.6)
    col = math.floor(r() * 4)
    return Obj(kind=kind, x=x, y=y, vx=0, vy=0, ph=ph, seed=seed, flap=flap, period=period, col=col,
               scared=0, fade=0, glow=0, leaving=False)


def sync_flyers(sim, kind, want):
    have = 0
    for a in sim.flyers:
        if a.kind == kind and not a.leaving:
            have += 1
    if have < want:
        sim.flyers.append(spawn_flyer(sim, kind))
    elif have > want:
        next(a for a in sim.flyers if a.kind == kind and not a.leaving).leaving = True


def step_flyer(a, sim, dt):
    t, bug = sim.t, a.kind == "firefly"
    a.scared = max(0, a.scared - dt)
    a.fade = a.fade - dt if a.leaving else min(1, a.fade + dt)
    a.flap += (16 if a.scared > 0 else 9) * dt
    wh = a.ph + 1.6 * math.sin(t * (0.2 if bug else 0.3) + a.seed) + 0.8 * math.sin(t * (0.7 if bug else 0.9) + a.seed * 3)
    px, py = 0, 0
    if a.x < 4 or a.x > sim.Wu - 4 or a.y < 3 or a.y > 44:
        px, py = (sim.Wu / 2 - a.x) * 0.3, (22 - a.y) * 0.3
    sp = 2 if bug else 5
    tvx = math.cos(wh) * sp + px
    tvy = math.sin(wh) * sp + (0 if bug else 1.2 * math.sin(a.flap)) + py
    k = min(1, dt * (0.5 if a.scared > 0 else 1.4))
    a.vx += (tvx - a.vx) * k
    a.vy += (tvy - a.vy) * k
    a.x += a.vx * dt
    a.y += a.vy * dt
    pulse = max(0, math.sin(TAU * t / a.period + a.ph))
    a.glow = 1 if a.scared > 0 else pulse * pulse * pulse


def step_sim(sim, dt, advance=True):
    if advance:
        sim.t += dt
    s, night = season_params(sim.t), night_level(sim.t, sim.mode)
    spawn_kind(sim, "spray", SPRAY_RATE, dt)
    for kind in ("petal", "leaf", "flake"):
        spawn_kind(sim, kind, FALL_RATE[kind] * sim.Wu / 100 * kind_weight(s, kind), dt)
    breeze = 1.5 + 1.2 * math.sin(sim.t * 0.35)
    for p in sim.parts:
        step_part(p, sim, dt, breeze)
    sim.parts = [p for p in sim.parts if p.age < p.life]
    for g in sim.gusts:
        g.age += dt
    sim.gusts = [g for g in sim.gusts if g.age < GUST_LIFE]
    sync_flyers(sim, "butterfly", math.floor(BUTTERFLIES * s["spring"] * (1 - night) + 0.5))
    sync_flyers(sim, "firefly", math.floor(FIREFLIES * (s["spring"] + s["summer"]) * night + 0.5))
    for a in sim.flyers:
        step_flyer(a, sim, dt)
    sim.flyers = [a for a in sim.flyers if not (a.leaving and a.fade <= 0)]


def poke(sim, x, y):
    """A click at (x, y) is a gust of wind: falling things nearby blow sideways away from it, flyers scatter."""
    sim.gusts.append(Obj(x=x, y=y, age=0))
    if len(sim.gusts) > MAX_GUSTS:
        sim.gusts.pop(0)
    n = 0
    for p in sim.parts:
        if p.kind == "spray":
            continue
        dx, dy = p.x - x, p.y - y
        d = math.hypot(dx, dy)
        if d > GUST_RADIUS:
            continue
        k = 1 - d / GUST_RADIUS
        p.vx += (-1 if dx < 0 else 1) * GUST_POWER * (0.4 + 0.6 * k)
        p.vy += 7 * k
        if p.landed:
            p.landed = False
            p.life = 40
            p.land = max(1, p.y - 1 - 3 * sim.r())
        n += 1
    for a in sim.flyers:
        dx, dy = a.x - x, a.y - y
        d = math.hypot(dx, dy) or 0.01
        if d > GUST_RADIUS:
            continue
        imp = 26 * (1 - d / GUST_RADIUS) + 10
        a.vx += dx / d * imp
        a.vy += dy / d * imp
        a.scared = SCARE_TIME
        n += 1
    sim.blown = n
    return n


PETAL, FLAKE, SPRAY = (1.0, 0.66, 0.82), (0.92, 0.95, 1.0), (0.8, 0.9, 1.0)
LEAF_COLS = ((0.95, 0.42, 0.06), (0.85, 0.18, 0.05), (1.0, 0.72, 0.16))
BUTTERFLY_COLS = ((1.0, 0.85, 0.25), (0.95, 0.95, 0.9), (0.35, 0.65, 1.0), (1.0, 0.55, 0.15))


def emit(sim, push):
    """Points push(x, y, r, g, b, size, layer): layer 0 solid, layer 1 soft additive glow."""
    night = night_level(sim.t, sim.mode)
    dim = 1 - 0.55 * night
    for p in sim.parts:
        size = 0.9
        if p.kind == "spray":
            c, f, size = SPRAY, (1 - p.age / p.life) * (1 - 0.4 * night), 0.8
        else:
            c = PETAL if p.kind == "petal" else FLAKE if p.kind == "flake" else LEAF_COLS[math.floor(p.tone * 3)]
            f = min(1, (p.life - p.age) / 1.5) * dim
        push(p.x, p.y, c[0] * f, c[1] * f, c[2] * f, size, 0)
    for a in sim.flyers:
        if a.kind == "firefly":
            g, k = a.glow * a.fade, (0.25 + 0.75 * a.glow) * a.fade
            push(a.x, a.y, 0.5 * 0.25 * g, 0.85 * 0.25 * g, 0.15 * 0.25 * g, 5 * (0.5 + g), 1)
            push(a.x, a.y, 0.85 * k, 1.0 * k, 0.3 * k, 0.9, 0)
        else:
            c, opened, f = BUTTERFLY_COLS[a.col], 0.3 + 0.9 * abs(math.cos(a.flap)), a.fade * dim
            push(a.x - opened, a.y + 0.3, c[0] * f, c[1] * f, c[2] * f, 1.0, 0)
            push(a.x + opened, a.y + 0.3, c[0] * f, c[1] * f, c[2] * f, 1.0, 0)
            push(a.x, a.y, 0.3 * f, 0.25 * f, 0.2 * f, 0.7, 0)
    for g in sim.gusts:
        f, run = 0.6 * (1 - g.age / GUST_LIFE), 4 + g.age * 26
        for k in range(-2, 3):
            y = g.y + k * 2.5 + math.sin(g.age * 6 + k) * 0.6
            for s in range(4):
                dx = run - s * 1.1 - abs(k) * 2
                push(g.x + dx, y, 0.5 * f, 0.6 * f, 0.65 * f, 0.8, 0)
                push(g.x - dx, y, 0.5 * f, 0.6 * f, 0.65 * f, 0.8, 0)


KIND_LABELS = (("petal", "petals"), ("butterfly", "butterflies"), ("leaf", "leaves"), ("flake", "snowflakes"), ("firefly", "fireflies"))


def counts(sim):
    n = {"spray": 0, "petal": 0, "leaf": 0, "flake": 0, "butterfly": 0, "firefly": 0}
    for p in sim.parts:
        n[p.kind] += 1
    for a in sim.flyers:
        n[a.kind] += 1
    return n


def status_text(sim):
    s, n = season_params(sim.t), counts(sim)
    out = "waterfall · %s · %s · spray %d" % (s["name"], "night" if night_level(sim.t, sim.mode) >= 0.5 else "day", n["spray"])
    for k, label in KIND_LABELS:
        if n[k] > 0:
            out += " · %s %d" % (label, n[k])
    return out

# ---------- scene painting (follows the page's fragment shader) ----------
RAMP = " .,:-~=+*vxo%#&W@"
BG = (4, 6, 14)
HUD_COL = (125, 130, 153)
FPS = 24
MIN_W, MIN_H = 40, 16
SCENE_TIME_WRAP = 480
MOUSE_ON, MOUSE_OFF = "\x1b[?1000h\x1b[?1006h", "\x1b[?1000l\x1b[?1006l"   # SGR click reports
MOUSE_RE = re.compile(r"\x1b\[<(\d+);(\d+);(\d+)([Mm])")
ESC_PREFIX_RE = re.compile(r"\x1b[\[O](<[\d;]*)?")

TDIM, TBRIGHT = (0.24, 0.30, 0.56), (0.42, 0.52, 0.82)
SNOW_NIGHT = 0.4                  # moonlit snow keeps some light, but less than the water, so the waterfall still stands out
SNOW_WHITE = (0.9, 0.93, 0.98)
ICE = (0.74, 0.86, 0.94)
FLOWER = (0.98, 0.9, 0.55)
WOOD = (0.6, 0.38, 0.18)
floor, sin, exp = math.floor, math.sin, math.exp


def hash2(x, y):
    """The shader's float hash: fract(p * (123.34, 456.21)), p += dot(p, p + 45.32), fract(p.x * p.y)."""
    x = (x * 123.34) % 1.0
    y = (y * 456.21) % 1.0
    d = x * (x + 45.32) + y * (y + 45.32)
    return ((x + d) * (y + d)) % 1.0


def noise(x, y):
    ix, iy = floor(x), floor(y)
    fx, fy = x - ix, y - iy
    fx = fx * fx * (3.0 - 2.0 * fx)
    fy = fy * fy * (3.0 - 2.0 * fy)
    a, b = hash2(ix, iy), hash2(ix + 1, iy)
    c, d = hash2(ix, iy + 1), hash2(ix + 1, iy + 1)
    lo = a + (b - a) * fx
    return lo + (c + (d - c) * fx - lo) * fy


def fbm(x, y, octaves=4):
    s, a = 0.0, 0.5
    for _ in range(octaves):
        s += a * noise(x, y)
        x *= 2.03
        y *= 2.03
        a *= 0.5
    return s


def mix3(a, b, k):
    return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k)


def scale3(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def mul3(a, b):
    return (a[0] * b[0], a[1] * b[1], a[2] * b[2])


def snow_on(snow, thr):
    return ss(0.0, 0.12, snow - thr)


def tint(c, bright, night):
    """The shader's nightTint: dark blue at night; water, foam and snow (bright = 1) keep more light."""
    if night <= 0:
        return c
    t = mix3(TDIM, TBRIGHT, bright)
    return mix3(c, mul3(c, t), night)


def half_fall(y, L):
    return L.fall * (1.0 + 0.35 * clamp((LIP - y) / (LIP - POOL_Y), 0.0, 1.0))


def opening(y):
    return max(0.0, POOL_Y + 12.0 - y) * 1.1


def edge_l(y, L):
    return half_fall(y, L) + 1.5 + 1.2 * sin(y * 0.45 + 0.7) + 0.7 * sin(y * 1.3 + 2.0) + opening(y)


def edge_r(y, L):
    return half_fall(y, L) + 1.5 + 1.2 * sin(y * 0.52 + 2.4) + 0.7 * sin(y * 1.1 + 0.3) + opening(y)


def ground_top(x):
    return BANK_Y + 1.2 * sin(x * 0.15 + 0.5) + 0.6 * sin(x * 0.41 + 1.7)


def far_ridge(x):
    return LIP + 7.0 + 2.5 * sin(x * 0.13 + 0.4) + 1.2 * sin(x * 0.37 + 1.1)


def d_seg(px, py, ax, ay, bx, by):
    pax, pay, bax, bay = px - ax, py - ay, bx - ax, by - ay
    h = clamp((pax * bax + pay * bay) / (bax * bax + bay * bay), 0.0, 1.0)
    return math.hypot(pax - bax * h, pay - bay * h)


# A static cell: four season colours plus the overlays that switch on by weight. Painted per frame by paint_static().
# (seasons, snow_thr, snow_col, litter_h, litter_col, flower_h)
def static_cell(seasons, snow_thr=2.0, snow_col=SNOW_WHITE, litter_h=-1.0, litter_col=None, flower_h=-1.0):
    return (seasons, snow_thr, snow_col, litter_h, litter_col, flower_h)


def paint_static(rec, w, snow, litter_thr, flower_thr, night):
    (c0, c1, c2, c3), thr, scol, lh, lcol, fh = rec
    col = (c0[0] * w[0] + c1[0] * w[1] + c2[0] * w[2] + c3[0] * w[3],
           c0[1] * w[0] + c1[1] * w[1] + c2[1] * w[2] + c3[1] * w[3],
           c0[2] * w[0] + c1[2] * w[1] + c2[2] * w[2] + c3[2] * w[3])
    if lh > litter_thr:
        col = lcol
    if fh > flower_thr:
        col = FLOWER
    sm = snow_on(snow, thr) if snow > thr else 0.0
    if sm > 0.0:
        col = mix3(col, scol, sm)
    return tint(col, SNOW_NIGHT * sm, night)


def back_cell(x, y, hc, L, cu, ru):
    """What the shader draws at (x, y) before the water: sky, far ridge, cliffs, pines, banks. Returns (kind, record)."""
    rec = ("sky", None)
    if y < far_ridge(x):
        k = 0.7 + 0.45 * fbm(x * 0.3, y * 0.6)
        rec = ("static", static_cell((scale3((0.12, 0.2, 0.2), k), scale3((0.08, 0.17, 0.13), k),
                                      scale3((0.2, 0.15, 0.12), k), scale3((0.3, 0.32, 0.38), k))))
    top = cliff_top(x, L)
    lft, rgt = x < L.cx - edge_l(y, L), x > L.cx + edge_r(y, L)
    if (lft or rgt) and y < top:
        strata, crack = fbm(x * 0.16, y * 0.85), fbm(x * 0.6 + 3.0, y * 0.2)
        shade = (0.35 + 0.55 * strata) * (0.5 if abs(crack - 0.5) < 0.025 else 1.0) * (1.0 + 0.25 * (1.0 - ss(0.0, 3.0, top - y)))
        rock = (0.7, 0.38, 0.17) if lft else (0.3, 0.22, 0.46)
        moss = (0.3, 0.42, 0.14) if lft else (0.12, 0.26, 0.18)
        green = scale3(mix3(rock, moss, 0.7 * ss(0.6, 0.68, fbm(x * 0.35 + 9.0, y * 0.35))), shade)
        rs = scale3(rock, shade)
        thr = 0.05 if top - y < 2.0 else (0.3 if fbm(x * 0.5, y * 1.6) > 0.62 else 2.0)
        rec = ("static", static_cell((green, green, rs, rs), thr, (0.95, 0.93, 0.9) if lft else (0.66, 0.7, 0.9)))
    if y > 60.0:
        for i, (px, base, h) in enumerate(L.pines):
            s, dx = (y - base) / h, x - px
            if -0.12 < s < 0.0 and abs(dx) < max(0.6, 0.5 * cu):
                rec = ("static", static_cell(((0.3, 0.18, 0.1),) * 4))
            elif 0.0 <= s < 1.0:
                tier = s * 4.0 - floor(s * 4.0)
                if abs(dx) < h * 0.34 * (1.0 - s) * (1.0 - 0.45 * tier) + max(0.3, 0.5 * cu):
                    c = scale3((0.07, 0.26, 0.12), (1.25 if dx < 0.0 else 0.75) * (0.8 + 0.4 * hash2(hc[0] * 2.1 + i, hc[1] * 2.1 + i)))
                    rec = ("static", static_cell((c,) * 4, 0.1 if tier < 0.4 else 0.6, (0.9, 0.93, 1.0)))
    gt = ground_top(x)
    if y < gt:
        n = fbm(x * 0.5, y * 0.9)
        k = (0.45 + 0.45 * n) * (0.7 if gt - y < 1.2 else 1.0)
        seasons = tuple(scale3(c, k) for c in ((0.3, 0.62, 0.2), (0.12, 0.5, 0.1), (0.5, 0.4, 0.13), (0.36, 0.38, 0.3)))
        thr, lift = 0.15 + 0.7 * fbm(x * 0.25 + 5.0, y * 0.4), 1.0
        for hx, hy, hrx, hry in L.heaps:
            dx, dy = (x - hx) / hrx, (y - hy) / hry
            e = dx * dx + dy * dy
            if e < 1.0:
                thr, lift = 0.0, 0.85 + 0.25 * dy
            elif e < 1.5 and dy < 0.0:
                lift = min(lift, 0.8)
        litter_col = mix3((0.95, 0.45, 0.08), (0.8, 0.16, 0.05), hash2(hc[0] * 3.1, hc[1] * 3.1))
        rec = ("static", static_cell(seasons, thr, scale3(SNOW_WHITE, (0.92 + 0.12 * n) * lift),
                                     hash2(hc[0] * 2.3 + 0.7, hc[1] * 2.3 + 0.7), litter_col, hash2(hc[0] * 1.7 + 0.3, hc[1] * 1.7 + 0.3)))
    return rec


def build(cols, rows, sim):
    """Everything that does not move, once per terminal size: which layer each cell shows and its static values."""
    L, Wu = sim.L, sim.Wu
    cu, ru = Wu / cols, WORLD_H / rows
    N = cols * rows
    S = {"cols": cols, "rows": rows, "cu": cu, "ru": ru, "Wu": Wu, "key": None, "clouds": {}}
    statics, sky, pool, stream, fall, foam, mist, front, crown, bench = [], [], [], [], [], [], [], [], [], []
    hf_pool = half_fall(POOL_Y, L)
    branch_w = max(0.7, 0.55 * ru)
    fork = (L.treeX + 0.06 * (L.crownY - 8.0), L.crownY - 6.0)
    limbs = ((L.crownX - L.crownRx * 0.65, L.crownY + 3.0), (L.crownX + L.crownRx * 0.6, L.crownY + 4.5),
             (L.crownX - 1.0, L.crownY + L.crownRy * 0.75))
    mx, my = Wu * 0.76, 94.0
    for r in range(rows):
        y = WORLD_H - (r + 0.5) * ru
        sky_k = clamp((y - 55.0) / 45.0, 0.0, 1.0)
        for c in range(cols):
            x = (c + 0.5) * cu
            i = r * cols + c
            hc = (c, rows - 1 - r)                     # the shader's ASCII cell index (counted from the bottom)
            kind, rec = back_cell(x, y, hc, L, cu, ru)
            water = False
            pr = math.hypot((x - L.cx) / L.poolRx, (y - POOL_Y) / POOL_RY)
            sx, sw = stream_x(y, L), stream_w(y)
            if pr < 1.0:
                water = True
                fi = fbm(x * 0.4, y * 0.8)
                kind, rec = "pool", (i, pr, mix3((0.1, 0.32, 0.46), (0.05, 0.18, 0.3), pr), fi, hc)
            elif y < POOL_Y and abs(x - sx) < sw:
                water = True
                kind, rec = "stream", (i, x, y, sx, abs(x - sx) / sw, fbm(x * 0.5, y * 0.5), hc)
            hf = half_fall(y, L)
            fx = (x - L.cx) / hf
            is_fall = POOL_Y <= y <= LIP + 0.8 and abs(fx) < 1.0
            if is_fall:
                kind, rec = "fall", (i, x, y, fx, noise(x * 2.0, y * 0.3))
            if kind == "sky":
                md = math.hypot(x - mx, y - my)
                day_n = mix3((0.07, 0.10, 0.17), (0.035, 0.05, 0.10), sky_k)
                day_w = mix3((0.09, 0.095, 0.12), (0.05, 0.055, 0.075), sky_k)
                night_c = mix3((0.018, 0.028, 0.07), (0.006, 0.01, 0.03), sky_k)
                hs = hash2(hc[0] * 1.37 + 0.5, hc[1] * 1.37 + 0.5)
                disc = 1.0 - ss(3.2, 3.6, md)
                moon = scale3((0.96, 0.95, 0.86), 0.88 + 0.12 * noise(x * 0.8, y * 0.8))
                sky.append((i, day_n, day_w, night_c, hs if hs > 0.986 else -1.0, exp(-md * md / 90.0), disc, moon, c, y))
            elif kind == "static":
                statics.append((i, rec))
            elif kind == "pool":
                pool.append(rec)
            elif kind == "stream":
                stream.append(rec)
            else:
                fall.append(rec)
            if water or is_fall:
                f = exp(-((x - L.cx) / (hf_pool * 1.6)) ** 2) * ss(POOL_Y - 4.0, POOL_Y - 1.0, y) * (1.0 - ss(POOL_Y + 0.5, POOL_Y + 5.0, y))
                if f > 0.01:
                    foam.append((i, f, x, y))
            # foreground: trunk, limbs, crown and bench (no mist over them)
            tcx = L.treeX + 0.06 * (y - 2.0)
            thw = 1.5 - 0.025 * (y - 2.0) + 1.2 * (1.0 - ss(2.0, 6.0, y))
            fg = None
            if 1.5 < y < L.crownY and abs(x - tcx) < max(thw, 0.5 * cu):
                bark = scale3((0.32, 0.2, 0.12), (0.6 + 0.6 * fbm(x * 1.5, y * 0.4)) * (1.2 if x < tcx else 0.8))
                fg = static_cell((bark,) * 4)
            if min(d_seg(x, y, fork[0], fork[1], lx, ly) for lx, ly in limbs) < branch_w:
                fg = static_cell(((0.3, 0.19, 0.11),) * 4)
            if fg:
                front.append((i, fg))
            else:
                m = exp(-((x - L.cx) / (L.poolRx * 0.85)) ** 2 - ((y - POOL_Y - 4.0) / 9.0) ** 2)
                if m > 0.01:
                    mist.append((i, m, x, y))
            cqx, cqy = (x - L.crownX) / L.crownRx, (y - L.crownY) / L.crownRy
            ce = math.hypot(cqx, cqy) + 0.3 * (fbm(x * 0.22, y * 0.22) - 0.5)
            if ce < 1.0:
                lit = clamp(0.5 + 0.35 * cqy - 0.3 * cqx + (fbm(x * 0.5 + 2.0, y * 0.5) - 0.5) * 0.9, 0.0, 1.0)
                if hash2(hc[0] * 3.7 + 1.1, hc[1] * 3.7 + 1.1) >= 0.75:
                    aut = scale3((1.0, 0.74, 0.18), 0.6 + 0.4 * lit)
                else:
                    aut = mix3((0.6, 0.1, 0.03), (0.98, 0.4, 0.06), lit)
                crown.append((i, hash2(hc[0] * 1.91 + 0.3, hc[1] * 1.91 + 0.3),
                              (mix3((0.82, 0.36, 0.58), (1.0, 0.84, 0.92), lit), mix3((0.03, 0.2, 0.05), (0.2, 0.56, 0.14), lit),
                               aut, mix3((0.45, 0.5, 0.66), (0.97, 0.98, 1.0), lit))))
            # bench: three samples down the cell, so its thin planks show even when a row is 2.5 units tall
            for oy in (0.0, -ru / 3, ru / 3):
                yy = y + oy
                bxl = x - L.benchX
                seat = 0.0 < bxl < L.benchLen and L.benchY < yy < L.benchY + 1.3
                back = 0.0 < bxl < L.benchLen and L.benchY + 2.4 < yy < L.benchY + 3.6
                post = (abs(bxl - 0.8) < max(0.5, 0.5 * cu) or abs(bxl - L.benchLen + 0.8) < max(0.5, 0.5 * cu)) and L.benchY - 2.5 < yy < L.benchY + 3.6
                if seat or back or post:
                    top_snow = (seat and yy > L.benchY + 0.7) or (back and yy > L.benchY + 3.0)
                    wood = scale3(WOOD, 0.8 + 0.3 * hash2(hc[0] * 4.3, hc[1] * 4.3))
                    bench.append((i, static_cell((wood,) * 4, 0.15 if top_snow else 2.0)))
                    break
    S.update(statics=statics, sky=sky, pool=pool, stream=stream, fall=fall, foam=foam, mist=mist, front=front,
             crown=crown, bench=bench, N=N, L=L, hf_pool=hf_pool)
    return S


def season_colours(S, sp, night):
    """Colours of the static cells for these weights; reused while the weights do not change (most frames)."""
    w = (sp["spring"], sp["summer"], sp["autumn"], sp["winter"])
    key = tuple(round(v, 3) for v in w + (sp["snow"], sp["litter"], night))
    if key == S["key"]:
        return
    S["key"] = key
    snow = sp["snow"]
    lthr = 1.0 - 0.4 * sp["litter"]
    fthr = 1.0 - 0.06 * sp["spring"]
    base = [None] * S["N"]
    for i, rec in S["statics"]:
        base[i] = paint_static(rec, w, snow, lthr, fthr, night)
    S["base"] = base
    S["front_cols"] = [(i, paint_static(rec, w, snow, lthr, fthr, night)) for i, rec in S["front"]]
    S["bench_cols"] = [(i, paint_static(rec, w, snow, lthr, fthr, night)) for i, rec in S["bench"]]
    dens = 0.92 * w[0] + 0.97 * w[1] + 0.85 * w[2] + 0.62 * w[3]
    crown = []
    for i, h, (c0, c1, c2, c3) in S["crown"]:
        if h < dens:
            col = (c0[0] * w[0] + c1[0] * w[1] + c2[0] * w[2] + c3[0] * w[3],
                   c0[1] * w[0] + c1[1] * w[1] + c2[1] * w[2] + c3[1] * w[3],
                   c0[2] * w[0] + c1[2] * w[1] + c2[2] * w[2] + c3[2] * w[3])
            crown.append((i, tint(col, SNOW_NIGHT * w[3], night)))
    S["crown_cols"] = crown


def render(S, sim):
    """Colour of every cell (0..1 floats): scene first, then the particles."""
    t = sim.t % SCENE_TIME_WRAP
    sp = season_params(sim.t)
    night = night_level(sim.t, sim.mode)
    wi, ice = sp["winter"], sp["ice"]
    season_colours(S, sp, night)
    col = S["base"][:]
    cols, rows, cu, ru, L = S["cols"], S["rows"], S["cu"], S["ru"], S["L"]

    # sky: clouds drift by whole columns (cached), stars and the moon by night
    shift = floor(t * 0.4 / cu)
    clouds = S["clouds"]
    if len(clouds) > 200000:
        clouds.clear()
    tw_t = t * 2.5
    for i, day_n, day_w, night_c, hs, glow, disc, moon, c, y in S["sky"]:
        key = (c + shift, y)
        cl = clouds.get(key)
        if cl is None:
            cl = clouds[key] = 0.05 * ss(0.55, 0.8, fbm((c + shift + 0.5) * cu * 0.05, y * 0.12))
        day = mix3(day_n, day_w, wi)
        col_i = (day[0] + cl, day[1] + cl * 1.1, day[2] + cl * 1.2)
        if night > 0.0:
            col_i = mix3(col_i, night_c, night)
            if hs > 0.0:
                col_i = mix3(col_i, scale3((0.85, 0.88, 1.0), 0.55 + 0.45 * sin(tw_t + hs * 90.0)), night)
            g = glow * night
            col_i = (col_i[0] + 0.22 * g, col_i[1] + 0.26 * g, col_i[2] + 0.42 * g)
            if disc > 0.0:
                col_i = mix3(col_i, moon, disc * night)
        col[i] = col_i

    # plunge pool, stream and waterfall
    spark_step = floor(t * 6.0) * 1.31
    ring_t = t * 5.0
    for i, pr, base, fi, hc in S["pool"]:
        c = mix3(base, (0.16, 0.24, 0.32), 0.6 * wi)
        ring = 0.6 * (0.5 + 0.5 * sin(pr * 26.0 - ring_t)) ** 6 * (1.0 - pr)
        c = (c[0] + 0.3 * ring, c[1] + 0.42 * ring, c[2] + 0.5 * ring)
        if hash2(hc[0] + spark_step, hc[1] + spark_step) > 0.985:
            c = mix3(c, (1.0, 1.0, 1.0), 0.7)
        if pr > 1.0 - 0.4 * ice * (0.7 + 0.6 * fi):
            c = scale3(ICE, 0.9 + 0.15 * fi)
        col[i] = tint(c, 1.0, night)
    for i, x, y, sx, e, fi, hc in S["stream"]:
        n = noise((x - sx) * 0.7, (y + t * 7.0) * 0.22)
        c = scale3(mix3((0.1, 0.34, 0.46), (0.06, 0.22, 0.34), e), 0.8 + 0.5 * n)
        c = mix3(c, (0.16, 0.24, 0.32), 0.6 * wi)
        if n > 0.78:
            c = mix3(c, (0.7, 0.85, 0.95), 0.6)
        if hash2(hc[0] + spark_step, hc[1] + spark_step) > 0.985:
            c = mix3(c, (1.0, 1.0, 1.0), 0.7)
        if e > 1.0 - 0.5 * ice * (0.7 + 0.6 * fi):
            c = scale3(ICE, 0.9 + 0.1 * n)
        col[i] = tint(c, 1.0, night)
    for i, x, y, fx, icen in S["fall"]:
        n1 = noise(x * 1.1, (y + t * 15.0) * 0.09)
        n2 = noise(x * 0.45 + 7.0, (y + t * 21.0) * 0.045)
        b = (0.2 + 0.6 * n1 + 0.35 * n2) * (0.72 + 0.28 * (1.0 - fx * fx)) + 0.3 * ss(LIP - 2.5, LIP, y)
        c = mix3((0.12, 0.26, 0.42), (0.9, 0.96, 1.0), clamp(b, 0.0, 1.0))
        if abs(fx) > 1.0 - 0.35 * ice * (0.6 + 0.8 * icen):
            c = scale3((0.7, 0.84, 0.95), 0.85 + 0.2 * n1)
        col[i] = tint(c, 1.0, night)
    foam_col = tint((0.92, 0.96, 1.0), 1.0, night)
    for i, f, x, y in S["foam"]:
        f *= 0.45 + 0.7 * noise(x * 0.9 + t * 1.9, y * 0.9 - t * 2.7)
        col[i] = mix3(col[i], foam_col, clamp(f, 0.0, 1.0))
    mk = 0.35 * (1.0 - 0.45 * night)
    for i, m, x, y in S["mist"]:
        m *= mk * (0.55 + 0.45 * fbm(x * 0.12 + t * 0.25, y * 0.18 - t * 0.12, 2) / 0.75)
        c = col[i]
        col[i] = (c[0] + 0.42 * m, c[1] + 0.46 * m, c[2] + 0.5 * m)
    for i, c in S["front_cols"]:
        col[i] = c
    for i, c in S["crown_cols"]:
        col[i] = c
    for i, c in S["bench_cols"]:
        col[i] = c

    # particles: solid points take their cell, glow adds around it
    Hu = WORLD_H
    glow = []

    def push(x, y, r, g, b, size, layer):
        if layer:
            glow.append((x, y, r, g, b, size))
            return
        c, rr = int(x / cu), int((Hu - y) / ru)
        if 0 <= c < cols and 0 <= rr < rows and x >= 0 and y <= Hu:
            col[rr * cols + c] = (r, g, b)

    emit(sim, push)
    for x, y, r, g, b, size in glow:
        rad = size / 2
        r0, r1 = max(0, int((Hu - y - rad) / ru)), min(rows, int((Hu - y + rad) / ru) + 1)
        c0, c1 = max(0, int((x - rad) / cu)), min(cols, int((x + rad) / cu) + 1)
        for rr in range(r0, r1):
            cy = Hu - (rr + 0.5) * ru
            for cc in range(c0, c1):
                d = math.hypot((cc + 0.5) * cu - x, cy - y) / rad
                if d < 1:
                    f = (1 - d) ** 2
                    o = col[rr * cols + cc]
                    col[rr * cols + cc] = (o[0] + r * f, o[1] + g * f, o[2] + b * f)
    return col


# ---------- output ----------
def glyphs(col, ansi):
    """Glyph by the brightest channel over the ramp, colour normalised the same way as the web ASCII pass."""
    out = []
    n = len(RAMP)
    for rr, gg, bb in col:
        lum = rr if rr > gg else gg
        lum = lum if lum > bb else bb
        idx = int(min(0.999, max(0.0, lum ** 0.75 * 1.1 if lum > 0 else 0.0)) * n)
        if not ansi:
            out.append(RAMP[idx])
            continue
        k = (0.45 + 0.75 * lum) / max(lum, 1e-3)
        out.append((min(255, int(rr * k * 255)), min(255, int(gg * k * 255)), min(255, int(bb * k * 255)), RAMP[idx]))
    return out


def status(sim, paused, W):
    line = " %s · t %.1fs%s · N D click Space R Q" % (status_text(sim), sim.t, " · paused" if paused else "")
    return line[:W].ljust(W)


def to_ansi(cells, cols, line):
    out = ["\x1b[H", "\x1b[48;2;%d;%d;%dm" % BG]
    last = None
    for k, (r, g, b, ch) in enumerate(cells):
        if k and k % cols == 0:
            out.append("\r\n")
        rgb = (r, g, b)
        if rgb != last:
            out.append("\x1b[38;2;%d;%d;%dm" % rgb)
            last = rgb
        out.append(ch)
    out.append("\r\n\x1b[38;2;%d;%d;%dm" % HUD_COL + line)
    return "".join(out)


_pending = ""   # unfinished escape sequence carried over to the next read


def read_keys(fd):
    """Return keys pressed since the last frame: names, plus ("mouse", b, x, y, down) for SGR mouse events."""
    global _pending
    fresh = ""
    while select.select([fd], [], [], 0)[0]:
        chunk = os.read(fd, 64)
        if not chunk:
            break
        fresh += chunk.decode(errors="ignore")
    data, _pending = _pending + fresh, ""
    keys, i = [], 0
    while i < len(data):
        if data[i] == "\x1b":
            if data[i + 1:i + 2] in ("[", "O") and data[i + 2:i + 3] in ("A", "B", "C", "D"):
                i += 3                                   # arrow keys do nothing here
                continue
            m = MOUSE_RE.match(data, i)
            if m:
                keys.append(("mouse", int(m[1]), int(m[2]), int(m[3]), m[4] == "M"))
                i = m.end()
                continue
            if fresh and ESC_PREFIX_RE.fullmatch(data, i):   # split mid-sequence: finish it next frame
                _pending = data[i:]
                break
            if data.startswith("\x1b[<", i):   # malformed mouse report: skip it, never treat it as Esc
                i += 3
                continue
            keys.append("esc")
        else:
            keys.append(data[i].lower())
        i += 1
    return keys


def parse_args(argv):
    ap = argparse.ArgumentParser(description="ASCII waterfall through the seasons, for the terminal.")
    ap.add_argument("--at", type=float, metavar="T", help="print one plain-text frame at T seconds (wrapped into the 48 s loop) and exit")
    ap.add_argument("--time", choices=TIME_MODES, default="auto", help="day, night, or auto (day and night alternate)")
    return ap.parse_args(argv)


def scene_size():
    W, H = shutil.get_terminal_size((100, 40))
    return W, H - 1                      # the last row is the status line


def main():
    args = parse_args(sys.argv[1:])
    mode = args.time

    def new_sim(W, rows, t0):
        return make_sim(W / (rows * 2), t0, mode)   # a terminal cell is about twice as tall as it is wide

    if args.at is not None:
        W, rows = scene_size()
        if W < MIN_W or rows < MIN_H - 1:
            print("Make the terminal at least %dx%d." % (MIN_W, MIN_H))
            return
        sim = new_sim(W, rows, args.at)
        ch = glyphs(render(build(W, rows, sim), sim), False)
        print("\n".join("".join(ch[r * W:(r + 1) * W]).rstrip() for r in range(rows)))
        print(status(sim, False, W).rstrip())
        return

    out = sys.stdout
    fd = sys.stdin.fileno()
    old = None
    if termios and sys.stdin.isatty():
        old = termios.tcgetattr(fd)
        tty.setcbreak(fd)
    out.write("\x1b[?1049h\x1b[?25l\x1b[48;2;%d;%d;%dm\x1b[2J" % BG + (MOUSE_ON if old else ""))
    sim, S, size, paused, t_keep = None, None, None, False, 0.0
    last = time.monotonic()
    try:
        while True:
            now = time.monotonic()
            dt, last = min(0.1, now - last), now
            W, rows = scene_size()
            if (W, rows) != size:
                size = (W, rows)
                out.write("\x1b[48;2;%d;%d;%dm\x1b[2J" % BG)
                if sim:
                    t_keep = sim.t
                sim = S = None
                if W >= MIN_W and rows >= MIN_H - 1:
                    sim = new_sim(W, rows, t_keep)        # a resize keeps the time, so the season carries on
                    S = build(W, rows, sim)
                last = time.monotonic()                   # building the scene is not scene time
            for k in read_keys(fd) if old else []:
                if isinstance(k, tuple):
                    _, b, x, y, down = k
                    if down and not b & 64 and not b & 3 and sim:   # left button press; wheel ignored
                        poke(sim, (x - 0.5) * S["cu"], WORLD_H - (y - 0.5) * S["ru"])
                    continue
                if k in ("q", "esc"):
                    return
                if not sim:
                    continue
                if k == " ":
                    paused = not paused
                elif k == "r":
                    sim = new_sim(W, rows, 0)
                elif k == "n":
                    sim.t = next_season_time(sim.t)
                elif k == "d":
                    mode = TIME_MODES[(TIME_MODES.index(mode) + 1) % len(TIME_MODES)]
                    sim.mode = mode
            if not sim:
                out.write("\x1b[H\x1b[38;2;255;255;255mMake the terminal at least %dx%d." % (MIN_W, MIN_H))
                out.flush()
                time.sleep(0.3)
                continue
            if not paused:
                step_sim(sim, dt)
            out.write(to_ansi(glyphs(render(S, sim), True), W, status(sim, paused, W)))
            out.flush()
            time.sleep(max(0.0, 1 / FPS - (time.monotonic() - now)))
    except KeyboardInterrupt:
        pass
    finally:
        if old:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
        out.write((MOUSE_OFF if old else "") + "\x1b[0m\x1b[2J\x1b[?25h\x1b[?1049l")
        out.flush()


if __name__ == "__main__":
    main()
