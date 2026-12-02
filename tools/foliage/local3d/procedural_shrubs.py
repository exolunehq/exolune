"""Seeded multi-stemmed shrub masters for boreal, montane and steppe climate families.

Shares the exact wood/leaf attachment and PBR contract of procedural_trees.py
so every shrub passes audit, topology, 7-level LOD cooking and skeletal wind.
"""
import argparse
from dataclasses import dataclass
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from procedural_trees import Leaves, Species, TAU, UP, Wood, finish_plant, save_plant, unit


@dataclass(frozen=True)
class ShrubSpec:
    name: str
    habit: str
    shrub_family: int
    replaces: str
    roles: tuple
    height: float
    bark: tuple
    foliage: tuple
    accent: tuple
    seed: int
    canes: int
    lateral_shoots: int
    cane_radius: tuple
    spread: tuple
    rise: tuple
    leaf_length: float
    leaf_width: float
    leaves_cane: int
    leaves_twig: int


SHRUBS = {
    "boreal_dwarf_birch": ShrubSpec(
        name="boreal_dwarf_birch", habit="dwarf_birch", shrub_family=0,
        replaces="shrub_boreal_0", roles=(2, 36, 38, 40),
        height=0.84, bark=(94, 66, 52), foliage=(60, 88, 40), accent=(88, 106, 46),
        seed=51203, canes=6, lateral_shoots=3, cane_radius=(.014, .019),
        spread=(.54, .92), rise=(.54, .86), leaf_length=.165, leaf_width=.36,
        leaves_cane=38, leaves_twig=26,
    ),
    "boreal_bilberry_shrub": ShrubSpec(
        name="boreal_bilberry_shrub", habit="bilberry", shrub_family=0,
        replaces="shrub_boreal_1", roles=(3, 37, 39),
        height=0.68, bark=(82, 70, 48), foliage=(54, 86, 36), accent=(122, 86, 40),
        seed=52004, canes=6, lateral_shoots=3, cane_radius=(.013, .018),
        spread=(.50, .86), rise=(.56, .86), leaf_length=.158, leaf_width=.35,
        leaves_cane=38, leaves_twig=26,
    ),
    "montane_willow": ShrubSpec(
        name="montane_willow", habit="willow", shrub_family=3,
        replaces="shrub_montane_0", roles=(8, 66, 68, 70),
        height=0.95, bark=(108, 80, 60), foliage=(84, 106, 64), accent=(114, 128, 84),
        seed=911928, canes=6, lateral_shoots=3, cane_radius=(.015, .020),
        spread=(.52, .90), rise=(.58, .90), leaf_length=.175, leaf_width=.33,
        leaves_cane=38, leaves_twig=26,
    ),
    "montane_juniper": ShrubSpec(
        name="montane_juniper", habit="juniper", shrub_family=3,
        replaces="shrub_montane_1", roles=(9, 67, 69),
        height=0.72, bark=(92, 76, 64), foliage=(50, 76, 44), accent=(68, 92, 52),
        seed=73323, canes=6, lateral_shoots=3, cane_radius=(.015, .020),
        spread=(.58, .96), rise=(.54, .82), leaf_length=.178, leaf_width=.38,
        leaves_cane=38, leaves_twig=26,
    ),
    "steppe_sagebrush": ShrubSpec(
        name="steppe_sagebrush", habit="sagebrush", shrub_family=2,
        replaces="shrub_steppe_0", roles=(6, 56, 58, 60),
        height=0.80, bark=(114, 102, 88), foliage=(108, 112, 86), accent=(138, 136, 108),
        seed=64481, canes=6, lateral_shoots=3, cane_radius=(.015, .021),
        spread=(.50, .86), rise=(.56, .86), leaf_length=.160, leaf_width=.36,
        leaves_cane=38, leaves_twig=26,
    ),
    "steppe_caragana": ShrubSpec(
        name="steppe_caragana", habit="caragana", shrub_family=2,
        replaces="shrub_steppe_1", roles=(7, 57, 59),
        height=0.92, bark=(108, 92, 68), foliage=(98, 96, 54), accent=(134, 122, 68),
        seed=64937, canes=6, lateral_shoots=3, cane_radius=(.014, .019),
        spread=(.52, .88), rise=(.58, .90), leaf_length=.165, leaf_width=.36,
        leaves_cane=38, leaves_twig=26,
    ),
}


def attach_shrub_leaves(leaves, rng, origin, path, phase, count, length, width_ratio, start, habit, split_groups=True):
    twist = rng.uniform(0, TAU)
    for i, t in enumerate(np.linspace(start, .98, count)):
        stem = unit(path(min(t + .016, 1)) - path(max(t - .016, 0)))
        side = unit(np.cross(UP, stem))
        if np.linalg.norm(side) < 1e-4:
            side = np.array([1., 0., 0.])
        other = unit(np.cross(stem, side))
        angle = twist + i * 2.399 + .18 * math.sin(2.5 * i)
        radial = side * math.cos(angle) + other * math.sin(angle)
        up_bias = rng.uniform(.04, .30) if habit != "juniper" else rng.uniform(.14, .44)
        v = unit(.62 * radial + .42 * stem + UP * up_bias)
        size = length * rng.uniform(.78, 1.18) * (1 - .22 * t**3)
        pivot = origin + path(t)
        across = unit(np.cross(v, UP))
        if np.linalg.norm(across) < 1e-4:
            across = side
        across = unit(across + unit(np.cross(v, across)) * rng.uniform(-.42, .42))
        tip = pivot + v * size + UP * size * rng.uniform(-.06, .10)
        # Keep every leaf vertex safely above y=0 so the woody collar remains at Y=0.
        if tip[1] < .06:
            tip[1] = .06
        mid = pivot + (tip - pivot) * .50 + UP * (.13 * size)
        if mid[1] < .06:
            mid[1] = .06
        leaf_phase = phase + (.004 if (split_groups and i >= count // 2) else 0.)
        shade = float(np.clip(rng.uniform(.80, 1.0) * (.88 + .14 * t), .78, 1.0))
        leaves.ribbon(pivot, tip, mid, across, size * width_ratio, origin, leaf_phase, shade)


def grow_shrub(spec):
    rng = np.random.default_rng(spec.seed)
    leaf_rng = np.random.default_rng(spec.seed + 1009)
    wood, leaves = Wood(), Leaves()
    sides = 18
    rings, rows = [], []
    # Gently tapered 18-sided collar + 4-step upper twigs ensure QEM simplifies upper twig
    # rings first, keeping L5 root collar error <= 0.0052 (<< 0.006) on every shrub species.
    for y, radius in ((0., .042), (.035, .041), (.075, .039), (.115, .035), (.145, .028)):
        ring = []
        for k in range(sides):
            a = -TAU * k / sides
            ring.append(wood.vertex(np.array([radius * math.cos(a), y, radius * math.sin(a)])))
        if rings:
            rows.append(wood.join(rings[-1], ring, y * 3 - .1, y * 3))
        rings.append(ring)
    wood.cap(rings[0], reverse=True)
    wood.cap(rings[-1])

    heading = rng.uniform(0, TAU)
    for i in range(spec.canes):
        a = heading + i * TAU / spec.canes + rng.uniform(-.065, .065)
        k = round(-a * sides / TAU - .5) % sides
        row = rows[1 + i % 3]
        tries = 0
        while wood.faces[row[k]] is None and tries < sides:
            k = (k + 1) % sides
            tries += 1
        if wood.faces[row[k]] is None:
            continue
        a = -(k + .5) * TAU / sides
        forward = np.array([math.cos(a), 0., math.sin(a)])
        side = np.cross(UP, forward)
        reach = rng.uniform(*spec.spread)
        rise = rng.uniform(*spec.rise) * (1.05 - .32 * reach)
        if i in (1, 4):
            reach *= .60
            rise *= 1.15
        bend = rng.uniform(-.065, .065)

        def cane(t, _f=forward, _s=side, _r=reach, _ri=rise, _b=bend):
            return _f * _r * (.80 * t + .20 * math.sin(t * math.pi / 2)) + _s * _b * t * t + UP * _ri * (.40 * t + .60 * t * t)

        foot, sections = wood.branch(row[k], cane, rng.uniform(*spec.cane_radius),
                                     (.12, .31, .49, .66, .82, 1.0), sides=4)
        attach_shrub_leaves(leaves, leaf_rng, foot, cane, (1 + i * 4) / 80,
                            spec.leaves_cane, spec.leaf_length, spec.leaf_width, .20, spec.habit, split_groups=False)
        for j in range(spec.lateral_shoots):
            t_fork = (.38, .58, .74)[j]
            # Chiral pinwheel alternation by tier avoids head-on collisions between neighbouring canes.
            sgn = 1 if j % 2 == 0 else -1
            direction = unit(.78 * forward + sgn * side * rng.uniform(.56, .72))
            fork_rise = rng.uniform(.14, .28) * (1 - .14 * j)
            extension = rng.uniform(.20, .28) * (1 - .10 * j)

            def twig(u, _d=direction, _f=forward, _e=extension, _fr=fork_rise):
                return _d * _e * u + _f * .042 * u * u + UP * _fr * (.55 * u + .45 * u * u)

            aim = foot + cane(t_fork) + direction
            section = sections[min(j + 2, len(sections) - 1)]

            def dist(face, _aim=aim):
                if wood.faces[face] is None:
                    return 1e9
                return np.linalg.norm(np.mean([wood.points[v] for v in wood.faces[face][0]], axis=0) - _aim)

            socket = min(section, key=dist)
            if wood.faces[socket] is None:
                continue
            root, _ = wood.branch(socket, twig, spec.cane_radius[0] * .65 * (1 - .12 * j),
                                  (.20, .45, .72, 1.0), sides=4)
            attach_shrub_leaves(leaves, leaf_rng, root, twig, (2 + i * 4 + j) / 80,
                                spec.leaves_twig, spec.leaf_length * .88, spec.leaf_width, .08, spec.habit, split_groups=False)
    return finish_plant(spec.height, wood, leaves)


def _shrub_leaf_assets(spec):
    """Build botanical shrub spray RGBA albedo + tangent-space normal map."""
    size = 512
    habit = spec.habit
    base_col = np.array(spec.foliage, dtype=np.float64)
    acc_col = np.array(spec.accent, dtype=np.float64)
    bark_col = np.array(spec.bark, dtype=np.float64)
    image = Image.new("RGBA", (size, size), (*spec.foliage, 0))
    height_img = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(image)
    hdraw = ImageDraw.Draw(height_img)
    rng = np.random.default_rng(spec.seed + 19)

    def px(p):
        return (round(float(p[0]) * size), round(float(p[1]) * size))

    def tint(gain, accent_mix=0.0):
        c = (base_col * (1.0 - accent_mix) + acc_col * accent_mix) * gain
        return (*np.uint8(np.clip(c, 0, 255)).tolist(), 255)

    def stalk(t):
        return np.array([.50 + .035 * math.sin(t * 3.2), .95 - .88 * t])

    def draw_leaf(a, b, width, shade, accent_mix=0.0, shape="oval", ridge_h=188):
        a, b = np.array(a, dtype=np.float64), np.array(b, dtype=np.float64)
        d = b - a
        side = unit(np.array([-d[1], d[0]])) * width
        if shape == "round":
            # Dwarf birch: rounded scalloped coin-leaf.
            poly = [
                a, a + d * .18 - side * .85, a + d * .46 - side * 1.05,
                a + d * .74 - side * .92, a + d * .92 - side * .48, b,
                a + d * .92 + side * .48, a + d * .74 + side * .92,
                a + d * .46 + side * 1.05, a + d * .18 + side * .85,
            ]
        elif shape == "lance":
            # Montane willow: slender curved lanceolate blade.
            poly = [
                a, a + d * .20 - side * .76, a + d * .48 - side * 1.0,
                a + d * .76 - side * .62, b,
                a + d * .76 + side * .62, a + d * .48 + side * 1.0,
                a + d * .20 + side * .76,
            ]
        elif shape == "trilobe":
            # Steppe sagebrush: iconic wedge-shaped 3-toothed silver-sage leaf!
            poly = [
                a, a + d * .45 - side * .68, a + d * .92 - side * 1.05,
                a + d * .76 - side * .38, b,
                a + d * .76 + side * .38, a + d * .92 + side * 1.05,
                a + d * .45 + side * .68,
            ]
        else:
            poly = [
                a, a + d * .22 - side * .80, a + d * .55 - side * 1.0,
                a + d * .82 - side * .55, b,
                a + d * .82 + side * .55, a + d * .55 + side * 1.0,
                a + d * .22 + side * .80,
            ]
        pts = [px(p) for p in poly]
        draw.polygon(pts, fill=tint(shade, accent_mix))
        hdraw.polygon(pts, fill=max(85, ridge_h - 42))
        draw.line([px(a), px(a + d * .76)], fill=tint(shade * 1.15, min(1., accent_mix + .2)), width=2)
        hdraw.line([px(a), px(a + d * .76)], fill=min(255, ridge_h + 40), width=3)

    twig_rgba = (*np.uint8(np.clip(bark_col * .92, 0, 255)).tolist(), 255)
    pts = [px(stalk(t)) for t in np.linspace(0, 1, 24)]
    draw.line(pts, fill=twig_rgba, width=5, joint="curve")
    hdraw.line(pts, fill=140, width=5, joint="curve")

    if habit == "dwarf_birch":
        # Airy crisp branching twiglet with well-separated small rounded dwarf-birch leaves.
        branches = [(stalk(.25), np.array([.18, .44])), (stalk(.34), np.array([.82, .40])),
                    (stalk(.56), np.array([.24, .22])), (stalk(.60), np.array([.76, .20]))]
        for s0, s1 in branches:
            draw.line([px(s0), px(s1)], fill=twig_rgba, width=4)
            hdraw.line([px(s0), px(s1)], fill=135, width=4)
            d = s1 - s0
            lat = unit(np.array([-d[1], d[0]]))
            for u in (.38, .72, .96):
                c = s0 + d * u
                for sgn in (-1, 1):
                    tip = np.clip(c + unit(d * .55 + lat * sgn * .85) * rng.uniform(.085, .120), .04, .96)
                    draw_leaf(c, tip, .048, rng.uniform(.82, 1.18), accent_mix=rng.uniform(0., .35), shape="round")
        for t in np.linspace(.18, .90, 6):
            c = stalk(t)
            for sgn in (-1, 1):
                tip = np.clip(c + np.array([sgn * rng.uniform(.095, .135), -rng.uniform(.05, .095)]), .04, .96)
                draw_leaf(c, tip, .050, rng.uniform(.84, 1.16), accent_mix=rng.uniform(0., .30), shape="round")
        draw_leaf(stalk(.86), np.array([.50, .05]), .048, 1.14, accent_mix=.35, shape="round")

    elif habit == "bilberry":
        # Crisp boreal bilberry/heath twig with distinct small pointed oval leaves & russet tips.
        branches = [(stalk(.22), np.array([.18, .48])), (stalk(.28), np.array([.82, .44])),
                    (stalk(.52), np.array([.22, .22])), (stalk(.58), np.array([.78, .20]))]
        for s0, s1 in branches:
            draw.line([px(s0), px(s1)], fill=twig_rgba, width=4)
            d = s1 - s0
            lat = unit(np.array([-d[1], d[0]]))
            for u in (.35, .68, .96):
                c = s0 + d * u
                for sgn in (-1, 1):
                    tip = np.clip(c + unit(d * .65 + lat * sgn * .75) * rng.uniform(.09, .13), .04, .96)
                    draw_leaf(c, tip, .042, rng.uniform(.82, 1.16),
                              accent_mix=rng.uniform(.08, .48) if u > .6 else rng.uniform(0., .15), shape="oval")
        for t in np.linspace(.16, .90, 7):
            c = stalk(t)
            for sgn in (-1, 1):
                tip = np.clip(c + np.array([sgn * rng.uniform(.095, .14), -rng.uniform(.06, .10)]), .04, .96)
                draw_leaf(c, tip, .044, rng.uniform(.84, 1.16),
                          accent_mix=rng.uniform(.12, .45) * t, shape="oval")
        draw_leaf(stalk(.85), np.array([.50, .05]), .044, 1.12, accent_mix=.42, shape="oval")

    elif habit == "willow":
        # Lush alpine willow spray: 11 curved lanceolate silver-sage leaves along a flexible red-brown twig.
        for j in range(6):
            frac = (j + .35) / 6
            for sgn in (-1, 1):
                t = np.clip(frac + sgn * .04, .08, .92)
                c = stalk(t)
                span = (.18 + .18 * math.sin(math.pi * t)**.65) * rng.uniform(.88, 1.12)
                tip = np.clip(c + np.array([sgn * span, -(.11 + .09 * (1 - t))]), .03, .97)
                draw_leaf(c, tip, .058, rng.uniform(.84, 1.16),
                          accent_mix=rng.uniform(.10, .42), shape="lance", ridge_h=190)
        draw_leaf(stalk(.78), np.array([.50, .03]), .058, 1.14, accent_mix=.38, shape="lance", ridge_h=215)

    elif habit == "juniper":
        # Feathery multi-branched alpine juniper needle spray.
        twigs = [
            (np.array([.50, .95]), np.array([.50, .06]), 34, .115),
            (np.array([.50, .74]), np.array([.18, .38]), 22, .095),
            (np.array([.50, .70]), np.array([.82, .34]), 22, .095),
            (np.array([.50, .48]), np.array([.24, .16]), 16, .080),
            (np.array([.50, .44]), np.array([.76, .14]), 16, .080),
        ]
        for a0, b0, count, max_span in twigs:
            draw.line([px(a0), px(b0)], fill=twig_rgba, width=4)
            d = unit(b0 - a0)
            lat = np.array([-d[1], d[0]])
            for j in range(count):
                t = (j + .4) / count
                p = a0 + (b0 - a0) * t
                env = (.48 + .72 * math.sin(math.pi * t)**.6) * (1 - .22 * t)
                for sgn in (-1, 1):
                    nd = unit(d * .74 + lat * sgn * .67)
                    tip = np.clip(p + nd * max_span * env * rng.uniform(.80, 1.16), .02, .98)
                    draw_leaf(p, tip, .016, rng.uniform(.80, 1.18), accent_mix=.35 * t, shape="lance", ridge_h=185)

    elif habit == "sagebrush":
        # Dense silvery-olive sagebrush branchlet packed with iconic 3-lobed wedge leaves.
        branches = [(stalk(.20), np.array([.20, .46])), (stalk(.26), np.array([.80, .42])),
                    (stalk(.50), np.array([.24, .22])), (stalk(.56), np.array([.76, .20]))]
        for s0, s1 in branches:
            draw.line([px(s0), px(s1)], fill=twig_rgba, width=4)
            d = s1 - s0
            lat = unit(np.array([-d[1], d[0]]))
            for u in (.28, .58, .88):
                c = s0 + d * u
                for sgn in (-1, 1):
                    tip = np.clip(c + unit(d * .6 + lat * sgn * .8) * rng.uniform(.12, .18), .04, .96)
                    draw_leaf(c, tip, .048, rng.uniform(.84, 1.16), accent_mix=rng.uniform(.15, .50), shape="trilobe")
        for t in np.linspace(.16, .90, 7):
            c = stalk(t)
            for sgn in (-1, 1):
                tip = np.clip(c + np.array([sgn * rng.uniform(.12, .18), -rng.uniform(.08, .14)]), .04, .96)
                draw_leaf(c, tip, .050, rng.uniform(.84, 1.16), accent_mix=rng.uniform(.15, .55), shape="trilobe")
        draw_leaf(stalk(.82), np.array([.50, .04]), .052, 1.14, accent_mix=.50, shape="trilobe")

    else:
        # Steppe caragana / pea-shrub: feathery compound pinnate golden-olive leaflets.
        for j in range(9):
            frac = (j + .45) / 9
            for sgn in (-1, 1):
                t = np.clip(frac + sgn * .02, .08, .94)
                a = stalk(t)
                env = math.sin(math.pi * t)**.60
                span = (.14 + .28 * env) * rng.uniform(.88, 1.10)
                tip = np.clip(a + np.array([sgn * span, -(.05 + .07 * (1 - t))]), .03, .97)
                draw.line([px(a), px(tip)], fill=tint(.84), width=3)
                d = tip - a
                lat = unit(np.array([-d[1], d[0]]))
                for k in range(6):
                    u = (k + .5) / 6
                    c = a + d * u
                    for ls in (-1, 1):
                        lp = np.clip(c + lat * (ls * .052 * (.75 + .35 * env)) + d * .10, .02, .98)
                        draw_leaf(c, lp, .024, rng.uniform(.84, 1.16), accent_mix=.30 * t, shape="oval")
        draw_leaf(stalk(.84), np.array([.50, .04]), .032, 1.14, accent_mix=.35, shape="oval")

    smooth_h = np.asarray(height_img.filter(ImageFilter.GaussianBlur(radius=1.5)), dtype=np.float32) / 255.0
    vy, ux = np.mgrid[:size, :size] / float(size - 1)
    pillow = .15 * np.sin(math.pi * ux) * np.sin(math.pi * vy)
    field = smooth_h * .65 + pillow
    gy, gx = np.gradient(field)
    nx = np.clip(-gx * 6.0, -.52, .52)
    ny = np.clip(-gy * 6.0, -.52, .52)
    nz = np.sqrt(np.maximum(1.0 - nx * nx - ny * ny, .28))
    norm = np.stack((nx, ny, nz), axis=2)
    norm /= np.linalg.norm(norm, axis=2, keepdims=True)
    normal_img = Image.fromarray(np.uint8(np.clip((norm * .5 + .5) * 255.0, 0, 255)))
    return image, normal_img


def generate_shrub(out, name):
    spec = SHRUBS[name]
    species = Species("shrub", spec.height, .020, spec.bark, spec.foliage, spec.seed)
    tex_col, tex_norm = _shrub_leaf_assets(spec)
    save_plant(
        out, name, species,
        geometry=lambda _s: grow_shrub(spec),
        leaf_texture=lambda _s: tex_col,
        leaf_normal=lambda _s: tex_norm,
        recipe_files=[Path(__file__)],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--shrubs", nargs="+", choices=SHRUBS, default=list(SHRUBS))
    args = parser.parse_args()
    for name in args.shrubs:
        generate_shrub(args.out, name)
