# The relief of Exolune on the CPU, in float64: the numpy port of MyPlanetEngine/Noise.hlsli, Tectonics.hlsli and
# Relief.hlsli, with the same hash, the same gradients, the same octave filtering and crease rounding. The engine's planet
# map is checked against it (tools/banc_carte.py); the erosion research (tools/hydro, level 0) and the coast survey
# (tools/cotes, through its cp.py) use it. Always the exact lattice: the GPU's float and pair splits only differ by
# float32 rounding.
#
# The large forms come from the tectonic map, which the engine computes at startup (Tectonics.cpp) and writes beside its
# executable, x64/Release/tectonique-<seed>.bin: run the engine once for a seed, then this port reads it
# (docs/spec-relief-tectonique.md, the CPU port). EXOLUNE_TECTONIQUE overrides the path, with {seed} for the seed. The
# volcanoes likewise, volcans-<seed>.bin, EXOLUNE_VOLCANS (docs/spec-volcanisme.md).
#
# Interface: the constants of PlanetSettings.hlsli, PLANET_SEED, Ctx(cell), elevation(ctx, p, extra, valleys),
# tectonic_fields(q), window(center, size_m, n), latlon(nlat, nlon), tangent_basis(p), move(p, t, metres). The level 0's
# inputs: elevation(ctx, p, valleys=False), the form before erosion; uplift(p), the rock uplift (mm/yr); erodibility(p),
# the rock's, relative (docs/spec-relief-tectonique.md, the level 0); climate(p), the climate map's fields, the year's
# precipitation (mm) among them, and humidity(precipitation), the materials' (docs/spec-climat.md).
# the rock's, relative (docs/spec-relief-tectonique.md, the level 0). The erosion (docs/spec-erosion.md): the level 0 read
# from the engine's cache, x64/Release/erosion-<seed>.bin (EXOLUNE_EROSION overrides it), erosion_map, erosion_valleys;
# elevation(ctx, p, valleys=True) carves its valleys and gullies, or with EROSION_RAVINES, step A, draws the ravines on the
# pre-erosion form instead (ReliefDetail; tools/hydro/verifie_ravines.py).
import math
import os
import numpy as np

R = 6378000.0  # m
R_KM = R / 1000.0

# The relief's settings (PlanetSettings.hlsli, first section). PLANET_SEED is read at every call.
PLANET_SEED = 0
RELIEF_WARP_TOP, RELIEF_WARP_OCTAVES, RELIEF_WARP = 800.0, 6, 30.0
RELIEF_SEGMENTS = (120.0, 0.25, 1.0)
RELIEF_TRENCH = (22.0, 6.0)
RELIEF_RIDGE_AXIS = 10.0
RELIEF_GRABEN = (25.0, 5.0)
RELIEF_TRANSFORM = (8.0, 4.0)
RELIEF_COAST = (12.0, 8.0, 40.0, 300.0)
RELIEF_COAST_SLOPE = (0.3, 2.0, 8.0)
RELIEF_COAST_NOISE = (60.0, 5.0, 0.62, 0.7)
RELIEF_RIAS = (0.6, 0.35)
RELIEF_BARRIER = (2.5, 0.6, 3.0, 0.5)
RELIEF_BARRIER_GAPS = (400.0, 15.0)
RELIEF_BARRIER_FORM = (0.6, 0.15, 4.0, 3)
RELIEF_COAST_QUIET = (0.1, 12.0)
RELIEF_DETAIL_TOP, RELIEF_OCTAVES, RELIEF_LACUNARITY = 50.0, 12, 2.11
RELIEF_DETAIL_WARP = (60.0, 5.0)
RELIEF_ORIENTED_OCTAVES, RELIEF_ORIENTATION = 3, (2.5, 450.0)
RELIEF_FOLD, RELIEF_FOLD_SETS = (26.0, 0.35, 150.0, 1.0), (2.0, 120.0)
RELIEF_FOLD_SADDLES, RELIEF_FOLD_REACH = (0.8, 50.0), (500.0, 800.0, 0.5, 0.7)
RELIEF_EROSION, RELIEF_RIDGE_EROSION = 1.5, 0.5
RELIEF_OLD_CREASE = 0.3
RELIEF_MESAS = (350.0, 12.0, 7.0)
RELIEF_MESA_STEP, RELIEF_RISER = 120.0, (0.1, 0.6)
RELIEF_BADLANDS = (45.0, 0.6, 6.0)
RELIEF_HIGHEST = (8000.0, 1000.0)
VOLCANO_FLOWS = (1.5, 0.25, 40.0, 15.0)
VOLCANO_CONES = 2.5
CONE_MAX_RADIUS, CONE_MAX_STRETCH, CONE_FIELD_REACH = 0.86, 1.24, 1.15
VOLCANO_REEF = (4.5, -12.0, 1.5)
VOLCANO_LOBES = (0.12, 0.1, 0.35)
EROSION_JITTER, EROSION_REACH = 0.3, 0.6
EROSION_FLOOR = (2.0, 0.002, 15.0)
EROSION_WALLS = (0.25, 0.65)
EROSION_GLACIER, EROSION_GLACIER_WALLS = (600.0, 0.4, 0.3, 22.0), 0.85
EROSION_SMOOTH, EROSION_COARSE = 60.0, 20.0
EROSION_GULLY_FIRST, EROSION_GULLY_SHARE, EROSION_GULLY, EROSION_GULLY_PERIODS = 2, 0.85, (0.02, 0.15, 0.1), 2
EROSION_GULLY_FORK = 0.3
EROSION_GULLY_CRITICAL = 1.25
EROSION_GULLY_ROCK = 2.74747742
EROSION_GULLY_MANTLE = (0.3, 1.0)
EROSION_GULLY_ROCK_RELIEF = (600.0, 1400.0)
EROSION_GLACIAL_SHARPEN = 0.2
EROSION_GLACIAL_BAND = 600.0
EROSION_WARP, EROSION_WALL_RELIEF = (40.0, 2.0), 0.35
EROSION_DELTA, EROSION_DELTA_DISCHARGE, EROSION_DELTA_FRONT = (60.0, 0.3, 1.6, 3.0), 300.0, 0.05
EROSION_FAN = (120.0, 0.2, 0.03)
EROSION_CLIFF_RETREAT = (1.0, 1.2, 3.0, 0.45)
EROSION_CLIFF_NOISE = 2.4
EROSION_CLIFF_BAY = (-12.0, -6.0)
EROSION_CLIFF_REACH = (1.0, 0.5, 8.0)
EROSION_CLIFF_SEA = (50.0, 0.25)
EROSION_CLIFF_HEIGHT = (8.0, 400.0)
EROSION_CLIFF_SLOPE_KM = 9.0
EROSION_CLIFF_FACE = 0.1
EROSION_CLIFF_SCREE = (0.7002, 0.22)
EROSION_CLIFF_PLATFORM = (-1.0, 0.02, 4.0)
EROSION_CLIFF_STACK = (0.065, 0.8, 1.4)
EROSION_CLIFF_WAVES = (0.28, 1.6)
# Step A (PlanetSettings.hlsli): the ravines on the pre-erosion form, the network's valleys, water and deposits off.
EROSION_RAVINES = True
RAVINE_PERIODS = (5000.0, 11)
RAVINE_CLIFF = (15.0, 0.5, 0.8)
RAVINE_SLOPE = (0.05, 0.3)
RAVINE_SHAPE = (0.15, 0.8, 0.8, 0.2)
RAVINE_STEER = (0.5, 1.0)
RAVINE_ROUNDING = (2.0, 0.1)
RAVINE_LAND = (0.0, 50.0)
RAVINE_ROCK = (0.5, 2.0)
RAVINE_WET = (0.6, 1.0)
RAVINE_PLAINS = 0.6
RAVINE_SEED = 20
# Step B (PlanetSettings.hlsli, the corridors): EROSION_RIVERS, on step A; the RIVER_* settings, as the engine's.
EROSION_RIVERS = True
RIVER_Q = (100.0, 300.0, 450.0)
RIVER_FLOOR = (230.0, 0.4, 4000.0, 0.35)
RIVER_FLOOR_ROCK = 0.5
RIVER_FLOOR_LOG2 = (-3.0, 1.0)
RIVER_VALLEY_NOISE = (12000.0, 1.0, 0.5)
RIVER_REACH = 8500.0
RIVER_WALL = (0.15, 0.5, 3000.0)
RIVER_SPURS = (0.6, 60.0, 0.6)
RIVER_CONFINEMENT = (0.25, 3.0)
RIVER_MEANDER = (40000.0, 12.0, 0.1, 0.05)
RIVER_CHANNEL_WAVE = 10000.0
RIVER_SPLIT = 6.0
RIVER_OFFSET_MAX = 2500.0
RIVER_SINUOUS = (0.02, 0.15, 0.3)
RIVER_WIDTH_NOISE = (1500.0, 0.9)
RIVER_BANK = 0.5
RIVER_BANK_DETAIL = (180.0, 0.7)
RIVER_BANK_SHOULDER = (2.0, 4.0)
RIVER_BANK_EDGE = (25.0, 0.25)
RIVER_CONFLUENCE = (0.5, 9.0)
RIVER_MOUTH = (2.0, 8.0, 600.0)
RIVER_CONTACT = (256.0, 25.0, 80.0)
RIVER_DELTA = (800.0, 2500.0, 14.0, 1800.0)
RIVER_STEEP_BANK = 3.0
RIVER_EXTEND = (15000.0, 12000.0, 0.15)
RIVER_JUNCTION = (12.0, 55.0)
RIVER_FLOODPLAIN = (0.2, 200.0)
RIVER_CAP_CELL = 500.0
RIVER_CAP_SAMPLES = 33
RIVER_SEED = 40
MAX_TERRAIN_HEIGHT = 10000.0
NO_LIMIT = 3.4e38
CREASE_ROUNDING = 2.0
CREASE_MIN_CELL = 2.0
MESH_BAND_LIMIT = 2.0

# The noise's own constants (Noise.hlsli): its deviation, its scale per quality, the means of the filtered signals.
SIGMA = 0.4
SCALE = {False: 2.1935, True: 2.0961}  # standard, best
MEAN_BILLOW = {False: -0.3503, True: -0.3448}  # 2 E|n| - 1
MEAN_RIDGED = {False: 0.5103, True: 0.5048}  # E[(1 - |n|)^2]
MEAN_VORONOI = -0.0550


class Ctx:
    """The filtering state of a window: its cell in metres; None, no filtering."""

    def __init__(self, cell=None):
        self.maxf = NO_LIMIT if cell is None else R / (MESH_BAND_LIMIT * cell)
        self.creasef = NO_LIMIT if cell is None else R / (MESH_BAND_LIMIT * max(cell, CREASE_MIN_CELL))

    def capped(self, f):
        c = Ctx()
        c.maxf, c.creasef = min(self.maxf, f), self.creasef
        return c


# --- The hash: xxHash32's rounds, nested axis by axis, then its avalanche; 32-bit integers that wrap. ---
_P1, _P2, _P3, _P4, _P5 = (np.uint32(x) for x in (0x9E3779B1, 0x85EBCA77, 0xC2B2AE3D, 0x27D4EB2F, 0x165667B1))
_ONE = np.uint32(1)


def _round(h, v):
    h = h + v * _P2
    h = (h << np.uint32(13)) | (h >> np.uint32(19))
    return h * _P1


def _mix(h):
    h = h ^ (h >> np.uint32(15))
    h = h * _P2
    h = h ^ (h >> np.uint32(13))
    h = h * _P3
    return h ^ (h >> np.uint32(16))


def _seed_term(seed):
    return np.uint32((int(seed) * 0x27D4EB2F) & 0xFFFFFFFF)


def _u32(c):
    return (c & 0xFFFFFFFF).astype(np.uint32)


def _corner_hashes(c):
    """The 8 corners of the cells c (n, 3) int64, bit 0 for x + 1, bit 1 for y + 1, bit 2 for z + 1."""
    x, y, z = _u32(c[:, 0]), _u32(c[:, 1]), _u32(c[:, 2])
    a0, a1 = _round(_P5, x), _round(_P5, x + _ONE)
    b = (_round(a0, y), _round(a1, y), _round(a0, y + _ONE), _round(a1, y + _ONE))
    return [_round(h, z) for h in b] + [_round(h, z + _ONE) for h in b]


def _gradient_table():
    # 256 unit vectors on a Fibonacci spiral, rounded to float32 as in Noise.hlsli.
    i = np.arange(256, dtype=np.float64)
    z = 1.0 - (2.0 * i + 1.0) / 256.0
    r = np.sqrt(1.0 - z * z)
    a = i * (math.pi * (3.0 - math.sqrt(5.0)))
    return np.stack([r * np.cos(a), r * np.sin(a), z], 1).astype(np.float32)


GRADIENTS = _gradient_table()
_G = GRADIENTS.astype(np.float64)
_SHIFT_STEP = np.array([0.7548776662, 0.5698402910, 0.4142135624], np.float32)


def _shift(o):
    # Each octave's lattice shifted by a fraction of a cell (docs/principes.md), computed in float32 as on the GPU.
    s = np.float32(o) * _SHIFT_STEP
    return (s - np.floor(s)).astype(np.float64)


def _lattice(p, f, o):
    x = p * f
    c = np.floor(x)
    q = x - c + _shift(o)
    fl = np.floor(q)
    return (c + fl).astype(np.int64), q - fl


def _fade(q, best):
    return q * q * q * (q * (q * 6.0 - 15.0) + 10.0) if best else q * q * (3.0 - 2.0 * q)


def _gradient(hashes, q, seed, best, s=None):
    k = _seed_term(seed)
    r = q - 1.0
    v = []
    for i, h in enumerate(hashes):
        g = _G[_mix(h + k) >> np.uint32(24)]
        v.append(g[:, 0] * (r[:, 0] if i & 1 else q[:, 0]) + g[:, 1] * (r[:, 1] if i & 2 else q[:, 1])
                 + g[:, 2] * (r[:, 2] if i & 4 else q[:, 2]))
    s = _fade(q, best) if s is None else s
    x0 = [v[j] + s[:, 0] * (v[j + 1] - v[j]) for j in (0, 2, 4, 6)]
    y0 = [x0[j] + s[:, 1] * (x0[j + 1] - x0[j]) for j in (0, 2)]
    return (y0[0] + s[:, 2] * (y0[1] - y0[0])) * SCALE[best]


def gradient_noise(p, seed, best=False, o=0):
    """One octave at the lattice point p (n, 3), unscaled frequency."""
    c, q = _lattice(np.asarray(p, np.float64), 1.0, o)
    return _gradient(_corner_hashes(c), q, seed, best)


def _value(h, seed):
    return (_mix(h + _seed_term(seed)) >> np.uint32(8)).astype(np.float64) * (2.0 / 16777216.0) - 1.0


# --- The bricks. ---
def _weight(ctx, f):
    return min(max(2.0 - 2.0 * f / ctx.maxf, 0.0), 1.0)


_PHI0 = 1.0 / math.sqrt(2.0 * math.pi)


def _excess(e):
    """The mean excess of the rounded |x| over |x|, for a normal noise of deviation SIGMA."""
    if e <= 0.0:
        return 0.0
    s, s2 = SIGMA, SIGMA * SIGMA
    if e < s:
        e2 = e * e
        return _PHI0 / s * e2 * (1.0 / 3.0 - e2 / (60.0 * s2) + e2 * e2 / (840.0 * s2 * s2) - e2 ** 3 / (12096.0 * s2 ** 3))
    u = e / s
    er, ph = math.erf(u / math.sqrt(2.0)), _PHI0 * math.exp(-0.5 * u * u)
    return s2 / (2.0 * e) * (er - 2.0 * u * ph) + 0.5 * e * er - 2.0 * s * (_PHI0 - ph)


def _crease(ctx, x, f):
    e = CREASE_ROUNDING * f / ctx.creasef
    a = np.abs(x)
    if e <= 0.0:
        return a
    return np.where(a >= e, a, 0.5 * (x * x / e + e)) - _excess(e)


def fbm(ctx, p, f, lac, n, seed, best):
    out, amp = np.zeros(len(p)), 1.0
    for o in range(n):
        w = _weight(ctx, f)
        if w <= 0.0:
            break
        c, q = _lattice(p, f, o)
        out += amp * w * _gradient(_corner_hashes(c), q, seed + o, best)
        f *= lac
        amp *= 0.5
    return out


def billow(ctx, p, f, lac, n, seed, best):
    out, amp = np.full(len(p), 0.5), 1.0
    for o in range(n):
        w = _weight(ctx, f)
        if w > 0.0:
            c, q = _lattice(p, f, o)
            b = 2.0 * _crease(ctx, _gradient(_corner_hashes(c), q, seed + o, best), f) - 1.0
            out += amp * (MEAN_BILLOW[best] + w * (b - MEAN_BILLOW[best]))
        else:
            out += amp * MEAN_BILLOW[best]
        f *= lac
        amp *= 0.5
    return out


def ridged(ctx, p, f, lac, n, seed, best, raw=None):
    out, chain, spectral = np.zeros(len(p)), np.ones(len(p)), 1.0
    for o in range(n):
        w = _weight(ctx, f)
        if w > 0.0:
            c, q = _lattice(p, f, o)
            g = _gradient(_corner_hashes(c), q, seed + o, best)
            if raw is not None and o == 0:
                raw.append(g)
            r = (1.0 - _crease(ctx, g, f)) ** 2
            r = MEAN_RIDGED[best] + w * (r - MEAN_RIDGED[best])
        else:
            r = np.full(len(p), MEAN_RIDGED[best])
            if raw is not None and o == 0:
                raw.append(np.full(len(p), np.nan))
        r = r * chain
        chain = np.clip(2.0 * r, 0.0, 1.0)
        out += r * spectral
        f *= lac
        spectral /= lac
    return 1.25 * out - 1.0


def voronoi(ctx, p, f, seed):
    w = _weight(ctx, f)
    if w <= 0.0:
        return np.full(len(p), MEAN_VORONOI)
    c, q = _lattice(p, f, 0)
    x, y, z = _u32(c[:, 0]), _u32(c[:, 1]), _u32(c[:, 2])
    best = np.full(len(p), np.inf)
    for dz in range(-2, 3):
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                h = _round(_round(_round(_P5, x + np.uint32(dx & 0xFFFFFFFF)), y + np.uint32(dy & 0xFFFFFFFF)),
                           z + np.uint32(dz & 0xFFFFFFFF))
                d0 = dx + _value(h, seed) - q[:, 0]
                d1 = dy + _value(h, seed + 1) - q[:, 1]
                d2 = dz + _value(h, seed + 2) - q[:, 2]
                best = np.minimum(best, d0 * d0 + d1 * d1 + d2 * d2)
    v = math.sqrt(3.0) * np.sqrt(best) - 1.0
    return MEAN_VORONOI + w * (v - MEAN_VORONOI)


def turbulence(ctx, p, f, power, n, seed):
    """The point displaced by three fBm of lacunarity 2, one per axis, sharing the lattice and the blend."""
    if _weight(ctx, f) <= 0.0:
        return p
    d, amp = np.zeros_like(p), 1.0
    for o in range(n):
        w = _weight(ctx, f)
        if w <= 0.0:
            break
        c, q = _lattice(p, f, o)
        h, s = _corner_hashes(c), _fade(q, False)
        for a in range(3):
            d[:, a] += amp * w * _gradient(h, q, seed + 16 * a + o, False, s)
        f *= 2.0
        amp *= 0.5
    return p + power * d


def turbulence_jacobian(ctx, p, f, power, n, seed):
    """RlTurbulenceJacobian: the displaced point's derivatives (n, 3, 3), [i, j] its axis i along the point's axis j."""
    j = np.broadcast_to(np.eye(3), (len(p), 3, 3)).copy()
    if _weight(ctx, f) <= 0.0:
        return j
    amp = 1.0
    for o in range(n):
        w = _weight(ctx, f)
        if w <= 0.0:
            break
        c, q = _lattice(p, f, o)
        h = _corner_hashes(c)
        for a in range(3):
            j[:, a] += power * amp * w * f * gradient_noise_d(c, q, seed + 16 * a + o, h, False)[1]
        f *= 2.0
        amp *= 0.5
    return j


def gradient_noise_d(cell, q, seed, hashes=None, best=True):
    """One octave and its gradient against the lattice coordinates, as RlGradientNoiseD (Noise.hlsli), best quality, or
    standard as RlCornersD: (value, gradient (n, 3)), the cell (n, 3) int64 and the remainder q (n, 3); hashes, the
    cell's corners already hashed, q then in [0, 1)."""
    fl = np.floor(q)
    cell, q = cell + fl.astype(np.int64), q - fl
    h = _corner_hashes(cell) if hashes is None else hashes
    k = _seed_term(seed)
    g = [_G[_mix(x + k) >> np.uint32(24)] for x in h]  # bit 0 x + 1, bit 1 y + 1, bit 2 z + 1
    r = q - 1.0
    n = []
    for i in range(8):
        d = np.stack([r[:, 0] if i & 1 else q[:, 0], r[:, 1] if i & 2 else q[:, 1], r[:, 2] if i & 4 else q[:, 2]], 1)
        n.append((g[i] * d).sum(1))
    s = _fade(q, best)
    ds = 30.0 * q * q * r * r if best else -6.0 * q * r
    n000, n100, n010, n110, n001, n101, n011, n111 = n
    g000, g100, g010, g110, g001, g101, g011, g111 = g
    k1, k2, k3 = n100 - n000, n010 - n000, n001 - n000
    k4, k5, k6 = n000 - n100 - n010 + n110, n000 - n010 - n001 + n011, n000 - n100 - n001 + n101
    k7 = n100 + n010 + n001 + n111 - n000 - n110 - n101 - n011
    a1, a2, a3 = g100 - g000, g010 - g000, g001 - g000
    a4, a5, a6 = g000 - g100 - g010 + g110, g000 - g010 - g001 + g011, g000 - g100 - g001 + g101
    a7 = g100 + g010 + g001 + g111 - g000 - g110 - g101 - g011
    sx, sy, sz = s[:, 0:1], s[:, 1:2], s[:, 2:3]
    value = (n000 + k1 * s[:, 0] + k2 * s[:, 1] + k3 * s[:, 2] + k4 * s[:, 0] * s[:, 1] + k5 * s[:, 1] * s[:, 2]
             + k6 * s[:, 2] * s[:, 0] + k7 * s[:, 0] * s[:, 1] * s[:, 2])
    grad = (g000 + a1 * sx + a2 * sy + a3 * sz + a4 * sx * sy + a5 * sy * sz + a6 * sz * sx + a7 * sx * sy * sz
            + ds * np.stack([k1 + k4 * s[:, 1] + k6 * s[:, 2] + k7 * s[:, 1] * s[:, 2],
                             k2 + k5 * s[:, 2] + k4 * s[:, 0] + k7 * s[:, 2] * s[:, 0],
                             k3 + k6 * s[:, 0] + k5 * s[:, 1] + k7 * s[:, 0] * s[:, 1]], 1))
    return value * SCALE[best], grad * SCALE[best]


# --- The tectonic map (MyPlanetEngine/Tectonics.h, Tectonics.hlsli), read from the engine's cache. ---
# The engine computes it at startup and writes it beside its executable, tectonique-<seed>.bin: a header, then RGBA half
# floats, per face 5 slices of (size + 2 pad)^2 texels, each face padded with the fields beyond its edges: the relief's
# three, then slice 3, the views' (age, margin, uplift, suture), slice 4 the erodibility, at full resolution.
_REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
TECTONIC_CACHE = os.environ.get("EXOLUNE_TECTONIQUE", os.path.join(_REPO, "x64", "Release", "tectonique-{seed}.bin"))
_maps = {}

# Each face's normal and texel axes, D3D's cube map layout.
_FN = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], np.float64)
_FS = np.array([[0, 0, -1], [0, 0, 1], [1, 0, 0], [1, 0, 0], [1, 0, 0], [-1, 0, 0]], np.float64)
_FT = np.array([[0, -1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1], [0, -1, 0], [0, -1, 0]], np.float64)
TECTONIC_BLEND = 1.5  # texels


def tectonic_map(seed=None):
    """The map of the seed (PLANET_SEED by default): (texels (6, 5, w, w, 4) float32, size, pad)."""
    seed = PLANET_SEED if seed is None else seed
    if seed not in _maps:
        path = TECTONIC_CACHE.format(seed=seed)
        if not os.path.exists(path):
            raise FileNotFoundError(f"{path}: run the engine once with this seed, it writes its tectonic map there")
        raw = open(path, "rb").read()
        assert raw[:8] == b"EXOTECT2", f"{path}: an older map, run the engine again"
        s, n, pad, slices, faces = (int(x) for x in np.frombuffer(raw[8:28], np.uint32))
        w = n + 2 * pad
        tex = np.frombuffer(raw[28:], np.float16).astype(np.float32).reshape(faces, slices, w, w, 4)
        _maps[seed] = (tex, n, pad)
    return _maps[seed]


def _weights(f):
    g, f2 = 1.0 - f, f * f
    w = np.stack([g * g * g, 3.0 * f2 * f - 6.0 * f2 + 4.0, -3.0 * f2 * f + 3.0 * f2 + 3.0 * f + 1.0, f2 * f], 1) / 6.0
    dw = np.stack([-g * g, 3.0 * f2 - 4.0 * f, -3.0 * f2 + 2.0 * f + 1.0, f2], 1) * 0.5
    return w, dw


def _face_read(tex, n, pad, q, face, slices):
    """The cubic B-spline of the slices at q on its face `face` (n,), its own texels; in 3D, the gradients of slice 0's x,
    slice 2's x and slice 2's y, as TectonicFace."""
    m = (q * _FN[face]).sum(1)
    x = ((q * _FS[face]).sum(1) / m + 1.0) * 0.5 * n - 0.5 + pad
    y = ((q * _FT[face]).sum(1) / m + 1.0) * 0.5 * n - 0.5 + pad
    cx, cy = np.floor(x), np.floor(y)
    wx, dx = _weights(x - cx)
    wy, dy = _weights(y - cy)
    ix, iy = cx.astype(np.int64) - 1, cy.astype(np.int64) - 1
    w = tex.shape[2]
    out = {s: np.zeros((len(q), 4)) for s in slices}
    g = {k: np.zeros((len(q), 2)) for k in ("forms", "side", "orientation")}
    for j in range(4):
        yy = np.clip(iy + j, 0, w - 1)
        for i in range(4):
            xx = np.clip(ix + i, 0, w - 1)
            k = (wx[:, i] * wy[:, j])[:, None]
            for s in slices:
                v = tex[face, s, yy, xx]
                out[s] += k * v
                for name, sl, ch in (("forms", 0, 0), ("side", 2, 0), ("orientation", 2, 1)):
                    if s == sl:
                        g[name][:, 0] += dx[:, i] * wy[:, j] * v[:, ch]
                        g[name][:, 1] += wx[:, i] * dy[:, j] * v[:, ch]
    grads = {k: (v[:, 0:1] * _FS[face] + v[:, 1:2] * _FT[face]) * (0.5 * n) for k, v in g.items()}
    # Convert the rock per texel, before interpolation, as TectonicFace. The GPU has no erodibility slice.
    out["erodibility"] = np.zeros(len(q))
    if 0 in slices and 2 in slices:
        resistance = np.array([1.0, 0.6, 1.0, 1.6, 0.45, 0.25])
        for j in range(4):
            yy = np.clip(iy + j, 0, w - 1)
            for i in range(4):
                xx = np.clip(ix + i, 0, w - 1)
                rock = np.minimum((tex[face, 2, yy, xx, 2] + 0.5).astype(int) % 8, 5)
                out["erodibility"] += wy[:, j] * wx[:, i] * resistance[rock] * (1.0 + np.clip(-tex[face, 0, yy, xx, 3], 0.0, 1.0))
    return out, grads


def tectonic_fields(q, slices=(0, 1, 2), seed=None):
    """The map's fields at the directions q (n, 3), as TectonicFields (Tectonics.hlsli): a dictionary slice -> (n, 4),
    and the gradients (n, 3) of slice 0's x, 'forms_gradient', of slice 2's x, 'gradient', and y, 'orientation_gradient';
    the faces blended near their edges."""
    tex, n, pad = tectonic_map(seed)
    q = np.asarray(q, np.float64)
    a = np.abs(q)
    axis = np.argmax(a, 1)  # ties: x, then y, as the shader
    rows = np.arange(len(q))
    largest = a[rows, axis]
    start = 1.0 - 2.0 * TECTONIC_BLEND / n
    face = 2 * axis + (q[rows, axis] < 0.0)
    total = np.ones(len(q))
    sums, grads = _face_read(tex, n, pad, q, face, slices)
    for k in (1, 2):
        other = (axis + k) % 3
        t = np.clip((a[rows, other] / largest - start) / (1.0 - start), 0.0, 1.0)
        w = t * t * (3.0 - 2.0 * t)
        sel = w > 0.0
        if not sel.any():
            continue
        f2 = 2 * other[sel] + (q[sel, other[sel]] < 0.0)
        o, g = _face_read(tex, n, pad, q[sel], f2, slices)
        for s in slices:
            sums[s][sel] += w[sel, None] * o[s]
        sums["erodibility"][sel] += w[sel] * o["erodibility"]
        for name in grads:
            grads[name][sel] += w[sel, None] * g[name]
        total[sel] += w[sel]
    out = {s: sums[s] / total[:, None] for s in slices}
    out["erodibility"] = sums["erodibility"] / total
    out["forms_gradient"] = grads["forms"] / total[:, None]
    out["gradient"] = grads["side"] / total[:, None]
    out["orientation_gradient"] = grads["orientation"] / total[:, None]
    return out


def uplift(p, seed=None):
    """The rock uplift (mm/yr) at the unit vectors p (n, 3), the level 0's: the large forms' own, a share of their
    convergence where they rise, < 0 in the forelands and the grabens (Tectonics.cpp)."""
    return tectonic_fields(p, (3,), seed)[3][:, 2]


def erodibility(p, seed=None):
    """The rock's erodibility at the unit vectors p (n, 3), relative to the young chains', 0.25 on the shields to 3 in the
    soft sediments (Tectonics.cpp, kErodibility)."""
    return tectonic_fields(p, (4,), seed)[4][:, 0]


# --- The climate map (MyPlanetEngine/Climate.h, Climate.hlsli), read from the engine's cache. ---
# The engine computes it at startup from the tectonic map and writes it beside its executable, climat-<seed>.bin: a header,
# then per texel the fields of CLIMATE_FIELDS as float32, face by face, row by row. EXOLUNE_CLIMAT overrides the path.
CLIMATE_CACHE = os.environ.get("EXOLUNE_CLIMAT", os.path.join(_REPO, "x64", "Release", "climat-{seed}.bin"))
CLIMATE_FIELDS = ("precipitation", "temperature", "amplitude", "summer", "wind_east", "wind_north", "continentality",
                  "upwelling")
_climates = {}


def climate_map(seed=None):
    """The climate map of the seed (PLANET_SEED by default): (fields (6, n, n, channels) float32, n)."""
    seed = PLANET_SEED if seed is None else seed
    if seed not in _climates:
        path = CLIMATE_CACHE.format(seed=seed)
        if not os.path.exists(path):
            raise FileNotFoundError(f"{path}: run the engine once with this seed, it writes its climate map there")
        raw = open(path, "rb").read()
        assert raw[:8] == b"EXOCLIM1", f"{path}: an older map, run the engine again"
        s, n, channels, faces = (int(x) for x in np.frombuffer(raw[8:24], np.uint32))
        _climates[seed] = (np.frombuffer(raw[24:], np.float32).reshape(faces, n, n, channels), n)
    return _climates[seed]


def _cube_cell(q, n):
    """The face holding each direction q (n, 3), D3D's choice, and q's texel coordinates on it, texel i's centre at i."""
    axis = np.argmax(np.abs(q), 1)
    rows = np.arange(len(q))
    face = 2 * axis + (q[rows, axis] < 0.0)
    m = (q * _FN[face]).sum(1)
    return face, ((q * _FS[face]).sum(1) / m + 1.0) * 0.5 * n - 0.5, ((q * _FT[face]).sum(1) / m + 1.0) * 0.5 * n - 0.5


def climate(p, seed=None):
    """The climate map's fields at the directions p (n, 3), as Climate::At: bilinear on the face holding p, the texels past
    its edge taken on the next face. A dictionary CLIMATE_FIELDS -> (n,): precipitation (mm/yr), temperature (C, the
    year's mean at sea level, the ground's 5 C colder per km), amplitude (C, the seasons' half), summer (the rain's share
    in the warm half-year), wind_east and wind_north (m/s), continentality (0 to 1), upwelling (C, <= 0)."""
    cells, n = climate_map(seed)
    q = np.asarray(p, np.float64)
    face, x, y = _cube_cell(q, n)
    fx, fy = np.floor(x), np.floor(y)
    u, v = x - fx, y - fy
    out = np.zeros((len(q), cells.shape[3]))
    for k in range(4):
        ii, jj = fx.astype(np.int64) + (k & 1), fy.astype(np.int64) + (k >> 1)
        f, i, j = face.copy(), ii.copy(), jj.copy()
        past = (ii < 0) | (jj < 0) | (ii >= n) | (jj >= n)
        if past.any():
            s_ = (ii[past] + 0.5) * 2.0 / n - 1.0
            t_ = (jj[past] + 0.5) * 2.0 / n - 1.0
            d = _FN[face[past]] + s_[:, None] * _FS[face[past]] + t_[:, None] * _FT[face[past]]
            f2, x2, y2 = _cube_cell(d, n)
            f[past] = f2
            i[past] = np.clip(np.floor(x2 + 0.5), 0, n - 1).astype(np.int64)
            j[past] = np.clip(np.floor(y2 + 0.5), 0, n - 1).astype(np.int64)
        w = ((u if k & 1 else 1.0 - u) * (v if k >> 1 else 1.0 - v))[:, None]
        out += w * cells[f, j, i]
    return {name: out[:, k] for k, name in enumerate(CLIMATE_FIELDS)}


def humidity(precipitation):
    """The humidity the materials and the plants read (Climate.hlsli): the log of the year's precipitation from 100 to
    3 000 mm, 0 to 1."""
    return np.clip(np.log(np.maximum(precipitation, 1.0) / 100.0) / np.log(30.0), 0.0, 1.0)


# --- The volcanoes (MyPlanetEngine/Volcanoes.hlsli), read from the engine's file, volcans-<seed>.bin: a header, the
# volcanoes (Tectonics::Volcano, 52 bytes), their index. The port evaluates every volcano within its reach of each point,
# which is what the index lists. ---
VOLCANO_CACHE = os.environ.get("EXOLUNE_VOLCANS", os.path.join(_REPO, "x64", "Release", "volcans-{seed}.bin"))
VOLCANO_DTYPE = np.dtype([("at", "<f4", 3), ("radius", "<f4"), ("height", "<f4"), ("shape", "<f4"), ("crater", "<f4"),
                          ("depth", "<f4"), ("top", "<f4"), ("reef", "<f4"), ("cones", "<f4"), ("fresh", "<f4"),
                          ("seed", "<u4")])
VOLCANO_NO_TOP, VOLCANO_REACH = 1e8, (1.7, 80.0)
_volcanoes = {}


def volcanoes(seed=None):
    """The volcanoes of the seed (PLANET_SEED by default), a structured array (VOLCANO_DTYPE)."""
    seed = PLANET_SEED if seed is None else seed
    if seed not in _volcanoes:
        path = VOLCANO_CACHE.format(seed=seed)
        if not os.path.exists(path):
            raise FileNotFoundError(f"{path}: run the engine once with this seed, it writes its volcanoes there")
        raw = open(path, "rb").read()
        assert raw[:8] == b"EXOVOLC1", f"{path}: an older file, run the engine again"
        count = int(np.frombuffer(raw[12:16], np.uint32)[0])
        _volcanoes[seed] = np.frombuffer(raw[28:28 + count * 52], VOLCANO_DTYPE)
    return _volcanoes[seed]


def _profile(x, shape):
    strato = np.exp(-3.0 * x) * (1.0 - _smooth(0.7, 1.3, x))
    shield = (1.0 - np.clip(x, 0.0, 1.0) ** 1.3) * (1.0 - _smooth(0.6, 1.0, x))
    return strato + (shield - strato) * shape


def _over(t):
    """1 - Phi(t)."""
    return 0.5 * np.vectorize(math.erfc)(np.asarray(t, np.float64) / math.sqrt(2.0))


def _vseed(v, k=0):
    return (int(v["seed"]) + k) & 0xFFFFFFFF


def _flows(ctx, xy, r, v, radius, cell_km):
    """VolcanoFlows: (thickness (n,), share (n,))."""
    x = r / radius
    env = _smooth(np.maximum(0.25 * radius, v["crater"]), np.maximum(0.4 * radius, v["crater"] + 0.1 * radius), r) * (1.0 - _smooth(1.0, 1.15, x))
    n = len(r)
    if v["fresh"] <= 0.0 or not (env > 0.0).any():
        return np.zeros(n), np.zeros(n)
    across = VOLCANO_FLOWS[0] * (1.0 + v["shape"])
    k = 0.5 * radius / across
    wide = np.maximum(r, 0.05 * radius) / k
    w = np.clip(2.0 - 2.0 * (R_KM / wide) / ctx.maxf, 0.0, 1.0)
    threshold = -0.6 + 1.9 * x
    e = np.maximum(0.6, 5.0 * cell_km / wide)
    lobe = _over(threshold + 0.5 * e)
    sel = w > 0.0
    if sel.any():
        c = xy[sel] / np.maximum(r[sel], 1e-4)[:, None]
        q = np.stack([k[sel] * c[:, 0], k[sel] * c[:, 1], r[sel] / np.maximum(VOLCANO_FLOWS[1] * radius[sel], 3.0)], 1) + [0.5, 0.25, 0.125]
        coarse = q * [0.4, 0.4, 1.5]
        q[:, 0] += 0.5 * gradient_noise(coarse, _vseed(v, 1), False) / SIGMA
        q[:, 1] += 0.5 * gradient_noise(coarse, _vseed(v, 2), False) / SIGMA
        nz = gradient_noise(q, _vseed(v), True) / SIGMA
        t = np.clip((nz - threshold[sel]) / e[sel], 0.0, 1.0)
        lobe[sel] = lobe[sel] + (t * t * (3.0 - 2.0 * t) - lobe[sel]) * w[sel]
    share = lobe * env
    thick = v["fresh"] * (VOLCANO_FLOWS[2] + (VOLCANO_FLOWS[3] - VOLCANO_FLOWS[2]) * v["shape"])
    return thick * env * (lobe - _over(threshold + 0.5 * e)), share


def _cone_density(xy, v, rift):
    r = np.linalg.norm(xy, axis=1)
    across = np.array([-rift[1], rift[0]])
    distance = np.minimum(np.abs(xy @ across), 1.3 * np.abs(xy @ (0.5 * across - 0.8660254 * rift)))
    corridor = 1.0 - _smooth(0.055, 0.23, distance / v["radius"])
    inner = v["crater"] + CONE_MAX_RADIUS * CONE_MAX_STRETCH
    summit = _smooth(inner, inner + 0.14 * v["radius"], r)
    return (v["cones"] * (0.32 + 0.68 * corridor) * (1.0 - _smooth(0.60, CONE_FIELD_REACH, r / v["radius"]))
            * (1.0 + (summit - 1.0) * _smooth(0.0, 1.0, v["crater"])))


def _cone_flank(d):
    rounding = np.maximum(0.06 - d, 0.0)
    t = np.clip(1.0 - d - rounding**2 / 0.12, 0.0, 1.0)
    return t**2 * (2.0 - t)


def _cones(ctx, xy, v, angle, cell_km):
    """VolcanoCones: (height (n,), presence (n,))."""
    n = len(xy)
    h, presence = np.zeros(n), np.zeros(n)
    if v["cones"] <= 0.0:
        return h, presence
    spacing = VOLCANO_CONES
    field_scale = (2.0 / 3.0) * spacing
    support = CONE_MAX_STRETCH * max(CONE_MAX_RADIUS, 2.0 * min(cell_km, 0.5 * field_scale) * CONE_MAX_STRETCH)
    reach = CONE_FIELD_REACH * v["radius"] + support
    active = np.flatnonzero(np.sum(xy**2, axis=1) < reach**2)
    if not len(active):
        return h, presence
    p = xy[active]
    w = float(np.clip(2.0 - 2.0 * (R_KM / field_scale) / ctx.maxf, 0.0, 1.0))
    rift = np.array([math.cos(angle), math.sin(angle)])
    age_height = 0.78 + 0.22 * v["fresh"]
    mean = _cone_density(p, v, rift) * age_height * (32.5 / spacing**2)
    if w > 0.0:
        g = np.floor(p / spacing)
        start = np.full(len(p), np.uint32(_vseed(v) ^ 0x165667B1), np.uint32)
        for k in range(9):
            cell = g + [k % 3 - 1, k // 3 - 1]
            ci = cell.astype(np.int64)
            hsh = _round(_round(start, _u32(ci[:, 0])), _u32(ci[:, 1]))
            u = np.stack([(_mix(hsh + np.uint32(i)) >> np.uint32(8)).astype(np.float64) / 16777216.0 for i in range(4)], 1)
            centre = (cell + 0.15 + 0.7 * u[:, 1:3]) * spacing
            local = p - centre
            keep = np.flatnonzero((np.sum(local**2, axis=1) < support**2) & (u[:, 0] < _cone_density(centre, v, rift)))
            if not len(keep):
                continue
            centre, local = centre[keep], local[keep]
            form = _mix(hsh[keep] + np.uint32(4))
            elongation, turn, height, vent_share = (
                ((form >> shift) & 255).astype(np.float64) / 255.0 for shift in (0, 8, 16, 24)
            )
            size_draw = u[keep, 3]
            size = 0.18 + (CONE_MAX_RADIUS - 0.18) * size_draw * (0.7 + 0.3 * size_draw)
            stretch = 1.0 + (CONE_MAX_STRETCH - 1.0) * elongation
            wide = np.maximum(size, 2.0 * cell_km * stretch)
            away = centre / np.sqrt(np.maximum(np.sum(centre**2, axis=1), 1e-8))[:, None]
            direction = np.where((centre @ rift < 0.0)[:, None], -rift, rift)
            along = 0.45 * direction + 0.55 * away
            along /= np.linalg.norm(along, axis=1)[:, None]
            axis = along + (1.3 * (turn - 0.5))[:, None] * np.stack([-along[:, 1], along[:, 0]], 1)
            axis /= np.linalg.norm(axis, axis=1)[:, None]
            qx = np.sum(local * axis, axis=1) / (stretch * wide)
            qy = (axis[:, 0] * local[:, 1] - axis[:, 1] * local[:, 0]) * stretch / wide
            rim = 0.16 + 0.22 * vent_share
            offset = rim * (0.1 + 0.24 * turn)
            bowl = np.clip(1.0 - ((qx - offset)**2 + qy**2) / rim**2, 0.0, 1.0)
            clear_rim = 1.0 - _smooth(0.55, 1.15, 2.0 * cell_km * stretch / (rim * size))
            floor = _cone_flank(rim) - (0.05 + 0.26 * height) * age_height
            d = np.hypot(qx, qy)
            flank = _cone_flank(d)
            flank += (floor - flank) * bowl**2 * clear_rim
            opening = _smooth(0.42, 0.92, qx / np.maximum(d, 1e-4)) * _smooth(0.08, 0.27, d)
            breach = 0.76 * _smooth(0.52, 0.94, vent_share) * opening * clear_rim
            deposit = flank * (1.0 - breach)
            area = (size / wide)**2
            i = active[keep]
            h[i] = np.maximum(h[i], deposit * age_height * (190.0 + 180.0 * height) * size * area)
            presence[i] = np.maximum(presence[i], w * v["fresh"] * area * 0.64 * _smooth(0.06, 0.60, deposit))
    h[active] = (1.0 - w) * mean + w * h[active]
    return h, presence


def _around(c, around, km, seed):
    """VolcanoAround: a noise on the circle around a volcano at the directions c (n, 2), in deviations."""
    q = np.stack([c[:, 0] * (around / km), c[:, 1] * (around / km), np.full(len(c), 0.5)], 1)
    return gradient_noise(q, seed, True) / SIGMA


def _drawn(v, k):
    """A volcano's uniform draw k, as (RlMix1(v.seed + k) >> 8) / 2^24."""
    return float((_mix(np.array([_vseed(v, k)], np.uint32)) >> np.uint32(8))[0]) / 16777216.0


def _reef(ctx, v, xy, r, lobes, cell_km):
    """VolcanoReef (Volcanoes.hlsli): (reef, crest, lagoon, lagoonLevel), each (n,)."""
    n = len(r)
    reef, crest, lagoon, level = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
    if v["reef"] <= 0.0:
        return reef, crest, lagoon, level
    c = xy / np.maximum(r, 1e-4)[:, None]
    rim = VOLCANO_REEF[2]
    w = min(max(2.0 - 2.0 * (R_KM / rim) / ctx.maxf, 0.0), 1.0)
    windward = 0.5 + 0.5 * c[:, 0]
    line = v["reef"] * lobes + 0.35 * rim * w * _around(c, v["reef"], 2.0 * rim, _vseed(v, 10))
    flat0 = (0.25 + 0.55 * windward) * (1.0 + 0.5 * w * _around(c, v["reef"], 3.0 * rim, _vseed(v, 11)))
    wp = min(max(2.0 - 2.0 * (R_KM * 2.5 / rim) / ctx.maxf, 0.0), 1.0)
    qp = xy * (2.5 / rim)
    ragged = wp * gradient_noise(np.stack([qp[:, 0], qp[:, 1], np.full(n, 4.3)], 1), _vseed(v, 15), True) / SIGMA
    cut = wp * gradient_noise(np.stack([qp[:, 0], qp[:, 1], np.full(n, 7.9)], 1), _vseed(v, 16), True) / SIGMA
    flat = np.maximum(flat0, 2.0 * cell_km)
    u = (r - line) / flat + 0.25 * ragged
    inside = u <= 1.0
    reef = np.where(inside, 1.0 - _smooth(0.6, 1.0, np.abs(u)), 0.0)
    lagoon = np.where(inside, 1.0 - _smooth(-1.0, -0.5, u), 0.0)
    pass_limit, motu_limit = -0.6 - 0.9 * windward, 1.2 - 0.9 * windward
    open_, motu = _over(pass_limit + 0.15), _over(motu_limit + 0.15)
    if w > 0.0:
        a = _smooth(pass_limit, pass_limit + 0.3, _around(c, v["reef"], rim, _vseed(v, 12)))
        b = _smooth(motu_limit, motu_limit + 0.3, 0.8 * _around(c, v["reef"], rim, _vseed(v, 13)) + 0.6 * cut)
        open_, motu = open_ + (a - open_) * w, motu + (b - motu) * w
    crest = ((-8.0 + 6.5 * open_) + VOLCANO_REEF[0] * motu * open_ * (1.0 - _smooth(0.15, 0.45, np.abs(u + 0.15 * cut)))) * flat0 / flat
    wl = min(max(2.0 - 2.0 * (R_KM / (2.0 * rim)) / ctx.maxf, 0.0), 1.0)
    q = np.stack([xy[:, 0] / (2.0 * rim), xy[:, 1] / (2.0 * rim), np.full(n, 9.1)], 1)
    level = VOLCANO_REEF[1] * (1.0 + 0.3 * wl * np.tanh(gradient_noise(q, _vseed(v, 14), True) / SIGMA))
    return reef, crest, lagoon, level


def volcano_edifices(ctx, p, seed=None):
    """VolcanoEdifices (Volcanoes.hlsli) at the unit vectors p (n, 3): (the edifices (m), quiet, volcanic, finish), finish
    a dictionary of the dominant volcano's top, topWeight, reef, crest, lagoon and lagoonLevel."""
    p = np.asarray(p, np.float64)
    n = len(p)
    cell_km = _cell_km(ctx)
    rise, sink, cones = np.zeros(n), np.zeros(n), np.zeros(n)
    quiet, volcanic, presence, dominant = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
    fin = dict(top=np.full(n, VOLCANO_NO_TOP), topWeight=np.zeros(n), reef=np.zeros(n), crest=np.zeros(n),
               lagoon=np.zeros(n), lagoonLevel=np.zeros(n))
    for v in volcanoes(seed):
        at = v["at"].astype(np.float64)
        reach = max(VOLCANO_REACH[0] * v["radius"], VOLCANO_REACH[1])
        off = (p - at) * R_KM
        r = np.linalg.norm(off, axis=1)
        sel = np.nonzero(r < reach)[0]
        if not len(sel):
            continue
        off, r = off[sel], r[sel]
        a = np.asarray(v["at"], np.float32)
        up = np.array([0.0, 1.0, 0.0], np.float32) if abs(a[1]) < 0.99 else np.array([1.0, 0.0, 0.0], np.float32)
        east = np.cross(a, up).astype(np.float64)
        east /= np.linalg.norm(east)
        north = np.cross(east, at)
        xy = np.stack([off @ east, off @ north], 1)
        base = min(max(float(v["radius"]), 2.0 * cell_km), reach / VOLCANO_REACH[0])
        height = v["height"] * (v["radius"] / base) ** 2
        c = xy / np.maximum(r, 1e-4)[:, None]
        angle = 6.2831853 * _drawn(v, 6)
        stretch = (VOLCANO_LOBES[1] + (VOLCANO_LOBES[2] - VOLCANO_LOBES[1]) * v["shape"]) * _drawn(v, 7)
        lobes = np.clip(1.0 + VOLCANO_LOBES[0] * (_around(c, 1.0, 1.0, _vseed(v, 4)) + 0.35 * _around(c, 2.5, 1.0, _vseed(v, 5))) / 1.06
                        + stretch * ((c[:, 0] ** 2 - c[:, 1] ** 2) * math.cos(2.0 * angle) + 2.0 * c[:, 0] * c[:, 1] * math.sin(2.0 * angle)),
                        0.7, 1.3)
        radius = base * lobes
        x = r / radius
        e = height * _profile(x, v["shape"])
        if v["crater"] > 0.0:
            wide = max(float(v["crater"]), 2.0 * cell_km)
            u = r / wide
            caldera = _smooth(0.8, 2.5, v["crater"])
            b = 1.0 - np.minimum(u, 1.0) ** (2.0 + 6.0 * caldera)
            bowl = (b * b + (b - b * b) * caldera) * (v["crater"] / wide) ** 2
            floor = height * _profile(v["crater"] / base, v["shape"]) - v["depth"]
            e = np.where(u < 1.0, e + (floor - e) * bowl, e)
        fl, flowing = _flows(ctx, xy, r, v, radius, cell_km)
        e = e + fl
        cn, pr = _cones(ctx, xy, v, angle, cell_km)
        cones[sel] = np.maximum(cones[sel], cn)
        presence[sel] = np.maximum(presence[sel], pr)
        rise[sel] += np.where(e > 0.0, e, 0.0) ** 4
        sink[sel] = np.minimum(sink[sel], e)
        core = 1.0 - _smooth(0.2, 1.3, x)
        summit = 1.0 - _smooth(0.4 + (0.15 - 0.4) * v["shape"], 0.8 + (0.35 - 0.8) * v["shape"], x)
        quiet[sel] = np.maximum(quiet[sel], (0.3 + 0.5 * v["fresh"]) * core)
        volcanic[sel] = np.maximum(volcanic[sel], v["fresh"] * np.maximum(0.8 * summit, flowing))
        dom = e > dominant[sel]
        if dom.any():
            i = sel[dom]
            dominant[i] = e[dom]
            fin["top"][i] = v["top"]
            fin["topWeight"][i] = (1.0 - _smooth(0.9, 1.05, x[dom])) if v["top"] < VOLCANO_NO_TOP else 0.0
            fin["reef"][i], fin["crest"][i], fin["lagoon"][i], fin["lagoonLevel"][i] = _reef(ctx, v, xy[dom], r[dom], lobes[dom], cell_km)
    return np.sqrt(np.sqrt(rise)) + sink + cones, quiet, np.maximum(volcanic, presence), fin


def volcano_finish(ctx, p, h, fin):
    """VolcanoFinish (Volcanoes.hlsli): the planed tops, the reefs and their lagoons, after the detail."""
    h = h.copy()
    t, tw = fin["top"], fin["topWeight"]
    k = np.clip(t, 20.0, 400.0)
    gap = np.maximum(k - np.abs(h - t), 0.0)
    low = np.minimum(h, t) - gap * gap / (4.0 * k)
    h = np.where(tw > 0.0, h + (low - h) * tw, h)
    h = h + (np.maximum(h, fin["lagoonLevel"]) - h) * fin["lagoon"]
    return np.maximum(h, h + (fin["crest"] - h) * fin["reef"])

# --- The erosion (MyPlanetEngine/Erosion.hlsli, Erosion.h), the level 0 read from the engine's cache. ---
# The engine computes its level 0 at startup (Erosion.cpp) and writes it beside its executable, erosion-<seed>.bin: a
# header, then two 32-bit words per cell of the tectonic map's cube, face by face, row by row (Erosion.h). The positions
# the shader computes in floats are computed here in float32: a node moved by 1e-7 radian moves a valley by 0.6 m.
EROSION_CACHE = os.environ.get("EXOLUNE_EROSION", os.path.join(_REPO, "x64", "Release", "erosion-{seed}.bin"))
_erosion = {}
_basins = {}
_contacts = {}
_flow_words = {}
_magic = {}
EROSION_WATER = 1.0
EROSION_RIVER_SHAPE = (2.4, 0.35, 0.3, 20.0)
EROSION_LAKE_TRANSITION = 2000.0
_HAS_RECEIVER, _LAKE, _SEA, _FAN_APEX, _MOUTH = 8, 1 << 12, 1 << 13, 1 << 14, 1 << 15
_F32 = np.float32


def erosion_map(seed=None):
    """The level 0 of the seed: (words (6 n^2, 2) uint32, n)."""
    seed = PLANET_SEED if seed is None else seed
    if seed not in _erosion:
        path = EROSION_CACHE.format(seed=seed)
        if not os.path.exists(path):
            raise FileNotFoundError(f"{path}: run the engine once with this seed, it writes its level 0 there")
        raw = open(path, "rb").read()
        assert raw[:8] in (b"EXOEROS2", b"EXOEROS3", b"EXOEROS4", b"EXOEROS5", b"EXOEROS6"), f"{path}: an older level 0, run the engine again"
        _magic[seed] = raw[:8]
        s, n = (int(x) for x in np.frombuffer(raw[8:16], np.uint32))
        data = np.frombuffer(raw[24:], np.uint32).reshape(-1, 2)
        _erosion[seed] = (data[:6*n*n], n)
        N = 6*n*n
        _basins[seed] = data[N:2*N] if raw[:8] != b"EXOEROS2" else np.zeros_like(data)
        if raw[:8] == b'EXOEROS6':
            limits = data[2*N:3*N]
            _contacts[seed] = np.stack((limits[:, 0]&65535, limits[:, 0]>>16, limits[:, 1]&65535, limits[:, 1]>>16), 1)/65535.
            _flow_words[seed] = data[3*N:4*N]
        else:
            _contacts[seed] = np.ones((N, 4))
            code = data[:N, 1]>>16&255
            _flow_words[seed] = np.stack((code | code<<8, np.zeros(N, np.uint32)), 1)
    return _erosion[seed]


def erosion_basins(seed=None):
    seed = PLANET_SEED if seed is None else seed
    erosion_map(seed)
    return _basins[seed]


def erosion_river_size(q):
    a,b,c,d = EROSION_RIVER_SHAPE
    return np.maximum(1.,a*np.sqrt(q)), np.clip(b*np.power(q,c),.15,d)*_smooth(.05,.5,q)


def erosion_river_cut(d,q,radius):
    width,depth = erosion_river_size(q)
    lo,hi = np.clip((d-radius)/width,-1.,1.),np.clip((d+radius)/width,-1.,1.)
    primitive = lambda x: x*(1.+x*x*(-2./3.+x*x*.2))
    return EROSION_WATER*depth*width*(primitive(hi)-primitive(lo))/(2.*radius)


def erosion_river_profile(d,z,q,walls,radius):
    width,_ = erosion_river_size(q)
    tail0,tail1 = np.maximum(radius-abs(d-width),0.),np.maximum(radius-abs(-d-width),0.)
    rise = walls*(np.maximum(d-width,0.)+(tail0*tail0+tail1*tail1)/(4.*radius))
    return z+rise-erosion_river_cut(d,q,radius)


def _edirection(f, s, t):
    """ErosionDirection: face f's point (s, t), float32."""
    one = np.ones_like(s)
    table = [(one, -t, -s), (-one, -t, s), (s, one, t), (s, -one, -t), (s, -t, one), (-s, -t, -one)]
    d = np.empty(s.shape + (3,), _F32)
    for k, (x, y, z) in enumerate(table):
        m = f == k
        d[m, 0], d[m, 1], d[m, 2] = x[m], y[m], z[m]
    return d


def _elocate(d, n):
    """ErosionLocate in float32: the face and the texel coordinates."""
    d = d.astype(_F32)
    a = np.abs(d)
    fx = (a[:, 0] >= a[:, 1]) & (a[:, 0] >= a[:, 2])
    fy = ~fx & (a[:, 1] >= a[:, 2])
    face = np.where(fx, np.where(d[:, 0] > 0, 0, 1), np.where(fy, np.where(d[:, 1] > 0, 2, 3), np.where(d[:, 2] > 0, 4, 5)))
    ma = np.where(fx, a[:, 0], np.where(fy, a[:, 1], a[:, 2]))
    sc = np.where(fx, np.where(d[:, 0] > 0, -d[:, 2], d[:, 2]), np.where(fy, d[:, 0], np.where(d[:, 2] > 0, d[:, 0], -d[:, 0])))
    tc = np.where(fx, -d[:, 1], np.where(fy, np.where(d[:, 1] > 0, d[:, 2], -d[:, 2]), -d[:, 1]))
    x = np.stack([sc / ma, tc / ma], 1).astype(_F32)
    return face, ((x + _F32(1.0)) * _F32(0.5) * _F32(n) - _F32(0.5)).astype(_F32)


def _ecell(face, ij, n):
    """ErosionCell: the cell (face, i, j), beyond the face's edge the cell holding that point."""
    inside = (ij >= 0).all(1) & (ij < n).all(1)
    cell = (face * n + np.clip(ij[:, 1], 0, n - 1)) * n + np.clip(ij[:, 0], 0, n - 1)
    if not inside.all():
        o = ~inside
        st = ((ij[o].astype(_F32) + _F32(0.5)) * _F32(2.0) / _F32(n) - _F32(1.0)).astype(_F32)
        f2, x = _elocate(_edirection(face[o], st[:, 0], st[:, 1]), n)
        k = np.clip(np.floor(x + _F32(0.5)), 0, n - 1).astype(np.int64)
        cell[o] = (f2 * n + k[:, 1]) * n + k[:, 0]
    return cell


def _eneighbour(c, k, n):
    """ErosionNeighbour: neighbour k, row by row, the centre left out."""
    m = np.where(k < 4, k, k + 1)
    ij = np.stack([c % n + m % 3 - 1, c // n % n + m // 3 - 1], 1)
    return _ecell(c // (n * n), ij, n)


def _enode(c, n):
    """ErosionNode in float32: the cell's centre moved by its hash."""
    h = _mix((c.astype(np.int64) * 0x9E3779B1 + 0x632BE5AB & 0xFFFFFFFF).astype(np.uint32))
    jitter = (np.stack([h & 0xFFFF, h >> 16], 1).astype(_F32) / _F32(65535.0) - _F32(0.5)) * _F32(2.0 * EROSION_JITTER)
    st = ((np.stack([c % n, c // n % n], 1).astype(_F32) + _F32(0.5) + jitter) * _F32(2.0) / _F32(n) - _F32(1.0)).astype(_F32)
    d = _edirection(c // (n * n), st[:, 0], st[:, 1])
    return (d / np.sqrt((d * d).sum(1, keepdims=True))).astype(_F32)


def _eread(words, c):
    t = words[c]
    lv = (t[:, 0] & 0xFFFF).astype(np.float64) * 0.25 - 8192.0
    gr = (t[:, 0] >> 16).astype(np.float64) * 0.25 - 8192.0
    q = 2.0 ** (((t[:, 1] >> 16) & 255).astype(np.float64) / 8.0 - 8.0)
    i8 = (t[:, 1] >> 24).astype(np.float64)
    ice = np.where(i8 > 0, 2.0 ** ((i8 - 1.0) / 6.0 + 10.0), 0.0)
    return lv, gr, q, ice, t[:, 1].astype(np.int64)


def erosion_climate(d):
    """ErosionClimate: computed year's precipitation (m/yr), sea-level temperature (C)."""
    fields = climate(d)
    return 0.001 * fields["precipitation"], fields["temperature"]


def erosion_equilibrium_line(d):
    p, t = erosion_climate(d)
    summer = (-296.0 + np.sqrt(296.0 * 296.0 - 36.0 * (645.0 - 1000.0 * p))) / 18.0
    return (t - (summer - 8.0)) / 6.5e-3 - 900.0


def _gullies(p, f, across, seed):
    """ErosionGullies: the stripes (n,) and their gradient per cell of the octave (n, 3)."""
    c, q = _lattice(p, f / EROSION_GULLY_PERIODS, 0)
    hs = _corner_hashes(c)
    s = _fade(q, True)
    k = _seed_term(seed)
    re, im = np.zeros(len(p)), np.zeros(len(p))
    for i, h in enumerate(hs):
        corner = np.array([i & 1, (i >> 1) & 1, i >> 2], np.float64)
        phase = 2.0 * math.pi * (EROSION_GULLY_PERIODS * ((q - corner) * across).sum(1)
                                 + (_mix(h + k) >> np.uint32(8)).astype(np.float64) / 16777216.0)
        t = np.where(corner > 0.5, s, 1.0 - s)
        w = t[:, 0] * t[:, 1] * t[:, 2]
        re += w * np.cos(phase)
        im += w * np.sin(phase)
    m = np.maximum(np.hypot(re, im), EROSION_GULLY_FORK)
    amp = 0.5 * math.pi * 0.5 * (1.0 + MEAN_BILLOW[True])
    return amp * re / m, (-amp * im / m * 2.0 * math.pi)[:, None] * across


def _curve(a, b, c):
    """ErosionCurveDistance: (distance, parameter, nearest point) to the quadratic Bezier a, b, c relative to the point."""
    best, at, near = np.full(len(a), 1e30), np.zeros(len(a)), a.copy()
    prev = a
    for k in range(1, 5):
        t = k * 0.25
        s = 1.0 - t
        nxt = s * s * a + 2.0 * s * t * b + t * t * c
        e = nxt - prev
        u = np.clip(-(prev * e).sum(1) / np.maximum((e * e).sum(1), 1e-30), 0.0, 1.0)
        qq = prev + u[:, None] * e
        d = (qq * qq).sum(1)
        better = d < best
        best, at = np.where(better, d, best), np.where(better, (k - 1 + u) * 0.25, at)
        near = np.where(better[:, None], qq, near)
        prev = nxt
    bend = a - 2.0 * b + c
    for _ in range(4):
        q = (1.0-at)[:,None]**2*a + (2.0*(1.0-at)*at)[:,None]*b + (at*at)[:,None]*c
        tangent = 2.0*((1.0-at)[:,None]*(b-a)+at[:,None]*(c-b))
        denom = (tangent*tangent).sum(1)+2.0*(q*bend).sum(1)
        at = np.clip(at-np.clip((q*tangent).sum(1)/np.maximum(denom,1e-20),-.25,.25),0.,1.)
    near = (1.0-at)[:,None]**2*a + (2.0*(1.0-at)*at)[:,None]*b + (at*at)[:,None]*c
    best = (near*near).sum(1)
    for endpoint,t in ((a,0.),(c,1.)):
        distance = (endpoint*endpoint).sum(1)
        better = distance < best
        near = np.where(better[:,None],endpoint,near)
        at, best = np.where(better,t,at),np.minimum(best,distance)
    # Heads and outlets are straight runs with a repeated control; solve their parameter as well as their distance.
    head, outlet = (a == b).all(1), (b == c).all(1)
    straight = head | outlet
    e = c-a
    u = np.clip(-(a*e).sum(1)/np.maximum((e*e).sum(1),1e-30),0.,1.)
    point = a+u[:,None]*e
    at = np.where(straight,np.where(head,np.sqrt(u),1.-np.sqrt(1.-u)),at)
    near = np.where(straight[:,None],point,near)
    best = np.where(straight,(point*point).sum(1),best)
    return np.sqrt(best), at, near


def _erosion_box_square_excess(x, radius):
    tail = np.maximum(radius - np.abs(x), 0.)
    cap = tail**3 / (6. * radius)
    return np.where(x >= 0., radius*radius/3. - cap, cap), tail*tail/(2. * radius)


def _erosion_profile(d, z, q, ice, slope, walls, depth, wide, widest, section=None):
    """ErosionProfile: (surface, floor share, glacier, rise).

    depth is unused, retained only for comparison with historical CPU references.
    """
    floor = np.minimum(EROSION_FLOOR[0] * np.sqrt(q) * np.clip(EROSION_FLOOR[1] / np.maximum(slope, 1e-6), 1.0, EROSION_FLOOR[2]), widest)
    floor = np.minimum(np.maximum(floor,erosion_river_size(q)[0]),widest)
    glacier = np.clip(np.log2(np.maximum(ice, 1.0)) - EROSION_GLACIER[3], 0.0, 1.0)
    trough = np.clip(EROSION_GLACIER[0] * (np.maximum(ice, 1.0) / 1e8) ** EROSION_GLACIER[1], 150.0, 1500.0)
    curvature = EROSION_GLACIER[2] / trough
    shoulder = EROSION_GLACIER_WALLS / (2.0 * curvature)
    if section is not None:
        section.update(floor_width=floor, curvature=curvature)
    # Exact local mean; network depth never scales the profile or the physical floor mask.
    radius = np.maximum(0.5 * wide, CREASE_MIN_CELL)
    right_bank, left_bank = d-floor, -d-floor
    right_tail, left_tail = np.maximum(radius-abs(right_bank),0.), np.maximum(radius-abs(left_bank),0.)
    fluvial = walls * (np.maximum(d-floor,0.)+(right_tail**2+left_tail**2)/(4.*radius))
    r_f = walls*(np.clip(.5+.5*right_bank/radius,0.,1.)-np.clip(.5+.5*left_bank/radius,0.,1.))
    u = np.minimum(d, shoulder)
    right, right_derivative = _erosion_box_square_excess(d-shoulder,radius)
    left, left_derivative = _erosion_box_square_excess(-d-shoulder,radius)
    glacial = (curvature*u*u+EROSION_GLACIER_WALLS*np.maximum(d-shoulder,0.)
               +curvature*np.maximum(radius*radius/3.-right-left,0.))
    r_g = 2.*curvature*u-curvature*(right_derivative-left_derivative)
    surface = z+fluvial+(glacial-fluvial)*glacier
    rise = r_f+(r_g-r_f)*glacier
    flat_river = 1.0-_smooth(floor,floor+np.maximum(floor,200.),d)
    flat = flat_river+(1.0-_smooth(.25*trough,.7*trough,d)-flat_river)*glacier
    return surface, flat, glacier, rise


def erosion_valleys(p, cell_km, walls, seed=None):
    """ErosionValleys: project the warped directions onto the sphere.
    Returns surface, gradient, floor, level, glacier, incision, deposit."""
    squared = (p * p).sum(1)
    inverse = (np.float32(1.0) / np.sqrt(squared.astype(np.float32))).astype(np.float64)
    inverse *= 1.5 - 0.5 * squared * inverse * inverse
    p = p * inverse[:, None]
    words, n = erosion_map(seed)
    N = len(p)
    radius, cell_m = R, 2.0 * R / n
    face, x = _elocate(p, n)
    origin = np.floor(x).astype(np.int64) - 1
    lake_level = np.zeros(N)
    band = min(EROSION_LAKE_TRANSITION/cell_m,.5)
    blend = _smooth(.5-band,.5+band,x-np.floor(x))
    for tap in range(4):
        offset = np.array([tap&1,tap>>1])
        c = _ecell(face,np.floor(x).astype(np.int64)+offset,n)
        basin = erosion_basins(seed)[c]
        weight = np.where(offset,blend,1.-blend).prod(axis=1)
        lake_level += weight*np.where(((basin[:,1]&65535)!=0)&(EROSION_WATER>0),np.maximum(0.,(basin[:,0]&65535)*.25-8192.),0.)
    v = dict(surface=np.full(N, 1e9), gradient=np.zeros((N, 3)), floor=np.zeros(N), level=np.zeros(N), glacier=np.zeros(N),
             incision=np.zeros(N), deposit=np.full(N, -1e9), channel_bed=np.full(N,1e9),channel_surface=np.full(N,1e9),
             lake_level=lake_level,
             flow=np.zeros((N,3)))
    v["links"] = [dict(d=np.zeros(N), z=np.full(N,1e9), floor_width=np.zeros(N),
                       curvature=np.zeros(N), glacier=np.zeros(N)) for _ in range(2)]
    v["walls"] = np.broadcast_to(walls, (N,))
    v["box_radius"] = max(1000.0 * cell_km, CREASE_MIN_CELL)
    second_candidate = np.full(N, 1e9)
    guide_surface = np.full(N, 1e9)
    wide = 2000.0 * cell_km
    walls = np.broadcast_to(walls, (N,))
    pf = p.astype(_F32)
    rest = (p - pf.astype(np.float64)).astype(_F32)

    def rel(x):  # a float32 position less the point, as the shader: (x - pf) - rest
        return ((x.astype(_F32) - pf) - rest).astype(np.float64)
    for k in range(16):
        r = _ecell(face, origin + np.array([k & 3, k >> 2]), n)
        lv, gr, q, ice, bits = _eread(words, r)
        pr32 = _enode(r, n)
        outlet = (bits & (_SEA | _LAKE)) != 0
        has = (bits & _HAS_RECEIVER) != 0
        rr = _eneighbour(r, bits & 7, n)
        lv2, gr2, q2, ice2, _ = _eread(words, rr)
        b = rel(pr32)
        mid = (_F32(0.5) * ((pr32 - pf) + (_enode(rr, n) - pf)) - rest).astype(np.float64)
        c = np.where(has[:, None], mid, b)
        z_down = np.where(has, 0.5 * (lv + lv2), lv)
        q_down = np.where(has, np.sqrt(q * q2), q)
        ice_down = np.where(has, 0.5 * (ice + ice2), ice)
        ground_down = np.where(has, 0.5 * (gr + gr2), gr)
        near_node = np.linalg.norm(b, axis=1) * radius <= (EROSION_REACH + 1.15) * cell_m
        # The deposits: deltas at the mouths, fans at the mountain front.
        dep = near_node & ((bits & (_MOUTH | _FAN_APEX)) != 0) & (ice <= 0.0)
        if dep.any():
            delta = (bits & _MOUTH) != 0
            apex = np.where(delta[:, None], c, b)
            ahead = c - b
            ahead = ahead / np.maximum(np.linalg.norm(ahead, axis=1, keepdims=True), 1e-30)
            along = -(apex * ahead).sum(1) * radius
            across = np.linalg.norm(-apex + (apex * ahead).sum(1, keepdims=True) * ahead, axis=1) * radius
            size = np.minimum(np.where(delta, EROSION_DELTA[0], EROSION_FAN[0]) * np.sqrt(q), 0.25 * cell_m)
            back = np.where(delta, EROSION_DELTA[1], EROSION_FAN[1])
            e = np.hypot(along / np.where(along > 0.0, size, back * size), across / (EROSION_DELTA[2] * size))
            fade = 1.0 - _smooth(0.2, 0.3, np.linalg.norm(apex, axis=1) * radius / cell_m)
            surface = np.where(delta, EROSION_DELTA[3] * (1.0 - e) - np.where(e > 1.0, EROSION_DELTA_FRONT * (e - 1.0) * size, 0.0),
                               lv - EROSION_FAN[2] * e * size - np.where(e > 1.0, (e - 1.0) * size, 0.0))
            ok = dep & (size > 10.0) & np.where(delta, q > EROSION_DELTA_DISCHARGE, True)
            v["deposit"] = np.where(ok, np.maximum(v["deposit"], -1e4 + (surface + 1e4) * fade), v["deposit"])
        inflows = (bits >> 4) & 255
        head = (inflows == 0) & ~outlet
        end = np.where(outlet[:, None], b, c)
        for kq in range(9):
            if kq < 8:
                sel = ((inflows >> kq) & 1) == 1
                if not sel.any():
                    continue
                qc = _eneighbour(r, np.full(N, kq), n)
                lq, gq, qq, iq, _ = _eread(words, qc)
                a = (_F32(0.5) * ((_enode(qc, n) - pf) + (pr32 - pf)) - rest).astype(np.float64)
                z_up, q_up, ice_up = 0.5 * (lq + lv), np.sqrt(qq * q), 0.5 * (iq + ice)
                ground_up = 0.5 * (gq + gr)
            else:
                sel = head
                a, z_up, q_up, ice_up = b, lv, q, ice
                ground_up = gr
            projected = [value-(value*pf).sum(1)[:,None]*pf for value in (a,b,end)]
            dist, t, near = _curve(*projected)
            d = dist * radius
            m = sel & near_node & (d < EROSION_REACH * cell_m)
            if not m.any():
                continue
            s0, z_end = 1.0 - t, np.where(outlet, lv, z_down)
            z = s0 * s0 * z_up + 2.0 * s0 * t * lv + t * t * z_end
            qt = 2.0 ** (s0*s0*np.log2(q_up)+2.*s0*t*np.log2(q)+t*t*np.log2(np.where(outlet,q,q_down)))
            it = s0*s0*ice_up+2.*s0*t*ice+t*t*np.where(outlet,ice,ice_down)
            tangent = 2.0 * (s0[:, None] * (b - a) + t[:, None] * (end - b))
            span = np.maximum(np.linalg.norm(tangent, axis=1), 1e-9) * radius
            water_slope = np.abs(2.0 * (s0 * (lv - z_up) + t * (z_end - lv))) / span
            water_slope = np.where(head,np.abs(z_end-lv)/np.maximum(np.linalg.norm(end-b,axis=1)*radius,1e-6),
                                   np.where(outlet,np.abs(lv-z_up)/np.maximum(np.linalg.norm(b-a,axis=1)*radius,1e-6),water_slope))
            ground = s0 * s0 * ground_up + 2.0 * s0 * t * gr + t * t * np.where(outlet, gr, ground_down)
            depth = np.maximum(ground - z, 0.0)
            section = {}
            surface, flat, glacier, rise = _erosion_profile(d, z, qt, it, water_slope, walls, depth, wide, 0.15 * cell_m, section)
            beyond = _smooth(0.35, 0.5, d / cell_m)
            s = surface + 1e4 * beyond
            guide = np.where(m,np.clip(0.5+0.5*(guide_surface-s)/EROSION_SMOOTH,0.,1.),0.)
            gradient = -rise[:,None]*near/np.maximum(np.linalg.norm(near,axis=1,keepdims=True),1e-12)
            v['gradient'] += guide[:,None]*(gradient-v['gradient'])
            guide_surface += guide*(s-guide_surface)-EROSION_SMOOTH*guide*(1.0-guide)
            low = m & (s < v["surface"])
            second = m & ~low & (s < second_candidate)
            for key, value in dict(d=d, z=z+1e4*beyond, glacier=glacier, **section).items():
                v["links"][1][key] = np.where(low, v["links"][0][key], np.where(second, value, v["links"][1][key]))
                v["links"][0][key] = np.where(low, value, v["links"][0][key])
            second_candidate = np.where(low, v["surface"], np.where(second, s, second_candidate))
            v["surface"] = np.where(low, s, v["surface"])
            v['level'] = np.where(low,z,v['level'])
            channel = erosion_river_profile(d,z,qt,walls,max(.5*wide,CREASE_MIN_CELL))+1e4*beyond
            wet = m & (EROSION_WATER>0) & (qt>.05)
            top = channel+erosion_river_cut(d,qt,max(.5*wide,CREASE_MIN_CELL))
            v['channel_surface'] = np.where(wet,np.minimum(v['channel_surface'],top),v['channel_surface'])
            wet_low = m & (EROSION_WATER>0) & (qt>.05) & (channel<v['channel_bed'])
            v['channel_bed'] = np.where(wet_low,channel,v['channel_bed'])
            width,water_depth = erosion_river_size(qt)
            speed = np.minimum(qt/np.maximum((16./15.)*width*water_depth,1e-3),4.)
            flow = tangent/np.maximum(np.linalg.norm(tangent,axis=1,keepdims=True),1e-12)*speed[:,None]
            v['flow'] = np.where(wet_low[:,None],flow,v['flow'])
            near_axis = np.where(m, 1.0 - _smooth(0.1, 0.35, d / cell_m), 0.0)
            v["incision"] = np.maximum(v["incision"], depth * near_axis)
            v["glacier"] = np.maximum(v["glacier"], glacier * near_axis)
            v["floor"] = np.where(m, np.maximum(v["floor"], flat * (1.0 - beyond)), v["floor"])
    return v


def erosion_cut(coarse, surface, k):
    """ErosionCut: a bounded shoulder transition; k=0 reaches the profile without a degenerate smoothstep."""
    depth = np.maximum(coarse-surface,0.)
    t = depth/np.maximum(np.maximum(k,depth),1e-20)
    return coarse-depth*t*t*(3.-2.*t)


def _erosion_box_ramp(x, radius):
    tail = np.maximum(radius-np.abs(x),0.)
    return np.maximum(x,0.)+tail*tail/(4.*radius)


def _erosion_box_positive_square(x, radius):
    return np.maximum(x,0.)**2+_erosion_box_square_excess(x,radius)[0]


def _erosion_section_crossing(depth, f, s, c, walls, glacier):
    """ErosionSectionCrossing: where the mixed section rises `depth` above its level."""
    lo, hi = np.minimum(f,s), np.maximum(f,s)
    def rise(t):
        return (1.-glacier)*walls*np.maximum(t-f,0.)+glacier*(c*np.minimum(t,s)**2+EROSION_GLACIER_WALLS*np.maximum(t-s,0.))
    at = np.where(depth<=rise(lo),.5*lo,np.where(depth<=rise(hi),.5*(lo+hi),hi+1.))
    floor, trough = at<f, at<s
    a = np.where(trough,glacier*c,0.)
    b = np.where(trough,0.,glacier*EROSION_GLACIER_WALLS)+np.where(floor,0.,(1.-glacier)*walls)
    g = np.where(trough,0.,glacier*(c*s*s-EROSION_GLACIER_WALLS*s))-np.where(floor,0.,(1.-glacier)*walls*f)
    rest = np.maximum(depth-g,0.)
    return 2.*rest/np.maximum(b+np.sqrt(b*b+4.*a*rest),1e-20)


def erosion_clipped_section(link, ground, walls, radius):
    """Box mean of a physical section clipped to constant ground."""
    d, z, f = link['d'], link['z'], link['floor_width']
    c, glacier = link['curvature'], link['glacier']
    depth = np.maximum(ground-z,0.)
    c = np.maximum(c,1e-30)
    shoulder = EROSION_GLACIER_WALLS/(2.*c)
    u = np.minimum(d,shoulder)
    glacial = (c*u*u+EROSION_GLACIER_WALLS*np.maximum(d-shoulder,0.)
               +c*np.maximum(radius*radius/3.-_erosion_box_square_excess(d-shoulder,radius)[0]
                             -_erosion_box_square_excess(-d-shoulder,radius)[0],0.))
    fluvial = walls*(_erosion_box_ramp(d-f,radius)+_erosion_box_ramp(-d-f,radius))
    xg = _erosion_section_crossing(depth,f,shoulder,c,walls,glacier)
    xf = np.maximum(f,xg)
    excess_f = walls*(_erosion_box_ramp(d-xf,radius)+_erosion_box_ramp(-d-xf,radius))
    excess_g = 0.
    for x in (d,-d):
        ramp = _erosion_box_ramp(x-xg,radius)
        excess_g += np.where(xg>=shoulder,EROSION_GLACIER_WALLS*ramp,
                             c*(_erosion_box_positive_square(x-xg,radius)+2.*xg*ramp
                                -_erosion_box_positive_square(x-shoulder,radius)))
    mean = z+(fluvial-excess_f)+(glacial-excess_g-fluvial+excess_f)*glacier
    return np.where((ground<=z)|(link['curvature']<=0.),ground,np.minimum(np.maximum(mean,z),ground))


def erosion_carve(h, coarse, v, k):
    """Clip each link at the actual ground before applying the bounded cut."""
    detail = h-coarse
    tail = np.maximum(k-abs(detail),0.)
    spurs = np.maximum(detail,0.)+tail*tail/(4.*k)
    lift = spurs*(1.-v['floor'])
    ground = h-lift
    surface = np.minimum(*(erosion_clipped_section(link,ground,v['walls'],v['box_radius'])
                           for link in v['links']))+lift
    return erosion_cut(h,surface,k*(1.-v['floor']))


def erosion_channel_cut(h, bed, surface):
    """ErosionChannelCut: a compact channel cannot excavate its unbounded bank envelope."""
    return np.minimum(np.maximum(h-bed,0.),np.maximum(surface-bed,0.))


# --- Step B: the rivers' corridors (MyPlanetEngine/Erosion.hlsli, ErosionRivers; docs/spec-erosion.md). The engine's
# courses from its conditioned map, built once per node in planet coordinates, each corridor evaluated at the points whose
# 4 x 4 nodes hold it. The prototype in a tangent plane: couloirs.py.
_courses = {}


def _course_byte(b):
    """Erosion.h's bits 24-31 decoded: the sinuosity, log2 of the valley floor's factor."""
    sinuous = RIVER_SINUOUS[2] + (1.0 - RIVER_SINUOUS[2]) * (b & 15).astype(np.float64) / 15.0
    return sinuous, RIVER_FLOOR_LOG2[0] + (RIVER_FLOOR_LOG2[1] - RIVER_FLOOR_LOG2[0]) * (b >> 4).astype(np.float64) / 15.0


def erosion_courses(seed=None):
    """Step B's course words (Erosion.h): per cell, the conditioned stage (m), the wall width (m), the sinuosity and log2
    of the valley floor's factor. A cache written before this sizing (EXOEROS5) has none: river_startup computes them, as
    the engine's startup would."""
    seed = PLANET_SEED if seed is None else seed
    if seed not in _courses:
        b = erosion_basins(seed)
        if _magic.get(seed) not in (b"EXOEROS5", b"EXOEROS6"):
            _courses[seed] = river_startup(seed)
        else:
            _courses[seed] = ((b[:, 0] >> 16).astype(np.float64) * 0.25 - 8192.0,
                              ((b[:, 1] >> 16) & 255).astype(np.float64) * 25.0, *_course_byte(b[:, 1] >> 24))
    return _courses[seed]


def _level16(z):
    return np.clip(np.round((z + 8192.0) * 4.0), 0, 65535) * 0.25 - 8192.0


def river_startup(seed=None, verbose=True):
    """Step B's startup mirrored on the level 0 (ErosionNodes.hlsl, ErosionStages.hlsl, Erosion::Condition): per cell, the
    conditioned stage (m), the wall width (m), the sinuosity and log2 of the valley floor's factor. Kept beside the erosion
    cache, keyed by its size and time."""
    seed = PLANET_SEED if seed is None else seed
    path = EROSION_CACHE.format(seed=seed)
    stamp = np.array([os.path.getsize(path), os.path.getmtime(path)])
    disk = os.path.splitext(path)[0] + "-couloirs-cpu.npz"
    if os.path.exists(disk):
        f = np.load(disk)
        if np.array_equal(f["stamp"], stamp) and "floor" in f:
            return f["stage"], f["wall"], f["sinuous"], f["floor"]
    words, n = erosion_map(seed)
    N = len(words)
    level = (words[:, 0] & 0xFFFF).astype(np.float64) * 0.25 - 8192.0
    bits = words[:, 1].astype(np.int64)
    code = (bits >> 16) & 255
    nodes = _enode(np.arange(N), n).astype(np.float64)
    # 1. The nodes: sinuosity, the floor's factor, amplitude and erodibility, quantised as ErosionNodes.hlsl.
    byte, amplitude, rock = np.empty(N, np.int64), np.empty(N), np.empty(N)
    for s in range(0, N, 262144):
        idx = np.arange(s, min(N, s + 262144))
        tf = tectonic_fields(nodes[idx])
        slope = np.linalg.norm(tf["forms_gradient"], axis=1) / (1000.0 * R_KM)
        sinuous = 1.0 - (1.0 - RIVER_SINUOUS[2]) * _smooth(RIVER_SINUOUS[0], RIVER_SINUOUS[1], slope)
        amplitude[idx] = tf[0][:, 1]
        k = np.clip(tf["erodibility"], 0.25, 3.98)
        floor = RIVER_FLOOR_ROCK * np.log2(k) + np.log2(1.0 + (RIVER_FLOOR[3] - 1.0) * _smooth(300.0, 1200.0, amplitude[idx]))
        f = np.round(15.0 * np.clip((floor - RIVER_FLOOR_LOG2[0]) / (RIVER_FLOOR_LOG2[1] - RIVER_FLOOR_LOG2[0]), 0.0, 1.0))
        byte[idx] = np.round(15.0 * (sinuous - RIVER_SINUOUS[2]) / (1.0 - RIVER_SINUOUS[2])).astype(np.int64) | f.astype(np.int64) << 4
        rock[idx] = np.round(64.0 * k) / 64.0
    sinuous, floor = _course_byte(byte)
    _courses[seed] = (level, np.full(N, 300.0), sinuous, floor)
    # 2. The stages: each course's channel sampled, the relief filtered at RIVER_CAP_CELL.
    has = (bits & _HAS_RECEIVER) != 0
    receiver = np.full(N, -1)
    receiver[has] = _eneighbour(np.flatnonzero(has), bits[has] & 7, n)
    length = np.zeros(N)
    length[has] = np.linalg.norm(nodes[receiver[has]] - nodes[has], axis=1) * R
    outlet = (bits & (_SEA | _LAKE)) != 0
    down = np.where(outlet, np.arange(N), receiver)
    twice = 16.0 * (math.log2(RIVER_Q[0]) + 8.0)
    candidates = np.flatnonzero((down >= 0) & (code + code[np.maximum(down, 0)] >= twice))
    ctx, t = Ctx(RIVER_CAP_CELL), np.linspace(0.0, 1.0, RIVER_CAP_SAMPLES)
    flags = np.zeros(N, np.int64)
    points, depth, groups = [], [], []
    for c in candidates:
        v = _node_courses(int(c), seed)
        if v is None:
            continue
        flags[c] |= 1
        todo = [(0, int(c), v["main"])]
        if v["main_inflow"] < 8:
            flags[_eneighbour(np.array([c]), np.array([v["main_inflow"]]), n)[0]] |= 2
        for k in range(8):
            if (v["connectors"] >> k) & 1:
                u = int(_eneighbour(np.array([c]), np.array([k]), n)[0])
                flags[u] |= 4
                todo.append((1, u, _connector(ctx, v, _river_node(u, seed))))
        for kind, owner, course in todo:
            T = _course_tangent(course, t)
            T /= np.linalg.norm(T, axis=1, keepdims=True)
            m, q = _meander(ctx, course, t, T)
            if course["taper"]:
                m = m * (1.0 - _smooth(0.6, 1.0, t))
            along = T - (T * q).sum(1, keepdims=True) * q
            along /= np.linalg.norm(along, axis=1, keepdims=True)
            points.append(q + ((m[0] + m[2]) / R)[:, None] * np.cross(along, q))
            qt = 2.0 ** _bez(course["lq"], t)
            # Only where the course carries water: a dry notch needs no cap.
            depth.append(np.where(qt > RIVER_Q[1], erosion_river_size(qt)[1], np.nan))
            groups.append((kind, owner))
    if verbose:
        print(f"river_startup: {len(groups)} courses, {len(groups) * len(t)} relief samples", flush=True)
    P = np.concatenate(points)
    P /= np.linalg.norm(P, axis=1, keepdims=True)
    h = np.concatenate([elevation(ctx, P[s:s + 200000], valleys=False) for s in range(0, len(P), 200000)]).reshape(len(groups), -1)
    caps = np.where(np.isnan(np.stack(depth)), 1e30, np.maximum(h, 0.0) - RIVER_BANK * np.nan_to_num(np.stack(depth))).min(1)
    main, connector, relief = np.full(N, 1e30), np.full(N, 1e30), np.zeros(N)
    for (kind, owner), cap, row in zip(groups, caps, h):
        if kind == 0:
            main[owner], relief[owner] = cap, row.mean()
        else:
            connector[owner] = cap
    # 3. Erosion::Condition.
    fill, knick = 15.0, 0.03
    order, children = [], [[] for _ in range(N)]
    for c in np.flatnonzero(has):
        children[receiver[c]].append(int(c))
    order = [int(c) for c in np.flatnonzero(~has)]
    for i in range(N):
        if i >= len(order):
            break
        order.extend(children[order[i]])
    z = level.copy()
    for c in reversed(order):
        if flags[c] & 1:
            z[c] = min(z[c], main[c] + fill)
        r = receiver[c]
        if r >= 0:
            z[r] = min(z[r], z[c])
            if flags[c] & 4:
                z[r] = min(z[r], connector[c] + fill)
    for c in order:
        r = receiver[c]
        if r < 0:
            continue
        bound = z[r] + knick * length[c]
        if flags[c] & 2:
            bound = min(bound, 2.0 * (main[r] + fill) - z[r])
        if flags[c] & 4:
            bound = min(bound, 2.0 * (connector[c] + fill) - z[r])
        z[c] = min(z[c], bound)
    wall = np.full(N, 12.0)
    for c in order:
        if flags[c] & 1:
            slope = (0.2 + 0.3 * _smooth(300.0, 1200.0, amplitude[c])) * rock[c] ** -0.25
            above = max(relief[c] - z[c], 0.0) + 0.25 * amplitude[c]
            wall[c] = round(min(max(above / slope, 300.0), 6000.0) / 25.0)
        elif receiver[c] >= 0:
            wall[c] = wall[receiver[c]]
    out = (_level16(z), wall * 25.0, sinuous, floor)
    np.savez(disk, stamp=stamp, stage=out[0], wall=out[1], sinuous=out[2], floor=out[3])
    return out


def _bez(k, t):
    """A quadratic Bezier of controls k (3,) or (3, d) at the parameters t (n,)."""
    s = 1.0 - t
    if np.ndim(k) == 2:
        return (s * s)[:, None] * k[0] + (2.0 * s * t)[:, None] * k[1] + (t * t)[:, None] * k[2]
    return s * s * k[0] + 2.0 * s * t * k[1] + t * t * k[2]


def _straight(k):
    return bool((k["xyz"][0] == k["xyz"][1]).all() or (k["xyz"][1] == k["xyz"][2]).all())


def _course_tangent(k, t):
    """ErosionCourseTangent: the direction at t (n, 3), a repeated control's straight run its regular limit."""
    a, b, c = k["xyz"]
    if _straight(k):
        return np.broadcast_to(c - a, (len(t), 3)).copy()
    return (b - a)[None] + t[:, None] * ((c - b) - (b - a))[None]


def _meander_octave(wave, finest, sinuous):
    r = wave / finest
    share = RIVER_MEANDER[3] + (RIVER_MEANDER[2] - RIVER_MEANDER[3]) * (1.0 - _smooth(2.0, 4.0, r))
    valley = np.maximum(_smooth(RIVER_SPLIT / 1.4, RIVER_SPLIT * 1.4, r),
                        _smooth(RIVER_CHANNEL_WAVE, 2.*RIVER_CHANNEL_WAVE, wave))
    return share * wave * _smooth(0.7, 1.4, r) * sinuous, valley


def _meander_bounds(finest, sinuous):
    """ErosionMeanderBounds: (the floodplain's meanders' bound, twice their amplitudes; the valley's amplitudes summed)."""
    fine, coarse = 0.0, 0.0
    for o in range(10):
        amp, split = _meander_octave(RIVER_MEANDER[0] * 0.5 ** o, finest, sinuous)
        fine, coarse = fine + 2.0 * amp * (1.0 - split), coarse + amp * split
    return fine, coarse


def _finest(lq):
    return RIVER_MEANDER[1] * 2.0 * erosion_river_size(2.0 ** lq)[0]


COST = dict(meander_octaves=0)  # step B's noise octaves read, for the per-point cost


def _meander(ctx, k, t, along, valley=False):
    """ErosionMeander: (mc, dmc, mf, dmf) at the parameters t (n,), along the unit tangents `along` (n, 3), and the course's
    point on the sphere (n, 3), the chordal curve's point taken radially; with valley, also the floor's half-width with
    its noise and that noise (2, n). The floodplain's meanders bend the channel within the floor, the valley beyond."""
    b = _bez(k["xyz"], t)
    q = b / np.linalg.norm(b, axis=1, keepdims=True)
    lq = _bez(k.get('trace_lq', k['lq']), t)
    n_v = _course_noise(ctx, q, RIVER_VALLEY_NOISE[0], 17)
    floor = np.minimum(_valley_floor(2.0 ** lq, _bez(k["floor"], t)) * 2.0 ** (RIVER_VALLEY_NOISE[1] * n_v), RIVER_FLOOR[2])
    if _weight(ctx, R/RIVER_MEANDER[0]) <= 0.:
        m = np.zeros((4, len(t)))
        return (m, q, np.stack((floor, n_v))) if valley else (m, q)
    finest, sinuous = _finest(lq), _bez(k["sinuous"], t)
    m, fine = np.zeros((4, len(t))), np.zeros(len(t))
    for o in range(10):
        wave = RIVER_MEANDER[0] * 0.5 ** o
        if not (wave >= 0.7 * finest).any():
            break
        amp, split = _meander_octave(wave, finest, sinuous)
        fine += 2.0 * amp * (1.0 - split)
        f = R / wave
        w = _weight(ctx, f)
        sel = np.flatnonzero((amp > 0.0) & (wave >= 0.7 * finest))
        if w > 0.0 and len(sel):
            COST["meander_octaves"] += len(sel)
            c, qq = _lattice(q[sel], f, o)
            v, g = gradient_noise_d(c, qq, _rseed(RIVER_SEED) + o)
            dv = (g * along[sel]).sum(1) / wave
            a = w * amp[sel] / SIGMA
            m[:, sel] += np.stack((split[sel] * v, split[sel] * dv, (1.0 - split[sel]) * v, (1.0 - split[sel]) * dv)) * a
    kf = np.maximum(fine, 1e-9)
    tc, tf = np.tanh(m[0] / RIVER_OFFSET_MAX), np.tanh(m[2] / kf)
    free = np.clip((floor - 2.0 * erosion_river_size(2.0 ** lq)[0]) / kf, 0.0, 1.0)
    offset, slope = kf * tf, m[3] * (1.0 - tf * tf)
    m = np.stack((RIVER_OFFSET_MAX * tc + (1.0 - free) * offset, m[1] * (1.0 - tc * tc) + (1.0 - free) * slope, free * offset, free * slope))
    return (m, q, np.stack((floor, n_v))) if valley else (m, q)


def _course_noise(ctx, q, wave, salt):
    """ErosionCourseNoise: a noise of wavelength `wave` (m) at the course's points q, within +-1."""
    f = R / wave
    weight = _weight(ctx, f)
    if weight <= 0.:
        return np.zeros(len(q))
    COST["meander_octaves"] += len(q)
    c, qq = _lattice(q, f, 0)
    n = weight * _gradient(_corner_hashes(c), qq, _rseed(RIVER_SEED) + salt, True)
    return np.clip(n / (2.0 * SIGMA), -1.0, 1.0)


def _course_share(lq):
    """ErosionCourseShare: the depth share, 0 at RIVER_Q[0], 1 from RIVER_Q[1]."""
    t = np.clip((np.exp2(lq)-RIVER_Q[0])/(RIVER_Q[1]-RIVER_Q[0]), 0., 1.)
    return t*t*(3.-2.*t)


def _width_factor(ctx, p, opening):
    """ErosionWidthFactor: bounded centred modulation, by the valley opening and two finer scales."""
    n = .5*opening + .3*_course_noise(ctx, p, RIVER_WIDTH_NOISE[0], 18)
    n += .2*_course_noise(ctx, p, RIVER_WIDTH_NOISE[0]*.25, 19)
    return 1.0 + RIVER_WIDTH_NOISE[1]*n


def _bank_factor(ctx, p):
    n = .55*_course_noise(ctx, p, RIVER_BANK_DETAIL[0], 20)
    n += .30*_course_noise(ctx, p, RIVER_BANK_DETAIL[0]*.25, 21)
    n += .15*_course_noise(ctx, p, RIVER_BANK_DETAIL[0]*.0625, 22)
    return 1.+RIVER_BANK_DETAIL[1]*n


def _river_spur_relief(ground, parent, fine):
    residual = np.maximum(ground-parent-fine, 0.)
    rounding = RIVER_SPURS[1]
    return np.where(residual < rounding, .5*residual*residual/rounding, residual-.5*rounding)


def river_spur_lift(ground, parent, fine, bank_level, keep):
    """ErosionSpurLift: the positive terrain residual reduces incision, without raising original ground."""
    spur, rounding = _river_spur_relief(ground, parent, fine), RIVER_SPURS[1]
    above = np.maximum(ground-bank_level, 0.)
    return keep*(above*above/(above+rounding))*spur/np.maximum(above+spur, 1e-6)


def river_spur_bank_lift(lift, run):
    """ErosionSpurBankLift: recovered height needs horizontal room beyond the physical dry bank."""
    run = np.maximum(run, 0.)
    allowance = RIVER_SPURS[2]*run*run/(run + RIVER_SPURS[1]/RIVER_SPURS[2])
    return np.where(lift <= .5*allowance, lift, allowance*(1.-.25*allowance/np.maximum(lift, 1e-9)))


def river_confinement(ground, parent, fine, bank_level):
    """ErosionConfinement: each flank contracts around its own terrain mass, within the original corridor."""
    above = np.maximum(ground-bank_level, 0.) + RIVER_SPURS[1]
    ratio = above/(above + RIVER_CONFINEMENT[1]*_river_spur_relief(ground, parent, fine))
    return RIVER_CONFINEMENT[0] + (1.-RIVER_CONFINEMENT[0])*ratio


def _wall_profile(x, lq):
    """ErosionWallProfile: the walls' rounded ramp at x, 0 at the floor's edge to 1 at the relief."""
    r = RIVER_WALL[0] + (RIVER_WALL[1] - RIVER_WALL[0]) * _smooth(math.log2(RIVER_Q[1]), math.log2(RIVER_WALL[2]), lq)
    t, s = np.clip(x, 0.0, 1.0), 1.0 / (1.0 - r)
    return np.where(t < r, 0.5 * s * t * t / r, np.where(t > 1.0 - r, 1.0 - 0.5 * s * (1.0 - t) ** 2 / r, s * (t - 0.5 * r)))


def river_corridor_profile(x, s):
    """ErosionCorridorProfile: signed, composed terrain change with the local fields frozen."""
    dv = np.hypot(s['along'], s['lv']+x)
    dc = np.hypot(s['along'], s['lc']+s['ratio']*x)
    g = _wall_profile((dv-s['F'])/(s['D']-s['F']), s['lq'])
    rough = s['rough']*_smooth(2.*s['bank'], 4.*s['bank'], dc)
    keep = _smooth(2.*s['bank'], s['keep'], dc)
    above = np.maximum(s['height']-rough, 0.)
    lift = keep*above*above/(above+RIVER_SPURS[1])*s['spur']/np.maximum(above+s['spur'], 1e-6)
    lift = river_spur_bank_lift(lift, dc-2.*s['bank'])
    delta = (rough-s['height']+lift)*(1.-g)
    return delta*np.where(delta > 0., s['fill'], s['share'])


def river_corridor_mean(s, radius):
    """ErosionCorridorMean: four-point quadrature split at the physical section's transitions."""
    s = {key: np.broadcast_to(value, np.shape(s['F'])) for key, value in s.items()}
    active = (np.abs(s['along']) < s['D']) & ~((s['fill'] <= 0.) & (s['height'] <= np.minimum(s['rough'], 0.)))
    if not active.any():
        return np.zeros_like(s['F'])
    r = np.full_like(s['F'], radius)
    rounding = RIVER_WALL[0]+(RIVER_WALL[1]-RIVER_WALL[0])*_smooth(math.log2(RIVER_Q[1]), math.log2(RIVER_WALL[2]), s['lq'])
    wall = s['D']-s['F']
    edges = [-r, r]
    for width in (s['F'], s['F']+rounding*wall, s['D']-rounding*wall, s['D']):
        reach = np.sqrt(np.maximum(width*width-s['along']*s['along'], 0.))
        edges.extend((-s['lv']-reach, -s['lv']+reach))
    for width in (2.*s['bank'], 4.*s['bank'], s['keep']):
        reach = np.sqrt(np.maximum(width*width-s['along']*s['along'], 0.))
        edges.extend(((-s['lc']-reach)/s['ratio'], (-s['lc']+reach)/s['ratio']))
    edges = np.sort(np.clip(np.stack(edges, axis=-1), -radius, radius), axis=-1)
    nodes = np.array([.0694318442, .3300094782, .6699905218, .9305681558])
    weights = np.array([.1739274226, .3260725774, .3260725774, .1739274226])
    total = np.zeros_like(r)
    for part in range(15):
        lo, hi = edges[:, part], edges[:, part+1]
        ids = np.flatnonzero((hi > lo) & active)
        if not len(ids):
            continue
        a = {key: value[ids, None] for key, value in s.items()}
        x = lo[ids, None]+(hi-lo)[ids, None]*nodes
        total[ids] += (hi-lo)[ids]*np.sum(river_corridor_profile(x, a)*weights, axis=1)
    return total/(2.*radius)


def _valley_floor(q, floor):
    """ErosionValleyFloor: the floor's half-width (m) by the law, before its noise."""
    return 0.5 * RIVER_FLOOR[0] * np.power(q, RIVER_FLOOR[1]) * 2.0 ** floor


def _cell_scale(c, n):
    st = (np.stack([c % n, c // n % n], -1).astype(np.float64) + 0.5) * 2.0 / n - 1.0
    k = 1.0 + (st * st).sum(-1)
    return np.minimum(np.sqrt(1.0 + st[..., 1] ** 2), np.sqrt(1.0 + st[..., 0] ** 2)) / k


def _river_node(c, seed=None):
    words, n = erosion_map(seed)
    stage, wall, sinuous, floor = erosion_courses(seed)
    bits = int(words[c, 1])
    data = int(_flow_words[PLANET_SEED if seed is None else seed][c, 0])
    code = data & 255
    return dict(c=c, at=_enode(np.array([c]), n)[0].astype(np.float64), bits=bits, code=code, out_code=data>>8&255,
                broken=bool(data & (1<<16)), graph_code=bits>>16&255, stops=_contacts[PLANET_SEED if seed is None else seed][c], lq=code / 8.0 - 8.0,
                stage=stage[c], wall=wall[c], sinuous=sinuous[c], floor=floor[c],
                lake=(int(_basins[PLANET_SEED if seed is None else seed][c, 0]) & 65535)*.25-8192.)


def _fan_strength(discharge, grade, wall):
    return _smooth(RIVER_DELTA[0], RIVER_DELTA[1], discharge)*(1.-_smooth(.002, .01, grade))*(1.-_smooth(600., 1600., wall))


def _node_courses(c, seed=None):
    """ErosionMainCourse: node c's main course and what continues it, or None without a river."""
    words, n = erosion_map(seed)
    v = _river_node(c, seed)
    bits = v["bits"]
    outlet = (bits & (_SEA | _LAKE)) != 0
    twice = 16.0 * (math.log2(RIVER_Q[0]) + 8.0)
    down = v
    if not outlet:
        if not bits & _HAS_RECEIVER:
            return None
        down = _river_node(int(_eneighbour(np.array([c]), np.array([bits & 7]), n)[0]), seed)
    if 2*(max(v['graph_code'], down['graph_code'])+1) < twice:
        return None
    main, up, connectors = 8, v, 0
    for k in range(8):
        if (bits >> (4 + k)) & 1:
            u = _river_node(int(_eneighbour(np.array([c]), np.array([k]), n)[0]), seed)
            target_code = u['out_code'] if u['stops'][2] < 1. else v['code']
            if u['out_code'] + target_code >= twice:
                connectors |= 1 << k
            if main == 8 or u['graph_code'] > up['graph_code']:
                main, up = k, u
    if outlet and main == 8:
        return None
    inflow = main < 8
    if v['code']+(v['code'] if v['broken'] else down['code']) < twice and (not inflow or 2*up['out_code'] < twice) and connectors == 0:
        return None
    head = not inflow or up['graph_code']+v['graph_code'] < twice
    up = dict(up, lq=up['out_code']/8.-8.)
    connectors &= ~(1 << main) if inflow else 0xFF
    keys = ("stage", "lq", "wall", "sinuous", "floor")
    start = {key: 0.5 * (up[key] + v[key]) if inflow else v[key] for key in keys}
    end = {key: 0.5 * (v[key] + down[key]) for key in keys}
    if inflow and up['broken']:
        start['lq'] = up['lq']
    if v['broken']:
        end['lq'] = v['lq']
    b = v["at"]
    k = dict(xyz=np.stack((0.5 * (up["at"] + b) if inflow else b, b, b if outlet else 0.5 * (b + down["at"]))),
             taper=False, dry=False, flare=np.zeros(3), fan=np.zeros(3), mouth=bool((bits | down['bits']) & (_LAKE | _SEA)) or np.any(v['stops'][:2] < 1.),
             stops=v['stops'][:2], part_lq=np.array([up['lq'], v['lq']]), split=True, fan_first=False,
             **{key: np.array([start[key], v[key], end[key]]) for key in keys})
    k['trace_lq'] = np.array([.5*(up['graph_code']+v['graph_code']) if inflow else v['graph_code'],
                             v['graph_code'], .5*(v['graph_code']+down['graph_code'])])/8.-8.
    if bits & _SEA:
        grade = start['stage']/max(np.linalg.norm(k['xyz'][1]-k['xyz'][0])*R, 1.)
        fan = _fan_strength(2.**v['lq'], grade, v['wall'])
        upstream = np.linalg.norm(k['xyz'][1]-k['xyz'][0])*R
        through = upstream/max(upstream+RIVER_EXTEND[0]*float(_cell_scale(np.array(c), n))*v['stops'][3], 1.)
        k['fan'] = np.array([0., fan*through, fan*through])
    if v['lake'] <= 0. and np.any(k['stops'] < 1.):
        first = k['stops'][0] < 1. and (k['stops'][1] >= 1. or up['out_code'] > v['code'])
        begin, end = (0., .5*k['stops'][0]) if first else (.5, .5+.5*k['stops'][1])
        at = lambda t: (1.-t)**2*k['xyz'][0]+2.*t*(1.-t)*k['xyz'][1]+t*t*k['xyz'][2]
        run = np.linalg.norm(at(end)-at(begin))*R
        discharge = 2.**(up['lq'] if first else v['lq'])
        width = float(erosion_river_size(discharge)[0])
        fan = _fan_strength(discharge, max(float(_bez(k['stage'], begin)), 0.)/max(run, 1.), float(_bez(k['wall'], end)))
        fan *= _smooth(4.*width, 12.*width, run)
        k['fan'] = (np.array([0., .5, 1.])-begin)*fan/max(end-begin, .001)
        k['fan_first'] = first
    return dict(main=k, r=v, head=head, outlet=outlet, main_inflow=main, connectors=connectors,
                scale=float(_cell_scale(np.array(c), n)))


def _head_course(v):
    k = dict(v["main"])
    extent = RIVER_EXTEND[1] * v["scale"]
    t0 = _course_tangent(k, np.zeros(1))[0]
    end = k["xyz"][0]
    start = end - extent / R * t0 / np.linalg.norm(t0)
    z, rise = k["stage"][0], RIVER_EXTEND[2] * extent
    k.update(xyz=np.stack((start, 0.5 * (start + end), end)), stage=np.array([z + rise, z + 0.5 * rise, z]),
             lq=np.full(3, k["lq"][0]), wall=np.full(3, k["wall"][0]), sinuous=np.full(3, k["sinuous"][0]),
             floor=np.full(3, k["floor"][0]), dry=True, fan=np.zeros(3), stops=np.ones(2), split=False, fan_first=False)
    k['trace_lq'] = np.full(3, k['trace_lq'][0])
    return k


def _outlet_course(v):
    k = dict(v["main"])
    a, b, _ = k["xyz"]
    d = (b - a) / np.linalg.norm(b - a)
    end = b + RIVER_EXTEND[0] * v["scale"] / R * d
    k.update(xyz=np.stack((b, 0.5 * (b + end), end)), **{key: np.full(3, k[key][2]) for key in ("stage", "lq", "wall", "sinuous", "floor")})
    upstream = max(np.linalg.norm(b-a)*R, 1.)
    fan_end = v['main']['fan'][2]*(1.+RIVER_EXTEND[0]*v['scale']/upstream)
    k['fan'] = np.array([v['main']['fan'][2], .5*(v['main']['fan'][2]+fan_end), fan_end])
    k['stops'] = np.full(2, 0. if v['r']['stops'][1] < 1. else v['r']['stops'][3])
    k['split'] = False
    k['fan_first'] = False
    k['trace_lq'] = np.full(3, k['trace_lq'][2])
    return k


def _junction(main, zS):
    """ErosionJunction: the first t from 0.5 where the main stage is down to zS."""
    z0 = main["stage"] - zS
    t = 0.0 if z0[0] <= 0.0 else z0[0] / max(z0[0] - z0[1] + math.sqrt(max(z0[1] ** 2 - z0[0] * z0[2], 0.0)), 1e-20)
    return min(max(t, 0.5), 1.0)


def _triangle_distance(a, b, c, up):
    """ErosionTriangleDistance: from the origin to the triangles a, b, c (n, 3) in the planes normal to up; zero inside."""
    e = (b - a, c - b, a - c)
    s = [(np.cross(ei, -x) * up).sum(1) for ei, x in zip(e, (a, b, c))]
    inside = ((s[0] >= 0) & (s[1] >= 0) & (s[2] >= 0)) | ((s[0] <= 0) & (s[1] <= 0) & (s[2] <= 0))
    d = np.full(len(a), np.inf)
    for x, ei in zip((a, b, c), e):
        u = np.clip(-(x * ei).sum(1) / np.maximum((ei * ei).sum(1), 1e-30), 0.0, 1.0)
        d = np.minimum(d, np.linalg.norm(x + u[:, None] * ei, axis=1))
    return np.where(inside, 0.0, d)


def _connector(ctx, v, u):
    """ErosionConnector: the inflow u re-routed to the main course's channel, arriving at Howard's angle."""
    main = v["main"]
    zS = 0.5 * (u["stage"] + v["r"]["stage"])
    tj = _junction(main, zS)
    t = np.array([tj])
    tangent = _course_tangent(main, t)[0]
    m, q, valley = _meander(ctx, main, t, (tangent / np.linalg.norm(tangent))[None], valley=True)
    q = q[0]
    along = tangent - (tangent @ q) * q
    along /= np.linalg.norm(along)
    left = np.cross(along, q)
    J = q + (m[0, 0] + m[2, 0]) / R * left
    a = 0.5 * (u["at"] + v["r"]["at"])
    into = (v["r"]["at"] - u["at"]) / np.linalg.norm(v["r"]["at"] - u["at"])
    span = max(np.linalg.norm(J - a), 1.0 / R)
    zJ = float(_bez(main["stage"], t)[0])
    sa, sb, sc = main["stage"]
    if _straight(main):
        slope = abs(sc - sa) / max(np.linalg.norm(main["xyz"][2] - main["xyz"][0]) * R, 1e-6)
    else:
        slope = abs(sb - sa + tj * ((sc - sb) - (sb - sa))) / max(np.linalg.norm(tangent) * R, 1e-6)
    cosine = min(max(slope / max((zS - zJ) / (span * R), 1e-9), 0.0), 1.0)
    theta = math.radians(min(max(math.degrees(math.acos(cosine)), RIVER_JUNCTION[0]), RIVER_JUNCTION[1]))
    side = 1.0 if (a - J) @ left > 0.0 else -1.0
    arrive = math.cos(theta) * along - side * math.sin(theta) * left
    d = J - a
    det = np.cross(into, arrive) @ q
    l0, l1 = (np.cross(d, arrive) @ q) / det, (np.cross(into, d) @ q) / det
    ahead = abs(det) > 1e-6 and 0.0 < l0 < 1.5 * span and 0.0 < l1 < 1.5 * span
    ctrl = a + min(l0, np.linalg.norm(v["r"]["at"] - a)) * into if ahead else 0.5 * (a + J)
    wS, wJ = 0.5 * (u["wall"] + v["r"]["wall"]), float(_bez(main["wall"], t)[0])
    sS, sJ = 0.5 * (u["sinuous"] + v["r"]["sinuous"]), float(_bez(main["sinuous"], t)[0])
    fS, fJ = 0.5 * (u["floor"] + v["r"]["floor"]), float(_bez(main["floor"], t)[0])
    # Its stage leaves at its own course's slope, falling to the main's: past its start the two go on alike.
    slope_up = (v["r"]["stage"] - u["stage"]) / max(np.linalg.norm(v["r"]["at"] - u["at"]) * R, 1e-6)
    zM = max(zS + slope_up * np.linalg.norm(ctrl - a) * R, zJ)
    incoming_lq = u['out_code']/8.-8.
    stop = u['stops'][2]
    k = dict(xyz=np.stack((a, ctrl, J)), stage=np.array([zS, zM, zJ]), lq=np.full(3, incoming_lq if stop < 1. else .5*(incoming_lq+v['r']['lq'])),
                trace_lq=np.full(3, .5*(u['graph_code']+v['r']['graph_code'])/8.-8.),
                wall=np.array([wS, 0.5 * (wS + wJ), wJ]), sinuous=np.array([sS, 0.5 * (sS + sJ), sJ]),
                floor=np.array([fS, 0.5 * (fS + fJ), fJ]), taper=True, dry=False,
                flare=np.zeros(3), fan=np.zeros(3), mouth=main['mouth'] or stop < 1.,
                stops=np.full(2, stop), split=False, part_lq=np.zeros(2), fan_first=False,
                junction=tj, octaves=int(np.sum(RIVER_MEANDER[0] * 0.5 ** np.arange(10) >= 0.7 * _finest(main["lq"][1]))))
    if stop >= 1. and 2.**k['lq'][0] > RIVER_Q[1]:
        main_width = float(erosion_river_size(2.**_bez(main['lq'], t)[0])[0])
        receiving_flow = along+np.clip(m[1, 0]+m[3, 0], -1., 1.)*left
        receiving_flow /= np.linalg.norm(receiving_flow)
        turn = float(receiving_flow @ np.cross((J-ctrl)/np.linalg.norm(J-ctrl), q))
        bank_turn = np.sign(turn)*_smooth(0., math.sin(math.radians(RIVER_JUNCTION[0])), abs(turn))
        receiving_width = main_width*float(_width_factor(ctx, q[None], valley[1])[0])
        k['flare'] = np.array([receiving_width, main_width, bank_turn])
    if stop < 1. and v['r']['lake'] <= 0.:
        end = (1.-stop)**2*a+2.*stop*(1.-stop)*ctrl+stop*stop*J
        run = np.linalg.norm(end-a)*R
        discharge = 2.**incoming_lq
        width = float(erosion_river_size(discharge)[0])
        fan = _fan_strength(discharge, max(zS, 0.)/max(run, 1.), float(_bez(k['wall'], stop)))
        fan *= _smooth(4.*width, 12.*width, run)
        k['fan'] = np.array([0., .5, 1.])*fan/max(stop, .001)
    return k


# gErosionWater (Erosion.hlsli): the pixel's water contour reads the channels alone; no corridor, bed or ground change.
WATER = False


def _course_reach(k):
    """ErosionCourseReach: its corridor or its channel, and its valley's offset (m); the channel's alone under WATER."""
    lq = max(k['lq'].max(), k['part_lq'].max() if k.get('split', False) else -1e9)
    trace = k.get('trace_lq', k['lq'])
    bounds = max(_meander_bounds(_finest(trace.max()), 1.0)[0], _meander_bounds(_finest(min(trace[0], trace[2])), 1.0)[0])
    nominal = float(erosion_river_size(2.0**lq)[0])
    W = max((1.0 + RIVER_WIDTH_NOISE[1])*nominal, k['flare'][0]) + RIVER_BANK_EDGE[0]
    W += max(min(RIVER_MOUTH[0]*nominal, RIVER_MOUTH[2]) if k.get('mouth', False) else 0., _smooth(0., 1., k['fan'].max())*RIVER_DELTA[3])
    F = min(float(_valley_floor(2.0 ** lq, k["floor"].max())) * 2.0 ** RIVER_VALLEY_NOISE[1], RIVER_FLOOR[2]) + 2.*math.sqrt(2.)*W
    share = _course_share(lq)
    D = min(share*F + max(share*k["wall"].max() * 2.0 ** RIVER_VALLEY_NOISE[2], 1.0), RIVER_REACH)
    return max(0. if WATER else D, 2.0 * W + bounds) + bounds + RIVER_OFFSET_MAX


def river_channel_mean(d, w, depth, radius):
    """Exact box mean of a flat wet bed and depth-scaled cubic bank shoulder."""
    lo = np.maximum(np.stack((d-radius, -d-radius), -1), 0.)
    hi = np.maximum(np.stack((d+radius, -d+radius), -1), 0.)
    w, depth = (np.asarray(x)[..., None] for x in (w, depth))
    shoulder = np.minimum(w, np.maximum(RIVER_BANK_SHOULDER[0], RIVER_BANK_SHOULDER[1]*depth))
    core = w-shoulder
    area = np.minimum(hi, core)-np.minimum(lo, core)
    a, b = (np.clip((x-core)/shoulder, 0., 1.) for x in (lo, hi))
    span = b-a
    mean = a*a*(3.-2.*a)+span*(3.*a*(1.-a)+span*(1.-2.*a-.5*span))
    area += shoulder*span*np.maximum(1.-mean, 0.)
    return (depth*area).sum(axis=-1)/(2.*radius)


def river_mouth_share(k, t, along, width):
    """Fixed physical approach to the cached contact, zero at the start of its owning part."""
    a, b, c = k['xyz']
    middle = .25*a+.5*b+.25*c
    first = (t < .5) & k.get('split', False)
    length = (np.where(first, np.linalg.norm(middle-a), np.linalg.norm(c-middle))
              if k.get('split', False) else np.linalg.norm(c-a))*R
    length = np.maximum(length, 1.)
    part = np.where(first, 2.*t, 2.*t-1.) if k.get('split', False) else t
    limit = np.where(first, k['stops'][0], k['stops'][1])
    run = np.maximum(np.minimum(RIVER_MOUTH[1]*width, limit*length), .001)
    remaining = (limit-part)*length-along
    return np.where((limit > 0.) & (limit < 1.), 1.-_smooth(0., run, remaining), 0.)


def river_channel_bank_cut(d, w, bank_height, above, radius):
    """Mean positive dry-bank incision, intersected with the ground before the symmetric box filter."""
    lo = np.maximum(np.stack((d - radius, -d - radius), -1), 0.)
    hi = np.maximum(np.stack((d + radius, -d + radius), -1), 0.)
    w, bank_height, above = (np.asarray(x)[..., None] for x in (w, bank_height, above))
    area = above * (np.minimum(hi, w) - np.minimum(lo, w))
    fraction = np.clip(above / np.maximum(bank_height, 1e-9), 0., 1.)
    end = .5 - np.sin(np.arcsin(1. - 2. * fraction) / 3.)
    shoulder = np.minimum(w, np.maximum(RIVER_BANK_SHOULDER[0], RIVER_BANK_SHOULDER[1]*bank_height))
    a, b = (np.clip((x - w) / shoulder, 0., end) for x in (lo, hi))
    span = b - a
    mean = a*a*(3. - 2.*a) + span*(3.*a*(1. - a) + span*(1. - 2.*a - .5*span))
    area += shoulder*span*np.maximum(above - bank_height*mean, 0.)
    area += np.maximum(np.minimum(hi, 2.*w)-np.maximum(lo, w+shoulder), 0.)*np.maximum(above-bank_height, 0.)
    rise = np.maximum(above - bank_height, 0.)
    reach = rise / RIVER_STEEP_BANK
    c, e = (np.clip(x - 2.*w, 0., reach) for x in (lo, hi))
    area += (e-c)*np.maximum(rise - .5*RIVER_STEEP_BANK*(c+e), 0.)
    return area.sum(-1) / (2.*radius)


def river_channel_coverage(d, w, radius):
    return np.maximum(np.minimum(d + radius, w) - np.maximum(d - radius, -w), 0.) / (2.*radius)


def river_stop_share(k, t, along, radius):
    stops = k.get('stops', np.ones(2))
    split = k.get('split', False)
    first = (t < .5) if split else np.zeros_like(t, dtype=bool)
    limit = np.where(first, stops[0], stops[1])
    a, b, c = k['xyz']
    middle = .25*a+.5*b+.25*c
    length = np.where(first, np.linalg.norm(middle-a), np.linalg.norm(c-middle)) if split else np.linalg.norm(c-a)
    length = np.maximum(length*R, 1.)
    part = np.where(first, 2.*t, 2.*t-1.) if split else t
    beyond = (part-limit)*length+along
    def primitive(x):
        u = np.clip(x/RIVER_CONTACT[2], 0., 1.)
        return np.minimum(x, 0.)+RIVER_CONTACT[2]*(u-u**3+.5*u**4)
    return np.where(limit >= 1., 1., np.clip((primitive(beyond+radius)-primitive(beyond-radius))/(2.*radius), 0., 1.))


def river_interval_coverage(lo, hi, radius):
    """Exact union of three clipped intervals, including containment and empty branches."""
    covered = np.maximum(hi-lo, 0.).sum(axis=-1)
    for a, b in ((0, 1), (0, 2), (1, 2)):
        covered -= np.maximum(np.minimum(hi[..., a], hi[..., b])-np.maximum(lo[..., a], lo[..., b]), 0.)
    covered += np.maximum(hi.min(axis=-1)-lo.max(axis=-1), 0.)
    return np.clip(covered/(2.*radius), 0., 1.)


def _corridor(ctx, k, p, hr, parent, fine, radius, sea, out, ids, cost):
    """ErosionCorridor at the points p[ids] (unit), into the combined fields out."""
    if _course_share(max(k['lq'].max(), k['part_lq'].max() if k.get('split', False) else -1e9)) <= 0.0:
        return
    P = p[ids]
    proj = lambda x: (x[None] - P) - ((x[None] - P) * P).sum(1, keepdims=True) * P
    a, b, c = (proj(x) for x in k["xyz"])
    e = c - a
    u = np.clip(-(a * e).sum(1) / np.maximum((e * e).sum(1), 1e-30), 0.0, 1.0)
    near_chord = (np.linalg.norm(a + u[:, None] * e, axis=1) - 0.5 * np.linalg.norm(b - 0.5 * (a + c), axis=1)) * R <= _course_reach(k) + radius
    ids, P, a, b, c = ids[near_chord], P[near_chord], a[near_chord], b[near_chord], c[near_chord]
    if not len(ids):
        return
    cost["corridors"][ids] += 1
    _, t, nearest = _curve(a, b, c)
    if _straight(k):
        T = c - a
    else:
        T = (b - a) + t[:, None] * ((c - b) - (b - a))
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    N = np.cross(T, P)
    lat, along = -(nearest * N).sum(1) * R, -(nearest * T).sum(1) * R
    # Past its ends, the stage along its slope, its neighbour's to first order.
    sa, sb, sc = k["stage"]
    if _straight(k):
        slope_z = (sc - sa) / np.maximum(np.linalg.norm(c - a, axis=1) * R, 1e-6)
    else:
        slope_z = (sb - sa + t * ((sc - sb) - (sb - sa))) / np.maximum(np.linalg.norm((b - a) + t[:, None] * ((c - b) - (b - a)), axis=1) * R, 1e-6)
    lq = _bez(k["lq"], t)
    if k.get('split', False) and np.any(k['stops'] < 1.):
        up = k['part_lq'][0] if k['stops'][0] < 1. else k['lq'][0]+(k['part_lq'][1]-k['lq'][0])*_smooth(0., .5, t)
        down = k['part_lq'][1] if k['stops'][1] < 1. else k['part_lq'][1]+(k['lq'][2]-k['part_lq'][1])*_smooth(.5, 1., t)
        lq = np.where(t < .5, up, down)
    z, q = _bez(k["stage"], t) + slope_z * along, 2.0 ** lq
    W0, depth0 = erosion_river_size(q)
    approach = river_mouth_share(k, t, along, W0) if k.get('mouth', False) else np.zeros_like(t)
    lake_level = out.get('lake_level', np.zeros(len(p)))[ids]
    z -= np.maximum(z-lake_level, 0.)*approach
    stop = river_stop_share(k, t, along, radius)
    live = np.zeros(len(t)) if k["dry"] else _smooth(RIVER_Q[1], RIVER_Q[2], q)*stop
    share = _course_share(lq) * (_smooth(0., 1., t) if k['dry'] else stop)
    fine_max, coarse = _meander_bounds(_finest(_bez(k.get('trace_lq', k['lq']), t)), _bez(k["sinuous"], t))
    # The corridor's half-width bound, the valley's noise at its largest.
    wall = share * _bez(k["wall"], t)
    width_bound = np.maximum((1.0 + RIVER_WIDTH_NOISE[1])*W0, k['flare'][0]) + RIVER_BANK_EDGE[0]
    width_bound += np.maximum(np.minimum(RIVER_MOUTH[0]*W0, RIVER_MOUTH[2]) if k.get('mouth', False) else 0., _smooth(0., 1., k['fan'].max())*RIVER_DELTA[3])
    D = np.minimum(share * (np.minimum(_valley_floor(q, _bez(k["floor"], t)) * 2.0 ** RIVER_VALLEY_NOISE[1], RIVER_FLOOR[2]) + 2.*math.sqrt(2.)*width_bound)
                   + np.maximum(wall * 2.0 ** RIVER_VALLEY_NOISE[2], 1.0), RIVER_REACH)
    coarse = RIVER_OFFSET_MAX * np.tanh(2.5 * coarse / RIVER_OFFSET_MAX)
    dv_low = np.maximum(np.abs(along), (np.abs(lat) - coarse - fine_max) * math.sqrt(0.5))
    dc_low = dv_low
    edge_max = width_bound * live + radius
    bank_max = edge_max - radius
    channel_low = np.where(dc_low > edge_max + bank_max,
                           z + (1.-RIVER_BANK_DETAIL[1])*RIVER_BANK*depth0*live + RIVER_STEEP_BANK * (dc_low - edge_max - bank_max), -1e9)
    keep = ((share > 0.) | (live > 0.)) & ~((dv_low >= D + radius) & ((live <= 0.0) | (channel_low >= hr[ids])))
    keep &= ~((live <= 0.) & (np.abs(along) >= D))
    if WATER:  # a channel out of reach adds no water: every branch lies within its width bound
        keep &= (live > 0.) & (dc_low <= width_bound + radius)
    sub = np.flatnonzero(keep)
    if not len(sub):
        return
    ids = ids[sub]
    remaining = np.linalg.norm(c-nearest, axis=1)*R
    t, T, N, lat, along, z, q, W0, depth0, live, fine_max, share, wall, remaining, slope_z, approach = (
        x[sub] for x in (t, T, N, lat, along, z, q, W0, depth0, live, fine_max, share, wall, remaining, slope_z, approach))
    cost["meanders"][ids] += 1
    before = COST["meander_octaves"]
    m, point, valley = _meander(ctx, k, t, T, valley=True)
    valley[0] = np.minimum(_valley_floor(q, _bez(k['floor'], t))*2.**(RIVER_VALLEY_NOISE[1]*valley[1]), RIVER_FLOOR[2])
    if k["taper"]:
        m = m * (1.0 - _smooth(0.6, 1.0, t))
    slope_valley, slope = np.clip(m[1], -1.0, 1.0), np.clip(m[1] + m[3], -1.0, 1.0)
    dv = np.hypot(along, (lat - m[0]) / np.sqrt(1.0 + slope_valley ** 2))
    dc = np.hypot(along, (lat - m[0] - m[2]) / np.sqrt(1.0 + slope ** 2))
    join_run = np.maximum(np.minimum(RIVER_CONFLUENCE[1]*(k['flare'][1]+W0), np.linalg.norm(c-a, axis=1)[sub]*R), .001)
    join = 1.-_smooth(0., join_run, remaining) if k['flare'][0] > 0. else 0.
    bank_factor = _bank_factor(ctx, p[ids])
    edge_noise = (bank_factor-1.)/RIVER_BANK_DETAIL[1]
    lake = out.get('lake_level', np.zeros(len(p)))[ids]
    receiving = 1.-_smooth(0., 2.*depth0, np.maximum(z-lake, 0.)) if k.get('mouth', False) else 0.
    fan_control = np.where((t >= .5) & k.get('fan_first', False), 0., np.clip(_bez(k['fan'], t), 0., 1.))
    fan = _smooth(0., 1., fan_control)
    spread = fan*np.minimum(RIVER_DELTA[2]*W0, RIVER_DELTA[3])
    aperture = np.maximum(approach, receiving*(1.-_smooth(0., RIVER_MOUTH[1]*depth0, hr[ids]-lake)))
    mouth = np.maximum(np.minimum(RIVER_MOUTH[0]*W0, RIVER_MOUTH[2])*aperture-spread, 0.)
    own_width = W0*_width_factor(ctx, point, valley[1])+mouth
    matched = own_width+(np.minimum(own_width, k['flare'][0])-own_width)*join
    opening = RIVER_CONFLUENCE[0]*np.maximum(k['flare'][0]-matched, 0.)*join
    base_width, bank_shift = matched+abs(k['flare'][2])*opening, k['flare'][2]*opening*live
    edge_offset = np.minimum(np.minimum(RIVER_BANK_EDGE[0], RIVER_BANK_EDGE[1]*W0), .25*base_width)*(.6+.4*_smooth(.002, .02, np.abs(slope_z)))*edge_noise
    W = (base_width+edge_offset)*live
    asymmetry = _course_noise(ctx, point, 2400., 24) if np.any(fan > 0.) else np.zeros(len(ids))
    geometric_tangent = (b-a)[sub]+t[:, None]*((c-b)-(b-a))[sub]
    fan_gradient = k['fan'][1]-k['fan'][0]+t*(k['fan'][2]-2.*k['fan'][1]+k['fan'][0])
    fan_slope = 6.*fan_control*(1.-fan_control)*fan_gradient*np.minimum(RIVER_DELTA[2]*W0, RIVER_DELTA[3])/np.maximum(np.linalg.norm(geometric_tangent, axis=1)*R, 1.)
    cost["octaves"][ids] += (COST["meander_octaves"] - before) / max(len(ids), 1)
    depth = depth0 * live
    bank_height = RIVER_BANK*depth*bank_factor*(1.-approach)
    zb = z + bank_height
    confinement = river_confinement(hr[ids], parent[ids], fine[ids], zb)
    valley_metric = 1./np.sqrt(1.+slope_valley*slope_valley)
    bank_metric = np.maximum(1., np.sqrt(1.+slope*slope)*valley_metric)
    belt = np.abs(m[2]+bank_shift*np.sqrt(1.+slope*slope))*valley_metric + 2.*(spread+np.maximum(W0, W))*bank_metric
    F = share * np.maximum(belt, valley[0]*confinement)
    outer = np.minimum(F + np.maximum(wall * 2.0 ** (RIVER_VALLEY_NOISE[2] * valley[1])*confinement, 1.0), RIVER_REACH)
    bank = np.maximum(spread+W, CREASE_MIN_CELL)
    h0 = hr[ids]
    section = dict(lv=(lat-m[0])*valley_metric, lc=(lat-m[0]-m[2])/np.sqrt(1.+slope*slope)-bank_shift, along=along,
                   ratio=1./(np.sqrt(1.+slope*slope)*valley_metric), F=F, D=outer, lq=np.log2(q), bank=bank,
                   keep=np.maximum(4.*bank, RIVER_SPURS[0]*np.maximum(F, share*valley[0])), height=h0-zb,
                   spur=_river_spur_relief(h0, parent[ids], fine[ids]), rough=np.maximum(RIVER_FLOODPLAIN[0]*fine[ids], -.8*bank_height),
                   share=share, fill=live*sea[ids])
    S = h0 if WATER else h0 + river_corridor_mean(section, radius)
    if not WATER:
        out["fill"][ids] = np.maximum(out["fill"][ids], S - h0)
        out["carve"][ids] = np.maximum(out["carve"][ids], h0 - S)
    lateral = (lat-m[0]-m[2])/np.sqrt(1.+slope*slope)-bank_shift
    intervals_lo, intervals_hi = np.zeros((len(ids), 3)), np.zeros((len(ids), 3))
    for branch in ((-1, 0, 1) if np.any(fan > 0.) else (0,)):
        fraction = 1.-.5*fan if branch == 0 else .25*fan*(1.+branch*.6*asymmetry)
        wet = (live > 0.) & (fraction > 0.)
        width, cut_depth = np.maximum(W*np.sqrt(fraction), 1e-3), depth*fraction**EROSION_RIVER_SHAPE[2]
        spread_factor = .85+branch*.15*asymmetry
        offset = lateral-branch*spread*spread_factor
        distance, edge = np.hypot(along, offset), width+radius
        inside = np.where(distance < edge, river_channel_mean(distance, width, cut_depth, radius), 0.)
        channel = S-river_channel_bank_cut(distance, width, bank_height, np.maximum(S-z, 0.), radius)-inside
        lower = wet & (channel < out['bed'][ids]) & (not WATER)
        flow = T+(slope+branch*fan_slope*spread_factor)[:, None]*N
        flow *= (np.minimum(q*fraction/np.maximum((2.*width-np.minimum(width, np.maximum(RIVER_BANK_SHOULDER[0], RIVER_BANK_SHOULDER[1]*cut_depth)))*cut_depth, 1e-3), 4.)/np.linalg.norm(flow, axis=1))[:, None]
        out['bed'][ids] = np.where(lower, channel, out['bed'][ids])
        wt = np.where(wet & (distance < edge), _smooth(0., np.maximum(width, CREASE_MIN_CELL), edge-distance), 0.)
        out['stage'][ids] += wt*z
        out['cut'][ids] = np.maximum(out['cut'][ids], np.where(wet, inside, 0.))
        out['weight'][ids] += wt
        out['flow'][ids] += wt[:, None]*flow
        signed = np.where(offset < 0., -distance, distance)
        intervals_lo[:, branch+1] = np.where(wet, np.clip(-signed-width, -radius, radius), 0.)
        intervals_hi[:, branch+1] = np.where(wet, np.clip(-signed+width, -radius, radius), 0.)
        out['edge'][ids] = np.where(wet, np.maximum(out['edge'][ids], edge-distance), out['edge'][ids])
        out['distance'][ids] = np.where(wet, np.minimum(out['distance'][ids], distance-width), out['distance'][ids])
        out['bank'][ids] = np.where(wet, np.maximum(out['bank'][ids], 1.-_smooth(0., 40., np.maximum(distance-width, 0.))), out['bank'][ids])
    out['coverage'][ids] = np.maximum(out['coverage'][ids], river_interval_coverage(intervals_lo, intervals_hi, radius))


def _erosion_lake_level(face, x, n, cell_m, seed=None):
    """ErosionLakeLevel: the terminal lakes' stage, continuous across their basins' bands."""
    level = np.zeros(len(x))
    band = min(EROSION_LAKE_TRANSITION / cell_m, 0.5)
    blend = _smooth(0.5 - band, 0.5 + band, x - np.floor(x))
    for tap in range(4):
        offset = np.array([tap & 1, tap >> 1])
        basin = erosion_basins(seed)[_ecell(face, np.floor(x).astype(np.int64) + offset, n)]
        weight = np.where(offset, blend, 1.0 - blend).prod(axis=1)
        level += weight * np.where(((basin[:, 1] & 65535) != 0) & (EROSION_WATER > 0), np.maximum(0.0, (basin[:, 0] & 65535) * 0.25 - 8192.0), 0.0)
    return level


def river_courses(ctx, c, seed=None):
    """Node c's courses, as the engine builds them for a footprint ctx: [(kind, course)], kind main, head, outlet or the
    connector's neighbour index."""
    v = _node_courses(c, seed)
    if v is None:
        return [], None
    words, n = erosion_map(seed)
    out = [("main", v["main"])]
    if v["head"]:
        out.append(("head", _head_course(v)))
    if v["outlet"]:
        out.append(("outlet", _outlet_course(v)))
    for k in range(8):
        if (v["connectors"] >> k) & 1:
            out.append((k, _connector(ctx, v, _river_node(int(_eneighbour(np.array([c]), np.array([k]), n)[0]), seed))))
    return out, v


def _river_footprint_reach(p, x, n, radius):
    """Conservative gnomonic footprint bound; preserve the original cross-face halo."""
    cell = 2.*R/n
    corner = 3.*radius/(cell*max(1.-2.*radius/R, .5))
    st = 2.*(x+.5)/n-1.
    normal = np.max(np.abs(p), axis=1, keepdims=True)
    local = radius/cell*np.sqrt(1.+st*st)/np.maximum(normal-radius/R, 1e-6)+1e-4
    interior = np.all(x-corner >= 1., axis=1) & np.all(x+corner <= n-3., axis=1)
    return np.where(interior[:, None], np.minimum(corner, local), corner)


def erosion_rivers(ctx, p, hr, parent, fine, seed=None):
    """ErosionRivers: corridors around unit points p (n, 3) on relief hr (m), pre-detail support `parent` and fine part `fine`: a dict of
    fill, carve, bed, stage, edge, distance, flow, lake_level, and the per-point cost (nodes, corridors, meanders,
    octaves)."""
    p = p / np.linalg.norm(p, axis=1, keepdims=True)
    words, n = erosion_map(seed)
    N, cell_m = len(p), 2.0 * R / n
    face, x = _elocate(p, n)
    lake = _erosion_lake_level(face, x, n, cell_m, seed)
    out = dict(fill=np.zeros(N), carve=np.zeros(N), bed=np.full(N, 1e9), stage=np.zeros(N), cut=np.zeros(N), weight=np.zeros(N),
               edge=np.full(N, -1e9), distance=np.full(N, 1e9), flow=np.zeros((N, 3)), lake_level=lake, coverage=np.zeros(N), bank=np.zeros(N))
    cost = dict(nodes=np.zeros(N), corridors=np.zeros(N), meanders=np.zeros(N), octaves=np.zeros(N))
    sea = _smooth(0., 50., hr-lake)
    radius = max(1000.0 * _cell_km(ctx), CREASE_MIN_CELL)
    reach_cells = _river_footprint_reach(p, x, n, radius)
    origin = np.floor(x-reach_cells).astype(np.int64)-1
    count = np.floor(x+reach_cells).astype(np.int64)+3-origin
    total = count.prod(1)
    cells = np.stack([np.where(k < total, _ecell(face, origin+np.stack((k % count[:, 0], k // count[:, 0]), 1), n), -1)
                      for k in range(int(total.max()))], 1)
    for r in np.unique(cells):
        if r < 0:
            continue
        ids = np.flatnonzero((cells == r).any(1))
        node = _enode(np.array([r]), n)[0].astype(np.float64)
        ids = ids[np.linalg.norm(node[None] - p[ids], axis=1) * R <= 1.15 * cell_m + RIVER_EXTEND[0] + 16000.0 + radius]
        if not len(ids):
            continue
        courses, v = river_courses(ctx, int(r), seed)
        if v is None:
            continue
        cost["nodes"][ids] += 1
        main = v["main"]
        reach = (2.0 * _course_reach(main) + radius) / R
        for kind, k in courses:
            sel = ids
            if not isinstance(kind, str):
                # Its triangle, start, node and junction on the main curve, widened: the engine's test.
                P = p[ids]
                proj = lambda x: (x[None] - P) - ((x[None] - P) * P).sum(1, keepdims=True) * P
                J0 = _bez(main["xyz"], np.array([_junction(main, k["stage"][0])]))[0]
                sel = ids[_triangle_distance(proj(k["xyz"][0]), proj(main["xyz"][1]), proj(J0), P) <= reach]
                cost["octaves"][sel] += k["octaves"]  # its junction's meander, per point in the engine
            if len(sel):
                _corridor(ctx, k, p, hr, parent, fine, radius, sea, out, sel, cost)
    weight = out.pop("weight")
    wet = weight > 0.0
    out["stage"] = np.where(wet, out["stage"] / np.where(wet, weight, 1.0), -1e9)
    out['flow'] = np.where(wet[:, None], out['flow']/np.where(wet, weight, 1.)[:, None], 0.)
    out["cost"] = cost
    return out


def river_lines(ctx, p, step, seed=None):
    """The live channels' lines near the points p, sampled every `step` (m): (n, 3) unit points, for the drawn water's
    dry share (etude_relief.py)."""
    words, n = erosion_map(seed)
    face, x = _elocate(p, n)
    lo, hi = np.floor(x.min(0)).astype(int) - 2, np.floor(x.max(0)).astype(int) + 3
    nodes = {int(_ecell(np.array([f]), np.array([[i, j]]), n)[0]) for f in np.unique(face)
             for i in range(lo[0], hi[0]) for j in range(lo[1], hi[1])}
    lines = []
    for c in sorted(nodes):
        courses, _ = river_courses(ctx, c, seed)
        for kind, k in courses:
            if k["dry"]:
                continue
            length = np.linalg.norm(np.diff(_bez(k["xyz"], np.linspace(0.0, 1.0, 65)), axis=0), axis=1).sum() * R
            t = np.linspace(0.0, 1.0, max(int(length / step), 2))
            live = _smooth(RIVER_Q[1], RIVER_Q[2], 2.0 ** _bez(k["lq"], t)) > 0.0
            t = t[live]
            if not len(t):
                continue
            T = _course_tangent(k, t)
            T /= np.linalg.norm(T, axis=1, keepdims=True)
            m, q = _meander(ctx, k, t, T)
            if k["taper"]:
                m = m * (1.0 - _smooth(0.6, 1.0, t))
            along = T - (T * q).sum(1, keepdims=True) * q
            along /= np.linalg.norm(along, axis=1, keepdims=True)
            at = q + ((m[0] + m[2]) / R)[:, None] * np.cross(along, q)
            lines.append(at / np.linalg.norm(at, axis=1, keepdims=True))
    return np.concatenate(lines) if lines else np.zeros((0, 3))


# --- The relief (MyPlanetEngine/Relief.hlsli): the large forms from the map, the detail from the noise. ---
def _smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _rseed(k):
    return (PLANET_SEED * 4096 + 64 * k) & 0xFFFFFFFF


def _cell_km(ctx):
    return R_KM / (MESH_BAND_LIMIT * ctx.maxf)


def _width(w, cell_km, depth):
    wide = np.maximum(w, 2.0 * cell_km)
    return wide, depth * w / wide


def _rcrease(x, e):
    a = np.abs(x)
    e = np.broadcast_to(e, a.shape)
    ex = np.vectorize(_excess)(e) if np.ndim(e) else _excess(float(e))
    inside = a < e
    safe = np.where(inside, e, 1.0)
    c = np.where(inside, 0.5 * (x * x / safe + e), a) - ex
    dc = np.where(inside, x / safe, np.sign(x))
    return c, dc


def _sharpen_crease(x, e, b):
    """ReliefSharpenCrease: change to the crease and its derivative; exact rounded |cos| mean, finite slope."""
    mean = 2.0 / math.pi
    scale = 0.5 * math.pi * 0.5 * (1.0 + MEAN_BILLOW[True])
    u, r = np.abs(x) / scale, np.broadcast_to(e / scale, x.shape)
    base = np.where(u < r, 0.5 * (u * u / r + r), u)
    derivative = np.where(u < r, x / e, np.sign(x))
    k = mean / ((1.0 + b) * mean - 0.5 * b)
    # As the shader's branches: the closed form is not evaluated for small or super-amplitude rounding.
    rr = r * r
    excess = rr / math.pi * (1.0 / 3.0 + rr * (1.0 / 60.0 + rr / 280.0))
    sel = (r >= 0.1) & (r < 1.0)
    root, angle = np.sqrt(1.0 - rr[sel]), np.arcsin(r[sel])
    excess[sel] = (rr[sel] * angle - 2.0 * r[sel] * (1.0 - root)
                   + 0.5 * (angle - r[sel] * root)) / (math.pi * r[sel])
    square = np.where(u < 1.0, u * u, 2.0 * u - 1.0)
    change = k * (1.0 + b) - 1.0
    slope = change * derivative - k * b * 2.0 * np.minimum(u, 1.0) * np.sign(x)
    value = scale * (change * (base - mean - excess) - k * b * (square - 0.5))
    large = r >= 1.0
    change = k * (1.0 - b) - 1.0
    return (np.where(large, scale * change * (base - (0.5 * r + 0.25 / r)), value),
            np.where(large, change * derivative, slope))


def _stripe_mean(e):
    """ReliefStripeMean: exact rounded sinusoid mean, less the ordinary noise's crease excess."""
    mean = 2.0 / math.pi
    scale = 0.5 * math.pi * 0.5 * (1.0 + MEAN_BILLOW[True])
    r = np.asarray(e) / scale
    rr = r * r
    excess = rr / math.pi * (1.0 / 3.0 + rr * (1.0 / 60.0 + rr / 280.0))
    sel = (r >= 0.1) & (r < 1.0)
    root, angle = np.sqrt(1.0 - rr[sel]), np.arcsin(r[sel])
    excess[sel] = (rr[sel] * angle - 2.0 * r[sel] * (1.0 - root)
                   + 0.5 * (angle - r[sel] * root)) / (math.pi * r[sel])
    value = np.where(r >= 1.0, scale * (0.5 * r + 0.25 / r), scale * (mean + excess))
    return value - np.vectorize(_excess)(e)


def _gully_gain(under, normal, stripe, share, critical=EROSION_GULLY_CRITICAL):
    """ReliefGullyGain: C1 headroom after reserving the ordinary octave; a phase-independent saturation."""
    left = np.maximum(critical - under - normal, 0.0)
    budget, own = left * left / critical, share * (normal + stripe)
    return budget / np.sqrt(budget * budget + own * own + 1e-30)


def _gully_rock(wavelength, relief, mountains, glacial):
    """ReliefGullyRock: the mantle-to-rock transition at the octave's own scale."""
    return mountains * _smooth(*EROSION_GULLY_ROCK_RELIEF, relief) * _smooth(*EROSION_GULLY_MANTLE, wavelength) * (0.8 + 0.2 * glacial)


def _map_slope(g, d):
    """ReliefMapSlope: a tectonic map's gradient, per unit of its face's coordinates, per radian at the direction d: through
    the gnomonic projection, divided by the face normal's share m of d, that normal's share of g dropped."""
    d = d / np.linalg.norm(d, axis=1, keepdims=True)
    rows, axis = np.arange(len(d)), np.argmax(np.abs(d), 1)
    normal = np.zeros_like(d)
    normal[rows, axis] = np.sign(d[rows, axis])
    m = (d * normal).sum(1)
    return (g - ((g * d).sum(1) / m)[:, None] * normal) / m[:, None]


def _ravine_mean(r):
    """ReliefRavineMean: the mean of sqrt(2 (1 + cos u) + r^2) over a turn, (2 / pi) sqrt(r^2 + 4) E(4 / (r^2 + 4)), E the
    complete elliptic integral of the second kind (Abramowitz and Stegun 17.3.36, error under 2e-8)."""
    m1 = r * r / (r * r + 4.0)
    a = 1.0 + m1 * (0.44325141463 + m1 * (0.06260601220 + m1 * (0.04757383546 + m1 * 0.01736506451)))
    b = m1 * (0.24998368310 + m1 * (0.09200180037 + m1 * (0.04069697526 + m1 * 0.00526449639)))
    return 2.0 / math.pi * np.sqrt(r * r + 4.0) * (a - b * np.log(m1))


def _ravine_profile(re, m, r):
    """ReliefRavineProfile: a blend's gully profile (re = m cos u), 2 |cos(u / 2)| m, its trough rounded over r radians of
    phase, less its mean; (value, its derivatives in re and in m)."""
    root = np.sqrt(np.maximum(2.0 * m * (m + re), 0.0) + (r * m) ** 2)
    mean, inv = _ravine_mean(r), 1.0 / np.maximum(root, 1e-30)
    return root - mean * m, m * inv, (2.0 * m + re + r * r * m) * inv - mean


def _ravine_blend(cell, q, up, across, period, k):
    """ReliefRavineBlend: ravine octave k's phasor blend at the point (cell, q) of a lattice of 2 periods, unshifted: the
    stripes across `across` from the 8 corners of a cell of a period, each its pivot jittered by its hash, at the point
    bent by one warp octave of that 2-period lattice. (re, m), boosted by m (2 - m), and their gradients per metre along
    the ground (n, 3), `across` held fixed."""
    seed = _rseed(RAVINE_SEED) + k
    qw = q + _shift(k)
    fl = np.floor(qw)
    cw, qw = cell + fl.astype(np.int64), qw - fl
    h = _corner_hashes(cw)
    d = [gradient_noise_d(cw, qw, seed + 32 + 16 * a, h) for a in range(3)]
    bend = RAVINE_SHAPE[3] / SIGMA
    xs = 2.0 * q + bend * np.stack([v for v, _ in d], 1) + _shift(k)
    fl = np.floor(xs)
    cs, qs = 2 * cell + fl.astype(np.int64), xs - fl
    s, ds = _fade(qs, True), 30.0 * qs * qs * (qs - 1.0) ** 2
    key, turn = _seed_term(seed), 2.0 * math.pi
    re, im, dre, dim = np.zeros(len(q)), np.zeros(len(q)), np.zeros_like(q), np.zeros_like(q)
    for i, hc in enumerate(_corner_hashes(cs)):
        r = _mix(hc + key)
        jitter = np.stack((r & 1023, (r >> 10) & 1023, (r >> 20) & 1023), 1) / 1023.0 - 0.5
        corner = np.array([i & 1, (i >> 1) & 1, i >> 2], np.float64)
        phase = turn * ((qs - corner - RAVINE_SHAPE[2] * jitter) * across).sum(1)
        t, dt = np.where(corner > 0.5, s, 1.0 - s), np.where(corner > 0.5, ds, -ds)
        w = t.prod(1)
        dw = np.stack((dt[:, 0] * t[:, 1] * t[:, 2], t[:, 0] * dt[:, 1] * t[:, 2], t[:, 0] * t[:, 1] * dt[:, 2]), 1)
        c, sn = np.cos(phase), np.sin(phase)
        re, im = re + w * c, im + w * sn
        dre += dw * c[:, None] - (turn * w * sn)[:, None] * across
        dim += dw * sn[:, None] + (turn * w * c)[:, None] * across
    m = np.hypot(re, im)
    boost = 2.0 - m
    dm = (re[:, None] * dre + im[:, None] * dim) / np.maximum(m, 1e-20)[:, None]
    dre, dm = boost[:, None] * dre - re[:, None] * dm, (2.0 - 2.0 * m)[:, None] * dm
    D = np.stack([g for _, g in d], 1)  # the warp's Jacobian rows, per cell of 2 periods

    def ground(u):  # per stripe cell to per metre: the bent lattice's Jacobian, a stripe cell per period
        v = (u + 0.5 * bend * np.einsum("na,naj->nj", u, D)) / period
        return v - up * (v * up).sum(1, keepdims=True)
    return re * boost, m * boost, ground(dre), ground(dm)


def detail(ctx, oriented, plain, oriented_octaves, top_km, octaves, relief, sharp, crease, seed, fold=None, fold_share=0.0,
           fold_weight=0.0, wide_octaves=0, gullies=None, coarse=None, cliff_slope=None, ravines=None, fine=None):
    """ReliefDetail (Relief.hlsli): (value, slope vector (n, 3)); fold, (value (n,), gradient per radian (n, 3)); gullies,
    a dictionary slope (n, 3), carved, share, glacial (n,), and with 'ravines', their amplitude factor (n,); coarse, a list
    given the sum of the octaves over EROSION_COARSE; ravines, a list given the ravines' height (m) and slope (n, 3); fine,
    a list given step B's fine relief: the part of the sum a mesh of RIVER_FLOODPLAIN[1] m filters out, in noise units,
    and the ravines of periods under twice that (m)."""
    up = plain / np.linalg.norm(plain, axis=1, keepdims=True)
    n = len(plain)
    rav = gullies is not None and "ravines" in gullies
    rav_h, rav_g = np.zeros(n), np.zeros((n, 3))
    fine_detail, fine_ravines = np.zeros(n), np.zeros(n)
    floodplain_f = R / (MESH_BAND_LIMIT * RIVER_FLOODPLAIN[1])
    if rav:
        # Slot i: the steering of ravine k_next + i, from the ground's slope and the octaves' crests rounded at its scale.
        t1, t2 = tangent_basis(plain)
        two = lambda v, s=slice(None): np.stack(((v * t1[s]).sum(1), (v * t2[s]).sum(1)), 1)
        first, K = RAVINE_PERIODS
        steer = np.repeat(two(gullies["slope"])[None], K, 0)
        x0 = plain * (R / (2.0 * first))
        c0 = np.floor(x0)
        q0, c0 = x0 - c0, c0.astype(np.int64)
        k_next = 0
    rnd, rid, chain, amp = np.zeros(n), np.zeros(n), np.ones(n), 1.0
    crest, top = np.zeros(n), np.zeros(n)
    rs, ds, cs = np.zeros((n, 3)), np.zeros((n, 3)), np.zeros((n, 3))
    coarse_value = np.zeros(n)
    cliff_value = np.zeros((n, 3))
    wide = np.zeros(n)
    f = R_KM / top_km
    metres = relief / (1000.0 * R_KM)
    sharp = np.broadcast_to(sharp, (n,))
    crease = np.broadcast_to(crease, (n,))
    bend = EROSION_GLACIAL_SHARPEN * gullies["glacial"] if gullies is not None else np.zeros(n)
    mean_abs, mean = 0.5 * (1.0 + MEAN_BILLOW[True]), 2.0 / math.pi
    stripe_scale = 0.5 * math.pi * mean_abs
    sharpen_slope = mean * (1.0 + bend) / ((1.0 + bend) * mean - 0.5 * bend)
    noise_gradient, noise_curvature = 26.0, 512.0
    curvature = np.zeros(n)
    for o in range(octaves):
        w = _weight(ctx, f)
        if w <= 0.0:
            break
        if gullies is not None and o == EROSION_GULLY_FIRST:
            gullies = dict(gullies)
            cut_depth = np.maximum(gullies['ground']+relief*coarse_value-gullies['surface'],0.)
            carved = _smooth(0.,800.,cut_depth)
            gullies['carved'] = carved
            gullies['slope'] = gullies['slope']+(gullies['valley_slope']-gullies['slope'])*carved[:,None]
            gullies['share'] = gullies['share']*carved*(1.-4.*carved*(1.-carved))
            amp = amp*np.maximum(1.,EROSION_WALL_RELIEF*np.minimum(gullies['incision'],cut_depth)/np.maximum(relief,1e-6))
        pt = oriented if o < oriented_octaves else plain
        c, q = _lattice(pt, f, o)
        v, g = gradient_noise_d(c, q, seed + o)
        g_lattice = g
        round_before, ridged_before = rs.copy(), ds.copy()
        value_before = rnd + (rid - rnd) * sharp
        g = g * f * metres[:, None]
        g = g - up * (g * up).sum(1, keepdims=True)
        share, limited_share = np.zeros(n), np.zeros(n)
        stripe_value, stripe_gradient = np.zeros(n), np.zeros((n, 3))
        round_a = amp * w / (1.0 + RELIEF_EROSION * (rs * rs).sum(1))
        folded = 1.0 - 0.5 * np.broadcast_to(fold_share, (n,)) * np.clip(fold_weight, 0.0, 1.0) if o in (1, 2) else 1.0
        ridge_a = 1.7 * amp * w * chain * folded / (1.0 + RELIEF_RIDGE_EROSION * (ds * ds).sum(1))
        if gullies is not None and o >= EROSION_GULLY_FIRST and R_KM / f > EROSION_GULLY[2]:
            under = gullies["slope"] + rs + (ds - rs) * sharp[:, None] - gullies["carved"][:, None] * cs
            steep = np.linalg.norm(under, axis=1)
            share = gullies["share"] * _smooth(EROSION_GULLY[0], EROSION_GULLY[1], steep) * (1.0 - _smooth(0.85, 1.0, crest * sharp)) * (1.0 - _smooth(0.9, 1.0, top * sharp))
            coefficient = (round_a + (ridge_a - round_a) * sharp) / max(w, 1e-20)
            stripe_coefficient = (round_a + (ridge_a * sharpen_slope - round_a) * sharp) / max(w, 1e-20)
            frequency = f / (1000.0 * R_KM)
            normal_bound = noise_gradient * relief * frequency * coefficient
            stripe_bound = stripe_scale * relief * stripe_coefficient * (2.0 / EROSION_GULLY_FORK) * (2.0 * math.pi * (frequency + 4.0 * curvature / np.maximum(steep, EROSION_GULLY[0])) + 5.625 * frequency)
            # A rock wall allows a larger slope, never an unbudgeted turn of the stripe's direction.
            rock = _gully_rock(R_KM / f, relief, sharp, gullies["glacial"])
            critical = EROSION_GULLY_CRITICAL + (EROSION_GULLY_ROCK - EROSION_GULLY_CRITICAL) * rock
            limited_share = share * _gully_gain(steep, normal_bound, stripe_bound, share, critical)
            sel = (limited_share > 0.0) | ((share > 0.0) & (R_KM / f > EROSION_CLIFF_SLOPE_KM))
            if sel.any():
                across = np.cross(up[sel], under[sel]) / steep[sel, None]
                sv, sg = _gullies(plain[sel], f, across, seed + 32 + o)
                stripe_value[sel] = sv
                stripe_gradient[sel] = sg * f * metres[sel, None]
        a = round_a
        rnd += a * v
        rs += a[:, None] * g
        if (limited_share > 0.0).any():
            rnd += round_a * limited_share * (stripe_value - v)
            rs += (round_a * limited_share)[:, None] * (stripe_gradient - g)
        x, gr, wr = v, g, np.full(n, w)
        if o == 0 and fold is not None:
            fs = np.broadcast_to(fold_share, (n,))
            gf = fold[1] * metres[:, None]
            gf = gf - up * (gf * up).sum(1, keepdims=True)
            x = v + (fold[0] - v) * fs
            gr = g + (gf - g) * fs[:, None]
            wr = w + (fold_weight - w) * fs
        e = np.maximum(crease, CREASE_ROUNDING * f / ctx.creasef)
        cr, dc = _rcrease(x, e)
        normal_c, normal_dc = cr.copy(), dc.copy()
        a = 1.7 * amp * wr * chain * folded / (1.0 + RELIEF_RIDGE_EROSION * (ds * ds).sum(1))
        if (limited_share > 0.0).any():
            stripe_c, stripe_dc = _rcrease(stripe_value, e)
            change, derivative = _sharpen_crease(stripe_value, e, bend)
            stripe_c += change
            stripe_dc += derivative
            normal_value, stripe_value_ridged = mean_abs - normal_c, _stripe_mean(e) - stripe_c
            rid += ridge_a * limited_share * (stripe_value_ridged - normal_value)
            ds += (ridge_a * limited_share)[:, None] * (-stripe_dc[:, None] * stripe_gradient + normal_dc[:, None] * gr)
            cr -= limited_share * (stripe_value_ridged - normal_value)
        r = 1.0 - cr
        rid += a * (1.0 - normal_c - 0.5 * (1.0 - MEAN_BILLOW[True]))
        ds += (a * -normal_dc)[:, None] * gr
        if R_KM / f > EROSION_CLIFF_SLOPE_KM and (share > 0.0).any():
            mixed = v + (stripe_value - v) * share
            mixed_gradient = g + (stripe_gradient - g) * share[:, None]
            _, old_dc = _rcrease(mixed, e)
            _, derivative = _sharpen_crease(mixed, e, bend)
            old_dc += share * (bend > 0.0) * derivative
            old_round = round_before + round_a[:, None] * mixed_gradient
            old_ridged = ridged_before + (a * -old_dc)[:, None] * mixed_gradient
            cliff_value = old_round + (old_ridged - old_round) * sharp[:, None]
        if rav:
            lam = R / f
            gs, grs = g, gr
            if o < oriented_octaves:
                gs = np.einsum("nij,ni->nj", gullies["oriented"], g_lattice) * f * metres[:, None]
                gs = gs - up * (gs * up).sum(1, keepdims=True)
                grs = gs
                if o == 0 and fold is not None:
                    grs = gs + (gf - gs) * fs[:, None]
            g2, r2 = two(round_a[:, None] * gs), two(a[:, None] * grs)
            for i in range(K - k_next):
                t = MESH_BAND_LIMIT * first * 0.5 ** (k_next + i) / lam
                kept = min(max(2.0 - 2.0 * t, 0.0), 1.0)
                if kept > 0.0:
                    dc = np.clip(x / np.maximum(e, CREASE_ROUNDING * t), -1.0, 1.0)
                    steer[i] += kept * (g2 + (-dc[:, None] * r2 - g2) * sharp[:, None])
            # Emit the ravines the next octave no longer steers.
            while k_next < K and (o + 1 == octaves or MESH_BAND_LIMIT * first * 0.5 ** k_next * RELIEF_LACUNARITY / lam >= 1.0):
                P = first * 0.5 ** k_next
                kept = min(max(2.0 - 2.0 * MESH_BAND_LIMIT * P / lam, 0.0), 1.0)
                level = gullies["ground"] + relief * (value_before + kept * (rnd + (rid - rnd) * sharp - value_before))
                S = np.linalg.norm(steer[0], axis=1)
                height = (RAVINE_SHAPE[0] * P * RAVINE_SHAPE[1] * np.tanh(S / RAVINE_SHAPE[1]) * gullies["ravines"]
                       * _smooth(*RAVINE_LAND, level) * _weight(ctx, R / P) * _smooth(*RAVINE_SLOPE, S)
                       * (1.0 - _smooth(RAVINE_CLIFF[1], RAVINE_CLIFF[2], S) if P < RAVINE_CLIFF[0] else 1.0))
                sel = np.flatnonzero(height > 0.0)
                if len(sel):
                    G = steer[0][sel]
                    across = (G[:, :1] * t2[sel] - G[:, 1:] * t1[sel]) / S[sel, None]
                    u = q0[sel] * 2.0 ** k_next
                    fu = np.floor(u)
                    re, m, dre, dm = _ravine_blend(c0[sel] * 2 ** k_next + fu.astype(np.int64), u - fu, up[sel], across, P, k_next)
                    rounding = 2.0 * math.pi * max(RAVINE_ROUNDING[0] * (R / P) / (MESH_BAND_LIMIT * ctx.creasef), RAVINE_ROUNDING[1])
                    value, d_re, d_m = _ravine_profile(re, m, rounding)
                    A = height[sel]
                    rav_h[sel] += A * value
                    if P < 2.0 * RIVER_FLOODPLAIN[1]:
                        fine_ravines[sel] += A * value
                    rav_g[sel] += A[:, None] * (d_re[:, None] * dre + d_m[:, None] * dm)
                    # The finer ravines steer down its walls, its troughs rounded at their scale.
                    re2, m2 = two(dre, sel), two(dm, sel)
                    for i in range(1, K - k_next):
                        _, d_re, d_m = _ravine_profile(re, m, 2.0 * math.pi * RAVINE_STEER[1] * 0.5 ** i)
                        steer[i][sel] += (RAVINE_STEER[0] * A)[:, None] * (d_re[:, None] * re2 + d_m[:, None] * m2)
                steer = np.roll(steer, -1, 0)
                k_next += 1
        frequency = f / (1000.0 * R_KM)
        intrinsic = np.maximum(crease, CREASE_ROUNDING * MESH_BAND_LIMIT * CREASE_MIN_CELL * frequency)
        curvature += amp * relief * frequency * frequency * (noise_curvature + 1.7 * sharp * sharpen_slope * noise_gradient * noise_gradient / np.maximum(intrinsic, 1e-20))
        chain = np.clip(0.3 + 1.2 * r, 0.0, 1.0)
        if o < wide_octaves:
            wide = rnd + (rid - rnd) * sharp
        crest = r
        if o == 0:
            top = r
        if f < R_KM / EROSION_COARSE:
            coarse_value = rnd + (rid - rnd) * sharp
            cs = rs + (ds - rs) * sharp[:, None]
        if f < R_KM / EROSION_CLIFF_SLOPE_KM and not (share > 0.0).any():
            cliff_value = rs + (ds - rs) * sharp[:, None]
        fine_detail += (rnd + (rid - rnd) * sharp - value_before) * (1.0 - min(min(max(2.0 - 2.0 * f / floodplain_f, 0.0), 1.0) / w, 1.0))
        f *= RELIEF_LACUNARITY
        amp *= 0.5
    if coarse is not None:
        coarse.append(coarse_value)
    if cliff_slope is not None:
        cliff_slope.append(cliff_value)
    if ravines is not None:
        ravines.append((rav_h, rav_g))
    if fine is not None:
        fine.append((fine_detail, fine_ravines))
    slope = rs + (ds - rs) * sharp[:, None]
    if wide_octaves:
        return rnd + (rid - rnd) * sharp, slope, wide
    return rnd + (rid - rnd) * sharp, slope


def _noise_d(ctx, p, km, seed):
    """ReliefNoiseD (Relief.hlsli): one octave in deviations, (value, gradient per radian (n, 3))."""
    f = R_KM / km
    w = _weight(ctx, f)
    if w <= 0.0:
        return np.zeros(len(p)), np.zeros((len(p), 3))
    c, q = _lattice(p, f, 0)
    v, g = gradient_noise_d(c, q, seed)
    return w * v / SIGMA, w * g * f / SIGMA


def _fold(ctx, p, along, along_gradient):
    """ReliefFold (Relief.hlsli): (value, gradient per radian (n, 3)), weight (n,)."""
    pi = math.pi
    w1, g1 = _noise_d(ctx, p, RELIEF_FOLD[2], _rseed(8))
    w2, g2 = _noise_d(ctx, p, RELIEF_FOLD[2] / 3.0, _rseed(8) + 2)
    scale = RELIEF_FOLD[1] * RELIEF_FOLD[0] / 1.118
    shift, shift_g = (w1 + 0.5 * w2) * scale, (g1 + 0.5 * g2) * scale
    z, zg = _noise_d(ctx, p, RELIEF_FOLD_SETS[1], _rseed(8) + 3)
    u = np.clip(0.5 + 0.6 * z, 0.0, 1.0)
    st = u * u * (3.0 - 2.0 * u)
    st_g = np.where((u > 0.0) & (u < 1.0), 3.6 * u * (1.0 - u), 0.0)[:, None] * zg
    k1 = pi / RELIEF_FOLD[0]
    k2 = k1 / RELIEF_FOLD_SETS[0]
    x = along + shift
    dx = along_gradient + shift_g
    s1, c1 = np.sin(k1 * x), np.cos(k1 * x)
    s2, c2 = np.sin(k2 * x), np.cos(k2 * x)
    n = (1.0 - st) * s1 + st * s2
    m = np.sqrt((1.0 - st) ** 2 + st ** 2)
    dn = ((1.0 - st) * c1 * k1 + st * c2 * k2)[:, None] * dx + (s2 - s1)[:, None] * st_g
    dm = ((2.0 * st - 1.0) / m)[:, None] * st_g
    zs, _ = _noise_d(ctx, p, RELIEF_FOLD_SADDLES[1], _rseed(8) + 1)
    w_short, w_long = _weight(ctx, R_KM / RELIEF_FOLD[0]), _weight(ctx, R_KM / (RELIEF_FOLD[0] * RELIEF_FOLD_SETS[0]))
    weight = (w_short + (w_long - w_short) * st) * (1.0 + RELIEF_FOLD_SADDLES[0] * np.tanh(1.5 * zs))
    a = 0.5 * (1.0 + MEAN_BILLOW[True]) * 0.5 * pi
    return (a * n / m, a * (dn / m[:, None] - (n / (m * m))[:, None] * dm)), weight


def _coast_noise(ctx, p, gain, rias, seed):
    """ReliefCoastNoise (Relief.hlsli): unit deviation; and its RELIEF_BARRIER_FORM.w widest octaves, their rias rounded."""
    mean_abs = 0.5 * (1.0 + MEAN_BILLOW[True])
    dev_abs = math.sqrt(SIGMA * SIGMA - mean_abs * mean_abs)
    f, total, amp = R_KM / RELIEF_COAST_NOISE[0], np.zeros(len(p)), np.ones(len(p))
    smooth = np.zeros(len(p))
    for o in range(int(RELIEF_COAST_NOISE[1])):
        w = _weight(ctx, f)
        if w <= 0.0:
            break
        c, q = _lattice(p, f, o)
        v = _gradient(_corner_hashes(c), q, seed + o, True)
        valley = (_crease(ctx, v, f) - mean_abs) * (SIGMA / dev_abs)
        share = rias if o > 0 else 0.0
        total += amp * w * (v + (valley - v) * share)
        if o < RELIEF_BARRIER_FORM[3]:
            wide = (_rcrease(v, 0.5 * SIGMA)[0] - mean_abs) * (SIGMA / dev_abs)
            smooth += amp * w * (v + (wide - v) * share)
        f *= 2.2
        amp = amp * gain
    norm = SIGMA * np.sqrt((1.0 - (gain * gain) ** RELIEF_COAST_NOISE[1]) / (1.0 - gain * gain))
    return total / norm, smooth / norm


def _sea_profile(x, w, cell_km, ground, amplitude, fan):
    """ReliefSeaProfile: two dry cells or submerged; flat core, Gaussian flanks, the whole profile's area kept."""
    sqrt_pi = 1.7724538509
    head = np.log(np.maximum(amplitude / np.maximum(-ground, 1e-20), 1.0))
    kept = w * np.minimum(np.sqrt(head), 0.5 * sqrt_pi * (1.0 + fan) * head)
    core = np.where((ground < 0.0) & (amplitude > 0.0), np.maximum(2.0 * cell_km - kept, 0.0), 0.0)
    amplitude = amplitude / (1.0 + 2.0 * core / (sqrt_pi * w * (1.0 + fan)))
    u = np.maximum(np.abs(x) - core, 0.0) / w
    g = np.exp(-u * u)
    g = g + np.where(x > 0.0, fan * (np.exp(-u * u / 9.0) - g), 0.0)
    return amplitude * g


def _terraces(h, step, slope, cell_km):
    x = h / step
    k = np.floor(x)
    drawn = (_mix((k.astype(np.int64) & 0xFFFFFFFF).astype(np.uint32) + np.uint32((PLANET_SEED * 0x9E3779B1) & 0xFFFFFFFF))
             >> np.uint32(8)).astype(np.float64) / 16777216.0
    mesh = 2000.0 * cell_km * slope / step
    riser = np.clip(np.maximum(RELIEF_RISER[0] + (RELIEF_RISER[1] - RELIEF_RISER[0]) * drawn, mesh), 0.0, 1.0)
    shift = np.clip(np.maximum(0.5 * (RELIEF_RISER[0] + RELIEF_RISER[1]), mesh), 0.0, 1.0)
    t = np.clip((x - k - (1.0 - riser)) / np.maximum(riser, 1e-9), 0.0, 1.0)
    return (k + t * t * (3.0 - 2.0 * t) + 0.5 * (1.0 - shift)) * step


def _coast_gradient(ctx, p, gain, rias, seed):
    """ReliefCoastGradient: filter both octaves and ria cusps at the physical wave-erosion scale."""
    mean_abs = 0.5 * (1.0 + MEAN_BILLOW[True])
    dev_abs = math.sqrt(SIGMA * SIGMA - mean_abs * mean_abs)
    physical_frequency = R_KM / EROSION_CLIFF_SLOPE_KM
    max_frequency = min(ctx.maxf, physical_frequency)
    crease_frequency = min(ctx.creasef, physical_frequency)
    f, total, amp = R_KM / RELIEF_COAST_NOISE[0], np.zeros_like(p), np.ones(len(p))
    for o in range(int(RELIEF_COAST_NOISE[1])):
        w = np.clip(2.0 - 2.0 * f / max_frequency, 0.0, 1.0)
        if w <= 0.0:
            break
        c, q = _lattice(p, f, o)
        n, g = gradient_noise_d(c, q, seed + o)
        e = CREASE_ROUNDING * f / crease_frequency
        dc = np.clip(n / max(e, 1e-30), -1.0, 1.0)
        share = rias if o > 0 else 0.0
        total += (amp * w * f * (1.0 + (dc * SIGMA / dev_abs - 1.0) * share))[:, None] * g
        f *= 2.2
        amp = amp * gain
    return total / SIGMA / np.sqrt((1.0 - (gain * gain) ** RELIEF_COAST_NOISE[1]) / (1.0 - gain * gain))[:, None]


def erosion_wave_wind(d):
    """ErosionWaveWind: climate mean wind's travel times force; 5 m/s -> 1, 8 m/s -> 1.6, calms fade below 1 m/s."""
    fields = climate(d)
    we, wn = fields["wind_east"], fields["wind_north"]
    speed = np.hypot(we, wn)
    strength = _smooth(0.0, 1.0, speed) * (1.0 + (EROSION_CLIFF_WAVES[1] - 1.0) * np.clip((speed - 5.0) / 3.0, 0.0, 1.0))
    east = np.stack([-d[:, 2], np.zeros(len(d)), d[:, 0]], 1) / np.maximum(np.linalg.norm(d[:, [0, 2]], axis=1, keepdims=True), 1e-6)
    north = np.cross(east, d)
    return (we[:, None] * east + wn[:, None] * north) * (strength / np.maximum(speed, 1e-6))[:, None]


def erosion_cliff_profile(h, hc, delta, depth):
    """ErosionCliffProfile: remap full height through a bounded contour, preserving the deeper sea floor."""
    platform = EROSION_CLIFF_PLATFORM[0] - depth * (1.0 - np.minimum(h / hc, 1.0))
    face = 1.0 - _smooth(hc, hc + delta, h)
    cut = np.minimum(np.maximum(h - platform, 0.0), (hc - EROSION_CLIFF_PLATFORM[0]) * face)
    return h - cut


def erosion_cliff_contact(hc, delta, talus):
    """ErosionCliffContact: physical face parameter at the talus contact."""
    height = hc - EROSION_CLIFF_PLATFORM[0]
    t = 2.0 * talus / (delta + np.sqrt(delta*delta + 4.0*height*talus))
    for _ in range(4):
        t -= (delta*t + height*t*t*(3.0-2.0*t)-talus)/(delta+6.0*height*t*(1.0-t))
    return t


def erosion_cliff_scree(h, hc, delta, talus, gradient):
    """ErosionCliffScree: a monotone talus attached to the face, without a landward moat."""
    contact = hc + delta*erosion_cliff_contact(hc,delta,talus)
    return np.maximum(talus-EROSION_CLIFF_SCREE[0]*np.maximum(contact-h,0.0)/gradient,0.0)


def erosion_cliff_linear_mean(lo, hi, centre, change):
    """Contribution of a positive-part line on a subinterval of the normalized [-1,1] footprint."""
    lo, hi = np.clip(lo,-1.,1.), np.clip(hi,-1.,1.)
    a, b = centre+change*lo, centre+change*hi
    pa, pb = np.maximum(a,0.), np.maximum(b,0.)
    share = np.where(np.minimum(a,b)<0.,np.maximum(pa,pb)/np.maximum(abs(b-a),1e-20),1.)
    return .25*np.maximum(hi-lo,0.)*(pa+pb)*np.clip(share,0.,1.)


def erosion_cliff_face_mean(lo, hi, t, radius, height):
    """Two Gauss nodes integrate one already-bounded cubic piece exactly."""
    lo, hi = np.clip(lo,-1.,1.), np.clip(hi,-1.,1.)
    middle, half = .5*(lo+hi), .5*np.maximum(hi-lo,0.)
    a = np.clip(t+radius*(middle-half*.57735026919),0.,1.)
    b = np.clip(t+radius*(middle+half*.57735026919),0.,1.)
    return .5*half*height*(2.-a*a*(3.-2.*a)-b*b*(3.-2.*b))


def erosion_cliff_mean(h, hc, delta, depth, talus, gradient, radius):
    """Box mean of the composed physical incision; fixed parameters, no one-sided mesh dilation."""
    h,hc,delta,depth,talus,gradient,radius = np.broadcast_arrays(h,hc,delta,depth,talus,gradient,radius)
    foot = EROSION_CLIFF_PLATFORM[0]
    height, platform_slope = hc-foot, 1.-depth/hc
    bottom = (foot-depth)/platform_slope
    safe_radius = np.where(radius>0.,radius,1.)
    contact_t = erosion_cliff_contact(hc,delta,talus)
    contact, slope = hc+delta*contact_t, EROSION_CLIFF_SCREE[0]/gradient
    toe = contact-talus/slope
    cut = erosion_cliff_linear_mean((bottom-h)/safe_radius,(np.minimum(toe,hc)-h)/safe_radius,
                                     platform_slope*(h-bottom),platform_slope*safe_radius)
    cut += erosion_cliff_linear_mean((np.maximum(bottom,toe)-h)/safe_radius,(hc-h)/safe_radius,
                                     height-talus+slope*delta*contact_t+(platform_slope-slope)*(h-hc),
                                     (platform_slope-slope)*safe_radius)
    t, r = (h-hc)/delta, safe_radius/delta
    q = delta*(1.-slope)+height*contact_t*(3.-2.*contact_t)
    b = height*(3.-2.*contact_t)
    start = np.where(q>=0.,0.,np.clip(-2.*q/(b+np.sqrt(np.maximum(b*b+8.*height*q,0.))),0.,contact_t))
    start = np.where(slope<1.+6.*height*contact_t*(1.-contact_t)/delta,start,contact_t)
    cut += erosion_cliff_face_mean(-t/r,(start-t)/r,t,r,height)
    cut += erosion_cliff_linear_mean((start-t)/r,(contact_t-t)/r,
                                     height+delta*contact_t-talus+(1.-slope)*(h-contact),(1.-slope)*safe_radius)
    cut += erosion_cliff_face_mean((contact_t-t)/r,(1.-t)/r,t,r,height)
    surface = h-np.clip(cut,0.,height)
    if np.any(radius<=0.):
        platform = foot-depth*(1.-np.minimum(h/hc,1.))
        raw = np.minimum(h,np.maximum(erosion_cliff_profile(h,hc,delta,depth),
                                      platform+erosion_cliff_scree(h,hc,delta,talus,gradient)))
        surface = np.where(radius<=0.,raw,surface)
    return np.where((h+radius<=bottom)|(h-radius>=hc+delta),h,surface)


def erosion_cliff_noise(p, km, seed):
    """ErosionCliffNoise: a precise lattice, with the same seeds and order as the shader."""
    c, q = _lattice(p, R_KM / km, 0)
    return _gradient(_corner_hashes(c), q, seed, True) / SIGMA


def erosion_coast_slope(forms_gradient, d, detail_slope):
    """ErosionCoastSlope: the same tangent projection, with only detail broader than the maximum platform."""
    ground = forms_gradient / (1000.0 * R_KM) + detail_slope
    return np.linalg.norm(ground - (ground * d).sum(1)[:, None] * d, axis=1)


def erosion_cliff_band(shore, retreat, relief, coast_slope):
    """ErosionCliffBand: cover the detail's possible shore displacement, with only an inland distance fade."""
    bound = np.minimum(retreat + EROSION_CLIFF_REACH[0] + relief / coast_slope, EROSION_CLIFF_REACH[2])
    return 1.0 - _smooth(bound - EROSION_CLIFF_REACH[1], bound, shore)


def erosion_sea_point(position, forms_gradient):
    """ErosionSeaPoint: one fixed marine witness; the small-angle rotation remains in doubles."""
    d = position.astype(np.float32).astype(np.float64)
    slope = forms_gradient - (forms_gradient*d).sum(1)[:, None]*d
    seaward = -slope / np.maximum(np.linalg.norm(slope, axis=1, keepdims=True), 1e-6)
    a = EROSION_CLIFF_RETREAT[2] / R_KM
    a2 = a*a
    sn = a*(1.0-a2/6.0+a2*a2/120.0)
    cs = 1.0-a2/2.0+a2*a2/24.0
    return position*cs + seaward*sn


def erosion_sea_access(height, coast_slope):
    """ErosionSeaAccess: conservative marine clearance, with its fade expressed as a coastal distance."""
    return 1.0-_smooth(-EROSION_CLIFF_SEA[0]-coast_slope*EROSION_CLIFF_SEA[1], -EROSION_CLIFF_SEA[0], height)


def erosion_coast(p, h, shore, coast_slope, rocky, near, coast_offset, forms_gradient, erodibility, cell_km, detail_slope, relief, shore_metric):
    """ErosionCoast: full-ground contour erosion; the approximate shore distance only bounds its support."""
    proxy_band = 1.0 - _smooth(EROSION_CLIFF_REACH[2] - EROSION_CLIFF_REACH[1], EROSION_CLIFF_REACH[2], np.abs(shore))
    shore = shore / shore_metric
    sel = (EROSION_CLIFF_RETREAT[0] != 0.0) & (proxy_band != 0.0) & (rocky > 0.3) & (near > 1e-3) & (shore < EROSION_CLIFF_REACH[2])
    out = h.copy()
    if not sel.any():
        return out
    ids = np.flatnonzero(sel)
    ps, hs, sh, cs, rk, nr, off, fg, er, metric = (x[sel] for x in (p, h, shore, coast_slope, rocky, near, coast_offset, forms_gradient, erodibility, shore_metric))
    shelter = _smooth(EROSION_CLIFF_BAY[0], EROSION_CLIFF_BAY[1], off)
    d = ps.astype(np.float32).astype(np.float64)
    slope = fg - (fg * d).sum(1)[:, None] * d
    seaward = -slope / np.maximum(np.linalg.norm(slope, axis=1, keepdims=True), 1e-6)
    exposure = shelter * (EROSION_CLIFF_WAVES[0] + (1.0 - EROSION_CLIFF_WAVES[0])
                          * np.maximum((-seaward * erosion_wave_wind(d)).sum(1), 0.0))
    hard = 1.0 - _smooth(0.45, 1.6, er)
    presence = (EROSION_CLIFF_RETREAT[0] * _smooth(0.3, 0.9, rk) * _smooth(1e-3, 0.05, nr)
                * shelter * np.maximum(hard, _smooth(0.1, EROSION_CLIFF_WAVES[0], exposure)))
    seed = PLANET_SEED * 4096 + 640
    variation = erosion_cliff_noise(ps, EROSION_CLIFF_NOISE, seed)
    retreat = np.minimum(EROSION_CLIFF_RETREAT[2], EROSION_CLIFF_RETREAT[1] * exposure * er
                          * np.maximum(0.2, 1.0 + EROSION_CLIFF_RETREAT[3] * variation))
    band = erosion_cliff_band(sh, retreat, relief[sel], cs)
    g = np.maximum(erosion_coast_slope(fg, d, detail_slope[sel]), np.maximum(cs * metric * 0.001, 1e-6))
    hc = np.clip(1000.0 * retreat * g, EROSION_CLIFF_HEIGHT[0], EROSION_CLIFF_HEIGHT[1])
    delta, footprint = EROSION_CLIFF_FACE * hc, 1000.0 * cell_km * g
    depth = np.minimum(1000.0 * retreat * EROSION_CLIFF_PLATFORM[1], EROSION_CLIFF_PLATFORM[2])
    bottom = (EROSION_CLIFF_PLATFORM[0]-depth)/(1.-depth/hc)
    if np.all((hs+footprint<=bottom)|(hs-footprint>=hc+delta)):
        return out
    patch = _smooth(-0.2, 0.6, erosion_cliff_noise(ps, 0.9, seed + 1))
    talus = hc * EROSION_CLIFF_SCREE[1] * patch
    surface = erosion_cliff_mean(hs,hc,delta,depth,talus,g,footprint)
    radius = EROSION_CLIFF_STACK[0]
    wide = max(radius, 2.0 * cell_km)
    x = erosion_cliff_noise(ps, EROSION_CLIFF_STACK[1], seed + 2) * EROSION_CLIFF_STACK[1]
    y = erosion_cliff_noise(ps, EROSION_CLIFF_STACK[1], seed + 3) * EROSION_CLIFF_STACK[1]
    remnants = _smooth(EROSION_CLIFF_STACK[2], EROSION_CLIFF_STACK[2] + 0.4, variation)
    edge = max(EROSION_CLIFF_FACE * radius, 2.0 * cell_km)
    stack = (remnants * (radius * radius / (wide * wide))
             * (1.0 - _smooth(max(0.0, wide - edge), wide, np.abs(x)))
             * (1.0 - _smooth(max(0.0, wide - edge), wide, np.abs(y))))
    out[ids] = hs + (surface - hs) * (presence * proxy_band[sel] * band * (1.0 - stack))
    return out


def _relief_ground(ctx, p, valleys=True, rivers_enabled=True):
    p = np.asarray(p, np.float64)
    cell_km = _cell_km(ctx)
    warped = turbulence(ctx, p, R_KM / RELIEF_WARP_TOP, RELIEF_WARP / (SIGMA * R_KM), RELIEF_WARP_OCTAVES, _rseed(0))
    m = tectonic_fields(warped)
    forms, sharp, side = m[0], m[1], m[2]
    h = forms[:, 0].copy()
    axis_km = np.abs(side[:, 0]) + (sharp[:, 0] - np.abs(side[:, 0])) * _smooth(25.0, 60.0, sharp[:, 0])
    rift = _smooth(-2500.0, -1000.0, h)
    segment = np.zeros(len(p))
    f = R_KM / RELIEF_SEGMENTS[0]
    wf = _weight(ctx, f)
    sel = (sharp[:, 1] > 1.0) | (np.abs(sharp[:, 2]) > 1.0)
    if wf > 0.0 and sel.any():
        c, q = _lattice(p[sel], f, 0)
        segment[sel] = wf * _gradient(_corner_hashes(c), q, _rseed(6), True)
    tr = sharp[:, 1] > 1.0
    w, depth = _width(RELIEF_TRENCH[0], cell_km, sharp[:, 1] * (1.0 + RELIEF_SEGMENTS[1] * segment))
    fl = RELIEF_TRENCH[1]
    h -= np.where(tr, depth * np.exp((fl - np.sqrt(axis_km ** 2 + fl * fl)) / w), 0.0)
    # Step A's steering: the profiles' slope (m/km of the boundary's distance), the segments' noise held fixed.
    profile = np.where(tr, depth * np.exp((fl - np.sqrt(axis_km ** 2 + fl * fl)) / w) * axis_km / (np.sqrt(axis_km ** 2 + fl * fl) * w), 0.0)
    dv = np.abs(sharp[:, 2]) > 1.0
    w, valley = _width(RELIEF_RIDGE_AXIS, cell_km, sharp[:, 2] * (1.0 + RELIEF_SEGMENTS[2] * segment))
    wall, graben = _width(RELIEF_GRABEN[1], cell_km, sharp[:, 2] * (1.0 + RELIEF_SEGMENTS[1] * segment))
    v1 = valley * np.exp(-axis_km ** 2 / (w * w))
    v2 = graben * (1.0 - _smooth(RELIEF_GRABEN[0] - wall, RELIEF_GRABEN[0] + wall, axis_km))
    h += np.where(dv, v1 + (v2 - v1) * rift, 0.0)
    u = np.clip((axis_km - RELIEF_GRABEN[0] + wall) / (2.0 * wall), 0.0, 1.0)
    profile += np.where(dv, -2.0 * axis_km / (w * w) * v1 * (1.0 - rift) - graben * 3.0 * u * (1.0 - u) / wall * rift, 0.0)
    sh = sharp[:, 3] > 1.0
    w, depth = _width(RELIEF_TRANSFORM[0] + (RELIEF_TRANSFORM[1] - RELIEF_TRANSFORM[0]) * rift, cell_km, sharp[:, 3])
    h -= np.where(sh, depth * np.exp(-axis_km ** 2 / (w * w)), 0.0)
    profile += np.where(sh, depth * np.exp(-axis_km ** 2 / (w * w)) * 2.0 * axis_km / (w * w), 0.0)
    profile = profile[:, None] * np.sign(side[:, :1]) * _map_slope(m["gradient"], warped)  # m per radian

    # The coasts: the level moved near the shore; on the flat coasts, barriers.
    coast_slope = np.maximum(np.linalg.norm(m["forms_gradient"], axis=1) / R_KM, RELIEF_COAST_SLOPE[0])
    rocky = _smooth(RELIEF_COAST_SLOPE[1], RELIEF_COAST_SLOPE[2], coast_slope)
    shore = h / coast_slope
    smooth = shore  # the smooth shore, the barriers': without the coast's and the detail's finer octaves
    original_shore = shore.copy()
    shore_metric = np.ones(len(p))
    near = np.exp(-shore * shore / RELIEF_COAST[2] ** 2 - h * h / RELIEF_COAST[3] ** 2)
    sel = near > 1e-3
    if sel.any():
        ps, rk, hs, ss = p[sel], rocky[sel], h[sel], coast_slope[sel]
        gain = RELIEF_COAST_NOISE[2] + (RELIEF_COAST_NOISE[3] - RELIEF_COAST_NOISE[2]) * rk
        rias = RELIEF_RIAS[1] + (RELIEF_RIAS[0] - RELIEF_RIAS[1]) * rk
        n, n0 = _coast_noise(ctx, ps, gain, rias, _rseed(7))
        moved = near[sel] * ss * (RELIEF_COAST[1] + (RELIEF_COAST[0] - RELIEF_COAST[1]) * rk)
        smooth = shore.copy()
        smooth[sel] = (hs + moved * n0) / ss
        hs = hs + moved * n
        sh_km = hs / ss
        h = h.copy()
        h[sel] = hs
        shore = shore.copy()
        shore[sel] = sh_km
        cliff = sel & (rocky > 0.3) & valleys & (EROSION_CLIFF_RETREAT[0] != 0.0) & (np.abs(shore) < EROSION_CLIFF_REACH[2])
        if cliff.any():
            d = p[cliff].astype(np.float32).astype(np.float64)
            cg = m["forms_gradient"][cliff]
            base_gradient = cg - (cg * d).sum(1)[:, None] * d
            nr, os_, cs_, rk_ = near[cliff], original_shore[cliff], coast_slope[cliff], rocky[cliff]
            near_gradient = (-2.0 * nr * (os_ / (RELIEF_COAST[2] ** 2 * cs_) + os_ * cs_ / RELIEF_COAST[3] ** 2))[:, None] * base_gradient
            gain_ = RELIEF_COAST_NOISE[2] + (RELIEF_COAST_NOISE[3] - RELIEF_COAST_NOISE[2]) * rk_
            rias_ = RELIEF_RIAS[1] + (RELIEF_RIAS[0] - RELIEF_RIAS[1]) * rk_
            noise_gradient = _coast_gradient(ctx, p[cliff], gain_, rias_, _rseed(7))
            distance = RELIEF_COAST[1] + (RELIEF_COAST[0] - RELIEF_COAST[1]) * rk_
            noise = (shore[cliff] - os_) / (nr * distance)
            coast_gradient = base_gradient + (cs_ * distance)[:, None] * (nr[:, None] * noise_gradient + noise[:, None] * near_gradient)
            coast_gradient -= (coast_gradient * d).sum(1)[:, None] * d
            shore_metric[cliff] = np.maximum(np.linalg.norm(coast_gradient, axis=1) / (R_KM * cs_), 0.25)
    large = h.copy()
    # The volcanoes' edifices, on the large forms; their young flanks quiet the detail.
    volc, quiet_v, volcanic, fin = volcano_edifices(ctx, p)
    h = h + volc

    relief, youth, strata = forms[:, 1] * (1.0 - quiet_v), np.clip(forms[:, 2], 0.0, 1.0), forms[:, 3]
    mountains = _smooth(300.0, 1200.0, relief)
    # The level 0's valleys, read at a point warped by a few km; the gullies' inputs.
    v = dict(surface=np.full(len(p), 1e9), floor=np.zeros(len(p)), incision=np.zeros(len(p)), deposit=np.full(len(p), -1e9),
             channel_bed=np.full(len(p),1e9),channel_surface=np.full(len(p),1e9),lake_level=np.zeros(len(p)),flow=np.zeros((len(p),3)))
    gullies = None
    network = valleys and not EROSION_RAVINES
    if valleys and not network:
        # Step A: nothing carved; the ravines' rock, climate and relief.
        zero = np.zeros(len(p))
        wet = RAVINE_WET[0] + (RAVINE_WET[1] - RAVINE_WET[0]) * humidity(climate(p)["precipitation"])
        gullies = dict(carved=zero, ground=h.copy(), surface=np.full(len(p), 1e9), valley_slope=np.zeros((len(p), 3)),
                       incision=zero, slope=(_map_slope(m["forms_gradient"], warped) + profile) / (1000.0 * R_KM), share=zero, glacial=zero,
                       ravines=np.sqrt(np.clip(m["erodibility"], *RAVINE_ROCK)) * wet * (RAVINE_PLAINS + (1.0 - RAVINE_PLAINS) * mountains))
    if network:
        wander = turbulence(ctx, p, R_KM / EROSION_WARP[0], EROSION_WARP[1] / (SIGMA * R_KM), 2, _rseed(9))
        v = erosion_valleys(wander, cell_km, EROSION_WALLS[0] + (EROSION_WALLS[1] - EROSION_WALLS[0]) * mountains)
        deep = h <= -500.0  # deeper, no valley nor deposit reaches
        for key, none in (("surface", 1e9), ("floor", 0.0), ("level", 0.0), ("glacier", 0.0), ("incision", 0.0), ("deposit", -1e9),
                          ("channel_bed",1e9),("channel_surface",1e9),("lake_level",0.)):
            v[key] = np.where(deep, none, v[key])
        for link in v["links"]:
            link["z"] = np.where(deep, 1e9, link["z"])
        v["gradient"] = np.where(deep[:, None], 0.0, v["gradient"])
        v['flow'] = np.where(deep[:,None],0.,v['flow'])
        gullies = dict(carved=np.zeros_like(h),ground=h.copy(),surface=v['surface'],valley_slope=v['gradient'],incision=v['incision'],
                       slope=m["forms_gradient"] / (1000.0 * R_KM),
                       share=EROSION_GULLY_SHARE * _smooth(-20.0, 60.0, h),
                       glacial=_smooth(-0.5, 0.5, (h - erosion_equilibrium_line(p)) / EROSION_GLACIAL_BAND))
    plain = p
    bent = turbulence(ctx, plain, R_KM / RELIEF_DETAIL_WARP[0], RELIEF_DETAIL_WARP[1] / (SIGMA * R_KM), 3, _rseed(4))
    reach = RELIEF_ORIENTATION[1]
    t = np.clip(side[:, 1] * (8.0 / (15.0 * reach)), -1.0, 1.0)  # the engine's quintic, levelling off at 15/8 reach
    lift = RELIEF_ORIENTATION[0] * reach * t * (1.875 + t * t * (-1.25 + 0.375 * t * t)) / R_KM
    oriented = bent * (1.0 + lift)[:, None]
    if gullies is not None and "ravines" in gullies:
        # Step A's steering: the oriented octaves' slope through the warp's and the lift's Jacobians (the map's warp aside).
        lift_gradient = (RELIEF_ORIENTATION[0] / R_KM * (1.0 - t * t) ** 2)[:, None] * _map_slope(m["orientation_gradient"], warped)
        gullies["oriented"] = ((1.0 + lift)[:, None, None] * turbulence_jacobian(ctx, plain, R_KM / RELIEF_DETAIL_WARP[0], RELIEF_DETAIL_WARP[1] / (SIGMA * R_KM), 3, _rseed(4))
                               + bent[:, :, None] * lift_gradient[:, None, :])
    crease = RELIEF_OLD_CREASE * (1.0 - youth)
    fold_share = (RELIEF_FOLD[3] * (1.0 - _smooth(RELIEF_FOLD_REACH[0], RELIEF_FOLD_REACH[1], side[:, 1])) * mountains
                  * _smooth(RELIEF_FOLD_REACH[2], RELIEF_FOLD_REACH[3], np.linalg.norm(m["orientation_gradient"], axis=1) / R_KM))
    fold, fold_weight = None, 0.0
    if (fold_share > 0.0).any():
        fold, fold_weight = _fold(ctx, plain, side[:, 1], m["orientation_gradient"])
    quiet = (1.0 + (RELIEF_COAST_QUIET[0] - 1.0) * (1.0 - rocky) * np.exp(-shore * shore / RELIEF_COAST_QUIET[1] ** 2))
    amplitude = relief * quiet
    coarse = []
    cliff_slope = []
    ravines = []
    fine = []
    d, slope, wide = detail(ctx, oriented, plain, RELIEF_ORIENTED_OCTAVES, RELIEF_DETAIL_TOP, RELIEF_OCTAVES, amplitude,
                      mountains, crease, _rseed(1), fold, np.where(fold_share > 0.0, fold_share, 0.0), fold_weight, int(RELIEF_BARRIER_FORM[3]), gullies, coarse, cliff_slope, ravines, fine)
    coarse = h + amplitude * coarse[0]
    h = h + amplitude * d
    smooth = smooth + amplitude * wide / coast_slope
    s = np.linalg.norm(slope, axis=1)
    land = _smooth(-20.0, 60.0, h)
    mesas = np.clip(2.0 * strata, 0.0, 1.0) * land
    badlands = np.clip(-2.0 * strata, 0.0, 1.0) * land * quiet
    if (mesas > 0.0).any():
        sel = mesas > 0.0
        tb, ts = detail(ctx, plain[sel], plain[sel], 0, RELIEF_MESAS[1], int(RELIEF_MESAS[2]),
                        np.full(sel.sum(), RELIEF_MESAS[0]), 0.0, 0.0, _rseed(5))
        hm = h[sel] + mesas[sel] * RELIEF_MESAS[0] * tb
        sm = np.linalg.norm(slope[sel] + mesas[sel, None] * ts, axis=1)
        h[sel] = hm + (_terraces(hm, RELIEF_MESA_STEP, sm, cell_km) - hm) * mesas[sel]
    if (badlands > 0.0).any():
        sel = badlands > 0.0
        b, _ = detail(ctx, plain[sel], plain[sel], 0, RELIEF_BADLANDS[1], int(RELIEF_BADLANDS[2]),
                      np.full(sel.sum(), RELIEF_BADLANDS[0]), 1.0, 0.0, _rseed(2))
        h[sel] += badlands[sel] * RELIEF_BADLANDS[0] * b
    # The ravines, on the whole pre-erosion ground.
    if valleys and not network:
        h = h + ravines[0][0]
        slope = slope + ravines[0][1]
    # Step B's corridors on that ground; their channels after the finish (_relief).
    rivers = None
    coast_height = h.copy()
    if valleys and not network and EROSION_RIVERS and rivers_enabled:
        rivers = dict(fill=np.zeros(len(p)), carve=np.zeros(len(p)), bed=np.full(len(p), 1e9), stage=np.full(len(p), -1e9), cut=np.zeros(len(p)),
                      edge=np.full(len(p), -1e9), distance=np.full(len(p), 1e9), flow=np.zeros((len(p), 3)), lake_level=np.zeros(len(p)), coverage=np.zeros(len(p)), bank=np.zeros(len(p)),
                      cost=dict(nodes=np.zeros(len(p)), corridors=np.zeros(len(p)), meanders=np.zeros(len(p)), octaves=np.zeros(len(p))))
        sel = np.flatnonzero(h > -500.0)
        if len(sel):
            r = erosion_rivers(ctx, p[sel], h[sel], (large + volc)[sel], amplitude[sel] * fine[0][0][sel] + fine[0][1][sel])
            for key, value in r.items():
                if key == "cost":
                    for c, x in value.items():
                        rivers["cost"][c][sel] = x
                else:
                    rivers[key][sel] = value
        h = h + rivers["fill"] - rivers["carve"]
    # The valleys carved into the coarse ground, the finer detail on their walls; the deposits.
    if network:
        h = erosion_carve(h, coarse, v, EROSION_SMOOTH)
    h = np.maximum(h, v["deposit"])
    if rivers is None:
        coast_height = h
    rough = 0.1 + 0.25 * _smooth(50.0, 400.0, relief) + 0.15 * _smooth(400.0, 1500.0, relief)
    rough = rough + (1.0 - rough) * youth * _smooth(500.0, 1500.0, relief)
    rough = rough + (0.6 - rough) * np.maximum(mesas, badlands)

    wall_slope = np.linalg.norm(slope - np.sum(slope*p, axis=1)[:, None]*p, axis=1) if cell_km < 0.005 else np.zeros(len(p))
    wall_slope = np.where(h > 2.0, wall_slope, 0.0)
    return dict(elev=h, large=large, relief=relief, youth=youth, strata=strata, ravines=ravines[0][0], ravine_slope=ravines[0][1],
                _wall_slope=wall_slope,
                rivers=rivers, fine=fine[0],
                channel_bed=v['channel_bed'],channel_surface=v['channel_surface'],lake_level=v['lake_level'],flow=v['flow'],
                volcanoes=volc, volcanic=volcanic, _fin=fin, _smooth=smooth,
                axis=sharp[:, 0], trench=sharp[:, 1], divergent=sharp[:, 2], shear=sharp[:, 3], roughness=rough,
                _wave=(p, coast_height, shore, coast_slope, rocky, near, shore-original_shore, m["forms_gradient"],
                       m["erodibility"], cell_km, cliff_slope[0], relief, shore_metric))


def _relief_finish(ctx, p, h, near, rocky, smooth, cell_km, fin):
    """ReliefFinish: smooth barriers, volcanic finish and summit limiting, also for the sea witness."""
    h = h.copy()
    # The flat coasts' barriers, along the smooth shore: arcs offshore between inlets, recurved toward them, a smooth beach,
    # low dunes and washover fans behind. Raised from the relief beneath them, their crests whole:
    # from the smooth level, fine coast noise cut them to the sea. Faded over the first half metre of dry land.
    bar = (near > 1e-3) & (rocky < 1.0) & (h < 0.5) & (np.abs(smooth + RELIEF_BARRIER[0]) < 10.0 * max(RELIEF_BARRIER[1], 2.0 * cell_km))
    if bar.any():
        pb, hb = p[bar], h[bar]
        fp, fi, fd = R_KM / RELIEF_BARRIER_GAPS[0], R_KM / RELIEF_BARRIER_GAPS[1], R_KM / RELIEF_BARRIER_FORM[2]
        c, q = _lattice(pb, fp, 0)
        patch = _weight(ctx, fp) * _gradient(_corner_hashes(c), q, _rseed(7) + 16, True) / SIGMA
        c, q = _lattice(pb, fi, 0)
        a = np.abs(_weight(ctx, fi) * _gradient(_corner_hashes(c), q, _rseed(7) + 17, True) / SIGMA)
        c, q = _lattice(pb, fd, 0)
        dunes = np.clip(_weight(ctx, fd) * _gradient(_corner_hashes(c), q, _rseed(7) + 18, True) / SIGMA, -1.0, 1.0)
        t = np.clip(a / 0.8, 0.0, 1.0)
        arch = t * (2.0 - t)
        over = 2.5 * (0.5 - RELIEF_BARRIER[3])
        presence = ((1.0 - rocky[bar]) * _smooth(over - 0.1, over + 0.1, patch)
                    * _smooth(RELIEF_BARRIER_FORM[1], 2.0 * RELIEF_BARRIER_FORM[1], a) * (1.0 - _smooth(0.0, 0.5, hb)))
        wb, lift = _width(RELIEF_BARRIER[1] * (0.6 + 0.4 * arch), cell_km,
                          np.maximum(RELIEF_BARRIER[2] * (0.75 + 0.25 * arch) * (1.0 + 0.4 * dunes) - hb, 0.0))
        x = smooth[bar] + RELIEF_BARRIER[0] * (1.0 - RELIEF_BARRIER_FORM[0] * (1.0 - arch))
        h[bar] = hb + _sea_profile(x, wb, cell_km, hb, presence * lift, np.clip(-dunes, 0.0, 1.0) / 3.0)
    h = volcano_finish(ctx, p, h, fin)
    def cap(x):
        return np.where(x > RELIEF_HIGHEST[0], RELIEF_HIGHEST[0] + RELIEF_HIGHEST[1] * np.tanh((x - RELIEF_HIGHEST[0]) / RELIEF_HIGHEST[1]), x)
    return cap(h)


def _rock_beds(p, h, slope, cell):
    """TerrainCornice.hlsli, in metres. Each band needs 8–12 samples per vertical period."""
    pitch = cell*np.maximum(1.0, slope + 0.35)
    bed = 1.0 - _smooth(8.0/12.0, 1.0, pitch)
    fold = gradient_noise(p*(R/32.0), _rseed(8), True)
    joint = gradient_noise(p*(R/12.0), _rseed(8) + 1, True)
    lens = _smooth(-0.32, 0.42, joint + 0.35*fold)
    phase = 2.0*np.pi*np.mod((h - 2.4*fold)/8.0, 1.0)
    lip = 1.0 - _smooth(4.0/12.0, 0.5, pitch)
    return lens*(0.38*bed*np.sin(phase) - 0.10*lip*np.sin(2.0*phase))


def _add_rock_beds(p, ground, cell):
    h = ground["elev"]
    slope = ground.pop("_wall_slope")
    dry_height = h - np.maximum(0.0, ground["lake_level"])
    bank = ground.get("river_bank", np.zeros(len(h)))
    wet = ground.get("water_coverage", ground["water_depth"] > 0.0)
    sel = ((cell*np.maximum(1.0, slope + 0.35) < 1.0) & (dry_height > 2.0) & (wet == 0.0)
           & (ground["water_depth"] <= 0.0) & (bank < 1.0) & (slope > 0.55))
    if np.any(sel):
        weight = _smooth(0.55, 0.95, slope[sel])*_smooth(2.0, 7.0, dry_height[sel])*(1.0-bank[sel])
        h[sel] += weight*_rock_beds(p[sel], h[sel], slope[sel], cell)
        ground["water_level"][sel] = np.minimum(ground["water_level"][sel], h[sel])
        ground["surface"][sel] = h[sel]
    return ground


def _relief(ctx, p, valleys=True, rivers_enabled=True):
    p = np.asarray(p, np.float64)
    ground = _relief_ground(ctx, p, valleys, rivers_enabled)
    args = ground.pop("_wave")
    h = ground["elev"]
    if valleys:
        candidate = erosion_coast(*args)
        ids = np.flatnonzero(candidate < args[1])
        if len(ids):
            witness = erosion_sea_point(p[ids], args[7][ids])
            sea = _relief_ground(ctx, witness, False)
            a = sea["_wave"]
            level = _relief_finish(ctx, witness, sea["elev"], a[5], a[4], sea["_smooth"], a[9], sea["_fin"])
            h = h.copy()
            coast = args[1][ids]+(candidate[ids]-args[1][ids])*erosion_sea_access(level, a[3])
            h[ids] = np.minimum(h[ids], coast)
    h = _relief_finish(ctx, p, h, args[5], args[4], ground.pop("_smooth"), args[9], ground.pop("_fin"))
    rivers = ground.pop("rivers")
    if rivers is not None:
        # Step B: the channels cut into the finished ground, the water at their stage where they are wet.
        # A wet channel cut into the ground it crosses, its stage never above it: no perched water, no wall at its edge.
        ground.pop('channel_surface'), ground.pop('channel_bed')
        ground["norivers"] = h.copy()
        stage = np.minimum(rivers["stage"], h)
        h = np.minimum(h - rivers["cut"], rivers["bed"])
        # A neighbour's dry bank may lower the composed bed. Its gap below this stage is not extra water depth.
        stage = np.minimum(stage, h + rivers["cut"])
        lake = rivers["lake_level"]
        ground["elev"], ground["lake_level"] = h, lake
        ground["water_level"] = np.maximum(0.0, np.maximum(stage, lake))
        ground["river_coverage"] = np.where(stage > 0., rivers["coverage"], 0.)
        ground["water_coverage"] = np.maximum(ground["river_coverage"], (lake > 0.) & (lake > h))
        column = np.maximum(stage-h, 0.)
        river_depth = rivers['cut']+(column-rivers['cut'])*rivers['coverage']
        ground["water_depth"] = np.maximum(np.where(stage > 0., river_depth, 0.), np.where(lake > 0., np.maximum(lake-h, 0.), 0.))
        ground['flow'] = rivers['flow']*np.where(ground['water_level'] > 0., np.clip(rivers['cut']/np.maximum(ground['water_depth'], 1e-3), 0., 1.), 0.)[:, None]
        ground["surface"] = np.maximum(ground["water_level"], h)
        river = np.where(rivers["edge"] > 0.0, np.where(stage > 0.0, np.minimum(stage - h, rivers["edge"]), -1e9), rivers["edge"])
        ground["water_clearance"] = np.maximum(river, np.where(lake > 0.0, lake - h, -1e9))
        ground["water_distance"] = np.minimum(rivers["distance"], np.where(lake > 0.0, np.abs(lake - h), 1e9))
        ground['river_bank'] = rivers['bank']
        ground["river_cost"] = rivers["cost"]
        return _add_rock_beds(p, ground, 1000.0*args[9])
    channel_surface,channel_bed = ground.pop('channel_surface'),ground.pop('channel_bed')
    river_surface = np.minimum(h,channel_surface)
    h -= erosion_channel_cut(h,channel_bed,channel_surface)
    ground["elev"], ground["norivers"] = h, h.copy()
    lake = ground['lake_level']>np.maximum(h,river_surface)
    ground['water_level'] = np.maximum(0.,np.maximum(ground['lake_level'],river_surface))
    ground['flow'] = np.where((lake|(ground['water_level']<=0.))[:,None],0.,ground['flow'])
    ground['water_depth'] = np.maximum(ground['water_level']-h,0.)
    ground['surface'] = np.maximum(ground['water_level'],h)
    return _add_rock_beds(p, ground, 1000.0*args[9])


def elevation(ctx, p, extra=False, valleys=True):
    """Elevation (m) of the unit vectors p (n, 3); with extra, the dictionary of the parts: elev, norivers (without the
    legacy alias of elev; use valleys=False for the pre-erosion form), large (large forms and sharp profiles), volcanoes (their edifices) and volcanic (the fresh
    volcanic ground), relief, youth, strata, the boundary's fields, roughness; ravines and ravine_slope, step A's."""
    d = _relief(ctx, p, valleys)
    return d if extra else d["elev"]


# --- Utilities, unrelated to the noise. ---
def window(center, size_m, n):
    """n x n points on the sphere, a square of size_m around center, rows north to south, columns west to east."""
    c = np.asarray(center, np.float64)
    c = c / np.linalg.norm(c)
    east = np.cross(c, [0.0, 1.0, 0.0])
    east = east / np.linalg.norm(east) if np.linalg.norm(east) > 1e-9 else np.array([1.0, 0.0, 0.0])
    north = np.cross(east, c)
    s = ((np.arange(n) + 0.5) / n - 0.5) * size_m / R
    u, v = np.meshgrid(s, -s)
    p = c + u.reshape(-1, 1) * east + v.reshape(-1, 1) * north
    return p / np.linalg.norm(p, axis=1, keepdims=True)


def latlon(nlat, nlon):
    """Cell centres of a latitude-longitude grid, rows from north to south, longitudes from -180 to 180."""
    lat = np.radians(np.linspace(90.0 - 90.0 / nlat, -90.0 + 90.0 / nlat, nlat))
    lon = np.radians(np.linspace(-180.0 + 180.0 / nlon, 180.0 - 180.0 / nlon, nlon))
    la, lo = np.meshgrid(lat, lon, indexing="ij")
    la, lo = la.reshape(-1), lo.reshape(-1)
    return np.stack([np.cos(la) * np.cos(lo), np.sin(la), np.cos(la) * np.sin(lo)], 1)


def tangent_basis(p):
    """Two unit tangents (n, 3) at each unit vector p, orthogonal to each other."""
    p = np.asarray(p, np.float64)
    a = np.where(np.abs(p[:, 1:2]) < 0.9, [[0.0, 1.0, 0.0]], [[1.0, 0.0, 0.0]])
    t1 = np.cross(p, a)
    t1 /= np.linalg.norm(t1, axis=1, keepdims=True)
    return t1, np.cross(p, t1)


def move(p, t, metres):
    """p moved along its tangent t by metres on the sphere."""
    a = np.asarray(metres, np.float64)[:, None] / R
    return p * np.cos(a) + t * np.sin(a)

if __name__ == "__main__":
    # The crease excess is continuous; the derivative noise's gradient is its value's, by finite differences; its value
    # is the plain noise's.
    assert abs(_excess(SIGMA * (1 - 1e-9)) - _excess(SIGMA)) < 1e-6
    rng = np.random.default_rng(1)
    c = rng.integers(-50, 50, (200, 3))
    q = rng.random((200, 3))
    v, g = gradient_noise_d(c, q, 7)
    assert np.allclose(v, _gradient(_corner_hashes(c), q, 7, True), atol=1e-9)
    for a in range(3):
        e = np.zeros(3)
        e[a] = 1e-6
        assert np.allclose((gradient_noise_d(c, q + e, 7)[0] - gradient_noise_d(c, q - e, 7)[0]) / 2e-6, g[:, a], atol=1e-5)
    # The terraces are continuous and keep the mean over many steps.
    h = np.linspace(0.0, 14000.0, 2000001)
    tr = _terraces(h, 140.0, 0.0, 0.0)
    assert np.abs(np.diff(tr)).max() < 1.0 and abs(tr.mean() - h.mean()) < 5.0, (np.abs(np.diff(tr)).max(), tr.mean() - h.mean())
    # The climate map, when the engine has written it: its texels read back at their centres; continuous across a face's
    # edge, a step of 1 km there moving the precipitation by a fraction of its change over a texel.
    if os.path.exists(CLIMATE_CACHE.format(seed=PLANET_SEED)):
        cells, n = climate_map()
        f, j, i = rng.integers(0, 6, 50), rng.integers(0, n, 50), rng.integers(0, n, 50)
        d = _FN[f] + ((i + 0.5) * 2.0 / n - 1.0)[:, None] * _FS[f] + ((j + 0.5) * 2.0 / n - 1.0)[:, None] * _FT[f]
        assert np.allclose(climate(d / np.linalg.norm(d, axis=1, keepdims=True))["precipitation"], cells[f, j, i, 0], rtol=1e-4)
        t = np.linspace(-0.9, 0.9, 200)
        edge = np.stack([np.ones_like(t), t, np.full_like(t, 1.0 - 1e-7)], 1)  # the edge of faces 0 and 4
        def across(metres):
            a, b = edge.copy(), edge.copy()
            a[:, 2] -= 0.5 * metres / R
            b[:, 2] += 0.5 * metres / R
            return np.abs(climate(a)["precipitation"] - climate(b)["precipitation"])
        jump, change = across(1e3), across(50e3)
        assert (jump <= 0.1 * change + 1.0).all(), (jump - 0.1 * change).max()
    # The real-ground remap is continuous through the old shoreline and both ends of the face. Its lowering never
    # exceeds Hc minus the platform foot, even with cells of 30 km, and all higher mountains remain exactly unchanged.
    d = np.array([[1.0, 0.0, 0.0]])
    assert erosion_coast_slope(np.array([[1000.0, R * 0.5, 0.0]]), d, np.zeros((1, 3)))[0] == 0.5
    witness = erosion_sea_point(d, np.array([[0.0, 0.0, 1.0]]))
    angle = np.arctan2(np.linalg.norm(np.cross(d, witness)), (d*witness).sum())
    assert abs(angle*R-1000.0*EROSION_CLIFF_RETREAT[2]) < 1e-6
    knots = np.array([-EROSION_CLIFF_SEA[0]-100.0*EROSION_CLIFF_SEA[1], -EROSION_CLIFF_SEA[0]])
    assert np.array_equal(erosion_sea_access(knots, 100.0), np.array([1.0, 0.0]))
    assert np.max(np.abs(erosion_sea_access(knots+1e-7, 100.0)-erosion_sea_access(knots-1e-7, 100.0))) < 1e-6
    # The band stays fully open seaward, includes the detail's displacement, and fades over a distance inland.
    assert erosion_cliff_band(np.array([-100.0, 0.0, 2.0]), 0.5, 200.0, 100.0).min() == 1.0
    for bound in (3.5, 8.0):
        shore = np.array([bound-EROSION_CLIFF_REACH[1], bound])
        relief = 200.0 if bound == 3.5 else 2000.0
        assert np.array_equal(erosion_cliff_band(shore, 0.5, relief, 100.0), np.array([1.0, 0.0]))
        assert np.max(np.abs(erosion_cliff_band(shore+1e-8, 0.5, relief, 100.0)
                             - erosion_cliff_band(shore-1e-8, 0.5, relief, 100.0))) < 1e-6
    for cell_km in (0.01, 0.1, 30.0):
        hc, slope, depth = 200.0, 0.1, 4.0
        delta = max(EROSION_CLIFF_FACE * hc, 2000.0 * cell_km * slope)
        knots = np.array([0.0, hc, hc + delta])
        assert np.max(np.abs(erosion_cliff_profile(knots + 1e-8, hc, delta, depth)
                             - erosion_cliff_profile(knots - 1e-8, hc, delta, depth))) < 1e-5
        h = np.linspace(-100.0, hc + delta + 1000.0, 20001)
        remapped = erosion_cliff_profile(h, hc, delta, depth)
        assert np.all(remapped <= h) and np.max(h - remapped) <= hc - EROSION_CLIFF_PLATFORM[0] + 1e-9
        assert np.array_equal(remapped[h >= hc + delta], h[h >= hc + delta])
        assert erosion_cliff_profile(np.array([-100.0]), hc, delta, depth)[0] == -100.0
    # The combined relief, when the engine has written its caches: volcanoes and the primary point's material survive
    # the valley and sea-witness queries. These places cover an atoll, a barrier coast, two cliffs, a chain and a forest.
    if all(os.path.exists(cache.format(seed=PLANET_SEED)) for cache in (TECTONIC_CACHE, VOLCANO_CACHE, EROSION_CACHE)):
        a = np.radians([[5.593, -115.057], [-27.18082, -152.21264], [8.73276, -103.30263],
                        [-3.21606, 169.25336], [-7.5, 117.0], [34.1611352, -73.72443]])
        p = np.stack([np.cos(a[:, 0]) * np.cos(a[:, 1]), np.sin(a[:, 0]), np.cos(a[:, 0]) * np.sin(a[:, 1])], 1)
        before = elevation(Ctx(1.0), p, extra=True, valleys=False)
        after = elevation(Ctx(1.0), p, extra=True, valleys=True)
        assert np.isfinite(after["elev"]).all()
        assert np.array_equal(after["volcanoes"], before["volcanoes"])
        assert np.array_equal(after["volcanic"], before["volcanic"])
        assert np.max(np.abs(after["elev"] - before["elev"])) > 1.0
    print("ok")
