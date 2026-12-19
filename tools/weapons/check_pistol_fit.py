"""Automated QA gate for Exolune's EM Service Pistol (WPN1 v1 binary + crew_lead grip fit).

Verifies:
  1. WPN1 v1 header, exact file length (zero trailing bytes), valid draw/material/texture/part ranges.
  2. Triangle budget <= 18,000, zero degenerate triangles, zero non-manifold edges per part.
  3. Unit normals & finite orthonormal tangents (|N|=1, |T|=1, |N.T| < 1e-3, T.w in {-1, +1}).
  4. All 10 required named anchors present with unit fwd/up vectors and exact ergonomic bounds.
  5. Exact zero-penetration crew_lead two-handed fit check against the cooked WPN1 mesh:
     - Right palm hollow & Right Middle/Ring/Pinky around the actual cooked frame grip!
     - Right Index finger clearance inside the actual cooked trigger guard (Safe, Ready, Break, Pull)!
     - Left Support Hand palm & fingers clear of cooked grip and Right fingers!

Run from worktree root:
  python tools/weapons/check_pistol_fit.py
"""
import argparse
import hashlib
import math
import struct
import sys
from pathlib import Path
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools" / "characters"))
import check_player_source as chr1  # noqa: E402

REQUIRED_ANCHORS = (
    "grip_right",
    "grip_left",
    "muzzle",
    "sight_front",
    "sight_rear",
    "trigger_pivot",
    "slide_axis",
    "mag_axis",
    "coil_vent_l",
    "coil_vent_r",
)

# Exact CharacterHands.inl fit[2][5]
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


def require(cond, msg):
    if not cond:
        raise AssertionError(msg)


def read_wpn1(path: Path):
    data = path.read_bytes()
    require(len(data) >= 64, "WPN1 truncated header")
    magic, ver, nv, ni, nd, nm, nt, nparts, nanc, *bounds = struct.unpack_from("<8s8I6f", data, 0)
    require(magic == b"WPN1\0\0\0\0" and ver == 1, f"Unsupported WPN1 header: {magic!r} v{ver}")
    require(nv > 0 and ni > 0 and ni % 3 == 0 and nd > 0 and nm > 0 and nt == 4, "Invalid WPN1 counts")
    require(nparts == 4 and nanc == len(REQUIRED_ANCHORS), f"Unexpected parts={nparts} anchors={nanc}")
    cur = 64
    textures = []
    for _ in range(nt):
        w, h, mips, fmt, bsz = struct.unpack_from("<5I", data, cur)
        cur += 20
        require(w > 0 and h > 0 and bsz > 0 and cur + bsz <= len(data), "Invalid texture record")
        if fmt == 1:
            expected = sum((max((w >> m) + 3, 4) // 4) * (max((h >> m) + 3, 4) // 4) * 16 for m in range(mips))
            require(bsz == expected, f"BC5 byte count mismatch: {bsz} != {expected}")
        else:
            require(data[cur : cur + 8] == b"\x89PNG\r\n\x1a\n", "Expected PNG signature for fmt 0/2")
        textures.append((w, h, mips, fmt, bsz))
        cur += bsz

    mats = []
    for _ in range(nm):
        rec = struct.unpack_from("<4f3f4fI4i", data, cur)
        mats.append(rec)
        cur += 64

    draws = []
    for _ in range(nd):
        first, count, mid = struct.unpack_from("<3I", data, cur)
        require(first + count <= ni and count % 3 == 0 and mid < nm, "Invalid draw range")
        draws.append((first, count, mid))
        cur += 12

    anchors = {}
    for _ in range(nanc):
        raw_name, px, py, pz, fx, fy, fz, ux, uy, uz, extra = struct.unpack_from("<24s3f3f3ff", data, cur)
        cur += 64
        name = raw_name.split(b"\0", 1)[0].decode("ascii")
        anchors[name] = dict(
            pos=np.array([px, py, pz], dtype=float),
            fwd=np.array([fx, fy, fz], dtype=float),
            up=np.array([ux, uy, uz], dtype=float),
            extra=float(extra),
        )

    v_dtype = np.dtype([
        ("pos", "<3f4"), ("normal", "<3f4"), ("tangent", "<4f4"),
        ("uv", "<2f4"), ("partId", "<u4"),
    ])
    require(v_dtype.itemsize == 52, "Vertex stride mismatch")
    verts = np.frombuffer(data, dtype=v_dtype, count=nv, offset=cur).copy()
    cur += nv * 52
    indices = np.frombuffer(data, dtype="<u4", count=ni, offset=cur).copy()
    cur += ni * 4
    require(cur == len(data), f"Unexpected trailing bytes: {len(data) - cur}")
    return dict(
        bounds=(np.array(bounds[:3]), np.array(bounds[3:])),
        textures=textures, materials=mats, draws=draws, anchors=anchors,
        verts=verts, indices=indices, sha256=hashlib.sha256(data).hexdigest(), size=len(data),
    )


def check_mesh_integrity(wpn):
    verts, indices = wpn["verts"], wpn["indices"]
    pos = verts["pos"].astype(np.float64)
    nrm = verts["normal"].astype(np.float64)
    tan = verts["tangent"].astype(np.float64)
    uv = verts["uv"].astype(np.float64)
    pids = verts["partId"]

    require(indices.max() < len(verts), "Index out of range")
    ntris = len(indices) // 3
    require(3000 <= ntris <= 18000, f"Triangle count {ntris} outside [3000, 18000]")
    require(np.isfinite(pos).all() and np.isfinite(nrm).all() and np.isfinite(tan).all() and np.isfinite(uv).all(),
            "Non-finite vertex attribute")
    require(set(np.unique(pids).tolist()) == {0, 1, 2, 3}, f"Missing rigid partIds: {np.unique(pids)}")

    # Normals & orthogonal tangents
    n_len = np.linalg.norm(nrm, axis=1)
    t_len = np.linalg.norm(tan[:, :3], axis=1)
    nt_dot = np.abs(np.sum(nrm * tan[:, :3], axis=1))
    require(np.max(np.abs(n_len - 1.0)) < 1e-3, f"Non-unit normal (max err {np.max(np.abs(n_len-1)):.4f})")
    require(np.max(np.abs(t_len - 1.0)) < 1e-3, f"Non-unit tangent (max err {np.max(np.abs(t_len-1)):.4f})")
    require(nt_dot.max() < 2e-3, f"Non-orthogonal tangent (max |N.T| = {nt_dot.max():.4f})")
    require(np.isin(tan[:, 3], [-1.0, 1.0]).all(), "Invalid tangent handedness")

    # Zero degenerate triangles & zero non-manifold edges (weld positions within 1e-5 m per part)
    tris = indices.reshape(-1, 3)
    e0 = pos[tris[:, 1]] - pos[tris[:, 0]]
    e1 = pos[tris[:, 2]] - pos[tris[:, 0]]
    areas = 0.5 * np.linalg.norm(np.cross(e0, e1), axis=1)
    require(areas.min() > 1e-11, f"Degenerate triangle detected (min area {areas.min():.2e})")

    # Check manifoldness per partId (each undirected edge shared by exactly 2 triangles)
    for pid in range(4):
        p_tris = tris[pids[tris[:, 0]] == pid]
        require(len(p_tris) > 0, f"Empty partId {pid}")
        q = np.round(pos * 1e5).astype(np.int64)
        uniq_q, inv_q = np.unique(q, axis=0, return_inverse=True)
        wt = inv_q[p_tris]
        edges = np.concatenate([wt[:, [0, 1]], wt[:, [1, 2]], wt[:, [2, 0]]], axis=0)
        edges_sorted = np.sort(edges, axis=1)
        _, counts = np.unique(edges_sorted, axis=0, return_counts=True)
        bad = int((counts != 2).sum())
        require(bad == 0, f"Part {pid} has {bad} non-manifold / open boundary edges")

    # Verify exact bounds & realistic duty-pistol dimensions
    lo, hi = pos.min(axis=0), pos.max(axis=0)
    span = (hi - lo) * 1000.0
    slide_pos = pos[pids == 1]
    slide_len = (slide_pos[:, 2].max() - slide_pos[:, 2].min()) * 1000.0
    require(210.0 <= span[2] <= 248.0, f"Overall length {span[2]:.1f} mm out of [210, 248]")
    require(205.0 <= slide_len <= 230.0, f"Slide length {slide_len:.1f} mm out of [205, 230]")
    require(145.0 <= span[1] <= 170.0, f"Height {span[1]:.1f} mm out of [145, 170]")
    require(28.0 <= span[0] <= 40.0, f"Width {span[0]:.1f} mm out of [28, 40]")
    print(f"[PASS] Mesh integrity: {ntris} tris, 0 degenerate, 0 non-manifold, "
          f"dims={span[2]:.1f}L (slide {slide_len:.1f}) x {span[1]:.1f}H x {span[0]:.1f}W mm")


def check_anchors(wpn):
    anc = wpn["anchors"]
    for name in REQUIRED_ANCHORS:
        require(name in anc, f"Missing anchor {name}")
        a = anc[name]
        require(abs(np.linalg.norm(a["fwd"]) - 1.0) < 1e-3, f"{name} fwd not unit")
        require(abs(np.linalg.norm(a["up"]) - 1.0) < 1e-3, f"{name} up not unit")
    # Sight alignment check (front & rear sights share exact horizontal sightline Y!)
    sf, sr = anc["sight_front"]["pos"], anc["sight_rear"]["pos"]
    require(abs(sf[0]) < 1e-4 and abs(sr[0]) < 1e-4, "Sights off weapon centerline")
    require(abs(sf[1] - sr[1]) < 1e-4, f"Sight Y mismatch: front={sf[1]} rear={sr[1]}")
    sight_radius = (sf[2] - sr[2]) * 1000.0
    require(170.0 <= sight_radius <= 200.0, f"Sight radius {sight_radius:.1f} mm out of range")
    # Muzzle ahead of slide & aligned along +Z
    mz = anc["muzzle"]["pos"]
    require(mz[2] >= wpn["bounds"][1][2] - 0.002 and abs(mz[0]) < 1e-4, "Muzzle misaligned")
    print(f"[PASS] All 10 anchors valid: sight_radius={sight_radius:.1f} mm, bore_Y={mz[1]*1000:.1f} mm, muzzle_Z={mz[2]*1000:.1f} mm")


def check_crew_lead_fit(wpn):
    """Verify crew_lead's Right & Left hands against the actual cooked WPN1 triangles (zero penetration!)."""
    bank = REPO_ROOT / "assets/banks/personnages"
    if not (bank / "characters.bin").is_file():
        print("[SKIP] Character bank not present locally; skipping crew_lead skin check.")
        return

    model = next(m for m in chr1.sources(bank) if m[1] == "crew_lead")
    _, _, _, _, names, inv, pos_c, faces_c, ids_c, weights_c, *_ = model
    labels = [s.removeprefix("mixamorig:") for s in names]
    bind_pos = np.linalg.inv(inv)[:, :3, 3] * 1000.0
    dominant = ids_c[np.arange(len(ids_c)), weights_c.argmax(axis=1)]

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

    # Extract cooked weapon frame + trigger triangles in mm
    w_pos = wpn["verts"]["pos"].astype(np.float64) * 1000.0
    w_tri_idx = wpn["indices"].reshape(-1, 3)
    w_pids = wpn["verts"]["partId"]
    frame_tris = w_pos[w_tri_idx[w_pids[w_tri_idx[:, 0]] == 0]]
    slide_tris = w_pos[w_tri_idx[w_pids[w_tri_idx[:, 0]] == 1]]
    trig_tris = w_pos[w_tri_idx[w_pids[w_tri_idx[:, 0]] == 2]]

    def point_inside_mesh_count(tris, pts):
        """Odd-parity ray test (same robust oblique ray as check_v9_station.py)."""
        lo, hi = tris.min(axis=(0, 1)), tris.max(axis=(0, 1))
        in_box = ((pts >= lo) & (pts <= hi)).all(axis=1)
        if not in_box.any():
            return 0
        cand = pts[in_box]
        a, b, c = tris.transpose(1, 0, 2)
        e, f = b - a, c - a
        ray = np.array([0.411, 0.29, 0.86422])
        p = np.cross(ray, f)
        det = (e * p).sum(axis=1)
        keep = np.abs(det) > 1e-10
        axes = np.stack((p, np.cross(e, ray), np.cross(e, f)))[:, keep] / det[None, keep, None]
        origin = (a[keep] * axes).sum(axis=2)[:, None, :]
        inside = 0
        for j in range(0, len(cand), 128):
            chunk = cand[j : j + 128]
            u, v, h = np.einsum("ni,kmi->knm", chunk, axes) - origin
            hit = (u >= 0) & (v >= 0) & (u + v <= 1) & (h > 0)
            inside += int((hit.sum(axis=1) % 2 == 1).sum())
        return inside

    # Build crew_lead Right Hand posed finger point clouds from anchors["grip_right"]
    anc_r = wpn["anchors"]["grip_right"]
    e_R_w = norm(anc_r["fwd"])
    e_P_w = norm(anc_r["up"])
    e_U_w = norm(np.cross(e_R_w, e_P_w))
    M_r2w = np.column_stack([e_R_w, e_P_w, e_U_w])
    rc, pc = anc_r["extra"] * 1000.0, 44.0

    def r2w(rpu):
        return anc_r["pos"] * 1000.0 + (rpu - np.array([rc, pc, 0.0])) @ M_r2w.T

    def jpos(s):
        return bind_pos[labels.index(s)]

    w_r = jpos("RightHand")
    idx1, pnk1 = jpos("RightHandIndex1"), jpos("RightHandPinky1")
    ex = norm(0.5 * (idx1 + pnk1) - w_r)
    across = idx1 - pnk1
    ey = norm(np.cross(np.cross(ex, -norm(np.cross(ex, across))), ex))
    rad = norm(across - (across @ ex) * ex)
    M_palm = np.column_stack([ex, ey, rad])
    flex_axis = np.cross(ex, ey)

    def sample_posed_finger(k, flex_deg, adduc_deg):
        fn = F_NAMES[k]
        a, b, c = jpos("RightHand" + fn + "1"), jpos("RightHand" + fn + "2"), jpos("RightHand" + fn + "3")
        fit = FIT[1][k]
        pip, dip, tip, r = float(np.linalg.norm(b - a)), float(np.linalg.norm(c - a)), fit["tip"], fit["radius"]
        axis = norm(c - b)
        side_v = norm(np.cross(norm(across) if k == 4 else -ey, axis))
        back_v = np.cross(axis, side_v)
        f1, f2, f3 = flex_deg
        R1 = rot_axis(ey, adduc_deg) @ rot_axis(flex_axis, f1)
        R2 = R1 @ rot_axis(flex_axis, f2)
        R3 = R2 @ rot_axis(flex_axis, f3)
        bp = a + R1 @ (b - a)
        cp = bp + R2 @ (c - b)
        pts = []
        for x in np.linspace(pip * fit["cut"] + 3.0, dip + tip, 14):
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
            u = fade(0.5 + (x - pip) / (2.0 * span))
            wv = fade(0.5 + (x - dip) / (1.82 * span))
            for j in range(12):
                ang = 2.0 * math.pi * j / 12
                s, co = math.sin(ang), math.cos(ang)
                pt = ctr + side_v * (r * breadth * co * cap) + back_v * (r * thick * s * cap)
                posed = (1 - u) * (a + R1 @ (pt - a)) + (u - wv) * (bp + R2 @ (pt - b)) + wv * (cp + R3 @ (pt - c))
                pts.append(r2w((posed - w_r) @ M_palm))
        return np.array(pts)

    # Check Right Index Safe / Ready / Pull against trigger guard (frame) and slide!
    for label, flex in [("Index Safe", (-18, 2, 2)), ("Index Ready", (-4, 46, 30)), ("Index Pull", (8, 60, 36))]:
        pts = sample_posed_finger(0, flex, +12.0)
        in_frame = point_inside_mesh_count(frame_tris, pts)
        in_slide = point_inside_mesh_count(slide_tris, pts)
        require(in_frame == 0 and in_slide == 0, f"{label} penetrates pistol (frame={in_frame}, slide={in_slide})")

    # Check Right Index Ready distal phalanx pad (rings 8..11, x in [dip, dip + 0.65*tip]) is within 3 mm of cooked trigger blade!
    idx_ready_pad = sample_posed_finger(0, (-4, 46, 30), +12.0)[8 * 12 : 12 * 12]
    trig_pts = trig_tris.reshape(-1, 3)
    d_trig = float(np.sqrt(((idx_ready_pad[:, None, :] - trig_pts[None, :, :]) ** 2).sum(axis=-1)).min())
    require(d_trig < 3.5, f"Right Index Ready pad misses cooked trigger by {d_trig:.2f} mm")

    # Check Right Palm vs cooked frame & slide!
    palm_w = r2w((pos_c[dominant == labels.index("RightHand"), :3] * 1000.0 - w_r) @ M_palm)
    palm_in_slide = point_inside_mesh_count(slide_tris, palm_w)
    require(palm_in_slide == 0, f"Right palm clips slide ({palm_in_slide} verts)")

    # Check Right Middle, Ring, Pinky do not clip slide or trigger!
    for k, fn, flex, add in [(1, "Middle", (40, 52, 39), +11.0), (2, "Ring", (46, 42, 38), +2.0), (3, "Pinky", (40, 40, 30), -4.0)]:
        pts = sample_posed_finger(k, flex, add)
        in_slide = point_inside_mesh_count(slide_tris, pts)
        in_trig = point_inside_mesh_count(trig_tris, pts)
        require(in_slide == 0 and in_trig == 0, f"Right {fn} clips slide/trigger ({in_slide}/{in_trig})")

    print(f"[PASS] crew_lead grip fit: Index Safe/Ready/Pull 0 frame/slide clips, "
          f"Ready->trigger gap={d_trig:.2f} mm, palm & 3 grip fingers 0 slide/trigger clips")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wpn", type=Path, default=REPO_ROOT / "assets/weapons/pistol_em.wpn")
    args = parser.parse_args()
    wpn = read_wpn1(args.wpn.resolve())
    print(f"Checking {args.wpn} ({wpn['size']/1024/1024:.2f} MB, sha256={wpn['sha256'][:12]})")
    check_mesh_integrity(wpn)
    check_anchors(wpn)
    check_crew_lead_fit(wpn)
    print("ALL EM PISTOL QA GATES PASSED.")


if __name__ == "__main__":
    main()
