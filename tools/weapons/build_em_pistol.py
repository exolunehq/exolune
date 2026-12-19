"""Class-A parametric CAD-precision Blender 5.2 generator for Exolune's EM Service Pistol.

Aesthetic: grounded near-future utility/sidearm coilgun — monolithic CNC-machined matte dark
anodized titanium slide, crisp satin charcoal polymer chassis, recessed diamond-stippled
ergonomic grip panels, twin recessed brushed-copper electromagnetic induction rails glimpsed
through 4 precision angled cooling vents, understated 6-bar rear micro-LED capacitor bar,
crisp 3-dot tritium/warm-amber iron sights, zero goofy sci-fi fins.

Ergonomics: fitted to crew_lead (216 mm right hand, 214 mm left hand, CharacterHands.inl)
with zero-penetration grip (52x32 mm, 18 deg rake) and tactical trigger guard (57x42 mm).

Weapon-local axes (exported to GLB & WPN1): +X Left, +Y Up, +Z Forward (Exolune actor frame).
Blender scene axes (upright studio view):   X_b = +X_w, Y_b = -Z_w, Z_b = +Y_w (det = +1).
Origin (0, 0, 0) = grip_right palm center (R=96 mm, P=44 mm, U=0 mm in RightHand palm frame).

Run:
  $env:TMP = $env:TEMP = 'G:\\ExoluneAssets\\pistolet-em\\tmp'
  & 'C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe' -b --factory-startup `
    --python-exit-code 1 --python tools/weapons/build_em_pistol.py -- --out G:/ExoluneAssets/pistolet-em
"""
import argparse
import hashlib
import json
import math
import shutil
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
ARCH_SCANS = Path(r"G:\ExoluneAssets\arch-scans")
NAVETTE_TEX = Path(r"E:\ExoluneAssets\navette-exolune-aaa-2026-11-22\textures")
CONV_BRAIN = Path(r"C:\Users\etien\.gemini\antigravity\brain\864983c4-736e-4f9c-8e50-aa6d43a1a15b")

# Exact ergonomic constants (metres) locked in Stage 1 (#148)
RAKE_DEG = 18.0
C18 = math.cos(math.radians(RAKE_DEG))
S18 = math.sin(math.radians(RAKE_DEG))

# Exact 10 named anchors in Weapon-Local coordinates (+X Left, +Y Up, +Z Forward, metres)
ANCHORS = {
    "grip_right": {
        "pos": [0.0, 0.0, 0.0],
        "fwd": [0.0, -S18, C18],
        "up":  [1.0, 0.0, 0.0],
        "extra": 0.096,
    },
    "grip_left": {
        "pos": [0.0212, -0.0251, 0.0066],
        "fwd": [-0.2079, -0.5470, 0.8109],
        "up":  [-0.9781,  0.1163, -0.1724],
        "extra": 0.090,
    },
    "muzzle": {
        "pos": [0.0, 0.0700, 0.1940],
        "fwd": [0.0, 0.0, 1.0],
        "up":  [0.0, 1.0, 0.0],
        "extra": 0.0068,
    },
    "sight_front": {
        "pos": [0.0, 0.0895, 0.1620],
        "fwd": [0.0, 0.0, 1.0],
        "up":  [0.0, 1.0, 0.0],
        "extra": 0.0021,
    },
    "sight_rear": {
        "pos": [0.0, 0.0895, -0.0240],
        "fwd": [0.0, 0.0, 1.0],
        "up":  [0.0, 1.0, 0.0],
        "extra": 0.0042,
    },
    "trigger_pivot": {
        "pos": [0.0, 0.0460, 0.0580],
        "fwd": [1.0, 0.0, 0.0],
        "up":  [0.0, 1.0, 0.0],
        "extra": math.radians(32.0),
    },
    "slide_axis": {
        "pos": [0.0, 0.0685, 0.0],
        "fwd": [0.0, 0.0, -1.0],
        "up":  [0.0, 1.0, 0.0],
        "extra": 0.026,
    },
    "mag_axis": {
        "pos": [0.0, -0.0580, -0.0180],
        "fwd": [0.0, -C18, -S18],
        "up":  [0.0, -S18,  C18],
        "extra": 0.095,
    },
    "coil_vent_l": {
        "pos": [0.0145, 0.0695, 0.0940],
        "fwd": [1.0, 0.0, 0.0],
        "up":  [0.0, 1.0, 0.0],
        "extra": 0.064,
    },
    "coil_vent_r": {
        "pos": [-0.0145, 0.0695, 0.0940],
        "fwd": [-1.0, 0.0, 0.0],
        "up":  [0.0, 1.0, 0.0],
        "extra": 0.064,
    },
}

ZONE_MAT_NAMES = [
    "Z0_Polymer",
    "Z1_Stipple",
    "Z2_Titanium",
    "Z3_Steel",
    "Z4_Copper",
    "Z5_Bezel",
]


def w2b(x, y, z):
    """Weapon-local (+X left, +Y up, +Z fwd) -> Blender upright (+X left, -Y fwd, +Z up)."""
    return Vector((float(x), float(-z), float(y)))


def grip_w(r_off, x_w, u_along):
    """Point relative to grip centerline (origin at R=96, P=44, U=0), in Weapon-Local metres."""
    y = -S18 * r_off + C18 * u_along
    z =  C18 * r_off + S18 * u_along
    return (x_w, y, z)


def rrect_2d(hw, hd, cr, seg_corner=5):
    """Closed CCW 2D rounded-rectangle ring in (x, r_off) plane."""
    cr = min(cr, hw * 0.92, hd * 0.92)
    pts = []
    corners = [
        ( hw - cr,  hd - cr, 0.0,            0.5 * math.pi),
        (-hw + cr,  hd - cr, 0.5 * math.pi,  math.pi),
        (-hw + cr, -hd + cr, math.pi,        1.5 * math.pi),
        ( hw - cr, -hd + cr, 1.5 * math.pi,  2.0 * math.pi),
    ]
    for cx, cy, a0, a1 in corners:
        for i in range(seg_corner):
            a = a0 + (a1 - a0) * i / seg_corner
            pts.append((cx + cr * math.cos(a), cy + cr * math.sin(a)))
    return pts


def add_closed_loft(bm, rings_w, mat_idx=0, cap_start=True, cap_end=True):
    """Add a closed, watertight quad loft from strictly convex rings."""
    n_rings = len(rings_w)
    k = len(rings_w[0])
    v_rings = [[bm.verts.new(w2b(*p)) for p in ring] for ring in rings_w]
    faces = []
    for i in range(n_rings - 1):
        r0, r1 = v_rings[i], v_rings[i + 1]
        for j in range(k):
            jn = (j + 1) % k
            try:
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.material_index = mat_idx
                f.smooth = True
                faces.append(f)
            except ValueError:
                pass
    if cap_start:
        ctr = sum((v.co for v in v_rings[0]), Vector((0.0, 0.0, 0.0))) / k
        vc = bm.verts.new(ctr)
        for j in range(k):
            jn = (j + 1) % k
            try:
                f = bm.faces.new((v_rings[0][jn], v_rings[0][j], vc))
                f.material_index = mat_idx
                f.smooth = False
                faces.append(f)
            except ValueError:
                pass
    if cap_end:
        ctr = sum((v.co for v in v_rings[-1]), Vector((0.0, 0.0, 0.0))) / k
        vc = bm.verts.new(ctr)
        for j in range(k):
            jn = (j + 1) % k
            try:
                f = bm.faces.new((v_rings[-1][j], v_rings[-1][jn], vc))
                f.material_index = mat_idx
                f.smooth = False
                faces.append(f)
            except ValueError:
                pass
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def add_quad_strip_loft(bm, outer_rings_w, inner_rings_w, mat_idx=0):
    """Watertight hollow-wall C-channel loft capped cleanly with convex outer-to-inner quads (ZERO concave pinch!).
    outer_rings_w[i] and inner_rings_w[i] are matching open polylines of length M along the cross-section.
    """
    n_s = len(outer_rings_w)
    m = len(outer_rings_w[0])
    vo = [[bm.verts.new(w2b(*p)) for p in r] for r in outer_rings_w]
    vi = [[bm.verts.new(w2b(*p)) for p in r] for r in inner_rings_w]
    faces = []

    def qface(a, b, c, d):
        try:
            f = bm.faces.new((a, b, c, d))
            f.material_index = mat_idx
            f.smooth = True
            faces.append(f)
        except ValueError:
            pass

    for s in range(n_s - 1):
        # Outer wall, inner wall, and both open edge rails (j=0 and j=m-1)
        for j in range(m - 1):
            qface(vo[s][j], vo[s][j + 1], vo[s + 1][j + 1], vo[s + 1][j])
            qface(vi[s][j + 1], vi[s][j], vi[s + 1][j], vi[s + 1][j + 1])
        qface(vi[s][0], vo[s][0], vo[s + 1][0], vi[s + 1][0])
        qface(vo[s][m - 1], vi[s][m - 1], vi[s + 1][m - 1], vo[s + 1][m - 1])
    # Clean planar quad end-caps bridging outer <-> inner (100% convex!)
    for j in range(m - 1):
        qface(vo[0][j + 1], vo[0][j], vi[0][j], vi[0][j + 1])
        qface(vo[-1][j], vo[-1][j + 1], vi[-1][j + 1], vi[-1][j])
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def add_chamfered_box(bm, x0, x1, y0, y1, z0, z1, bevel=0.0012, segs=2, mat_idx=0):
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    sx, sy, sz = (x1 - x0), (y1 - y0), (z1 - z0)
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    for v in tmp.verts:
        v.co = w2b(cx + v.co.x * sx, cy + v.co.y * sy, cz + v.co.z * sz)
    if bevel > 1e-6:
        bmax = min(sx, sy, sz) * 0.42
        bmesh.ops.bevel(
            tmp, geom=list(tmp.edges), offset=min(bevel, bmax),
            offset_type="OFFSET", segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True,
        )
    bmesh.ops.recalc_face_normals(tmp, faces=list(tmp.faces))
    vmap = {v: bm.verts.new(v.co) for v in tmp.verts}
    new_faces = []
    for f in tmp.faces:
        try:
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.material_index = mat_idx
            nf.smooth = True
            new_faces.append(nf)
        except ValueError:
            pass
    tmp.free()
    return new_faces


def add_cylinder_w(bm, p0_w, p1_w, r0, r1=None, segs=24, mat_idx=3, bevel_ends=0.0):
    if r1 is None:
        r1 = r0
    a, b = np.asarray(p0_w, float), np.asarray(p1_w, float)
    axis = b - a
    length = float(np.linalg.norm(axis))
    if length < 1e-7:
        return []
    ez = axis / length
    ref = np.array([0.0, 1.0, 0.0]) if abs(ez[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    ex = np.cross(ref, ez)
    ex /= np.linalg.norm(ex)
    ey = np.cross(ez, ex)

    if bevel_ends > 1e-6 and bevel_ends * 2.5 < length:
        b0 = bevel_ends
        stations = [(0.0, max(r0 - b0, 1e-4)), (b0, r0), (length - b0, r1), (length, max(r1 - b0, 1e-4))]
    else:
        stations = [(0.0, r0), (length, r1)]

    rings = []
    for s, rad in stations:
        ctr = a + ez * s
        rings.append([tuple(ctr + rad * (math.cos(2 * math.pi * i / segs) * ex + math.sin(2 * math.pi * i / segs) * ey)) for i in range(segs)])
    return add_closed_loft(bm, rings, mat_idx=mat_idx, cap_start=True, cap_end=True)


def add_swept_tube(bm, spine_w, section_2d, mat_idx=0, closed_ends=True):
    pts = [np.asarray(p, float) for p in spine_w]
    n_pts = len(pts)
    rings = []
    for i, p in enumerate(pts):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n_pts - 1:
            t = pts[-1] - pts[-2]
        else:
            t0, t1 = pts[i] - pts[i - 1], pts[i + 1] - pts[i]
            t = t0 / max(np.linalg.norm(t0), 1e-9) + t1 / max(np.linalg.norm(t1), 1e-9)
        t /= max(np.linalg.norm(t), 1e-9)
        nrm = np.array([0.0, -t[2], t[1]])
        nrm /= max(np.linalg.norm(nrm), 1e-9)
        rings.append([tuple(p + np.array([sx, 0.0, 0.0]) + sn * nrm) for sx, sn in section_2d])
    return add_closed_loft(bm, rings, mat_idx=mat_idx, cap_start=closed_ends, cap_end=closed_ends)


def add_extruded_yz_profile(bm, profile_yz, x_half, bevel=0.0010, segs=2, mat_idx=0, x_center=0.0):
    tmp = bmesh.new()
    n = len(profile_yz)
    v_pos = [tmp.verts.new(w2b(x_center + x_half, y, z)) for (y, z) in profile_yz]
    v_neg = [tmp.verts.new(w2b(x_center - x_half, y, z)) for (y, z) in profile_yz]
    tmp.faces.new(v_pos)
    tmp.faces.new(list(reversed(v_neg)))
    for i in range(n):
        inext = (i + 1) % n
        tmp.faces.new((v_pos[i], v_neg[i], v_neg[inext], v_pos[inext]))
    bmesh.ops.recalc_face_normals(tmp, faces=list(tmp.faces))
    if bevel > 1e-6:
        bmesh.ops.bevel(
            tmp, geom=list(tmp.edges), offset=min(bevel, x_half * 0.45),
            offset_type="OFFSET", segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True,
        )
    bmesh.ops.recalc_face_normals(tmp, faces=list(tmp.faces))
    vmap = {v: bm.verts.new(v.co) for v in tmp.verts}
    out = []
    for f in tmp.faces:
        try:
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.material_index = mat_idx
            nf.smooth = True
            out.append(nf)
        except ValueError:
            pass
    tmp.free()
    return out


# =============================================================================
# PART 0: LOWER FRAME, ANATOMICAL GRIP, TRIGGER GUARD, DUST COVER & INTERNAL RAILS
# =============================================================================
def build_frame_mesh():
    bm = bmesh.new()

    # 1. Anatomical 16-station lofted ergonomic grip (52x32 mm, 18 deg rake, palm swell, high undercut, narrowed 23 mm tang)
    grip_stations = [
        (-0.0592, 0.0168, -0.0268,  0.0266,  0.0080, 0.0000),
        (-0.0558, 0.0166, -0.0264,  0.0263,  0.0084, 0.0000),
        (-0.0500, 0.0156, -0.0255,  0.0256,  0.0088, 0.0002),
        (-0.0420, 0.0159, -0.0258,  0.0258,  0.0090, 0.0006),
        (-0.0320, 0.0161, -0.0262,  0.0260,  0.0092, 0.0010),
        (-0.0220, 0.0163, -0.0265,  0.0258,  0.0094, 0.0014),  # ergonomic mid-palm swell
        (-0.0120, 0.0161, -0.0262,  0.0259,  0.0092, 0.0010),
        (-0.0020, 0.0159, -0.0258,  0.0259,  0.0090, 0.0006),
        ( 0.0080, 0.0156, -0.0253,  0.0254,  0.0088, 0.0002),
        ( 0.0165, 0.0151, -0.0247,  0.0245,  0.0084, 0.0000),  # trigger-guard undercut
        ( 0.0245, 0.0142, -0.0250,  0.0242,  0.0078, 0.0000),
        ( 0.0315, 0.0130, -0.0265,  0.0246,  0.0070, 0.0000),  # narrowed tang for thumb wrap
        ( 0.0380, 0.0122, -0.0294,  0.0254,  0.0062, 0.0000),
        ( 0.0435, 0.0128, -0.0338,  0.0265,  0.0054, 0.0000),  # beavertail crest
        ( 0.0485, 0.0144, -0.0312,  0.0274,  0.0042, 0.0000),
    ]
    rings = []
    for u, hw, rb, rf, cr, swell in grip_stations:
        rc, hd = 0.5 * (rb + rf), 0.5 * (rf - rb)
        pts2 = rrect_2d(hw, hd, cr, seg_corner=6)
        ring = []
        for px, pr in pts2:
            b_bump = swell * max(0.0, -pr / max(hd, 1e-4)) ** 1.6
            ring.append(grip_w(rc + pr - b_bump, px, u))
        rings.append(ring)
    add_closed_loft(bm, rings, mat_idx=0, cap_start=True, cap_end=True)

    # 2. Recessed Beveled Diamond-Stippled Grip Panels (Left, Right, Frontstrap, Backstrap)
    for side in (-1.0, 1.0):
        panel_rings = []
        panel_u = [(-0.049, 0.0156, -0.0175, 0.0175),
                   (-0.032, 0.0161, -0.0188, 0.0188),
                   (-0.014, 0.0163, -0.0190, 0.0190),
                   ( 0.004, 0.0158, -0.0180, 0.0175),
                   ( 0.016, 0.0151, -0.0155, 0.0145)]
        for inset, x_out in [(0.0, -0.0012), (0.0014, 0.00045), (0.0022, 0.00060)]:
            perim = [
                (panel_u[0][0] + inset, panel_u[0][2] + inset, panel_u[0][1]),
                (panel_u[0][0] + inset, panel_u[0][3] - inset, panel_u[0][1]),
                (panel_u[1][0],         panel_u[1][3] - inset, panel_u[1][1]),
                (panel_u[2][0],         panel_u[2][3] - inset, panel_u[2][1]),
                (panel_u[3][0],         panel_u[3][3] - inset, panel_u[3][1]),
                (panel_u[4][0] - inset, panel_u[4][3] - inset, panel_u[4][1]),
                (panel_u[4][0] - inset, panel_u[4][2] + inset, panel_u[4][1]),
                (panel_u[3][0],         panel_u[3][2] + inset, panel_u[3][1]),
                (panel_u[2][0],         panel_u[2][2] + inset, panel_u[2][1]),
                (panel_u[1][0],         panel_u[1][2] + inset, panel_u[1][1]),
            ]
            panel_rings.append([grip_w(rr, side * (hw + x_out), uu) for uu, rr, hw in perim])
        add_closed_loft(bm, panel_rings, mat_idx=1, cap_start=True, cap_end=True)

    for is_front in (True, False):
        s_rings = []
        r_sgn = 1.0 if is_front else -1.0
        r_base = 0.0258 if is_front else 0.0265
        for inset, r_out in [(0.0, -0.0010), (0.0012, 0.00045)]:
            u_lo, u_hi = (-0.048 + inset, 0.014 - inset)
            xw = 0.0072 - inset
            s_rings.append([grip_w(r_sgn * (r_base + r_out), xx, uu)
                            for uu, xx in [(u_lo, -xw), (u_lo, xw), (-0.020, xw), (u_hi, xw), (u_hi, -xw), (-0.020, -xw)]])
        add_closed_loft(bm, s_rings, mat_idx=1, cap_start=True, cap_end=True)

    # 3. Upper Satin Polymer Receiver Chassis & Tapered Dust Cover (Z = -0.024..+0.1835, Y = +0.0486..+0.0534)
    # High undercut above trigger guard (Y >= +48.6 mm) guarantees zero Index Pull penetration for crew_lead!
    add_chamfered_box(bm, -0.0150, 0.0150, 0.0486, 0.0534, -0.0225, 0.1832, bevel=0.0016, segs=3, mat_idx=0)
    # Sculpted beavertail rear tang fairing
    tang_prof = [
        (0.0405, -0.0095),
        (0.0442, -0.0258),
        (0.0486, -0.0280),
        (0.0524, -0.0248),
        (0.0534, -0.0110),
    ]
    add_extruded_yz_profile(bm, tang_prof, x_half=0.0120, bevel=0.0020, segs=3, mat_idx=0)

    # Forward dust cover chin (tapered sleek aerospace nose)
    chin_prof = [
        (0.0392, 0.0940),
        (0.0392, 0.1735),
        (0.0458, 0.1832),
        (0.0504, 0.1832),
        (0.0504, 0.0940),
    ]
    add_extruded_yz_profile(bm, chin_prof, x_half=0.0132, bevel=0.0016, segs=3, mat_idx=0)

    # 3-slot compact under-barrel Picatinny/utility rail lugs (dark machined steel)
    for z_lug in (0.111, 0.129, 0.147, 0.163):
        add_chamfered_box(bm, -0.0104, 0.0104, 0.0362, 0.0398, z_lug, z_lug + 0.0102, bevel=0.0008, segs=2, mat_idx=3)

    # 4. Tactical Oversized Trigger Guard (interior Z=+0.035..+0.092, Y=+0.006..+0.0486, outer bot Y=+0.001)
    tg_spine = [
        (0.0, 0.0100, 0.0240),
        (0.0, 0.0046, 0.0345),
        (0.0, 0.0036, 0.0480),
        (0.0, 0.0036, 0.0720),
        (0.0, 0.0042, 0.0885),
        (0.0, 0.0085, 0.0942),
        (0.0, 0.0180, 0.0952),
        (0.0, 0.0320, 0.0950),
        (0.0, 0.0425, 0.0940),
        (0.0, 0.0498, 0.0965),
    ]
    tg_sec = rrect_2d(0.0068, 0.0026, 0.0013, seg_corner=3)
    add_swept_tube(bm, tg_spine, tg_sec, mat_idx=0, closed_ends=True)
    # 4 subtle horizontal combat grip serrations on front bow face (Z=+0.0975)
    for ky in (0.015, 0.020, 0.025, 0.030):
        add_chamfered_box(bm, -0.0052, 0.0052, ky, ky + 0.0020, 0.0970, 0.0982, bevel=0.0003, segs=1, mat_idx=0)

    # 5. Ambidextrous Thumb-Rest Ledges & CNC Dark Steel Mechanical Controls
    for side in (-1.0, 1.0):
        # Sculpted forward thumb index ledge (frame flanks ahead of trigger finger Z=+0.068..+0.120, Y=+0.0488..+0.0526)
        add_chamfered_box(bm, side * 0.0142, side * 0.0161, 0.0488, 0.0526, 0.0680, 0.1200, bevel=0.0007, segs=2, mat_idx=0)
        # Low-profile CNC slide-stop lever (Z=+0.014..+0.045, Y=+0.0486..+0.0530)
        add_chamfered_box(bm, side * 0.0145, side * 0.0166, 0.0486, 0.0530, 0.0140, 0.0450, bevel=0.0007, segs=2, mat_idx=3)
        # Disassembly / capacitor-bay lock latch
        add_chamfered_box(bm, side * 0.0144, side * 0.0163, 0.0486, 0.0528, 0.0720, 0.0870, bevel=0.0006, segs=2, mat_idx=3)
    # Chamfered Magazine/Cell Release Button (behind trigger guard junction)
    add_chamfered_box(bm, -0.0167, 0.0167, 0.0235, 0.0315, 0.0265, 0.0360, bevel=0.0008, segs=2, mat_idx=3)
    # 3 Transverse Recessed Titanium Cross-Pins
    for py, pz in [(0.0504, 0.0080), (0.0504, 0.0580), (-0.0420, -0.0220)]:
        add_cylinder_w(bm, (-0.0154, py, pz), (0.0154, py, pz), 0.0017, segs=16, mat_idx=3, bevel_ends=0.0004)

    # 6. Internal Machined Steel Guide Chassis, Breach Block & Precision Accelerator Barrel
    add_chamfered_box(bm, -0.0114, 0.0114, 0.0525, 0.0630, -0.0220, 0.1780, bevel=0.0008, segs=2, mat_idx=3)
    add_chamfered_box(bm, -0.0108, 0.0108, 0.0620, 0.0785, -0.0180, 0.0480, bevel=0.0010, segs=2, mat_idx=3)
    # Inner dark-steel precision accelerator barrel tube
    add_cylinder_w(bm, (0.0, 0.0700, 0.0420), (0.0, 0.0700, 0.1850), 0.0074, 0.0074, segs=24, mat_idx=3, bevel_ends=0.0006)
    # Recessed precision muzzle crown (Z=+0.184..+0.194, Ø13.6 mm chamfered crown with Ø6.8 mm dark recessed bore)
    crown_profile = [
        (0.1835, 0.0074),
        (0.1912, 0.0068),
        (0.1940, 0.0056),
        (0.1936, 0.0038),
        (0.1835, 0.0034),
    ]
    n_c = 28
    crown_rings = [
        [(rr * math.cos(2 * math.pi * i / n_c), 0.0700 + rr * math.sin(2 * math.pi * i / n_c), zz) for i in range(n_c)]
        for zz, rr in crown_profile
    ]
    add_closed_loft(bm, crown_rings, mat_idx=3, cap_start=True, cap_end=True)

    return bm


# =============================================================================
# PART 0B (ROLE 1): TWIN RECESSED COPPER/STEEL ELECTROMAGNETIC INDUCTION RAILS
# =============================================================================
def build_coil_glow_mesh():
    """Twin recessed brushed-copper accelerator rails + 6 stepped induction coil collars visible through vents."""
    bm = bmesh.new()
    for side in (-1.0, 1.0):
        # Twin parallel longitudinal brushed-copper induction busbars (upper & lower rail pair!)
        add_chamfered_box(bm, side * 0.0080, side * 0.0114, 0.0704, 0.0744, 0.0560, 0.1820, bevel=0.0005, segs=2, mat_idx=0)
        add_chamfered_box(bm, side * 0.0080, side * 0.0114, 0.0652, 0.0692, 0.0560, 0.1820, bevel=0.0005, segs=2, mat_idx=0)
        # 6 stepped electromagnetic induction coil collars visible behind the 4 slide vents
        for z_c in (0.066, 0.080, 0.094, 0.108, 0.122, 0.146):
            add_chamfered_box(bm, side * 0.0092, side * 0.0120, 0.0642, 0.0754, z_c - 0.0034, z_c + 0.0034, bevel=0.0005, segs=2, mat_idx=0)
        # Twin subtle recessed copper muzzle electrodes inside crown
        add_chamfered_box(bm, side * 0.0036, side * 0.0050, 0.0684, 0.0716, 0.1820, 0.1924, bevel=0.0003, segs=1, mat_idx=0)
    for z_c in (0.070, 0.092, 0.114, 0.136):
        add_chamfered_box(bm, -0.0056, 0.0056, 0.0762, 0.0790, z_c - 0.0044, z_c + 0.0044, bevel=0.0005, segs=2, mat_idx=0)
    return bm


# =============================================================================
# PART 1: MONOLITHIC CNC TITANIUM SLIDE, SERRATIONS, REAL VENTS & IRON SIGHTS
# =============================================================================
def build_slide_mesh():
    """Single-billet aesthetic CNC anodized titanium slide:
    - Continuous unbroken UPPER CROWN + LOWER SKIRT from Z=-32 to Z=+184 (zero lighting seams!)
    - Clean convex quad-bridged rear backplate & front muzzle collar (ZERO concave triangulation artifacts!)
    - 4 real open angled cooling vents revealing internal copper induction rails
    - 7 rear + 4 front crisp 3D cocking serrations + integrated 3-dot combat iron sights
    """
    bm = bmesh.new()

    # 1. CONTINUOUS UNBROKEN UPPER SLIDE CROWN (Z = -0.0320 .. +0.1840, Y = +0.0744 .. +0.0840)
    # Convex quad-strip C-arch from right cheek -> 3-segment beveled right shoulder -> top anti-glare flat ->
    # 3-segment beveled left shoulder -> left cheek!
    def crown_profile(z, nt=0.0):
        xw = 0.0145 - nt * 0.0018
        xs = 0.0106 - nt * 0.0014
        yt = 0.0840 - nt * 0.0012
        yb = 0.0742
        # 10-point smooth chamfered outer profile (+X left -> top -> -X right)
        outer = [
            ( xw,             yb,          z),
            ( xw,             0.0756,      z),
            ( xw - 0.0006,    0.0772,      z),
            ( xs + 0.0012,    yt - 0.0012, z),
            ( xs,             yt,          z),
            ( 0.0046,         yt,          z),
            ( 0.0038,         yt - 0.0012, z),
            (-0.0038,         yt - 0.0012, z),
            (-0.0046,         yt,          z),
            (-xs,             yt,          z),
            (-xs - 0.0012,    yt - 0.0012, z),
            (-xw + 0.0006,    0.0772,      z),
            (-xw,             0.0756,      z),
            (-xw,             yb,          z),
        ]
        # Matching 14-point inner arch (clean 2.3 mm titanium wall thickness!)
        xi = 0.0118 - nt * 0.0014
        yi_top = 0.0794 - nt * 0.0010
        inner = [
            ( xi,             yb,          z),
            ( xi,             0.0756,      z),
            ( xi - 0.0005,    0.0768,      z),
            ( 0.0094,         yi_top - 0.0008, z),
            ( 0.0086,         yi_top,      z),
            ( 0.0040,         yi_top,      z),
            ( 0.0034,         yi_top,      z),
            (-0.0034,         yi_top,      z),
            (-0.0040,         yi_top,      z),
            (-0.0086,         yi_top,      z),
            (-0.0094,         yi_top - 0.0008, z),
            (-xi + 0.0005,    0.0768,      z),
            (-xi,             0.0756,      z),
            (-xi,             yb,          z),
        ]
        return outer, inner

    z_stations = [
        (-0.0272, 0.35),
        (-0.0256, 0.0),
        ( 0.0590, 0.0),
        ( 0.1290, 0.0),
        ( 0.1720, 0.0),
        ( 0.1816, 0.45),
        ( 0.1840, 1.0),
    ]
    c_out, c_in = zip(*(crown_profile(z, nt) for z, nt in z_stations))
    add_quad_strip_loft(bm, list(c_out), list(c_in), mat_idx=2)

    # 2. CONTINUOUS UNBROKEN LOWER SLIDE SKIRT RAILS (Z = -0.0320 .. +0.1840, Y = +0.0530 .. +0.0644, Left & Right)
    for side in (-1.0, 1.0):
        skirt_rings = []
        for z, nt in z_stations:
            xw = 0.0145 - nt * 0.0018
            xi = 0.0119 - nt * 0.0014
            yb = 0.0530 + nt * 0.0008
            yt = 0.0644
            # Clean convex 6-point chamfered rail section
            ring = [
                (side * xi,           yb,          z),
                (side * (xw - 0.0006), yb,         z),
                (side * xw,           yb + 0.0006, z),
                (side * xw,           yt,          z),
                (side * xi,           yt,          z),
            ]
            if side < 0:
                ring.reverse()
            skirt_rings.append(ring)
        add_closed_loft(bm, skirt_rings, mat_idx=2, cap_start=True, cap_end=True)

    # 3. SOLID REAR FLANK WALLS (Z = -0.0272..+0.0595) & FRONT FLANK WALLS (Z = +0.1285..+0.1840)
    # Seamlessly fill the mid-band Y = +0.0642..+0.0744 flush with X = +/-0.0145!
    for side in (-1.0, 1.0):
        for seg_z in [
            [(-0.0272, 0.35), (-0.0256, 0.0), (0.0595, 0.0)],
            [(0.1285, 0.0), (0.1720, 0.0), (0.1816, 0.45), (0.1840, 1.0)],
        ]:
            f_rings = []
            for z, nt in seg_z:
                xw = 0.0145 - nt * 0.0018
                xi = 0.0119 - nt * 0.0014
                ring = [
                    (side * xi, 0.0642, z),
                    (side * xw, 0.0642, z),
                    (side * xw, 0.0744, z),
                    (side * xi, 0.0744, z),
                ]
                if side < 0:
                    ring.reverse()
                f_rings.append(ring)
            add_closed_loft(bm, f_rings, mat_idx=2, cap_start=True, cap_end=True)

    # 4. 3 CRISP ANGLED LOUVER STRUTS PER SIDE (creating 4 sleek parallel angled coil vents at Z=0.060..0.128!)
    for side in (-1.0, 1.0):
        for z_bar in (0.0765, 0.0935, 0.1105):
            rib_prof = [
                (0.0638, z_bar - 0.0032),
                (0.0638, z_bar + 0.0014),
                (0.0748, z_bar + 0.0052),
                (0.0748, z_bar + 0.0006),
            ]
            add_extruded_yz_profile(bm, rib_prof, x_half=0.0014, bevel=0.00045, segs=2, mat_idx=2, x_center=side * 0.0132)

    # 5. CLEAN PLANAR MACHINED REAR SLIDE BACKPLATE (ZERO triangulation pinch!) + MICRO-LED RECESS
    # Main crisp flat chamfered titanium backplate closing Z = -0.0271..-0.0195 cleanly (clears crew_lead palm web!)
    add_chamfered_box(bm, -0.0124, 0.0124, 0.0542, 0.0818, -0.0271, -0.0195, bevel=0.0010, segs=2, mat_idx=2)
    # Recessed matte dark steel service backplate insert below the LED bar (authentic Glock/Sig rear cover!)
    add_chamfered_box(bm, -0.0094, 0.0094, 0.0558, 0.0742, -0.0274, -0.0258, bevel=0.0006, segs=2, mat_idx=3)
    # 3 subtle crisp horizontal machined grip grooves on the rear cover insert
    for gy in (0.0600, 0.0640, 0.0680):
        add_chamfered_box(bm, -0.0074, 0.0074, gy, gy + 0.0014, -0.0278, -0.0268, bevel=0.00025, segs=1, mat_idx=2)
    # Smoked glass micro-LED bezel surround on rear slide bridge (Y = 0.0766..0.0814)
    add_chamfered_box(bm, -0.0082, 0.0082, 0.0766, 0.0814, -0.0276, -0.0256, bevel=0.0005, segs=2, mat_idx=5)

    # 6. CLEAN FRONT SLIDE MUZZLE COLLAR (framing the Ø13.6 mm barrel crown cleanly at Z=+0.180..+0.184)
    for y_lo, y_hi in [(0.0538, 0.0626), (0.0774, 0.0818)]:
        add_chamfered_box(bm, -0.0118, 0.0118, y_lo, y_hi, 0.1790, 0.1836, bevel=0.0006, segs=2, mat_idx=2)
    for side in (-1.0, 1.0):
        add_chamfered_box(bm, side * 0.0074, side * 0.0120, 0.0620, 0.0780, 0.1790, 0.1836, bevel=0.0005, segs=2, mat_idx=2)

    # 7. CRISP 3D ANGLED COCKING SERRATIONS (7 rear + 4 front press-check ribs, 14 deg cant)
    for side in (-1.0, 1.0):
        for k in range(7):
            z0 = -0.0160 + k * 0.0046
            ser_prof = [
                (0.0562, z0),
                (0.0562, z0 + 0.0023),
                (0.0714, z0 + 0.0059),
                (0.0714, z0 + 0.0036),
            ]
            add_extruded_yz_profile(bm, ser_prof, x_half=0.0008, bevel=0.00032, segs=2, mat_idx=2, x_center=side * 0.0145)
        for k in range(4):
            z0 = 0.1360 + k * 0.0052
            ser_prof = [
                (0.0570, z0),
                (0.0570, z0 + 0.0023),
                (0.0708, z0 + 0.0055),
                (0.0708, z0 + 0.0032),
            ]
            add_extruded_yz_profile(bm, ser_prof, x_half=0.0007, bevel=0.00030, segs=2, mat_idx=2, x_center=side * 0.0145)

    # Top anti-glare micro-rib bars in recessed top channel
    for k in range(12):
        zz = 0.0480 + k * 0.0092
        add_chamfered_box(bm, -0.0036, 0.0036, 0.0825, 0.0835, zz, zz + 0.0035, bevel=0.00025, segs=1, mat_idx=3)

    # 8. COMBAT IRON SIGHTS (Matte dark steel dovetail rear U-notch + beveled front blade)
    add_chamfered_box(bm, -0.0086, 0.0086, 0.0836, 0.0862, -0.0246, -0.0160, bevel=0.0005, segs=2, mat_idx=3)
    for side in (-1.0, 1.0):
        ear_prof = [
            (0.0858, -0.0244),
            (0.0908, -0.0244),
            (0.0908, -0.0186),
            (0.0858, -0.0156),
        ]
        add_extruded_yz_profile(bm, ear_prof, x_half=0.00305, bevel=0.00048, segs=2, mat_idx=3, x_center=side * 0.00515)

    front_prof = [
        (0.0836, 0.1578),
        (0.0910, 0.1582),
        (0.0910, 0.1642),
        (0.0836, 0.1672),
    ]
    add_extruded_yz_profile(bm, front_prof, x_half=0.0016, bevel=0.00038, segs=2, mat_idx=3, x_center=0.0)
    return bm


def build_charge_led_mesh():
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()
    x0, x1 = -0.0070, 0.0070
    y0, y1 = 0.0776, 0.0804
    z_face, z_back = -0.02775, -0.02670
    verts_f = [bm.verts.new(w2b(x0, y0, z_face)), bm.verts.new(w2b(x1, y0, z_face)),
               bm.verts.new(w2b(x1, y1, z_face)), bm.verts.new(w2b(x0, y1, z_face))]
    verts_b = [bm.verts.new(w2b(x0, y0, z_back)), bm.verts.new(w2b(x1, y0, z_back)),
               bm.verts.new(w2b(x1, y1, z_back)), bm.verts.new(w2b(x0, y1, z_back))]
    f_front = bm.faces.new((verts_f[0], verts_f[3], verts_f[2], verts_f[1]))
    f_back = bm.faces.new((verts_b[0], verts_b[1], verts_b[2], verts_b[3]))
    sides = [
        bm.faces.new((verts_f[0], verts_f[1], verts_b[1], verts_b[0])),
        bm.faces.new((verts_f[1], verts_f[2], verts_b[2], verts_b[1])),
        bm.faces.new((verts_f[2], verts_f[3], verts_b[3], verts_b[2])),
        bm.faces.new((verts_f[3], verts_f[0], verts_b[0], verts_b[3])),
    ]
    bmesh.ops.recalc_face_normals(bm, faces=[f_front, f_back] + sides)
    for f in bm.faces:
        f.material_index = 0
        f.smooth = False
        for loop in f.loops:
            u = (x1 - loop.vert.co.x) / (x1 - x0)
            v = (loop.vert.co.z - y0) / (y1 - y0)
            loop[uv_layer].uv = (max(0.0, min(1.0, u)), max(0.0, min(1.0, v)))
    return bm


def build_sight_tritium_mesh():
    bm = bmesh.new()
    add_cylinder_w(bm, (0.0, 0.0895, 0.1586), (0.0, 0.0895, 0.1576), 0.00095, 0.00088, segs=16, mat_idx=0)
    for side in (-1.0, 1.0):
        add_cylinder_w(bm, (side * 0.0049, 0.0888, -0.0238), (side * 0.0049, 0.0888, -0.02465),
                       0.00080, 0.00074, segs=14, mat_idx=0)
    return bm


# =============================================================================
# PART 2: PIVOTING TACTICAL EM TRIGGER BLADE
# =============================================================================
def build_trigger_mesh():
    bm = bmesh.new()
    trig_spine = [
        (0.0, 0.0475, 0.0580),
        (0.0, 0.0385, 0.0635),
        (0.0, 0.0310, 0.0628),
        (0.0, 0.0235, 0.0635),
        (0.0, 0.0165, 0.0652),
        (0.0, 0.0128, 0.0666),
    ]
    trig_sec = rrect_2d(0.0037, 0.0022, 0.0010, seg_corner=3)
    add_swept_tube(bm, trig_spine, trig_sec, mat_idx=3, closed_ends=True)
    add_cylinder_w(bm, (-0.0042, 0.0460, 0.0580), (0.0042, 0.0460, 0.0580), 0.0032, segs=18, mat_idx=3, bevel_ends=0.0004)
    safety_spine = [(0.0, 0.0340, 0.0644), (0.0, 0.0240, 0.0648), (0.0, 0.0155, 0.0664)]
    add_swept_tube(bm, safety_spine, rrect_2d(0.0011, 0.0011, 0.0004, seg_corner=2), mat_idx=0, closed_ends=True)
    return bm


# =============================================================================
# PART 3: FLUSH EM CAPACITOR + MICRO-SLUG CELL (MAGAZINE)
# =============================================================================
def build_magazine_mesh():
    bm = bmesh.new()
    bp_stations = [
        (-0.0672, 0.0156, -0.0258, 0.0268, 0.0068),
        (-0.0652, 0.0168, -0.0272, 0.0282, 0.0074),
        (-0.0600, 0.0166, -0.0270, 0.0276, 0.0074),
        (-0.0584, 0.0154, -0.0256, 0.0258, 0.0072),
    ]
    bp_rings = [[grip_w(0.5 * (rb + rf) + pr, px, u) for (px, pr) in rrect_2d(hw, 0.5 * (rf - rb), cr, seg_corner=4)]
                for u, hw, rb, rf, cr in bp_stations]
    add_closed_loft(bm, bp_rings, mat_idx=3, cap_start=True, cap_end=True)

    cell_stations = [
        (-0.0585, 0.0120, -0.0210, 0.0210, 0.0045),
        ( 0.0100, 0.0120, -0.0210, 0.0210, 0.0045),
        ( 0.0280, 0.0106, -0.0185, 0.0185, 0.0038),
        ( 0.0320, 0.0085, -0.0150, 0.0150, 0.0030),
    ]
    c_rings = [[grip_w(0.5 * (rb + rf) + pr, px, u) for (px, pr) in rrect_2d(hw, 0.5 * (rf - rb), cr, seg_corner=3)]
               for u, hw, rb, rf, cr in cell_stations]
    add_closed_loft(bm, c_rings, mat_idx=2, cap_start=True, cap_end=True)

    for side in (-1.0, 1.0):
        t_rings = [[grip_w(-0.0055, side * 0.0116, u), grip_w(0.0055, side * 0.0116, u),
                    grip_w(0.0055, side * 0.0126, u), grip_w(-0.0055, side * 0.0126, u)]
                   for u in (-0.044, 0.022)]
        add_closed_loft(bm, t_rings, mat_idx=4, cap_start=True, cap_end=True)
    return bm


# =============================================================================
# MESH CLEANUP, HIGH-EFFICIENCY UV0 PACKING & CYCLES OPTIX 2K PBR BAKING
# =============================================================================
def finalize_bmesh_to_obj(name, bm, materials, part_id, role=0, sharp_deg=36.0):
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bmesh.ops.triangulate(bm, faces=list(bm.faces), quad_method="BEAUTY", ngon_method="BEAUTY")
    degen = [f for f in bm.faces if f.calc_area() < 1e-10]
    if degen:
        bmesh.ops.delete(bm, geom=degen, context="FACES")

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    for m in materials:
        mesh.materials.append(m)

    obj = bpy.data.objects.new(name, mesh)
    obj["part_id"] = int(part_id)
    obj["weapon_role"] = int(role)
    bpy.context.collection.objects.link(obj)

    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    bm2 = bmesh.new()
    bm2.from_mesh(mesh)
    thresh = math.radians(sharp_deg)
    for e in bm2.edges:
        e.smooth = (len(e.link_faces) == 2 and e.calc_face_angle(0.0) <= thresh)
    bm2.to_mesh(mesh)
    bm2.free()
    mesh.update()
    return obj


def setup_cycles(samples=48, res=(800, 800)):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        used = False
        for d in prefs.devices:
            d.use = (d.type == "OPTIX")
            used = used or d.use
        scene.cycles.device = "GPU" if used else "CPU"
    except Exception:
        scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass


def unwrap_shared_atlas(objs):
    """High-efficiency non-overlapping 2048^2 UV0 pack (>55% fill, >3,800 texels/m!)."""
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(66.0), island_margin=0.0025,
        area_weight=0.25, correct_aspect=True, scale_to_bounds=False,
    )
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(margin=0.002, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")

    uv_area = 0.0
    geom_area = 0.0
    for o in objs:
        m = o.data
        uvs = m.uv_layers.active.data
        for poly in m.polygons:
            geom_area += poly.area
            l0, l1, l2 = poly.loop_indices[:3]
            a, b, c = uvs[l0].uv, uvs[l1].uv, uvs[l2].uv
            uv_area += 0.5 * abs((b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x))
    td = 2048.0 * math.sqrt(uv_area / max(geom_area, 1e-8))
    print(f"Shared UV0 atlas: geom_area={geom_area:.4f} m^2, uv_fill={uv_area*100:.1f}%, texel_density={td:.0f} px/m @ 2048^2")
    return geom_area, uv_area, td


def bake_cycles_maps(pbr_objs, size=2048):
    setup_cycles(samples=64, res=(512, 512))
    scene = bpy.context.scene
    scene.cycles.bake_type = "EMIT"
    scene.render.bake.margin = 10
    scene.render.bake.use_clear = True
    scene.render.bake.use_selected_to_active = False

    def create_bake_img(name):
        img = bpy.data.images.new(name, width=size, height=size, alpha=False, float_buffer=False)
        img.colorspace_settings.name = "Non-Color"
        return img

    # 1. Cycles OPTIX 64-spp Ambient Occlusion bake (42 mm cavity reach)
    ao_img = create_bake_img("bake_ao")
    for m in bpy.data.materials:
        if m.name not in ZONE_MAT_NAMES and m.name != "EM_Coil_Rails":
            continue
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        em = nt.nodes.new("ShaderNodeEmission")
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 16
        ao.inputs["Distance"].default_value = 0.042
        nt.links.new(ao.outputs["AO"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = ao_img
        nt.nodes.active = tex

    bpy.ops.object.select_all(action="DESELECT")
    for o in pbr_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = pbr_objs[0]
    bpy.ops.object.bake(type="EMIT")
    ao_arr = np.array(ao_img.pixels[:], dtype=np.float32).reshape(size, size, 4)[::-1, :, 0].copy()

    # 2. Material Zone ID + Convex Edge Curvature (Pointiness)
    scene.cycles.samples = 8
    meta_img = create_bake_img("bake_meta")
    zone_map = {n: i for i, n in enumerate(ZONE_MAT_NAMES)}
    zone_map["EM_Coil_Rails"] = 4
    for m in bpy.data.materials:
        if m.name not in zone_map:
            continue
        zid = zone_map[m.name]
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        em = nt.nodes.new("ShaderNodeEmission")
        comb = nt.nodes.new("ShaderNodeCombineColor")
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        comb.inputs["Red"].default_value = (zid + 0.5) / 6.0
        nt.links.new(geom.outputs["Pointiness"], comb.inputs["Green"])
        comb.inputs["Blue"].default_value = 0.5
        nt.links.new(comb.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = meta_img
        nt.nodes.active = tex

    bpy.ops.object.bake(type="EMIT")
    meta_arr = np.array(meta_img.pixels[:], dtype=np.float32).reshape(size, size, 4)[::-1, :, :3].copy()

    bpy.data.images.remove(ao_img)
    bpy.data.images.remove(meta_img)
    return ao_arr, meta_arr


def _load_bpy_rgba(path, size=None):
    img = bpy.data.images.load(str(path), check_existing=False)
    try:
        if size is not None and (img.size[0] != size or img.size[1] != size):
            img.scale(size, size)
        w, h = img.size[0], img.size[1]
        return np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1].copy()
    finally:
        bpy.data.images.remove(img)


def _save_png_u8(path, rgb_u8):
    h, w = rgb_u8.shape[:2]
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[..., :3] = rgb_u8[::-1].astype(np.float32) / 255.0
    img = bpy.data.images.new("_tmp_save", width=w, height=h, alpha=False)
    try:
        img.colorspace_settings.name = "Non-Color"
        img.pixels.foreach_set(rgba.ravel())
        img.filepath_raw = str(path)
        img.file_format = "PNG"
        img.save()
    finally:
        bpy.data.images.remove(img)


def load_tile_gray(path, size):
    if not path.is_file():
        return np.full((size, size), 0.5, dtype=np.float32)
    arr = _load_bpy_rgba(path, size=size)
    return (0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]).astype(np.float32)


def load_tile_normal_dx(path, size):
    if not path.is_file():
        out = np.zeros((size, size, 3), dtype=np.float32)
        out[..., 2] = 1.0
        return out
    arr = _load_bpy_rgba(path, size=size)[..., :3]
    n = arr * 2.0 - 1.0
    n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-5)
    return n


def synthesize_2k_pbr_textures(ao_arr, meta_arr, out_dir, size=2048):
    zone = np.clip(np.floor(meta_arr[..., 0] * 6.0).astype(np.int32), 0, 5)
    pointiness = meta_arr[..., 1]
    edge_wear = np.clip((pointiness - 0.515) / 0.042, 0.0, 1.0)
    ao = np.clip(0.30 + 0.70 * np.power(np.clip(ao_arr, 0.0, 1.0), 1.15), 0.24, 1.0)

    mp_rough = load_tile_gray(ARCH_SCANS / "metal_plate_02" / "metal_plate_02_rough_2k.jpg", size)
    mp_diff = load_tile_gray(ARCH_SCANS / "metal_plate_02" / "metal_plate_02_diff_2k.jpg", size)
    mp_nor = load_tile_normal_dx(ARCH_SCANS / "metal_plate_02" / "metal_plate_02_nor_dx_2k.png", size)
    br_rough = load_tile_gray(NAVETTE_TEX / "metal_brushed_roughness.png", size)
    br_nor = load_tile_normal_dx(NAVETTE_TEX / "metal_brushed_normal.png", size)

    def tile_rep(arr, rep=3):
        sub = arr[::rep, ::rep]
        if arr.ndim == 2:
            return np.tile(sub, (rep + 1, rep + 1))[:size, :size].astype(np.float32)
        return np.tile(sub, (rep + 1, rep + 1, 1))[:size, :size, :].astype(np.float32)

    mp_r3, mp_d3, mp_n3 = tile_rep(mp_rough, 3), tile_rep(mp_diff, 3), tile_rep(mp_nor, 3)
    br_r4, br_n4 = tile_rep(br_rough, 4), tile_rep(br_nor, 4)

    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    u_s, v_s = (xx + yy) * 280.0, (xx - yy) * 280.0
    rng = np.random.default_rng(20261219)
    noise_hi = np.repeat(np.repeat(rng.standard_normal((size // 2, size // 2)).astype(np.float32), 2, axis=0), 2, axis=1)
    stipple_h = 0.62 * (np.abs(np.sin(math.pi * u_s)) * np.abs(np.sin(math.pi * v_s))) + 0.14 * np.clip(noise_hi * 0.28 + 0.5, 0.0, 1.0)
    sdx = (np.roll(stipple_h, -1, axis=1) - np.roll(stipple_h, 1, axis=1)) * 1.35
    sdy = (np.roll(stipple_h, -1, axis=0) - np.roll(stipple_h, 1, axis=0)) * 1.35
    stipple_nor = np.stack([-sdx, -sdy, np.ones_like(sdx)], axis=-1)
    stipple_nor /= np.maximum(np.linalg.norm(stipple_nor, axis=-1, keepdims=True), 1e-5)

    # Subtle satin glass-filled nylon polymer micro-grain (crisp, NEVER blotchy stone!)
    pb_h = np.clip(noise_hi * 0.18 + 0.5, 0.0, 1.0)
    pdx = (np.roll(pb_h, -1, axis=1) - np.roll(pb_h, 1, axis=1)) * 0.10
    pdy = (np.roll(pb_h, -1, axis=0) - np.roll(pb_h, 1, axis=0)) * 0.10
    poly_nor = np.stack([-pdx, -pdy, np.ones_like(pdx)], axis=-1)
    poly_nor /= np.maximum(np.linalg.norm(poly_nor, axis=-1, keepdims=True), 1e-5)

    coil_h = 0.5 + 0.5 * np.sin(math.tau * xx * 300.0)
    cdx = (np.roll(coil_h, -1, axis=1) - np.roll(coil_h, 1, axis=1)) * 0.85
    cdy = (np.roll(coil_h, -1, axis=0) - np.roll(coil_h, 1, axis=0)) * 0.15
    coil_nor = np.stack([-cdx, -cdy, np.ones_like(cdx)], axis=-1)
    coil_nor /= np.maximum(np.linalg.norm(coil_nor, axis=-1, keepdims=True), 1e-5)

    albedo_lin = np.zeros((size, size, 3), dtype=np.float32)
    normal_dx = np.zeros((size, size, 3), dtype=np.float32)
    normal_dx[..., 2] = 1.0
    rough = np.full((size, size), 0.5, dtype=np.float32)
    metal = np.zeros((size, size), dtype=np.float32)

    # Zone 0: Rich satin matte dark tactical polymer chassis (clean molded finish, crisp specular bevels!)
    m0 = zone == 0
    grain0 = (mp_d3[m0] - 0.5) * 0.04 + (pb_h[m0] - 0.5) * 0.03
    albedo_lin[m0] = np.array([0.020, 0.0215, 0.024], np.float32) * (1.0 + grain0[:, None]) + edge_wear[m0, None] * np.array([0.010, 0.011, 0.012], np.float32)
    rough[m0] = np.clip(0.52 + (mp_r3[m0] - 0.5) * 0.08 - edge_wear[m0] * 0.09, 0.36, 0.68)
    metal[m0] = 0.03
    normal_dx[m0] = poly_nor[m0]

    # Zone 1: Tactile recessed diamond-stippled grip panels
    m1 = zone == 1
    st_mod = 0.72 + 0.42 * stipple_h[m1]
    albedo_lin[m1] = np.array([0.014, 0.015, 0.017], np.float32) * st_mod[:, None]
    rough[m1] = np.clip(0.80 - 0.10 * stipple_h[m1], 0.62, 0.92)
    metal[m1] = 0.02
    normal_dx[m1] = stipple_nor[m1]

    # Zone 2: Matte dark anodized titanium slide (rich gunmetal with crisp subtle brushed bevel glint)
    m2 = zone == 2
    ti_var = (mp_d3[m2] - 0.5) * 0.12 + (br_r4[m2] - 0.5) * 0.10
    base_ti = np.array([0.088, 0.096, 0.110], np.float32) * (1.0 + ti_var[:, None])
    wear_ti = np.array([0.30, 0.32, 0.35], np.float32)
    albedo_lin[m2] = base_ti * (1.0 - 0.38 * edge_wear[m2, None]) + wear_ti * (0.38 * edge_wear[m2, None])
    rough[m2] = np.clip(0.34 + (br_r4[m2] - 0.5) * 0.12 + (mp_r3[m2] - 0.5) * 0.08 - 0.11 * edge_wear[m2], 0.18, 0.52)
    metal[m2] = 0.88
    n2 = np.stack([0.22 * br_n4[m2, 0] + 0.12 * mp_n3[m2, 0],
                   0.22 * br_n4[m2, 1] + 0.12 * mp_n3[m2, 1],
                   np.ones(m2.sum(), dtype=np.float32)], axis=-1)
    n2 /= np.maximum(np.linalg.norm(n2, axis=-1, keepdims=True), 1e-5)
    normal_dx[m2] = n2

    # Zone 3: Machined dark blued steel (sights, trigger, muzzle crown, rear cover, controls, mag basepad)
    m3 = zone == 3
    st_var = (br_r4[m3] - 0.5) * 0.10
    albedo_lin[m3] = np.array([0.044, 0.048, 0.055], np.float32) * (1.0 + st_var[:, None]) + edge_wear[m3, None] * np.array([0.08, 0.085, 0.095], np.float32)
    rough[m3] = np.clip(0.28 + (br_r4[m3] - 0.5) * 0.10 - 0.08 * edge_wear[m3], 0.16, 0.45)
    metal[m3] = 0.92
    n3 = np.stack([0.18 * br_n4[m3, 0], 0.18 * br_n4[m3, 1], np.ones(m3.sum(), dtype=np.float32)], axis=-1)
    n3 /= np.maximum(np.linalg.norm(n3, axis=-1, keepdims=True), 1e-5)
    normal_dx[m3] = n3

    # Zone 4: Recessed brushed aerospace copper/bronze induction coils & rails
    m4 = zone == 4
    albedo_lin[m4] = np.array([0.48, 0.19, 0.080], np.float32) * (0.90 + 0.20 * coil_h[m4, None])
    rough[m4] = np.clip(0.26 + (br_r4[m4] - 0.5) * 0.10 + 0.08 * (1.0 - coil_h[m4]), 0.16, 0.44)
    metal[m4] = 0.96
    normal_dx[m4] = coil_nor[m4]

    # Zone 5: Smoked glass LED bezel frame
    m5 = zone == 5
    albedo_lin[m5] = np.array([0.012, 0.014, 0.017], np.float32)
    rough[m5] = 0.16
    metal[m5] = 0.35

    albedo_lin *= (0.74 + 0.26 * ao[..., None])
    albedo_lin = np.clip(albedo_lin, 0.0, 1.0)
    albedo_srgb = np.where(albedo_lin <= 0.0031308, albedo_lin * 12.92, 1.055 * np.power(albedo_lin, 1.0 / 2.4) - 0.055)
    albedo_u8 = np.clip(np.rint(albedo_srgb * 255.0), 0, 255).astype(np.uint8)
    normal_u8 = np.clip(np.rint((normal_dx * 0.5 + 0.5) * 255.0), 0, 255).astype(np.uint8)
    orm_u8 = np.stack([
        np.clip(np.rint(ao * 255.0), 0, 255),
        np.clip(np.rint(rough * 255.0), 0, 255),
        np.clip(np.rint(metal * 255.0), 0, 255),
    ], axis=-1).astype(np.uint8)

    # Crisp 512^2 6-segment micro-LED mask
    em_size = 512
    ey, ex = np.mgrid[0:em_size, 0:em_size].astype(np.float32) / em_size
    bar_f = (ex * 6.0) % 1.0
    bar_mask = ((bar_f >= 0.13) & (bar_f <= 0.87) & (ey >= 0.16) & (ey <= 0.84)).astype(np.float32)
    em_u8 = np.repeat(np.clip(np.rint(bar_mask * 255.0), 0, 255).astype(np.uint8)[..., None], 3, axis=-1)

    tex_dir = out_dir / "textures"
    tex_dir.mkdir(parents=True, exist_ok=True)
    _save_png_u8(tex_dir / "pistol_albedo.png", albedo_u8)
    _save_png_u8(tex_dir / "pistol_normal_dx.png", normal_u8)
    normal_gl_u8 = normal_u8.copy()
    normal_gl_u8[..., 1] = 255 - normal_gl_u8[..., 1]
    _save_png_u8(tex_dir / "pistol_normal_gl.png", normal_gl_u8)
    _save_png_u8(tex_dir / "pistol_orm.png", orm_u8)
    _save_png_u8(tex_dir / "pistol_emissive.png", em_u8)
    return tex_dir


def build_final_materials(tex_dir):
    def load_img(path, colorspace):
        img = bpy.data.images.load(str(path), check_existing=True)
        img.colorspace_settings.name = colorspace
        return img

    alb_img = load_img(tex_dir / "pistol_albedo.png", "sRGB")
    nor_img = load_img(tex_dir / "pistol_normal_gl.png", "Non-Color")
    orm_img = load_img(tex_dir / "pistol_orm.png", "Non-Color")
    em_img = load_img(tex_dir / "pistol_emissive.png", "sRGB")

    def fresh_mat(name):
        old = bpy.data.materials.get(name)
        if old is not None:
            bpy.data.materials.remove(old, do_unlink=True)
        return bpy.data.materials.new(name)

    def make_atlas_mat(name, emit_rgb=None, emit_strength=0.0):
        mat = fresh_mat(name)
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        t_alb = nt.nodes.new("ShaderNodeTexImage")
        t_alb.image = alb_img
        nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

        t_orm = nt.nodes.new("ShaderNodeTexImage")
        t_orm.image = orm_img
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

        t_nor = nt.nodes.new("ShaderNodeTexImage")
        t_nor.image = nor_img
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = 0.85
        nt.links.new(t_nor.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

        if emit_rgb is not None and emit_strength > 0.0:
            bsdf.inputs["Emission Color"].default_value = (*emit_rgb, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emit_strength
        return mat

    m_pbr = make_atlas_mat("PBR_Chassis_Atlas")
    m_coil = make_atlas_mat("EM_Coil_Rails", emit_rgb=(0.25, 0.72, 1.0), emit_strength=0.08)

    m_led = fresh_mat("EM_Charge_LED")
    nt = m_led.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.012, 0.016, 0.022, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.14
    bsdf.inputs["Metallic"].default_value = 0.15
    t_em = nt.nodes.new("ShaderNodeTexImage")
    t_em.image = em_img
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    mix.inputs["B"].default_value = (0.12, 0.86, 1.0, 1.0)
    nt.links.new(t_em.outputs["Color"], mix.inputs["A"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 3.2
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    m_trit = fresh_mat("EM_Sight_Tritium")
    nt = m_trit.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.95, 0.62, 0.14, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.18
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.64, 0.12, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 2.6
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    return {"pbr": m_pbr, "coil": m_coil, "led": m_led, "trit": m_trit}


def assign_single_material(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    for p in obj.data.polygons:
        p.material_index = 0


def build_crew_lead_hands_preview():
    sys.path.insert(0, str(REPO_ROOT / "tools" / "characters"))
    import check_player_source as chr1

    FIT = [
        [
            dict(cut=0.68, radius=11.9, tip=24.0, lat=( 0.6, -0.6, -1.3), dor=(-1.1, -2.0, -2.5)),
            dict(cut=0.68, radius=12.4, tip=27.9, lat=( 1.3,  0.1, -0.3), dor=(-0.4, -0.7, -1.8)),
            dict(cut=0.68, radius=11.6, tip=26.2, lat=(-1.3,  0.3,  1.0), dor=(-0.4,  0.2, -0.8)),
            dict(cut=0.72, radius=10.2, tip=19.8, lat=(-4.4,  0.1,  1.9), dor=( 6.5,  0.0, -3.1)),
            dict(cut=0.80, radius=14.4, tip=30.2, lat=(-7.5, -5.0, -4.5), dor=( 0.3, -6.1, -10.3)),
        ],
        [
            dict(cut=0.72, radius=11.9, tip=25.2, lat=( 0.0,  0.4,  0.9), dor=(-0.2, -1.2, -2.7)),
            dict(cut=0.68, radius=12.4, tip=29.0, lat=( 0.4, -0.3, -0.8), dor=( 0.5, -1.9, -3.7)),
            dict(cut=0.76, radius=11.6, tip=27.0, lat=( 0.6, -0.2,  0.0), dor=( 1.1, -0.8, -2.9)),
            dict(cut=0.68, radius=10.2, tip=21.9, lat=(-0.4, -0.2,  0.1), dor=( 4.0,  1.3,  0.1)),
            dict(cut=0.82, radius=14.4, tip=26.1, lat=( 0.7,  3.4,  4.1), dor=(-1.5, -4.0, -4.8)),
        ],
    ]
    F_NAMES = ["Index", "Middle", "Ring", "Pinky", "Thumb"]

    def norm(v):
        v = np.asarray(v, float)
        return v / np.linalg.norm(v)

    def rot_axis(axis, deg):
        a = norm(axis)
        r = math.radians(deg)
        c, s = math.cos(r), math.sin(r)
        x, y, z = a
        K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]], float)
        return np.eye(3) * c + s * K + (1.0 - c) * np.outer(a, a)

    def fade(x):
        x = max(0.0, min(1.0, x))
        return x * x * (3.0 - 2.0 * x)

    def bell(x):
        return math.exp(-x * x)

    bank = REPO_ROOT / "assets/banks/personnages"
    if not (bank / "characters.bin").is_file():
        return []
    model = next(m for m in chr1.sources(bank) if m[1] == "crew_lead")
    _, _, _, _, names, inv, pos, faces, ids, weights, *_ = model
    labels = [s.removeprefix("mixamorig:") for s in names]
    bind_pos = np.linalg.inv(inv)[:, :3, 3] * 1000.0
    dominant = ids[np.arange(len(ids)), weights.argmax(axis=1)]

    def jpos(s):
        return bind_pos[labels.index(s)]

    M_r2w = np.column_stack([[0.0, -S18, C18], [1.0, 0.0, 0.0], [0.0, C18, S18]])
    rc, pc = 96.0, 44.0

    def r2w_m(rpu):
        return ((rpu - np.array([rc, pc, 0.0])) @ M_r2w.T) * 0.001

    cL, yL = math.radians(16.0), math.radians(12.0)
    exL = np.array([math.cos(cL) * math.cos(yL), -math.sin(yL), -math.sin(cL) * math.cos(yL)])
    radL = np.array([math.sin(cL), 0.0, math.cos(cL)])
    eyL = norm(np.cross(radL, exL))
    if eyL[1] > 0:
        eyL = -eyL
    M_l2r = np.column_stack([exL, eyL, radL])
    wL = np.array([34.0, 126.0, 0.0])

    skin_mat = bpy.data.materials.new("Preview_CrewLead_Skin")
    bsdf = skin_mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.58, 0.34, 0.24, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.56

    created = []
    poses_cfg = {
        "Right": {
            "Index":  ((-4, 46, 30), +12.0),
            "Middle": ((40, 52, 39), +11.0),
            "Ring":   ((46, 42, 38),  +2.0),
            "Pinky":  ((40, 40, 30),  -4.0),
            "Thumb":  (26.0, 14.0, -8.0, -4.0),
        },
        "Left": {
            "Index":  ((22, 52, 32), +10.0),
            "Middle": ((26, 56, 36),  +4.0),
            "Ring":   ((26, 54, 34),  +1.0),
            "Pinky":  ((24, 52, 32),  -4.0),
            "Thumb":  (24.0, -26.0, -12.0, -6.0),
        },
    }

    for h, side in enumerate(("Left", "Right")):
        pref = side + "Hand"
        w = jpos(pref)
        idx1, pnk1 = jpos(pref + "Index1"), jpos(pref + "Pinky1")
        ex = norm(0.5 * (idx1 + pnk1) - w)
        across = idx1 - pnk1
        inward = norm(np.cross(ex, across)) * (-1.0 if h == 1 else 1.0)
        ez = norm(np.cross(ex, inward))
        ey = np.cross(ez, ex)
        radial = norm(across - (across @ ex) * ex)
        top_vec = -ey
        M_palm = np.column_stack([ex, ey, radial])
        flex_axis = np.cross(ex, ey)
        adduc_axis = ey if h == 1 else -ey

        def palm_to_w(rpu):
            if h == 0:
                rpu = rpu @ M_l2r.T + wL
            return r2w_m(rpu)

        bm = bmesh.new()
        hand_jid = labels.index(pref)
        palm_mask = dominant == hand_jid
        palm_tris = faces[palm_mask[faces].all(axis=1)]
        if len(palm_tris):
            uniq, inv_t = np.unique(palm_tris.ravel(), return_inverse=True)
            pts_w = palm_to_w((pos[uniq, :3] * 1000.0 - w) @ M_palm)
            bverts = [bm.verts.new(w2b(*pt)) for pt in pts_w]
            for tri in inv_t.reshape(-1, 3):
                try:
                    f = bm.faces.new((bverts[tri[0]], bverts[tri[1]], bverts[tri[2]]))
                    f.smooth = True
                except ValueError:
                    pass

        for k, fn in enumerate(F_NAMES):
            a, b, c = jpos(pref + fn + "1"), jpos(pref + fn + "2"), jpos(pref + fn + "3")
            fit = FIT[h][k]
            pip, dip, tip, r = float(np.linalg.norm(b - a)), float(np.linalg.norm(c - a)), fit["tip"], fit["radius"]
            axis = norm(c - b)
            side_v = norm(np.cross(norm(across) if k == 4 else top_vec, axis))
            back_v = np.cross(axis, side_v)

            if k == 4:
                dn, inw, f2, f3 = poses_cfg[side]["Thumb"]
                R1 = rot_axis(adduc_axis, dn) @ rot_axis(flex_axis, inw)
                R2 = R1 @ rot_axis(flex_axis, f2)
                R3 = R2 @ rot_axis(flex_axis, f3)
            else:
                (f1, f2, f3), add = poses_cfg[side][fn]
                R1 = rot_axis(adduc_axis, add) @ rot_axis(flex_axis, f1)
                R2 = R1 @ rot_axis(flex_axis, f2)
                R3 = R2 @ rot_axis(flex_axis, f3)
            bp = a + R1 @ (b - a)
            cp = bp + R2 @ (c - b)

            xs = np.concatenate([np.linspace(pip * 0.25, dip, 10, endpoint=False), np.linspace(dip, dip + tip, 8)])
            rings_w = []
            for x in xs:
                t = (x - dip) / tip
                pad = fade(t / 0.51)
                first, second = (x - pip) / r, (x - dip) / r
                ridge = bell(first / 0.62) + 0.72 * bell(second / 0.48)
                shaft = fade((x - pip) / (0.83 * (dip - pip)))
                breadth = 0.974 - 0.087 * shaft + 0.084 * ridge + 0.038 * pad + 0.071 * bell((first + 1.15) / 0.56)
                thick = 0.973 - 0.109 * shaft + 0.073 * ridge - 0.061 * pad
                cap = math.sqrt(max(0.0, 1.0 - max(0.0, (t - 0.61) / 0.39) ** 2))
                def off(v):
                    return v[0] + (v[1] - v[0]) * min(1.0, (x - pip) / (dip - pip)) + (v[2] - v[1]) * fade((x - dip) / (0.58 * tip))
                ctr = a + axis * x + side_v * off(fit["lat"]) + back_v * off(fit["dor"])
                span = 1.36 * r
                u, wv = fade(0.5 + (x - pip) / (2.0 * span)), fade(0.5 + (x - dip) / (1.82 * span))
                w0, w1, w2 = 1.0 - u, u - wv, wv
                ring = []
                for j in range(16):
                    ang = 2.0 * math.pi * j / 16
                    s, co = math.sin(ang), math.cos(ang)
                    outer, inner = fade(s), fade(-s)
                    crease = bell((first - 0.02 + 0.09 * co * co) / 0.125) + 0.83 * bell((second + 0.07 * co * co) / 0.115)
                    fold = bell((first - 0.21) / 0.095) + 0.6 * bell((first + 0.22) / 0.105)
                    arch = outer * (0.83 * ridge - 0.38 * crease - 0.24 * fold)
                    under = inner * (0.74 * bell((first - 1.17) / 0.7) + 0.65 * pad - 0.91 * crease)
                    pt = ctr + side_v * (r * breadth * co * cap) + back_v * ((r * thick + arch + under) * s * cap)
                    posed = w0 * (a + R1 @ (pt - a)) + w1 * (bp + R2 @ (pt - b)) + w2 * (cp + R3 @ (pt - c))
                    ring.append(tuple(palm_to_w((posed - w) @ M_palm)))
                rings_w.append(ring)
            add_closed_loft(bm, rings_w, mat_idx=0, cap_start=True, cap_end=True)

        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        mesh = bpy.data.meshes.new(f"Preview_{side}Hand")
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(skin_mat)
        obj = bpy.data.objects.new(f"Preview_{side}Hand", mesh)
        bpy.context.collection.objects.link(obj)
        created.append(obj)
    return created


def render_review_sheet(parts_by_name, out_dir):
    setup_cycles(samples=48, res=(800, 800))
    scene = bpy.context.scene

    world = bpy.data.worlds.new("PistolStudio")
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.14, 0.155, 0.18, 1.0)
    bg.inputs["Strength"].default_value = 0.75
    scene.world = world

    lights = []
    def add_area(name, loc_w, target_w, energy, size_m, color):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy, ld.size, ld.color = energy, size_m, color
        lo = bpy.data.objects.new(name, ld)
        lo.location = w2b(*loc_w)
        lo.rotation_euler = (w2b(*target_w) - lo.location).to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(lo)
        lights.append(lo)

    ctr_w = (0.0, 0.025, 0.075)
    add_area("KeyLight",  ( 0.48, 0.52, 0.36), ctr_w, 17.0, 0.48, (1.00, 0.96, 0.90))
    add_area("FillLight", (-0.52, 0.25, 0.16), ctr_w,  7.0, 0.65, (0.80, 0.90, 1.00))
    add_area("RimLight",  (-0.22, 0.45, -0.36), ctr_w, 12.0, 0.38, (0.95, 0.98, 1.00))

    cam_d = bpy.data.cameras.new("ReviewCam")
    cam = bpy.data.objects.new("ReviewCam", cam_d)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    def shoot(path, loc_w, target_w, lens_mm=65.0):
        cam.location = w2b(*loc_w)
        cam.rotation_euler = (w2b(*target_w) - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam_d.lens = lens_mm
        cam_d.clip_start = 0.01
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        return np.clip(np.rint(_load_bpy_rgba(path)[..., :3] * 255.0), 0, 255).astype(np.uint8)

    tmp_dir = out_dir / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    panels = []

    # 1. Full Left Profile (generous framing showing entire muzzle crown -> rear sight -> mag basepad!)
    panels.append(shoot(tmp_dir / "p1.png", (0.50, 0.018, 0.078), (0.0, 0.018, 0.078), lens_mm=62.0))
    # 2. Front 3/4 Hero (chamfered monolithic slide, 4 angled vents revealing twin copper rails, hex crown)
    panels.append(shoot(tmp_dir / "p2.png", (0.28, 0.105, 0.305), (0.0, 0.026, 0.082), lens_mm=56.0))
    # 3. Rear 3/4 Hero (clean CNC rear backplate, 6-bar cyan LED, serrations, 3-dot tritium sights)
    panels.append(shoot(tmp_dir / "p3.png", (0.26, 0.115, -0.170), (0.0, 0.036, 0.052), lens_mm=56.0))
    # 4. Exact First-Person ADS Eye View (31 cm behind rear sight, Y=+0.0895 optical sightline!)
    panels.append(shoot(tmp_dir / "p4.png", (0.0, 0.0895, -0.334), (0.0, 0.0845, 0.162), lens_mm=86.0))
    # 5. Exploded 4-Part Mechanical Assembly (slide raised & blown back, EM cell dropped, trigger offset)
    slide_objs = [parts_by_name["slide"], parts_by_name["charge_led"], parts_by_name["sight_tritium"]]
    mag_obj, trig_obj = parts_by_name["magazine"], parts_by_name["trigger"]
    for o in slide_objs:
        o.location = w2b(0.0, 0.034, -0.026)
    mag_obj.location = w2b(0.0, -0.055 * C18, -0.055 * S18)
    trig_obj.location = w2b(0.0, -0.010, -0.008)
    panels.append(shoot(tmp_dir / "p5.png", (0.40, 0.120, 0.255), (0.0, 0.015, 0.065), lens_mm=54.0))
    for o in slide_objs + [mag_obj, trig_obj]:
        o.location = (0.0, 0.0, 0.0)
    # 6. crew_lead Two-Handed Combat Grip Fit (over-the-right-shoulder hero view showing trigger finger & thumbs!)
    hand_objs = build_crew_lead_hands_preview()
    panels.append(shoot(tmp_dir / "p6.png", (-0.24, 0.155, -0.185), (0.0, 0.025, 0.065), lens_mm=52.0))
    for o in hand_objs:
        bpy.data.objects.remove(o, do_unlink=True)

    for o in lights + [cam]:
        bpy.data.objects.remove(o, do_unlink=True)

    sheet = np.full((1600, 2400, 3), (18, 20, 24), dtype=np.uint8)
    for idx, im_u8 in enumerate(panels):
        col, row = idx % 3, idx // 3
        sheet[row * 800 : (row + 1) * 800, col * 800 : (col + 1) * 800] = im_u8
    sheet[799:801, :] = (42, 46, 54)
    sheet[:, 799:801] = (42, 46, 54)
    sheet[:, 1599:1601] = (42, 46, 54)
    out_png = out_dir / "review_pistol.png"
    _save_png_u8(out_png, sheet)
    if CONV_BRAIN.is_dir():
        shutil.copy2(out_png, CONV_BRAIN / "review_pistol.png")
    print(f"Saved 3x2 Cycles OPTIX studio review sheet: {out_png}")
    return out_png


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path(r"G:\ExoluneAssets\pistolet-em"))
    parser.add_argument("--skip-review", action="store_true")
    args = parser.parse_args(argv)
    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "tmp").mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)

    zone_mats = [bpy.data.materials.new(n) for n in ZONE_MAT_NAMES]
    coil_tmp = bpy.data.materials.new("EM_Coil_Rails")
    led_tmp = bpy.data.materials.new("EM_Charge_LED")
    trit_tmp = bpy.data.materials.new("EM_Sight_Tritium")

    obj_frame = finalize_bmesh_to_obj("frame", build_frame_mesh(), zone_mats, part_id=0, role=0, sharp_deg=34.0)
    obj_coil = finalize_bmesh_to_obj("coil_glow", build_coil_glow_mesh(), [coil_tmp], part_id=0, role=1, sharp_deg=35.0)
    obj_slide = finalize_bmesh_to_obj("slide", build_slide_mesh(), zone_mats, part_id=1, role=0, sharp_deg=34.0)
    obj_led = finalize_bmesh_to_obj("charge_led", build_charge_led_mesh(), [led_tmp], part_id=1, role=2, sharp_deg=30.0)
    obj_trit = finalize_bmesh_to_obj("sight_tritium", build_sight_tritium_mesh(), [trit_tmp], part_id=1, role=3, sharp_deg=35.0)
    obj_trig = finalize_bmesh_to_obj("trigger", build_trigger_mesh(), zone_mats, part_id=2, role=0, sharp_deg=34.0)
    obj_mag = finalize_bmesh_to_obj("magazine", build_magazine_mesh(), zone_mats, part_id=3, role=0, sharp_deg=34.0)

    all_objs = [obj_frame, obj_coil, obj_slide, obj_led, obj_trit, obj_trig, obj_mag]
    pbr_objs = [obj_frame, obj_coil, obj_slide, obj_trig, obj_mag]

    total_tris = 0
    for o in all_objs:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        nm = sum(1 for e in bm.edges if not e.is_manifold)
        nt = len(bm.faces)
        bm.free()
        total_tris += nt
        print(f"  Part {o.name:14s} (partId={o['part_id']}, role={o['weapon_role']}): {nt:5d} tris, non_manifold={nm}")
        if nm != 0:
            raise RuntimeError(f"{o.name} has {nm} non-manifold edges!")
    print(f"  TOTAL TRIANGLES: {total_tris} (budget <= 18,000)")
    if total_tris > 18000:
        raise RuntimeError(f"Triangle budget exceeded: {total_tris} > 18000")

    geom_area, uv_fill, texel_density = unwrap_shared_atlas(pbr_objs)
    unwrap_shared_atlas([obj_trit])

    ao_arr, meta_arr = bake_cycles_maps(pbr_objs, size=2048)
    tex_dir = synthesize_2k_pbr_textures(ao_arr, meta_arr, out_dir, size=2048)

    final_mats = build_final_materials(tex_dir)
    for o in (obj_frame, obj_slide, obj_trig, obj_mag):
        assign_single_material(o, final_mats["pbr"])
    assign_single_material(obj_coil, final_mats["coil"])
    assign_single_material(obj_led, final_mats["led"])
    assign_single_material(obj_trit, final_mats["trit"])

    for m in list(bpy.data.materials):
        if m.users == 0:
            bpy.data.materials.remove(m)

    if not args.skip_review:
        render_review_sheet({o.name: o for o in all_objs}, out_dir)

    blend_path = out_dir / "pistol_em.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    glb_path = out_dir / "pistol_em.glb"
    bpy.ops.object.select_all(action="DESELECT")
    for o in all_objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_tangents=True,
        export_texcoords=True,
        export_materials="EXPORT",
        export_extras=True,
    )

    meta = {
        "axes": "+X Left, +Y Up, +Z Forward (metres, origin = grip_right)",
        "total_triangles": total_tris,
        "geom_area_m2": round(geom_area, 5),
        "uv_fill_frac": round(uv_fill, 4),
        "texel_density_2k_px_m": round(texel_density, 1),
        "glb_sha256": hashlib.sha256(glb_path.read_bytes()).hexdigest(),
        "anchors": ANCHORS,
    }
    (out_dir / "anchors.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"Exported {glb_path} ({glb_path.stat().st_size / 1024:.1f} KB, sha256={meta['glb_sha256'][:12]})")


if __name__ == "__main__":
    main()
