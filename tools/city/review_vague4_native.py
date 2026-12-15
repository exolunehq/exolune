"""Wave 4 (Lots D1, D2 & D3 — Market, Twin Greenhouses, Civic Halls & Water Tower) native DX12 audit,
BEFORE/AFTER comparison, and F1-F12 route generator.

Audits the unified Wave 4 city bank for:
  - Preservation of Wave 0 (4 houses), Wave 1 (5 ground PBR + 6 B1 + 8 E1), Wave 2 (12 B2 + 2 C1 + 3 C2a),
    and Wave 3 (5 E2 transit & spaceport landmarks) -> 40 preserved models.
  - Lot D1: community_market (21 inst., 1F walkable open-air solar market pavilion).
  - Lot D2: greenhouse_long (6 inst.), nested_greenhouse (4 inst.) -> 100% greenhouses.
  - Lot D3: civic_petals (2 inst., 2F), civic_workshop (2 inst., 2F), water_tower (11 inst., exterior) -> 100% civic/utilities.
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


LOT_D_CONTRACTS = {
    "community_market": {
        "dx": (19.4, 21.6),
        "dy": (19.7, 21.8),
        "lo_z": (-0.05, 0.05),
        "hi_z": (7.10, 7.90),
        "walkable": True,
        "max_tris": 60000,
    },
    "greenhouse_long": {
        "dx": (15.9, 17.7),
        "dy": (43.5, 48.2),
        "lo_z": (-0.05, 0.05),
        "hi_z": (8.05, 8.95),
        "walkable": True,
        "max_tris": 60000,
    },
    "nested_greenhouse": {
        "dx": (25.7, 28.5),
        "dy": (25.7, 28.5),
        "lo_z": (-0.05, 0.05),
        "hi_z": (8.55, 9.50),
        "walkable": True,
        "max_tris": 60000,
    },
    "civic_petals": {
        "dx": (34.4, 38.2),
        "dy": (27.3, 30.3),
        "lo_z": (-0.05, 0.05),
        "hi_z": (11.40, 12.60),
        "walkable": True,
        "max_tris": 60000,
    },
    "civic_workshop": {
        "dx": (27.6, 30.6),
        "dy": (27.4, 30.4),
        "lo_z": (-0.05, 0.05),
        "hi_z": (10.45, 11.55),
        "walkable": True,
        "max_tris": 60000,
    },
    "water_tower": {
        "dx": (14.5, 16.2),
        "dy": (12.5, 13.9),
        "lo_z": (-0.05, 0.05),
        "hi_z": (14.25, 15.75),
        "walkable": False,
        "max_tris": 50000,
    },
}

LOT_D_IDS = list(LOT_D_CONTRACTS.keys())


def audit_bank(bank: Path) -> dict:
    """Strictly verify Wave 0..Wave 4 (46 AAA models + 5 ground PBR scans) in a cooked unified bank."""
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
        "lot_d": {},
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

    # Verify Wave 0 + Wave 1 + Wave 2 + Wave 3 preserved models (40 models)
    prev_ids = (
        list(PRESERVED_HOUSES)
        + list(LOT_B1_IDS)
        + list(LOT_E1_CONTRACTS.keys())
        + list(LOT_B2_IDS)
        + list(LOT_C1_IDS)
        + list(LOT_C2A_IDS)
        + list(LOT_E2_IDS)
    )
    for mid in prev_ids:
        m = by_id.get(mid)
        if not m or len(m["levels"]) != 5:
            errors.append(f"Previous wave regression on {mid}")
        else:
            report["preserved_counts"][mid] = inst_counts.get(mid, 0)

    # Verify Wave 4 (Lots D1, D2 & D3)
    for mid, contract in LOT_D_CONTRACTS.items():
        m = by_id.get(mid)
        if not m:
            errors.append(f"Lot D missing model: {mid}")
            continue
        lo, hi = m["bounds_z_up"]
        dx, dy = hi[0] - lo[0], hi[1] - lo[1]
        tris = [l["triangles"] for l in m["levels"]]
        if len(tris) != 5:
            errors.append(f"Lot D {mid}: expected 5 LODs, got {len(tris)}")
        if tris and tris[0] > contract["max_tris"]:
            errors.append(f"Lot D {mid}: LOD0={tris[0]} exceeds {contract['max_tris']} budget")
        if contract["walkable"]:
            if m.get("prop_instances", 0) <= 0:
                errors.append(f"Lot D {mid}: expected furnished props > 0")
            if m.get("walk_triangles", 0) <= 0 or m.get("wall_triangles", 0) <= 0:
                errors.append(f"Lot D {mid}: missing walk/wall collision mesh")
        if not (contract["dx"][0] <= dx <= contract["dx"][1]):
            errors.append(f"Lot D {mid}: width {dx:.2f} m outside {contract['dx']}")
        if not (contract["dy"][0] <= dy <= contract["dy"][1]):
            errors.append(f"Lot D {mid}: depth {dy:.2f} m outside {contract['dy']}")
        if not (contract["lo_z"][0] <= lo[2] <= contract["lo_z"][1]):
            errors.append(f"Lot D {mid}: lo[2]={lo[2]:.3f} m outside {contract['lo_z']}")
        if not (contract["hi_z"][0] <= hi[2] <= contract["hi_z"][1]):
            errors.append(f"Lot D {mid}: hi[2]={hi[2]:.2f} m outside {contract['hi_z']}")
        if inst_counts.get(mid, 0) <= 0:
            errors.append(f"Lot D {mid}: 0 instances placed in layout.json")

        report["lot_d"][mid] = {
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
    if report["doors_count"] < 65:
        errors.append(f"Expected >= 65 CITYDOR1 interactive doors (50 prev + 15 Lot D), got {report['doors_count']}")

    if not layout.get("cables"):
        errors.append("No cable car lines placed in layout.json")
    if inst_counts.get("landing_pad", 0) < 2 or inst_counts.get("space_terminal", 0) < 1:
        errors.append("Spaceport platform missing space_terminal or landing_pad")

    report["passed"] = len(errors) == 0
    return report


def vague4_views(bank: Path):
    """Return list of (name, x, y, h_above_terrain, pitch_deg, heading_deg, sun_lat_off, sun_lon_off, label)."""
    ctx = BankContext(bank)
    layout = ctx.layout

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

    def add_local(name: str, inst: dict, cam_l, tgt_l, sun=DAY, label: str = ""):
        add_look(name, local_to_world(inst, *cam_l), local_to_world(inst, *tgt_l), sun=sun, label=label)

    by_type = {}
    for inst in layout["instances"]:
        by_type.setdefault(inst["id"], []).append(inst)

    mk0 = by_type["community_market"][0]
    gl0 = by_type["greenhouse_long"][0]
    ng0 = by_type["nested_greenhouse"][0]
    cp0 = by_type["civic_petals"][0]
    cw0 = by_type["civic_workshop"][0]
    wt0 = by_type["water_tower"][0]

    # --- Lot D1: community_market ---
    add_local("d1_market_day", mk0, (16.0, -18.5, 5.2), (0.0, 0.0, 2.8), DAY, "D1 · community_market (jour)")
    add_local("d1_market_dusk", mk0, (-15.0, -17.5, 4.5), (0.0, 0.0, 2.5), DUSK, "D1 · community_market (crepuscule)")
    add_local("d1_market_interior", mk0, (0.0, -9.5, 2.0), (0.0, 4.0, 2.6), DUSK, "D1 · community_market (allees & etals)")

    # --- Lot D2: greenhouse_long & nested_greenhouse ---
    add_local("d2_greenhouse_long_day", gl0, (-22.0, -30.0, 8.8), (0.0, -2.0, 3.0), DAY, "D2 · greenhouse_long (jour)")
    add_local("d2_greenhouse_long_dusk", gl0, (-14.0, -32.0, 5.2), (0.0, -6.0, 2.8), DUSK, "D2 · greenhouse_long (crepuscule)")
    add_local("d2_greenhouse_long_interior", gl0, (-1.8, -18.5, 2.0), (-1.2, 6.0, 2.4), DUSK, "D2 · greenhouse_long (bacs hydroponiques)")

    add_local("d2_nested_greenhouse_day", ng0, (17.5, -26.0, 6.8), (0.0, 0.0, 3.4), DAY, "D2 · nested_greenhouse (jour)")
    add_local("d2_nested_greenhouse_dusk", ng0, (-16.0, -24.5, 5.5), (0.0, 0.0, 3.2), DUSK, "D2 · nested_greenhouse (crepuscule)")
    add_local("d2_nested_greenhouse_interior", ng0, (-4.2, -10.0, 2.0), (-2.0, 5.0, 2.6), DUSK, "D2 · nested_greenhouse (double dome)")

    # --- Lot D3: civic_petals, civic_workshop & water_tower ---
    add_local("d3_civic_petals_day", cp0, (16.0, -32.0, 8.2), (0.0, 0.0, 4.8), DAY, "D3 · civic_petals (jour)")
    add_local("d3_civic_petals_dusk", cp0, (-14.0, -30.0, 6.8), (0.0, 0.0, 4.5), DUSK, "D3 · civic_petals (crepuscule)")
    add_local("d3_civic_petals_interior", cp0, (-1.0, -11.0, 2.2), (0.0, 6.0, 4.2), DUSK, "D3 · civic_petals (escalier & bibliotheque)")

    add_local("d3_civic_workshop_day", cw0, (14.5, -28.0, 7.2), (0.0, 0.0, 4.2), DAY, "D3 · civic_workshop (jour)")
    add_local("d3_civic_workshop_dusk", cw0, (-13.5, -26.5, 6.0), (0.0, 0.0, 4.0), DUSK, "D3 · civic_workshop (crepuscule)")
    add_local("d3_civic_workshop_interior", cw0, (0.0, -8.5, 2.1), (1.0, 6.0, 3.2), DUSK, "D3 · civic_workshop (fablab & mezzanine)")

    add_local("d3_water_tower_day", wt0, (11.5, -18.5, 8.0), (0.0, 0.0, 7.8), DAY, "D3 · water_tower (jour)")
    add_local("d3_water_tower_dusk", wt0, (-10.5, -17.5, 7.2), (0.0, 0.0, 8.2), DUSK, "D3 · water_tower (crepuscule)")
    add_local("d3_water_tower_cistern", wt0, (10.5, -12.0, 12.2), (0.0, 0.0, 11.8), DAY, "D3 · water_tower (citerne & eau)")

    return layout, views


def build_contact_sheets(before_pngs: dict, after_pngs: dict, views: list, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    groups = [
        (
            "sheet_lot_d1_d2_market_greenhouses.png",
            [v for v in views if v[0].startswith(("d1_market_", "d2_greenhouse_long_", "d2_nested_greenhouse_")) and not v[0].endswith("_interior")],
        ),
        (
            "sheet_lot_d3_civic_water_tower.png",
            [v for v in views if v[0].startswith(("d3_civic_petals_", "d3_civic_workshop_", "d3_water_tower_")) and not v[0].endswith("_interior")],
        ),
        (
            "sheet_lot_d_interiors.png",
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
        _, views = vague4_views(a.bank)
        print(f"Capturing BEFORE baseline ({len(views)} views) from {a.bank} ...", flush=True)
        capture_dx12(a.bank, views, a.out / "before", exe, a.size, a.lock, "vague4-before")
        print(f"BEFORE baseline complete in {a.out / 'before'}", flush=True)
        return

    report = audit_bank(a.bank)
    (a.out / "audit-vague4.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(f"Wave 4 bank audit: {'PASS' if report['passed'] else 'FAIL'} ({len(report['errors'])} error(s))", flush=True)
    for err in report["errors"]:
        print("  ERROR:", err, flush=True)
    if not report["passed"]:
        raise SystemExit(1)
    if a.audit_only:
        return

    exe = resolve_exe(a.exe)
    _, views = vague4_views(a.bank)
    before_pngs = {}
    if a.before_dir and a.before_dir.is_dir():
        for v in views:
            png = a.before_dir / f"{v[0]}.png"
            if png.is_file():
                before_pngs[v[0]] = png
        print(f"Reused {len(before_pngs)}/{len(views)} BEFORE PNGs from {a.before_dir}", flush=True)
    elif a.before_bank:
        print(f"Capturing BEFORE baseline ({len(views)} views) from {a.before_bank} ...", flush=True)
        before_pngs, _ = capture_dx12(a.before_bank, views, a.out / "before", exe, a.size, a.lock, "vague4-before")

    print(f"Capturing AFTER Wave 4 ({len(views)} views) from {a.bank} ...", flush=True)
    after_pngs, actual_route = capture_dx12(a.bank, views, a.out / "after", exe, a.size, a.lock, "vague4-after")
    sheets = build_contact_sheets(before_pngs, after_pngs, views, a.out / "compare")
    print("Contact sheets written:", [str(s) for s in sheets], flush=True)

    f12_pick = [
        "d1_market_day",
        "d1_market_dusk",
        "d2_greenhouse_long_day",
        "d2_greenhouse_long_interior",
        "d2_nested_greenhouse_day",
        "d2_nested_greenhouse_dusk",
        "d3_civic_petals_day",
        "d3_civic_petals_interior",
        "d3_civic_workshop_day",
        "d3_civic_workshop_interior",
        "d3_water_tower_day",
        "d3_water_tower_dusk",
    ]
    by_name = {v[0]: line for v, line in zip(views, actual_route)}
    f12_lines = [by_name[k] for k in f12_pick if k in by_name]
    if a.route_out:
        a.route_out.parent.mkdir(parents=True, exist_ok=True)
        a.route_out.write_text("\n".join(f12_lines) + "\n", encoding="utf8")
        print(f"F1-F12 route written: {a.route_out} ({len(f12_lines)} stops)", flush=True)
    if a.cmd_out:
        a.cmd_out.parent.mkdir(parents=True, exist_ok=True)
        rel_route = (
            a.route_out.relative_to(ROOT)
            if a.route_out and a.route_out.is_relative_to(ROOT)
            else (a.route_out or Path("tools/tests/2026-12-15-vague4-d1-d2-d3.txt"))
        )
        cmd = (
            "@echo off\n"
            f'cd /d "{ROOT}"\n'
            f'powershell -NoProfile -ExecutionPolicy Bypass -File tools\\lance.ps1 -Ville "{a.bank}" '
            f'-Parcours {str(rel_route).replace("/", "\\\\")} -DepartTest 1 -Camera libre -Resolution fenetre -SansNuages\n'
        )
        a.cmd_out.write_text(cmd, encoding="utf8")
        print(f"Quick-launch CMD written: {a.cmd_out}", flush=True)


if __name__ == "__main__":
    main()
