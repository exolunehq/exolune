"""Seeded, Y-up woody masters for the planetary rendering review.

Run with offline Python or Blender in background mode. Each fork grows from
an open face of its parent. The two primitive streams use the same attachment
contract as the locally reconstructed plants.
"""
import argparse
from dataclasses import dataclass
import hashlib
import io
import json
import math
from pathlib import Path
import site
import sys

import numpy as np

try:
    from PIL import Image, ImageDraw, ImageFilter
except ImportError:  # Blender 5.2 shares its Python ABI with the offline cooker.
    sys.path.append(site.getusersitepackages())
    from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit import check
from variations import write_glb


@dataclass(frozen=True)
class Species:
    habit: str
    height: float
    radius: float
    bark: tuple
    foliage: tuple
    seed: int


SPECIES = {
    "boreal_spruce": Species("spruce", 15.0, .029, (76, 58, 48), (48, 78, 40), 34613),
    "boreal_scots_pine": Species("pine", 16.0, .030, (156, 94, 54), (52, 82, 46), 28933),
    "dead_conifer_snag": Species("snag", 9.0, .042, (146, 136, 118), (136, 140, 106), 82529),
    "temperate_birch": Species("birch", 12.5, .022, (212, 206, 194), (74, 110, 46), 41047),
    "savanna_acacia": Species("acacia", 8.0, .039, (82, 68, 56), (84, 104, 52), 7211),
    "tropical_palm": Species("palm", 12.0, .025, (124, 104, 80), (54, 102, 50), 60343),
    "tropical_tree_fern": Species("fern", 3.6, .050, (58, 44, 32), (50, 94, 42), 63907),
}
UP = np.array([0., 1., 0.])
TAU = 2 * math.pi
GRADED_BARK = {"birch", "pine", "fern"}


def unit(v):
    return v / max(np.linalg.norm(v), 1e-9)


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / np.maximum(edge1 - edge0, 1e-9), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


class Wood:
    """A continuous surface with UV seams introduced only on export."""

    def __init__(self):
        self.points = []
        self.faces = []

    def vertex(self, position):
        self.points.append(position)
        return len(self.points) - 1

    def polygon(self, ids, uv):
        self.faces.append((ids, uv))
        return len(self.faces) - 1

    def join(self, a, b, bottom, top):
        sides = len(b)
        quads = []
        for i in range(sides):
            j = (i + 1) % sides
            u, u1 = i / sides, (i + 1) / sides
            quads.append(self.polygon([a[i], a[j], b[j], b[i]],
                                      [(u, bottom), (u1, bottom), (u1, top), (u, top)]))
        return quads

    def cap(self, ring, reverse=False, v_center=.5):
        ids = list(reversed(ring)) if reverse else ring
        centre = self.vertex(np.mean([self.points[i] for i in ids], axis=0))
        uv = [(.5 + .04 * math.cos(i * TAU / len(ids)),
               v_center + .04 * math.sin(i * TAU / len(ids))) for i in range(len(ids))]
        for i in range(len(ids)):
            j = (i + 1) % len(ids)
            self.polygon([centre, ids[i], ids[j]], [(.5, v_center), uv[i], uv[j]])

    def trunk(self, species, rng):
        habit = species.habit
        height = {"spruce": .975, "pine": .90, "birch": .95, "acacia": .64,
                  "palm": .80, "fern": .72, "snag": 1.0}[habit]
        levels = np.r_[0, .016, .044, .086, .135,
                       np.linspace(.18, height, 10 if habit == "fern" else 22)]
        heading = rng.uniform(0, TAU)
        radial = np.array([math.cos(heading), 0, math.sin(heading)])
        across = np.cross(UP, radial)
        lean = {"palm": .075, "fern": .045, "acacia": .040, "pine": .032,
                "birch": .028, "spruce": .009}.get(habit, .012)
        sectors = 14 if habit == "fern" else 24
        graded = habit in GRADED_BARK
        rings, centers, quads = [], [], []
        for row, y in enumerate(levels):
            t = y / height
            sway = .55 * lean * math.sin(3.6 * t) * t if habit == "pine" else .45 * lean * math.sin(4 * t) * t
            centre = UP * y + radial * lean * t**1.45 + across * sway
            centers.append(centre)
            ring = []
            for i in range(sectors):
                angle = TAU * i / sectors
                direction = np.array([math.cos(angle), 0., -math.sin(angle)])
                root = max(0, math.cos(6 * angle + .23 * math.sin(2 * angle)))**3
                lobe = 1.45 if habit == "spruce" else 1.25 if habit == "fern" else 2.1
                flare_decay = .052 if habit == "fern" else .034
                flare = math.exp(-y / flare_decay) * (1 + lobe * root)
                taper = max(.065, 1 - .925 * t)
                if habit == "pine":
                    taper = max(.16, 1 - .78 * t)
                elif habit in ("palm", "fern"):
                    taper = .92 - .18 * t + .22 * t**6
                elif habit == "snag":
                    taper = 1 - .63 * t
                flute = .055 if habit == "fern" else .085
                radius = species.radius * (taper + flare) * (1 + flute * math.cos(5 * angle + 3 * t))
                splinter = .035 * math.sin(i * 2.2) if habit == "snag" and row == len(levels) - 1 else 0
                ring.append(self.vertex(centre + direction * radius + UP * splinter))
            if row:
                if graded:
                    v0 = .02 + .80 * (levels[row - 1] / height)
                    v1 = .02 + .80 * (y / height)
                else:
                    v0, v1 = levels[row - 1] * 4, y * 4
                quads.append(self.join(rings[-1], ring, v0, v1))
            rings.append(ring)
        self.cap(rings[0], reverse=True, v_center=.05 if graded else .5)
        self.cap(rings[-1], v_center=.80 if graded else .5)
        return levels, quads, centers

    def socket(self, face):
        ids, _ = self.faces[face]
        self.faces[face] = None
        return ids, np.mean([self.points[i] for i in ids], axis=0)

    def branch(self, face, path, radius, steps=(.13, .35, .59, .80, 1.0), sides=8, v_range=(0., 1.)):
        boundary, origin = self.socket(face)
        previous = boundary
        sections = []
        perimeter = np.array([self.points[i] for i in boundary])
        edge = unit(perimeter[1] - perimeter[0])
        vertical = unit(perimeter[3] - perimeter[0])
        side = unit(-edge - vertical)
        v_lo, v_hi = v_range
        for k, t in enumerate(steps):
            axis = unit(path(min(t + .01, 1)) - path(max(t - .01, 0)))
            side = unit(side - axis * np.dot(axis, side))
            other = np.cross(axis, side)
            centre = origin + path(t)
            r = radius * (1 - .90 * t)
            ring = [self.vertex(centre + r *
                                (math.cos(i * TAU / sides) * side + math.sin(i * TAU / sides) * other))
                    for i in range(sides)]
            v_cur = v_lo + (v_hi - v_lo) * t
            if k == 0 and sides == len(boundary):
                sections.append(self.join(previous, ring, v_lo, v_cur))
            elif k == 0:
                for i in range(4):
                    j = (i + 1) % 4
                    u, m, u1 = i / 4, (i + .5) / 4, (i + 1) / 4
                    left, mid, right = ring[2 * i], ring[(2 * i + 1) % 8], ring[(2 * i + 2) % 8]
                    self.polygon([boundary[i], boundary[j], mid], [(u, v_lo), (u1, v_lo), (m, v_cur)])
                    self.polygon([boundary[i], mid, left], [(u, v_lo), (m, v_cur), (u, v_cur)])
                    self.polygon([boundary[j], right, mid], [(u1, v_lo), (u1, v_cur), (m, v_cur)])
            else:
                v_prev = v_lo + (v_hi - v_lo) * steps[k - 1]
                sections.append(self.join(previous, ring, v_prev, v_cur))
            previous = ring
        self.cap(previous, v_center=v_hi)
        return origin, sections

    def primitive(self):
        pos = np.array(self.points)
        normals = np.zeros_like(pos)
        triangles = []
        for face in self.faces:
            if face is None:
                continue
            ids, uv = face
            for i in range(1, len(ids) - 1):
                corners = (0, i, i + 1)
                ix = [ids[c] for c in corners]
                normal = np.cross(pos[ix[1]] - pos[ix[0]], pos[ix[2]] - pos[ix[0]])
                normals[ix] += normal
                triangles.append([(ids[c], *uv[c]) for c in corners])
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
        mapping = {}
        indices = []
        for tri in triangles:
            for key in tri:
                indices.append(mapping.setdefault(key, len(mapping)))
        ids = [key[0] for key in mapping]
        return {"POSITION": pos[ids], "NORMAL": normals[ids],
                "TEXCOORD_0": np.array([key[1:] for key in mapping])}, indices


class Leaves:
    def __init__(self):
        self.rows = []
        self.indices = []

    def ribbon(self, pivot, tip, mid, side, width, shoot, phase, shade):
        # Full-width root and tip UV rows preserve the padded silhouette in
        # coarse LODs. The atlas shapes each lamina from stalk to apex.
        side = unit(side)
        tangent = unit(tip - pivot)
        normal = unit(np.cross(side, tangent))
        if normal[1] < 0:
            side, normal = -side, -normal
        first = len(self.rows)
        for t, p, w in [(0., pivot, .50), (.5, mid, 1.), (1., tip, .58)]:
            for sign in (-1, 1):
                point = p + sign * w * width * side
                n = unit(normal + .17 * sign * side - .24 * (t - .5) * tangent)
                self.rows.append([*point, *n, (sign + 1) * .5, 1 - t, *shoot, .35 + .58 * t,
                                  *pivot, t, phase, .86 * shade, shade, .86 * shade, 1.])
        self.indices.extend(first + i for i in (0, 1, 3, 0, 3, 2, 2, 3, 5, 2, 5, 4))

    def primitive(self):
        a = np.array(self.rows)
        return {"POSITION": a[:, :3], "NORMAL": a[:, 3:6], "TEXCOORD_0": a[:, 6:8],
                "_WIND_PIVOT": a[:, 8:11], "_WIND_WEIGHT": a[:, 11],
                "_LEAF_PIVOT": a[:, 12:15], "_LEAF_WEIGHT": a[:, 15],
                "_WIND_PHASE": a[:, 16], "COLOR_0": a[:, 17:21]}, self.indices


def boughs(habit, rng):
    if habit == "spruce":
        # Ten dense organically staggered tiers (40 boughs) starting cleanly above the y=0.18
        # root collar probe zone while keeping coarse L6 well under 3,000 triangles.
        tiers = [5, 5, 4, 4, 4, 4, 4, 4, 3, 3]
        for tier, n in enumerate(tiers):
            crown = tier / (len(tiers) - 1)
            for j in range(n):
                y = .21 + .745 * crown + rng.uniform(-.024, .024) * (1 - .45 * crown)
                reach = (.335 * (1 - crown)**.82 + .040) * rng.uniform(.84, 1.16)
                rise = -.052 * (1 - crown)**1.05 + .046 * crown + rng.uniform(-.018, .018)
                bow = -.036 * (1 - crown)**0.85 + .018 * crown
                radius = .0105 * (1 - .62 * crown)
                yield (y, TAU * j / n + tier * 2.399 + rng.uniform(-.22, .22),
                       reach, rise, bow, radius, True)
    elif habit == "palm":
        # Two staggered whorls: 6 ascending inner spears + 14 sweeping outer fronds.
        for j in range(6):
            frac = (j + .5) / 6
            yield (.775 + .020 * frac, j * 2.399 + rng.uniform(-.15, .15),
                   rng.uniform(.19, .26), rng.uniform(.13, .19), .13, .010, True)
        for j in range(14):
            outer = (j + .5) / 14
            yield (.735 + .040 * (1 - outer), j * 2.399 + .7 + rng.uniform(-.14, .14),
                   (.29 + .18 * outer) * rng.uniform(.90, 1.10),
                   .03 - .24 * outer + rng.uniform(-.03, .03),
                   .15 + .04 * outer, .011, True)
    elif habit == "fern":
        # Five rising vase-arch inner fronds + eleven wide sweeping lush Cyathea outer fronds.
        for j in range(5):
            frac = (j + .5) / 5
            yield (.680 + .030 * frac, j * 2.399 + rng.uniform(-.18, .18),
                   rng.uniform(.32, .42), rng.uniform(.22, .32), rng.uniform(.15, .20), .009, True)
        for j in range(11):
            outer = (j + .5) / 11
            yield (.635 + .060 * (1 - outer), j * 2.399 + .9 + rng.uniform(-.16, .16),
                   (.46 + .18 * outer) * rng.uniform(.88, 1.12),
                   .08 - .16 * outer + rng.uniform(-.04, .04),
                   rng.uniform(.22, .28), .012, True)
    elif habit == "pine":
        # Three weathered lower dead stubs below the open crown.
        for j in range(3):
            y = .34 + .065 * j + rng.uniform(-.015, .015)
            yield (y, j * 2.399 + rng.uniform(-.25, .25),
                   rng.uniform(.075, .115), rng.uniform(-.035, -.005), -.010, .008, False)
        # Fourteen sculptural, well-tiered spreading upper limbs forming layered crown clouds.
        count = 14
        for j in range(count):
            t = (j + .5) / count
            y = .48 + .41 * t
            reach = (.35 * (1 - .42 * t) + .04) * rng.uniform(.88, 1.10)
            rise = .12 - .03 * t + rng.uniform(-.012, .012)
            bow = -.012 + .022 * t
            radius = .016 * (1 - .45 * t)
            yield (y, j * 2.399 + rng.uniform(-.10, .10), reach, rise, bow, radius, True)
    elif habit == "birch":
        # Seventeen slender ascending limbs giving silver birch its airy weeping-oval crown
        # while keeping coarse L6 wood + foliage cleanly under the 3,000-triangle budget.
        count = 17
        for j in range(count):
            t = (j + .5) / count
            y = .31 + .59 * t + rng.uniform(-.012, .012)
            reach = .285 * (1 - .56 * t) * rng.uniform(.86, 1.14)
            rise = .225 * (1 - .46 * t) + rng.uniform(-.018, .018)
            bow = .056 * (1 - .4 * t)
            radius = .0095 * (1 - .48 * t)
            yield (y, j * 2.399 + rng.uniform(-.18, .18), reach, rise, bow, radius, True)
    elif habit == "acacia":
        # Ten wide ascending V-limbs forming an authentic flat-topped savanna umbrella.
        count = 10
        for j in range(count):
            t = (j + .5) / count
            y = .32 + .28 * t
            reach = (.48 - .10 * t) * rng.uniform(.90, 1.12)
            rise = .50 - .19 * t + rng.uniform(-.02, .02)
            bow = .065
            radius = .026 * (1 - .32 * t)
            yield (y, j * 2.399 + rng.uniform(-.16, .16), reach, rise, bow, radius, True)
    else:
        for j in range(14):
            t = (j + .5) / 14
            yield (.28 + .64 * t, j * 2.40 + rng.uniform(-.19, .19),
                   rng.uniform(.10, .25), rng.uniform(-.10, .042), .015, .017, True)


def populate(leaves, habit, rng, shoot, path, forward, phase, is_fork=False):
    lateral = unit(np.cross(UP, forward))
    pinnae = habit in ("palm", "fern")
    if habit == "fern":
        count = 40
    elif habit == "palm":
        count = 46
    elif habit == "spruce":
        count = 44
    elif habit == "pine":
        count = 36 if is_fork else 44
    elif habit == "birch":
        count = 34 if is_fork else 42
    elif habit == "acacia":
        count = 40 if is_fork else 48
    else:
        count = 44
    for j in range(count):
        frac = (j // 2 + .55) / (count / 2)
        if pinnae:
            t = .14 + .84 * frac
        elif habit == "spruce":
            t = .18 + .80 * frac
        elif habit == "pine":
            t = (.20 if is_fork else .32) + (.78 if is_fork else .66) * frac
        elif habit == "acacia":
            t = (.22 if is_fork else .36) + (.76 if is_fork else .62) * frac
        else:
            t = .24 + .74 * frac
        sign = -1 if j % 2 else 1
        pivot = shoot + path(t)
        spread = math.sin(math.pi * t)**.66
        if habit == "spruce":
            # Full, layered 3D conifer foliage: alternating horizontal bough pads and gently
            # angled side-feathers (-0.20 to -0.68) with rich roll tilt so the spruce reads
            # full and solid from eye level and horizon without flat sky-ladder gaps or curtains.
            size = .078 + .182 * max(0., 1. - pivot[1])**.68
            reach = size * (.50 + .72 * spread) * rng.uniform(.86, 1.16)
            sweep = lateral * sign * .95 + forward * rng.uniform(.36, .84)
            layer_drop = -.66 if (j % 3 == 0) else -.24
            drop = layer_drop * (1. - .68 * pivot[1]) + .14 * pivot[1] + rng.uniform(-.16, .14)
            arch = .13
            halfwidth = .48
        elif habit == "pine":
            # Tufted, wide umbrella needle clouds concentrated on outer limbs & forks.
            size = .152 if is_fork else .175
            reach = size * (.48 + .72 * spread) * rng.uniform(.84, 1.16)
            sweep = lateral * sign * .92 + forward * rng.uniform(.35, .82)
            drop = rng.uniform(-.08, .26) + .08 * (1 - t)
            arch = .18
            halfwidth = .46
        elif habit == "birch":
            # Delicate pendulous weeping birch sprays.
            size = .098 if is_fork else .110
            reach = size * (.46 + .74 * spread) * rng.uniform(.85, 1.15)
            sweep = lateral * sign * .86 + forward * rng.uniform(.28, .70)
            drop = -.78 + rng.uniform(-.22, .18)
            arch = .13
            halfwidth = .43
        elif habit == "fern":
            # Lush, broad feathered bipinnate tree-fern pinnae tapering smoothly at apex.
            size = .175
            reach = size * (.34 + .84 * math.sin(math.pi * t)**.70) * rng.uniform(.90, 1.08)
            sweep = lateral * sign * .96 + forward * rng.uniform(.22, .50)
            drop = -.08 + .18 * (1 - t) + rng.uniform(-.09, .09)
            arch = .15
            halfwidth = .26
        elif habit == "palm":
            size = .132
            reach = size * (.38 + .78 * spread) * rng.uniform(.88, 1.10)
            sweep = lateral * sign + forward * rng.uniform(.28, .62)
            drop = -.68 + rng.uniform(-.18, .12)
            arch = .16
            halfwidth = .058
        elif habit == "acacia":
            # Flat-topped umbrella foliage pads on upper canopy horizon.
            size = .108 if is_fork else .118
            reach = size * (.48 + .72 * spread) * rng.uniform(.86, 1.14)
            sweep = lateral * sign * .94 + forward * rng.uniform(.36, .78)
            drop = .06 + rng.uniform(-.14, .18)
            arch = .09
            halfwidth = .40
        else:
            size = .018
            reach = size * (.40 + .77 * spread) * rng.uniform(.85, 1.13)
            sweep = lateral * sign + forward * rng.uniform(.32, .75)
            drop = -.74 + rng.uniform(-.24, .24)
            arch = .07
            halfwidth = .26
        direction = unit(sweep + UP * drop)
        tip = pivot + reach * direction
        mid = (pivot + tip) * .5 + UP * reach * arch
        tilt = .72 if habit == "spruce" else .25 if habit == "fern" else .44
        side = unit(np.cross(UP, direction) + UP * rng.uniform(-tilt, tilt))
        group = min(2, int(3 * j / count))
        wind_origin = shoot + path(group * .26)
        shade = rng.uniform(.80, 1.0)
        if habit in ("pine", "spruce"):
            # Subtle interior-crown darkening for richer botanical depth.
            shade = float(np.clip(shade * (.86 + .16 * t), .78, 1.0))
        leaves.ribbon(pivot, tip, mid, side, reach * halfwidth, wind_origin,
                      phase + group / 1024, shade)


def populate_crown_cap(leaves, habit, rng, apex, phase):
    """Add soft apical shoots so spruce spires and pine domes never end in bare sticks."""
    if habit == "spruce":
        for j in range(26):
            frac = j / 26
            angle = j * 2.399
            y_off = -.095 + .115 * frac
            pivot = apex + UP * y_off
            radial = np.array([math.cos(angle), 0., math.sin(angle)])
            reach = (.115 * (1 - .62 * frac) + .024) * rng.uniform(.88, 1.14)
            direction = unit(radial * (1 - .52 * frac) + UP * (.18 + .85 * frac))
            tip = pivot + reach * direction
            mid = (pivot + tip) * .5 + UP * reach * .12
            side = unit(np.cross(UP, direction) + UP * rng.uniform(-.55, .55))
            leaves.ribbon(pivot, tip, mid, side, reach * .48, apex, phase, rng.uniform(.84, 1.0))
    elif habit == "pine":
        for j in range(16):
            angle = j * 2.399
            radial = np.array([math.cos(angle), 0., math.sin(angle)])
            pivot = apex + radial * rng.uniform(.01, .05) + UP * rng.uniform(-.02, .03)
            reach = rng.uniform(.12, .165)
            direction = unit(radial * .85 + UP * rng.uniform(.20, .58))
            tip = pivot + reach * direction
            mid = (pivot + tip) * .5 + UP * reach * .20
            side = unit(np.cross(UP, direction) + UP * rng.uniform(-.30, .30))
            leaves.ribbon(pivot, tip, mid, side, reach * .48, apex, phase, rng.uniform(.84, 1.0))


def plant(species):
    rng = np.random.default_rng(species.seed)
    wood, leaves = Wood(), Leaves()
    levels, trunk, centers = wood.trunk(species, rng)
    habit = species.habit
    last_phase = 1 / 127
    for number, (y, angle, reach, rise, bow, radius, foliated) in enumerate(boughs(habit, rng)):
        row = min(len(trunk) - 1, max(0, int(np.searchsorted(levels, y) - 1)))
        sectors = len(trunk[row])
        sector = int(round(-angle * sectors / TAU - .5)) % sectors
        tries = 0
        while wood.faces[trunk[row][sector]] is None and tries < sectors:
            sector = (sector + 1) % sectors
            tries += 1
        if wood.faces[trunk[row][sector]] is None:
            continue
        angle = -(sector + .5) * TAU / sectors
        forward = np.array([math.cos(angle), 0., math.sin(angle)])
        lateral = np.cross(UP, forward)
        turn = rng.uniform(-.16, .16) * reach if habit == "pine" else rng.uniform(-.18, .18) * reach

        def path(t, _fwd=forward, _lat=lateral, _reach=reach, _rise=rise, _bow=bow, _turn=turn):
            if habit == "spruce":
                # Sweeping conifer bough: gentle dip in mid-bough, subtle upturned distal tip.
                lift = _rise * t + _bow * math.sin(math.pi * t) + .026 * (t**3)
            elif habit == "fern":
                # Rising fern vase curving into a graceful downward arch.
                lift = _rise * (t**1.6) + _bow * math.sin(math.pi * (t**0.82))
            else:
                lift = _rise * t * t * (3 - 2 * t) + _bow * math.sin(math.pi * t)**2
            return _fwd * (_reach * t) + UP * lift + _lat * (_turn * t * t)

        if habit == "fern":
            steps, sides, v_range = (.14, .38, .65, .85, 1.0), 4, (.85, .98)
        elif habit == "pine":
            steps, sides = (.13, .35, .59, .80, 1.0), 8
            v_range = (.56, .95) if foliated else (.14, .34)
        elif habit == "birch":
            steps, sides, v_range = (.13, .35, .59, .80, 1.0), 8, (.34, .94)
        else:
            steps, sides, v_range = (.13, .35, .59, .80, 1.0), 8, (0., 1.)

        shoot, sections = wood.branch(trunk[row][sector], path, radius, steps, sides=sides, v_range=v_range)
        if not foliated:
            continue
        phase = (number + 1) / 127
        last_phase = phase
        populate(leaves, habit, rng, shoot, path, forward, phase, is_fork=False)
        if habit in ("birch", "acacia", "pine"):
            for j, sign in enumerate((-1, 1)):
                start = (.50, .74)[j] if habit == "pine" else (.47, .70)[j]
                fork_spread = .66 if habit == "pine" else .83
                fork_dir = unit(forward * .68 + sign * lateral * fork_spread)
                section = sections[(1, 2)[j]]
                target = shoot + path(start) + fork_dir

                def facing(face, _t=target):
                    if wood.faces[face] is None:
                        return 1e9
                    return np.linalg.norm(np.mean([wood.points[v] for v in wood.faces[face][0]], axis=0) - _t)

                face = min(section, key=facing)
                if wood.faces[face] is None:
                    continue
                fork_scale = .42 if habit == "pine" else .48 if habit == "acacia" else .46

                def fork(t, _fd=fork_dir, _r=reach * fork_scale):
                    if habit == "birch":
                        # Graceful slender weeping secondary twigs.
                        lift = .032 * t - .072 * t * t
                    elif habit == "pine":
                        lift = .045 * t + .018 * math.sin(math.pi * t)
                    else:
                        lift = .035 * t + .020 * t * t
                    return _fd * _r * t + UP * lift

                fork_vr = (.86, .98) if habit == "birch" else (.62, .97) if habit == "pine" else (0., 1.)
                fork_sides = 4 if habit == "birch" else 8
                fork_steps = (.22, .58, 1.0) if habit == "birch" else (.13, .35, .59, .80, 1.0)
                root, _ = wood.branch(face, fork, radius * .44, steps=fork_steps, sides=fork_sides, v_range=fork_vr)
                populate(leaves, habit, rng, root, fork, fork_dir, (62 + 2 * number + j) / 127, is_fork=True)

    if habit in ("spruce", "pine"):
        populate_crown_cap(leaves, habit, rng, centers[-1], last_phase)

    return finish_plant(species.height, wood, leaves)


def finish_plant(height, wood, leaves):
    """Set a common root datum and preserve tangent frames and wind pivots."""
    parts = [wood.primitive(), leaves.primitive()]
    points = np.vstack([attrs["POSITION"] for attrs, _ in parts])
    scale = height / np.ptp(points[:, 1])
    floor = points[:, 1].min()
    for attrs, _ in parts:
        for name in ("POSITION", "_WIND_PIVOT", "_LEAF_PIVOT"):
            if name in attrs:
                attrs[name] = (attrs[name] - floor * UP) * scale
    for attrs, indices in parts:
        triangles = np.asarray(indices).reshape(-1, 3)
        pts = attrs["POSITION"][triangles]
        uv = attrs["TEXCOORD_0"][triangles]
        u, v = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
        a, b = pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0]
        det = u[:, 0] * v[:, 1] - v[:, 0] * u[:, 1]
        inv = np.divide(1., det, out=np.zeros_like(det), where=np.abs(det) > 1e-12)
        tangent = (a * v[:, 1:2] - b * u[:, 1:2]) * inv[:, None]
        bitangent = (b * u[:, :1] - a * v[:, :1]) * inv[:, None]
        normals = attrs["NORMAL"]
        t_acc, b_acc = np.zeros_like(normals), np.zeros_like(normals)
        for col in triangles.T:
            np.add.at(t_acc, col, tangent)
            np.add.at(b_acc, col, bitangent)
        t_acc -= normals * np.sum(normals * t_acc, axis=1, keepdims=True)
        weak = np.linalg.norm(t_acc, axis=1) < 1e-9
        axis = np.tile([1., 0, 0], (weak.sum(), 1))
        axis[np.abs(normals[weak, 0]) > .85] = [0, 0, 1]
        t_acc[weak] = np.cross(axis, normals[weak])
        t_acc /= np.maximum(np.linalg.norm(t_acc, axis=1, keepdims=True), 1e-9)
        hand = np.where(np.sum(np.cross(normals, t_acc) * b_acc, axis=1) < 0, -1, 1)
        attrs["TANGENT"] = np.column_stack((t_acc, hand))
    return parts


def bark_maps(species):
    size = 1024
    habit = species.habit
    vy, ux = np.mgrid[:size, :size] / float(size)
    y, x = vy * TAU, ux * TAU
    phase = species.seed % 31
    rng = np.random.default_rng(species.seed)

    # Periodic horizontal coordinates keep cylindrical trunks completely seamless.
    ridge = .5 + .5 * np.sin(14 * x + 1.3 * np.sin(3 * y + .8 * np.sin(3 * x) + phase))
    crack = ridge**5
    fine_ridge = .5 + .5 * np.sin(29 * x + 1.1 * np.sin(7 * y + 1.4 * np.cos(4 * x)))
    fleck = np.sin(43 * x + 3 * np.sin(6 * y)) * np.cos(11 * y - .5 * np.sin(2 * x))
    bands = .5 + .5 * np.cos(17 * y + 1.5 * np.sin(2 * x) + .5 * np.cos(5 * x))
    grain = rng.normal(0, .022, (size, size))

    if habit == "birch":
        # Authentic silver birch: charcoal fissured base (v < 0.22), bright papery white
        # upper trunk with crisp dark charcoal horizontal lenticels (0.22..0.84),
        # and dark reddish-chocolate outer weeping twigs (v > 0.85).
        base_edge = .22 + .035 * np.sin(3 * x + 1.1) + .018 * np.sin(7 * x + 2.3)
        base_mask = 1.0 - smoothstep(base_edge - .055, base_edge + .045, vy)
        twig_mask = smoothstep(.83, .87, vy)

        # Horizontal lenticel dashes: sharp narrow bands gated by short random horizontal segments.
        lenticel = np.zeros((size, size), dtype=np.float32)
        scars = np.zeros((size, size), dtype=np.float32)
        for _ in range(260):
            cy = rng.uniform(.16, .84)
            cx = rng.uniform(0., 1.)
            half_w = rng.uniform(.018, .085)
            half_h = rng.uniform(.0016, .0048)
            dx_wrap = np.abs(((ux - cx + .5) % 1.0) - .5)
            dy_dist = np.abs(vy - cy)
            dash = np.clip(1.0 - (dx_wrap / half_w)**2 - (dy_dist / half_h)**2, 0.0, 1.0)
            lenticel = np.maximum(lenticel, dash**0.65 * rng.uniform(.55, 1.0))
        # Dark diamond knot/branch scars along the white trunk.
        for _ in range(26):
            cy = rng.uniform(.25, .80)
            cx = rng.uniform(0., 1.)
            half_w = rng.uniform(.028, .062)
            half_h = rng.uniform(.010, .022)
            dx_wrap = np.abs(((ux - cx + .5) % 1.0) - .5)
            dy_dist = np.abs(vy - cy)
            diamond = np.clip(1.0 - (dx_wrap / half_w) - (dy_dist / half_h), 0.0, 1.0)
            scars = np.maximum(scars, diamond**0.7 * rng.uniform(.65, 1.0))

        papery = np.array([214., 208., 196.])[None, None, :] * (1.0 + .045 * np.sin(24 * y + .8 * np.sin(3 * x)) + .02 * fleck + grain)[:, :, None]
        # Warm pale cinnamon inner bark peeking lightly behind occasional peeling bands.
        peel = np.clip((.5 + .5 * np.sin(11 * y + 2.1 * np.sin(2 * x)))**9 * (.5 + .5 * np.sin(5 * x)), 0.0, 1.0)
        papery = papery * (1.0 - .35 * peel[:, :, None]) + np.array([164., 124., 88.])[None, None, :] * (.35 * peel[:, :, None])
        # Dark charcoal lenticels & branch scars.
        dark_mark = np.clip(np.maximum(lenticel * .86, scars * .92), 0.0, 1.0)
        white_bark = papery * (1.0 - dark_mark[:, :, None]) + np.array([34., 31., 28.])[None, None, :] * dark_mark[:, :, None]

        # Rough dark diamond-fissured charcoal lower trunk bark.
        fissure = (ridge * .65 + fine_ridge * .35)**4
        dark_base = np.array([62., 56., 50.])[None, None, :] * (1.0 + .22 * (ridge - .5) - .55 * fissure + .06 * fleck + grain)[:, :, None]
        # Slender reddish-chocolate twigs.
        twig_col = np.array([76., 48., 38.])[None, None, :] * (1.0 + .12 * (fine_ridge - .5) + .04 * fleck + grain)[:, :, None]

        albedo = white_bark * (1.0 - base_mask[:, :, None]) + dark_base * base_mask[:, :, None]
        albedo = albedo * (1.0 - twig_mask[:, :, None]) + twig_col * twig_mask[:, :, None]
        relief = (
            (1.0 - base_mask) * (1.0 - twig_mask) * (-.26 * dark_mark + .04 * np.sin(24 * y) + .02 * fleck)
            + base_mask * (.26 * (ridge - .5) - .38 * fissure + .08 * fleck)
            + twig_mask * (.08 * (fine_ridge - .5) + .03 * fleck)
        )
        rough_g = np.clip(182 + 48 * base_mask + 34 * dark_mark - 40 * relief, 130, 248)

    elif habit == "pine":
        # Authentic Scots pine: dark deeply fissured grey-brown lower bark (v < 0.44)
        # transitioning organically to warm flaky salmon-ochre upper trunk & limbs (v >= 0.44).
        upper_edge = .44 + .05 * np.sin(2 * x + .6) + .025 * np.sin(5 * x + 1.7)
        upper_mask = smoothstep(upper_edge - .10, upper_edge + .10, vy)

        # Deep irregular blocky bark plates on lower trunk.
        plate_v = .5 + .5 * np.sin(9 * y + 1.2 * np.sin(4 * x))
        deep_crack = np.clip(crack * .85 + (1.0 - plate_v)**6 * .45, 0.0, 1.0)
        lower_col = np.array([76., 60., 50.])[None, None, :] * (1.0 + .24 * (ridge - .5) - .46 * deep_crack + .07 * fleck + grain)[:, :, None]

        # Warm flaky salmon-russet papery plates on upper trunk & crown boughs.
        flake = (.5 + .5 * np.sin(18 * x + 2.2 * np.sin(8 * y))) * (.5 + .5 * np.cos(14 * y + 1.4 * np.sin(5 * x)))
        flake_edge = np.clip(flake**4, 0.0, 1.0)
        upper_base = np.array([158., 94., 54.])[None, None, :]
        upper_col = upper_base * (1.0 + .18 * (flake - .5) - .24 * flake_edge + .05 * fleck + grain)[:, :, None]
        upper_col[:, :, 0] += 12.0 * (1.0 - flake_edge) * (.5 + .5 * np.sin(7 * y))

        albedo = lower_col * (1.0 - upper_mask[:, :, None]) + upper_col * upper_mask[:, :, None]
        relief = (
            (1.0 - upper_mask) * (.26 * (ridge - .5) - .34 * deep_crack + .08 * fleck)
            + upper_mask * (.14 * (flake - .5) - .18 * flake_edge + .05 * fleck)
        )
        rough_g = np.clip(212 - 22 * upper_mask - 58 * relief, 130, 248)

    elif habit == "fern":
        # Dark fibrous tree-fern trunk: matted peat root skirt (v < 0.28),
        # overlapping scaly diamond frond-base scars (0.28..0.82), olive-brown stipe (> 0.84).
        stipe_mask = smoothstep(.82, .86, vy)
        root_mask = 1.0 - smoothstep(.22, .32, vy)
        diamond = np.abs(np.sin(8 * x + 12 * y)) * np.abs(np.sin(8 * x - 12 * y))
        fiber = np.sin(55 * x + 2.5 * np.sin(9 * y)) * .5 + .5
        trunk_col = np.array([62., 46., 33.])[None, None, :] * (1.0 + .28 * (diamond - .45) + .12 * (fiber - .5) - .22 * root_mask + grain)[:, :, None]
        stipe_col = np.array([76., 68., 38.])[None, None, :] * (1.0 + .12 * (fiber - .5) + grain)[:, :, None]
        albedo = trunk_col * (1.0 - stipe_mask[:, :, None]) + stipe_col * stipe_mask[:, :, None]
        relief = (1.0 - stipe_mask) * (.28 * (diamond - .45) + .12 * (fiber - .5) - .16 * crack) + stipe_mask * (.08 * (fiber - .5))
        rough_g = np.clip(226 - 50 * relief, 150, 248)

    elif habit == "palm":
        # Distinct horizontal ringed palm leaf-scar bands + fine vertical fibrous strips.
        ring_scar = (.5 + .5 * np.cos(28 * y + .6 * np.sin(3 * x)))**6
        fiber = .5 + .5 * np.sin(52 * x + 1.2 * np.sin(4 * y))
        relief = -.26 * ring_scar + .08 * (fiber - .5) + .04 * fleck
        albedo = np.array(species.bark)[None, None, :] * (1.0 + relief + grain)[:, :, None]
        rough_g = np.clip(214 - 55 * relief, 135, 248)

    else:
        # Spruce, acacia, snag: deeply plated / cracked woody bark.
        scale_plate = (.5 + .5 * np.cos(19 * y + 1.8 * np.sin(4 * x))) if habit == "spruce" else 0.0
        relief = .22 * (ridge - .5) - .26 * crack + .075 * fleck + .08 * np.sin(25 * x + 5 * y) * np.cos(11 * y) - .10 * scale_plate**4
        albedo = np.array(species.bark)[None, None, :] * (1.0 + relief + grain)[:, :, None]
        rough_g = np.clip(210 - 65 * relief, 130, 248)

    dx = (np.roll(relief, -1, 1) - np.roll(relief, 1, 1)) * 2.4
    dy = (np.roll(relief, -1, 0) - np.roll(relief, 1, 0)) * 2.4
    n = np.stack((-dx, -dy, np.ones_like(dx)), axis=2)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    rough = np.stack((np.full_like(relief, 255), rough_g, np.zeros_like(relief)), axis=2)
    return [Image.fromarray(np.uint8(np.clip(layer, 0, 255))) for layer in (albedo, (n * .5 + .5) * 255, rough)]


def _draw_leaf_assets(species):
    """Build both RGBA baseColor and tangent-space normal map for a species' foliage card."""
    size = 512
    habit = species.habit
    colour = np.array(species.foliage, dtype=np.float64)
    image = Image.new("RGBA", (size, size), (*species.foliage, 0))
    height_img = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(image)
    hdraw = ImageDraw.Draw(height_img)
    rng = np.random.default_rng(species.seed + 7)

    def px(p):
        return (round(float(p[0]) * size), round(float(p[1]) * size))

    def tint(gain, warm=0.0):
        c = colour * gain
        c = np.array([c[0] * (1.0 + .12 * warm), c[1] * (1.0 + .05 * warm), c[2] * (1.0 - .10 * warm)])
        return (*np.uint8(np.clip(c, 0, 255)).tolist(), 255)

    def twig_col(gain=1.0):
        b = np.array(species.bark, dtype=np.float64) * gain
        return (*np.uint8(np.clip(b, 0, 255)).tolist(), 255)

    def blade(a, b, width, shade, warm=0.0, ridge_h=190, serrate=False):
        a, b = np.array(a, dtype=np.float64), np.array(b, dtype=np.float64)
        d = b - a
        side = unit(np.array([-d[1], d[0]])) * width
        if serrate:
            # Diamond-ovate serrated leaf silhouette (birch).
            polygon = [
                a,
                a + d * .18 - side * .72,
                a + d * .38 - side * 1.05,
                a + d * .55 - side * .88,
                a + d * .74 - side * .52,
                b,
                a + d * .72 + side * .50,
                a + d * .53 + side * .86,
                a + d * .36 + side * 1.02,
                a + d * .16 + side * .68,
            ]
        else:
            polygon = [a, a + d * .24 - side * .78, a + d * .58 - side, b,
                       a + d * .54 + side * .92, a + d * .20 + side * .70]
        pts = [px(p) for p in polygon]
        draw.polygon(pts, fill=tint(shade, warm))
        hdraw.polygon(pts, fill=max(80, ridge_h - 45))
        # Midrib + slight crown ridge for crisp micro-normal lighting.
        mid_pts = [px(a), px(a + d * .76)]
        draw.line(mid_pts, fill=tint(shade * 1.15, warm + .3), width=2)
        hdraw.line(mid_pts, fill=min(255, ridge_h + 40), width=3)
        if serrate:
            # Diagonal birch lateral veins kept cleanly inside the serrated margin.
            for u in (.26, .42, .58, .72):
                c = a + d * u
                for sgn in (-1, 1):
                    vp = [px(c), px(c + d * .13 + side * (sgn * .46 * (1 - .45 * u)))]
                    draw.line(vp, fill=tint(shade * 1.09, warm + .15), width=1)
                    hdraw.line(vp, fill=min(255, ridge_h + 18), width=1)

    def stalk(t):
        return np.array([.5 + .035 * math.sin(t * 3.1), .96 - .90 * t])

    if habit == "spruce":
        # Rich feathery multi-twig spruce bough spray: main central shoot + 4 diverging side shoots
        # packed with dense forward-angled conifer needles.
        twigs = [
            (np.array([.50, .96]), np.array([.50, .06]), 38, .125),
            (np.array([.50, .74]), np.array([.20, .34]), 24, .095),
            (np.array([.50, .70]), np.array([.80, .30]), 24, .095),
            (np.array([.50, .46]), np.array([.26, .16]), 18, .080),
            (np.array([.50, .43]), np.array([.74, .14]), 18, .080),
        ]
        for a0, b0, count, max_span in twigs:
            draw.line([px(a0), px(b0)], fill=twig_col(.85), width=5)
            hdraw.line([px(a0), px(b0)], fill=140, width=5)
            d = unit(b0 - a0)
            lat = np.array([-d[1], d[0]])
            for j in range(count):
                t = (j + .4) / count
                p = a0 + (b0 - a0) * t
                env = (.42 + .78 * math.sin(math.pi * t)**.65) * (1 - .25 * t)
                for sgn in (-1, 1):
                    # Needles angle forward at ~40° along the shoot, slightly denser & overlapping.
                    n_dir = unit(d * .72 + lat * (sgn * .68) + np.array([rng.uniform(-.08, .08), rng.uniform(-.08, .08)]))
                    n_len = max_span * env * rng.uniform(.78, 1.18)
                    shade = rng.uniform(.78, 1.16) * (.86 + .22 * t)
                    warm = .35 * t
                    blade(p, p + n_dir * n_len, .016, shade, warm=warm, ridge_h=175 + int(55 * t))
        # Terminal needle cluster at main tip.
        for ang in (-.45, -.15, .15, .45):
            tip_d = np.array([math.sin(ang), -math.cos(ang)])
            blade(np.array([.50, .09]), np.array([.50, .09]) + tip_d * .075, .015, 1.15, warm=.4, ridge_h=225)

    elif habit == "pine":
        # Authentic Scots pine tufted needle-fascicle cloud: woody russet branched twiglets
        # bursting into dense radiating sunburst rosettes of long fine twin pine needles.
        rosettes = [
            (np.array([.50, .20]), .21, 24),
            (np.array([.31, .34]), .20, 22),
            (np.array([.69, .33]), .20, 22),
            (np.array([.26, .56]), .19, 20),
            (np.array([.74, .55]), .19, 20),
            (np.array([.48, .44]), .20, 22),
            (np.array([.38, .72]), .17, 18),
            (np.array([.62, .71]), .17, 18),
        ]
        # Connect woody russet twigs to each needle rosette.
        base = np.array([.50, .95])
        hub = np.array([.50, .62])
        draw.line([px(base), px(hub)], fill=twig_col(.82), width=6)
        hdraw.line([px(base), px(hub)], fill=135, width=6)
        for center, _, _ in rosettes:
            draw.line([px(hub), px(center)], fill=twig_col(.88), width=4)
            hdraw.line([px(hub), px(center)], fill=145, width=4)
        for idx, (center, rad, needles) in enumerate(rosettes):
            base_shade = .88 + .16 * (1.0 - center[1])
            for k in range(needles):
                # Fan needles predominantly upward and outward in twin-needle fascicles.
                ang = -math.pi * .92 + (k / max(needles - 1, 1)) * math.pi * 1.84 + rng.uniform(-.09, .09)
                n_dir = np.array([math.cos(ang), math.sin(ang) - .28])
                n_dir = unit(n_dir)
                n_len = rad * rng.uniform(.72, 1.18)
                tip = np.clip(center + n_dir * n_len, .03, .97)
                shade = base_shade * rng.uniform(.78, 1.18)
                warm = .25 if center[1] < .42 else -.05
                blade(center, tip, .0165, shade, warm=warm, ridge_h=160 + int(70 * (1 - center[1])))

    elif habit == "birch":
        # Delicate slender dark-brown birch shoot carrying 13 crisp doubly-serrated diamond-ovate leaves.
        pts = [px(stalk(t)) for t in np.linspace(0, 1, 24)]
        draw.line(pts, fill=(72, 48, 36, 255), width=4, joint="curve")
        hdraw.line(pts, fill=130, width=4, joint="curve")
        # Two short side sub-twigs make the spray fuller & more natural.
        sub_twigs = [
            (stalk(.24), np.array([.22, .52])),
            (stalk(.36), np.array([.78, .44])),
        ]
        for s0, s1 in sub_twigs:
            draw.line([px(s0), px(s1)], fill=(76, 50, 38, 255), width=3)
            hdraw.line([px(s0), px(s1)], fill=125, width=3)
            d = s1 - s0
            for u in (.45, .95):
                a = s0 + d * u
                for sgn in (-1, 1):
                    ang_dir = unit(d * .7 + np.array([-d[1], d[0]]) * (sgn * .65))
                    tip = np.clip(a + ang_dir * rng.uniform(.14, .19), .04, .96)
                    blade(a, tip, .072, rng.uniform(.82, 1.14), warm=.15, ridge_h=185, serrate=True)
        for j in range(6):
            frac = (j + .45) / 6
            for sgn in (-1, 1):
                t = np.clip(frac + sgn * .05, .10, .92)
                a = stalk(t)
                span = (.15 + .18 * math.sin(math.pi * t)**.65) * rng.uniform(.86, 1.12)
                tip = np.clip(a + np.array([sgn * span, -(.07 + .09 * (1 - t))]), .04, .96)
                blade(a, tip, .082 * (.85 + .25 * math.sin(math.pi * t)),
                      rng.uniform(.82, 1.18), warm=.12 * t, ridge_h=175 + int(45 * t), serrate=True)
        blade(stalk(.84), np.array([.50, .04]), .070, 1.14, warm=.25, ridge_h=215, serrate=True)

    elif habit == "fern":
        # Gracefully tapered lanceolate bipinnate tree-fern pinna with finely cut pinnules.
        pts = [px(stalk(t)) for t in np.linspace(0, 1, 32)]
        draw.line(pts, fill=(68, 72, 34, 255), width=5, joint="curve")
        hdraw.line(pts, fill=165, width=5, joint="curve")
        n = 30
        for j in range(n):
            frac = (j + .4) / n
            for sgn in (-1, 1):
                t = np.clip(frac + sgn * .14 / n, .03, .97)
                a = stalk(t)
                # Broad near base (t=0.15..0.30), tapering cleanly to an acute fern tip.
                env = (1.0 - .90 * (t**1.15)) * (.45 + .55 * min(t / .18, 1.0))
                span = (.03 + .42 * env) * rng.uniform(.92, 1.08)
                tip = np.clip(a + np.array([sgn * span, -(.022 + .065 * (1 - t))]), .02, .98)
                shade = rng.uniform(.84, 1.16) * (.90 + .16 * t)
                blade(a, tip, .019 * (.65 + .45 * env), shade, warm=.15 * t, ridge_h=185)
                for u in (.24, .44, .64, .82):
                    c = a + (tip - a) * u
                    lobe_len = .034 * (.45 + .75 * env) * (1 - .48 * u)
                    for sway in (-1, 1):
                        lp = np.clip(c + np.array([sgn * lobe_len * .85, sway * lobe_len * .62]), .02, .98)
                        blade(c, lp, .009, shade * rng.uniform(.90, 1.08), ridge_h=170)
        blade(stalk(.88), np.array([.50, .03]), .018, 1.14, warm=.2, ridge_h=215)

    elif habit == "palm":
        # Sleek V-folded tropical palm leaflet with crisp central yellow-green midrib.
        pts = [px(stalk(t)) for t in np.linspace(0, 1, 32)]
        left_edge, right_edge = [], []
        for t in np.linspace(0, 1, 24):
            c = stalk(t)
            w = .23 * math.sin(math.pi * (t**0.72))**0.82 * (1.0 - .18 * t)
            left_edge.append(px([c[0] - w, c[1]]))
            right_edge.append(px([c[0] + w, c[1]]))
        poly = left_edge + list(reversed(right_edge))
        draw.polygon(poly, fill=tint(1.0, warm=.08))
        hdraw.polygon(poly, fill=165)
        draw.line(pts, fill=tint(1.24, warm=.45), width=4)
        hdraw.line(pts, fill=250, width=7)

    elif habit == "acacia":
        # Fine feathery compound bipinnate acacia spray with mip-resilient paired leaflets.
        pts = [px(stalk(t)) for t in np.linspace(0, 1, 24)]
        draw.line(pts, fill=twig_col(.92), width=4, joint="curve")
        hdraw.line(pts, fill=140, width=4, joint="curve")
        for j in range(11):
            frac = (j + .45) / 11
            for sgn in (-1, 1):
                t = np.clip(frac + sgn * .02, .08, .94)
                a = stalk(t)
                env = math.sin(math.pi * t)**.62
                span = (.12 + .30 * env) * rng.uniform(.88, 1.10)
                tip = np.clip(a + np.array([sgn * span, -(.04 + .06 * (1 - t))]), .03, .97)
                draw.line([px(a), px(tip)], fill=tint(.84), width=3)
                d = tip - a
                lat = unit(np.array([-d[1], d[0]]))
                for k in range(11):
                    u = (k + .5) / 11
                    c = a + d * u
                    for ls in (-1, 1):
                        lp = np.clip(c + lat * (ls * .034 * (.72 + .38 * env)) + d * .07, .02, .98)
                        blade(c, lp, .0135, rng.uniform(.84, 1.16), warm=.20, ridge_h=180)
        blade(stalk(.86), np.array([.50, .04]), .024, 1.12, warm=.25, ridge_h=205)

    else:
        # Dead conifer snag: sparse fine hanging grey-green beard-lichen wisps.
        pts = [px(stalk(t)) for t in np.linspace(0, 1, 24)]
        draw.line(pts, fill=tint(.78), width=4, joint="curve")
        hdraw.line(pts, fill=135, width=4, joint="curve")
        for j in range(10):
            frac = (j + .5) / 10
            for sgn in (-1, 1):
                t = frac + sgn * .013
                a = stalk(t)
                span = (.10 + .26 * math.sin(math.pi * t)**.7) * rng.uniform(.88, 1.10)
                tip = np.clip(a + np.array([sgn * span, -(.03 + .07 * (1 - t))]), .02, .98)
                blade(a, tip, .022, rng.uniform(.83, 1.16), ridge_h=165)
                for u in (.35, .56, .74):
                    c = a + (tip - a) * u
                    for sway in (-1, 1):
                        blade(c, np.clip(c + np.array([sgn * .045, sway * .028]), .02, .98),
                              .008, rng.uniform(.86, 1.10), ridge_h=155)
        blade(stalk(.86), stalk(1), .020, 1.10, ridge_h=185)

    # Convert softened heightfield into a bounded tangent-space normal map so foliage catches
    # subtle directional & backlit relief without noisy specular sparkles at distance.
    smooth_h = np.asarray(height_img.filter(ImageFilter.GaussianBlur(radius=1.6)), dtype=np.float32) / 255.0
    # Add gentle convex pillow across the whole card to help individual ribbons read as 3D sprays.
    vy, ux = np.mgrid[:size, :size] / float(size - 1)
    pillow = .16 * np.sin(math.pi * ux) * np.sin(math.pi * vy)
    field = smooth_h * .65 + pillow
    gy, gx = np.gradient(field)
    scale_n = 7.5 if habit in ("spruce", "pine", "fern") else 5.5
    nx = np.clip(-gx * scale_n, -.55, .55)
    ny = np.clip(-gy * scale_n, -.55, .55)
    nz = np.sqrt(np.maximum(1.0 - nx * nx - ny * ny, .25))
    norm = np.stack((nx, ny, nz), axis=2)
    norm /= np.linalg.norm(norm, axis=2, keepdims=True)
    normal_img = Image.fromarray(np.uint8(np.clip((norm * .5 + .5) * 255.0, 0, 255)))
    return image, normal_img


def leaf_map(species):
    return _draw_leaf_assets(species)[0]


def leaf_normal_map(species):
    return _draw_leaf_assets(species)[1]


def save_plant(out, name, species, *, geometry=plant, leaf_texture=leaf_map,
               leaf_normal=leaf_normal_map, recipe_files=()):
    doc = {"asset": {"version": "2.0", "generator": "Exolune seeded woody plants"},
           "scene": 0, "scenes": [{"nodes": [0, 1]}], "nodes": [], "meshes": [], "materials": [],
           "accessors": [], "bufferViews": [], "textures": [], "images": []}
    binary = bytearray()

    def view(data, target=None):
        binary.extend(b'\0' * ((-len(binary)) % 4))
        entry = {"buffer": 0, "byteOffset": len(binary), "byteLength": len(data)}
        if target:
            entry["target"] = target
        doc["bufferViews"].append(entry)
        binary.extend(data)
        return len(doc["bufferViews"]) - 1

    def attribute(values, index=False):
        values = np.asarray(values, dtype="<u4" if index else "<f4")
        width = values.shape[1] if values.ndim == 2 else 1
        entry = {"bufferView": view(values.tobytes(), 34963 if index else 34962),
                 "componentType": 5125 if index else 5126, "count": len(values),
                 "type": ("SCALAR", "VEC2", "VEC3", "VEC4")[width - 1],
                 "min": np.atleast_1d(values.min(0)).tolist(), "max": np.atleast_1d(values.max(0)).tolist()}
        doc["accessors"].append(entry)
        return len(doc["accessors"]) - 1

    for i, (attrs, indices) in enumerate(geometry(species)):
        label = ("wood", "foliage")[i]
        doc["meshes"].append({"name": label, "primitives": [{
            "attributes": {k: attribute(v) for k, v in attrs.items()},
            "indices": attribute(indices, True), "material": i}]})
        doc["nodes"].append({"name": label, "mesh": i})

    if leaf_texture is leaf_map and leaf_normal is leaf_normal_map:
        foliage_col, foliage_norm = _draw_leaf_assets(species)
        maps = [*bark_maps(species), foliage_col, foliage_norm]
    else:
        maps = [*bark_maps(species), leaf_texture(species)]
        if leaf_normal is not None:
            maps.append(leaf_normal(species))

    for bitmap in maps:
        encoded = io.BytesIO()
        bitmap.save(encoded, format="PNG", compress_level=6)
        doc["images"].append({"bufferView": view(encoded.getvalue()), "mimeType": "image/png"})
        doc["textures"].append({"source": len(doc["images"]) - 1})

    doc["materials"] = [
        {"name": "Bark", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0},
          "metallicRoughnessTexture": {"index": 2}, "metallicFactor": 0}, "normalTexture": {"index": 1}},
        {"name": "Foliage", "doubleSided": True, "alphaMode": "MASK", "alphaCutoff": .5,
         "pbrMetallicRoughness": {"baseColorTexture": {"index": 3}, "roughnessFactor": .82, "metallicFactor": 0}}]
    if len(maps) >= 5:
        doc["materials"][1]["normalTexture"] = {"index": 4}
    doc["buffers"] = [{"byteLength": len(binary)}]
    folder = out / name
    folder.mkdir(parents=True, exist_ok=False)
    asset = folder / "plant.glb"
    write_glb(asset, doc, binary)
    audit = check(asset, height=species.height)
    evidence = {"species": name, "seed": species.seed, "height_m": species.height,
                "method": "Seeded branching surface with attached botanical ribbons and locally drawn PBR maps",
                "source_rights": "Original procedural geometry and textures",
                "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "source_sha256": hashlib.sha256(asset.read_bytes()).hexdigest(), "audit": audit}
    if recipe_files:
        evidence["recipe_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in recipe_files}
    (folder / "source-report.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf8")
    print(name, evidence["source_sha256"], audit["triangles"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--species", nargs="+", choices=SPECIES, default=list(SPECIES))
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else None)
    for name in args.species:
        save_plant(args.out, name, SPECIES[name])
