"""Wave 5 (Lot C2b — Final 8 Exolune Ribbon Habitats -> 100.0% Exolune City) native DX12 audit,
BEFORE/AFTER comparison, and F1-F12 route generator.

Audits the unified 100% Exolune Wave 5 city bank for:
  - Preservation of Wave 0 (4 houses), Wave 1 (5 ground PBR + 6 B1 + 8 E1), Wave 2 (12 B2 + 2 C1 + 3 C2a),
    Wave 3 (5 E2 transit & spaceport landmarks), and Wave 4 (6 D1/D2/D3 market, greenhouses, civic, water tower)
    -> 46 preserved models.
  - Lot C2b (final 8 ribbon habitats -> 54/54 city models = 100.0%):
    ribbon_helix (9F), ribbon_apartments (4F), ribbon_fan (6F), ribbon_twin_loft (6F),
    ribbon_cascade (6F), ribbon_tall (8F), ribbon_garden_steps (5F), ribbon_crown (7F).
"""
from pathlib import Path
import argparse
import json
import math
import sys

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from review_batch_native import BankContext, DEFAULT_GPU_LOCK, resolve_exe
from review_native import ROOT
from review_vague1_native import LOT_A_ROLES, LOT_B1_IDS, LOT_E1_CONTRACTS, PRESERVED_HOUSES
from review_vague2_native import LOT_B2_IDS, LOT_C1_IDS, LOT_C2A_IDS, capture_dx12
from review_vague3_native import LOT_E2_IDS
from review_vague4_native import LOT_D_IDS


LOT_C2B_CONTRACTS = {
    "ribbon_helix": {
        "dx": (20.4, 24.0),
        "dy": (19.0, 22.5),
        "lo_z": (-2.05, 0.05),
        "hi_z": (25.5, 29.0),
        "max_tris": 60000,
    },
    "ribbon_apartments": {
        "dx": (38.5, 44.0),
        "dy": (17.2, 20.5),
        "lo_z": (-2.05, 0.05),
        "hi_z": (15.8, 18.5),
        "max_tris": 60000,
    },
    "ribbon_fan": {
        "dx": (37.8, 43.4),
        "dy": (21.2, 25.0),
        "lo_z": (-2.05, 0.05),
        "hi_z": (19.4, 22.5),
        "max_tris": 60000,
    },
    "ribbon_twin_loft": {
        "dx": (33.8, 38.8),
        "dy": (18.4, 21.6),
        "lo_z": (-2.05, 0.05),
        "hi_z": (18.2, 21.2),
        "max_tris": 60000,
    },
    "ribbon_cascade": {
        "dx": (42.2, 48.2),
        "dy": (19.0, 22.2),
        "lo_z": (-2.05, 0.05),
        "hi_z": (19.4, 22.5),
        "max_tris": 60000,
    },
    "ribbon_tall": {
        "dx": (39.2, 45.0),
        "dy": (22.8, 26.6),
        "lo_z": (-2.05, 0.05),
        "hi_z": (28.0, 32.0),
        "max_tris": 60000,
    },
    "ribbon_garden_steps": {
        "dx": (46.8, 53.2),
        "dy": (21.0, 24.4),
        "lo_z": (-2.05, 0.05),
        "hi_z": (17.6, 20.6),
        "max_tris": 60000,
    },
    "ribbon_crown": {
        "dx": (41.6, 47.6),
        "dy": (33.4, 38.6),
        "lo_z": (-2.05, 0.05),
        "hi_z": (22.4, 25.8),
        "max_tris": 60000,
    },
}

LOT_C2B_IDS = list(LOT_C2B_CONTRACTS.keys())


def audit_bank(bank: Path) -> dict:
    """Strictly verify Wave 0..Wave 5 (ALL 54/54 AAA city models + 5 ground PBR scans) in a cooked unified bank."""
    library = json.loads((bank / "library.json").read_text(encoding="utf8"))
    materials = json.loads((bank / "materials.json").read_text(encoding="utf8"))
    layout = json.loads((bank / "layout.json").read_text(encoding="utf8"))
    by_id = {m["id"]: m for m in library["models"]}
    mat_by_name = {m["name"]: m for m in materials["materials"]}
    inst_counts = {}
    for inst in layout["instances"]:
        inst_counts[inst["id"]] = inst_counts.get(inst["id"], 0) + 1

    errors = []
    report = {
        "bank": str(bank),
        "total_instances": len(layout["instances"]),
        "lot_a": {},
        "lot_c2b": {},
        "preserved_counts": {},
        "errors": errors,
    }

    # Verify Lot A (5 ground PBR scans)
    for name, role in LOT_A_ROLES.items():
        m = mat_by_name.get(name)
        if not m or int(round(m["properties"][3])) != role or m["texture"][3] >= -0.5:
            errors.append(f"Lot A regression on {name}")
        else:
            report["lot_a"][name] = {"role": role, "layer": int(round(m["texture"][0]))}

    # Verify Wave 0..Wave 4 preserved models (46 models)
    prev_ids = (
        list(PRESERVED_HOUSES)
        + list(LOT_B1_IDS)
        + list(LOT_E1_CONTRACTS.keys())
        + list(LOT_B2_IDS)
        + list(LOT_C1_IDS)
        + list(LOT_C2A_IDS)
        + list(LOT_E2_IDS)
        + list(LOT_D_IDS)
    )
    for mid in prev_ids:
        m = by_id.get(mid)
        if not m or len(m["levels"]) != 5:
            errors.append(f"Previous wave regression on {mid}")
        else:
            report["preserved_counts"][mid] = inst_counts.get(mid, 0)

    # Verify Wave 5 (Lot C2b — final 8 ribbon habitats)
    for mid, contract in LOT_C2B_CONTRACTS.items():
        m = by_id.get(mid)
        if not m:
            errors.append(f"Lot C2b missing model: {mid}")
            continue
        lo, hi = m["bounds_z_up"]
        dx, dy = hi[0] - lo[0], hi[1] - lo[1]
        tris = [l["triangles"] for l in m["levels"]]
        if len(tris) != 5:
            errors.append(f"Lot C2b {mid}: expected 5 LODs, got {len(tris)}")
        if tris and tris[0] > contract["max_tris"]:
            errors.append(f"Lot C2b {mid}: LOD0={tris[0]} exceeds {contract['max_tris']} budget")
        if m.get("prop_instances", 0) <= 0:
            errors.append(f"Lot C2b {mid}: expected furnished props > 0")
        if m.get("walk_triangles", 0) <= 0 or m.get("wall_triangles", 0) <= 0:
            errors.append(f"Lot C2b {mid}: missing walk/wall collision mesh")
        if not (contract["dx"][0] <= dx <= contract["dx"][1]):
            errors.append(f"Lot C2b {mid}: width {dx:.2f} m outside {contract['dx']}")
        if not (contract["dy"][0] <= dy <= contract["dy"][1]):
            errors.append(f"Lot C2b {mid}: depth {dy:.2f} m outside {contract['dy']}")
        if not (contract["lo_z"][0] <= lo[2] <= contract["lo_z"][1]):
            errors.append(f"Lot C2b {mid}: lo[2]={lo[2]:.3f} m outside {contract['lo_z']}")
        if not (contract["hi_z"][0] <= hi[2] <= contract["hi_z"][1]):
            errors.append(f"Lot C2b {mid}: hi[2]={hi[2]:.2f} m outside {contract['hi_z']}")
        if inst_counts.get(mid, 0) <= 0:
            errors.append(f"Lot C2b {mid}: 0 instances placed in layout.json")

        report["lot_c2b"][mid] = {
            "instances": inst_counts.get(mid, 0),
            "levels": tris,
            "bounds_z_up": [[round(v, 3) for v in lo], [round(v, 3) for v in hi]],
            "size_m": [round(dx, 3), round(dy, 3), round(hi[2] - lo[2], 3)],
            "prop_instances": m.get("prop_instances", 0),
            "walk_triangles": m.get("walk_triangles", 0),
            "wall_triangles": m.get("wall_triangles", 0),
            "source_sha256": m["source_sha256"],
        }

    report["doors_count"] = library.get("doors_count", 0)
    if report["doors_count"] < 96:
        errors.append(f"Expected >= 96 CITYDOR1 interactive doors (66 prev + 32 Lot C2b), got {report['doors_count']}")

    if not layout.get("cables"):
        errors.append("No cable car lines placed in layout.json")
    if inst_counts.get("landing_pad", 0) < 2 or inst_counts.get("space_terminal", 0) < 1:
        errors.append("Spaceport platform missing space_terminal or landing_pad")

    report["passed"] = len(errors) == 0
    return report


def vague5_views(bank: Path):
    """Return list of (name, x, y, h_above_terrain, pitch_deg, heading_deg, sun_lat_off, sun_lon_off, label)."""
    ctx = BankContext(bank)
    layout = ctx.layout
    library = json.loads((bank / "library.json").read_text(encoding="utf8"))
    by_model = {m["id"]: m for m in library["models"]}

    DAY = (8.0, -24.0)
    DUSK = (-1.5, -78.0)
    views = []

    def add_look(name: str, cam_xyz, tgt_xyz, sun=DAY, label: str = ""):
        cx, cy, cz = cam_xyz
        tx, ty, tz = tgt_xyz
        ground_c = ctx.ground_world(cx, cy)
        h_above = max(0.35, cz - ground_c)
        horiz = max(0.25, math.hypot(tx - cx, ty - cy))
        pitch = math.degrees(math.atan2(cz - tz, horiz))
        heading = math.degrees(math.atan2(tx - cx, ty - cy))
        views.append((name, cx, cy, h_above, pitch, heading, sun[0], sun[1], label or name))

    def local_to_world(inst: dict, lx: float, ly: float, lz: float):
        x, y, z = inst["position"]
        yaw = inst["yaw"]
        c, s = math.cos(yaw), math.sin(yaw)
        return (x + lx * c - ly * s, y + lx * s + ly * c, z + lz)

    # Precompute obstacle footprints for automatic unobstructed camera selection
    obstacles = []
    for inst in layout["instances"]:
        m = by_model.get(inst["id"])
        if not m:
            continue
        lo, hi = m["bounds_z_up"]
        r = 0.52 * math.hypot(hi[0] - lo[0], hi[1] - lo[1])
        if r >= 4.0:
            obstacles.append((inst, inst["position"][0], inst["position"][1], inst["position"][2] + hi[2], r))

    def clearance_score(inst: dict, cam_l):
        wx, wy, wz = local_to_world(inst, *cam_l)
        best = 1e9
        for oinst, ox, oy, otop, orad in obstacles:
            if oinst is inst:
                continue
            if wz > otop + 4.0:
                continue
            d = math.hypot(wx - ox, wy - oy) - orad
            if d < best:
                best = d
        return best

    def pick_clear_inst_and_cams(mid: str, dist_y: float, off_x: float, cam_z: float, tgt_z: float):
        cands = [i for i in layout["instances"] if i["id"] == mid]
        best = None
        for inst in cands:
            c_day = (off_x, -dist_y, cam_z)
            c_dusk = (-off_x, -dist_y * 0.94, cam_z * 0.88)
            s_day = clearance_score(inst, c_day)
            s_dusk = clearance_score(inst, c_dusk)
            # Also try flipped angles if one side is tight
            if s_day < 4.0:
                alt = (-off_x * 1.25, -dist_y * 1.05, cam_z * 1.15)
                if clearance_score(inst, alt) > s_day:
                    c_day = alt
                    s_day = clearance_score(inst, alt)
            if s_dusk < 4.0:
                alt = (off_x * 1.25, -dist_y * 1.05, cam_z * 1.05)
                if clearance_score(inst, alt) > s_dusk:
                    c_dusk = alt
                    s_dusk = clearance_score(inst, alt)
            score = min(s_day, s_dusk) + 0.1 * (s_day + s_dusk)
            if best is None or score > best[0]:
                best = (score, inst, c_day, c_dusk)
        return best[1], best[2], best[3], (0.0, 0.0, tgt_z)

    specs = [
        ("ribbon_helix",        34.0, 14.0, 12.0, 12.0, (0.0, -6.2, 2.0),  (0.0, 4.0, 2.4)),
        ("ribbon_apartments",   42.0, 17.0,  9.5,  7.5, (0.0, -7.2, 2.0),  (0.0, 4.5, 2.4)),
        ("ribbon_fan",          44.0, 16.0, 11.0,  9.5, (0.0, -8.5, 2.0),  (0.0, 4.5, 2.4)),
        ("ribbon_twin_loft",    40.0, 15.0, 10.5,  9.0, (0.0, -8.0, 5.2),  (0.0, 4.0, 5.4)),
        ("ribbon_cascade",      46.0, 17.0, 11.0,  9.0, (0.0, -7.8, 2.0),  (0.0, 4.0, 2.4)),
        ("ribbon_tall",         48.0, 18.0, 14.0, 13.5, (0.0, -9.2, 2.0),  (0.0, 4.5, 2.5)),
        ("ribbon_garden_steps", 48.0, 18.0, 10.5,  8.5, (0.0, -8.8, 2.0),  (2.0, 4.0, 2.6)),
        ("ribbon_crown",        50.0, 19.0, 12.5, 11.0, (0.0, -10.0, 2.1), (0.0, 5.0, 2.8)),
    ]

    for mid, dist_y, off_x, cam_z, tgt_z, int_cam, int_tgt in specs:
        inst, c_day, c_dusk, tgt = pick_clear_inst_and_cams(mid, dist_y, off_x, cam_z, tgt_z)
        add_look(f"c2b_{mid}_day", local_to_world(inst, *c_day), local_to_world(inst, *tgt), DAY, f"C2b · {mid} (jour)")
        add_look(f"c2b_{mid}_dusk", local_to_world(inst, *c_dusk), local_to_world(inst, *tgt), DUSK, f"C2b · {mid} (crepuscule)")
        add_look(f"c2b_{mid}_interior", local_to_world(inst, *int_cam), local_to_world(inst, *int_tgt), DUSK, f"C2b · {mid} (interieur)")

    return layout, views


def build_contact_sheets(before_pngs: dict, after_pngs: dict, views: list, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    groups = [
        (
            "sheet_lot_c2b_towers.png",
            [v for v in views if any(v[0].startswith(f"c2b_{m}_") for m in ("ribbon_helix", "ribbon_tall", "ribbon_twin_loft")) and not v[0].endswith("_interior")],
        ),
        (
            "sheet_lot_c2b_waves.png",
            [v for v in views if any(v[0].startswith(f"c2b_{m}_") for m in ("ribbon_apartments", "ribbon_fan", "ribbon_cascade")) and not v[0].endswith("_interior")],
        ),
        (
            "sheet_lot_c2b_flagships.png",
            [v for v in views if any(v[0].startswith(f"c2b_{m}_") for m in ("ribbon_garden_steps", "ribbon_crown")) and not v[0].endswith("_interior")],
        ),
        (
            "sheet_lot_c2b_interiors.png",
            [v for v in views if v[0].endswith("_interior")],
        ),
    ]
    written = []
    tw, th = 640, 360
    pad_px = 12
    bar_h = 28
    for fname, gviews in groups:
        if not gviews:
            continue
        rows = len(gviews)
        cols = 2 if before_pngs else 1
        canvas = Image.new("RGB", (cols * tw + (cols + 1) * pad_px, rows * (th + bar_h) + (rows + 1) * pad_px), (18, 22, 26))
        draw = ImageDraw.Draw(canvas)
        for r, v in enumerate(gviews):
            name, label = v[0], v[-1]
            y0 = pad_px + r * (th + bar_h + pad_px)
            if before_pngs and name in before_pngs:
                im_b = Image.open(before_pngs[name]).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
                canvas.paste(im_b, (pad_px, y0 + bar_h))
                draw.text((pad_px + 6, y0 + 6), f"AVANT · {label}", fill=(220, 195, 160))
                ax = 2 * pad_px + tw
            else:
                ax = pad_px
            im_a = Image.open(after_pngs[name]).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            canvas.paste(im_a, (ax, y0 + bar_h))
            draw.text((ax + 6, y0 + 6), f"APRES AAA · {label}", fill=(160, 235, 190))
        dest = out_dir / fname
        canvas.save(dest)
        written.append(dest)
    return written


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bank", type=Path, required=True)
    p.add_argument("--before-bank", type=Path)
    p.add_argument("--before-dir", type=Path, help="Reuse already-captured BEFORE PNG directory")
    p.add_argument("--before-only", action="store_true", help="Capture ONLY BEFORE baseline from --bank into --out/before")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--exe", type=Path)
    p.add_argument("--size", default="1280 720")
    p.add_argument("--audit-only", action="store_true")
    p.add_argument("--route-out", type=Path)
    p.add_argument("--cmd-out", type=Path)
    p.add_argument("--lock", type=Path, default=DEFAULT_GPU_LOCK)
    a = p.parse_args()

    a.out.mkdir(parents=True, exist_ok=True)
    if a.before_only:
        exe = resolve_exe(a.exe)
        _, views = vague5_views(a.bank)
        print(f"Capturing BEFORE baseline ({len(views)} views) from {a.bank} ...", flush=True)
        capture_dx12(a.bank, views, a.out / "before", exe, a.size, a.lock, "vague5-before")
        print(f"BEFORE baseline complete in {a.out / 'before'}", flush=True)
        return

    report = audit_bank(a.bank)
    (a.out / "audit-vague5.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(f"Wave 5 bank audit: {'PASS' if report['passed'] else 'FAIL'} ({len(report['errors'])} error(s))", flush=True)
    for err in report["errors"]:
        print("  ERROR:", err, flush=True)
    if not report["passed"]:
        raise SystemExit(1)
    if a.audit_only:
        return

    exe = resolve_exe(a.exe)
    _, views = vague5_views(a.bank)
    before_pngs = {}
    if a.before_dir and a.before_dir.is_dir():
        for v in views:
            png = a.before_dir / f"{v[0]}.png"
            if png.is_file():
                before_pngs[v[0]] = png
        print(f"Reused {len(before_pngs)}/{len(views)} BEFORE PNGs from {a.before_dir}", flush=True)
    elif a.before_bank:
        print(f"Capturing BEFORE baseline ({len(views)} views) from {a.before_bank} ...", flush=True)
        before_pngs, _ = capture_dx12(a.before_bank, views, a.out / "before", exe, a.size, a.lock, "vague5-before")

    print(f"Capturing AFTER Wave 5 ({len(views)} views) from {a.bank} ...", flush=True)
    after_pngs, actual_route = capture_dx12(a.bank, views, a.out / "after", exe, a.size, a.lock, "vague5-after")
    sheets = build_contact_sheets(before_pngs, after_pngs, views, a.out / "compare")
    print("Contact sheets written:", [str(s) for s in sheets], flush=True)

    f12_pick = [
        "c2b_ribbon_helix_day",
        "c2b_ribbon_apartments_day",
        "c2b_ribbon_fan_day",
        "c2b_ribbon_twin_loft_day",
        "c2b_ribbon_twin_loft_interior",
        "c2b_ribbon_cascade_day",
        "c2b_ribbon_tall_day",
        "c2b_ribbon_garden_steps_day",
        "c2b_ribbon_garden_steps_interior",
        "c2b_ribbon_crown_day",
        "c2b_ribbon_crown_dusk",
        "c2b_ribbon_crown_interior",
    ]
    by_name = {v[0]: line for v, line in zip(views, actual_route)}
    f12_lines = [by_name[k] for k in f12_pick if k in by_name]

    if a.route_out:
        a.route_out.parent.mkdir(parents=True, exist_ok=True)
        a.route_out.write_text("\n".join(f12_lines) + "\n", encoding="utf8")
        print(f"F1-F12 route written: {a.route_out} ({len(f12_lines)} stops)", flush=True)

    if a.cmd_out:
        rel_route = a.route_out.relative_to(ROOT) if a.route_out and a.route_out.is_relative_to(ROOT) else a.route_out
        cmd_text = (
            "@echo off\n"
            f'cd /d "{ROOT}"\n'
            f'powershell -NoProfile -ExecutionPolicy Bypass -File tools\\lance.ps1 '
            f'-Ville "{a.bank}" '
            f'-Parcours {rel_route} -DepartTest 1 -Camera libre -Resolution fenetre -SansNuages\n'
        )
        a.cmd_out.parent.mkdir(parents=True, exist_ok=True)
        a.cmd_out.write_text(cmd_text, encoding="utf8")
        print(f"Quick-launch CMD written: {a.cmd_out}", flush=True)


if __name__ == "__main__":
    main()
