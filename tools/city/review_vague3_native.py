"""Wave 3 (Lot E2 — 5 Transit & Spaceport Landmarks) native DX12 audit, BEFORE/AFTER comparison, and F1-F12 route generator.

Audits the unified Wave 3 city bank for:
  - Preservation of Wave 0 (4 houses), Wave 1 (5 ground PBR + 6 B1 + 8 E1), and Wave 2 (12 B2 + 2 C1 + 3 C2a).
  - Lot E2: 5 furnished walkable transit & spaceport landmark buildings:
      cable_station (4), garden_station (3), interlaced_station (1),
      asymmetric_hangar (2), space_terminal (1) -> 100% of transit & spaceport.
  - Strict settlement.py placement contracts (lo[2]=0 on stations/terminal, bullwheel/rail/spaceport bounds).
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
from review_vague2_native import LOT_B2_IDS, LOT_C1_IDS, LOT_C2A_IDS, capture_dx12, pick_instance


LOT_E2_CONTRACTS = {
    "cable_station": {
        "dx": (21.6, 22.4),
        "dy": (19.0, 20.1),
        "lo_z": (-0.05, 0.05),
        "hi_z": (10.70, 11.10),
        "min_doors": 2,
    },
    "garden_station": {
        "dx": (32.2, 35.4),
        "dy": (29.2, 32.3),
        "lo_z": (-0.05, 0.05),
        "hi_z": (29.50, 30.50),
        "min_doors": 2,
    },
    "interlaced_station": {
        "dx": (52.0, 57.2),
        "dy": (41.2, 45.4),
        "lo_z": (-0.05, 0.05),
        "hi_z": (29.50, 30.50),
        "min_doors": 3,
    },
    "asymmetric_hangar": {
        "dx": (29.8, 32.9),
        "dy": (29.6, 32.8),
        "lo_z": (-2.10, 0.05),
        "hi_z": (13.50, 14.50),
        "min_doors": 2,
    },
    "space_terminal": {
        "dx": (63.7, 65.7),
        "dy": (47.5, 49.1),
        "lo_z": (-0.05, 0.05),
        "hi_z": (12.60, 13.45),
        "min_doors": 3,
    },
}

LOT_E2_IDS = list(LOT_E2_CONTRACTS.keys())


def audit_bank(bank: Path) -> dict:
    """Strictly verify Wave 0 + Wave 1 + Wave 2 + Wave 3 (Lot E2) in a cooked unified bank."""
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
        "lot_e2": {},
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

    # Verify Wave 0 + Wave 1 + Wave 2 preserved models (35 models)
    prev_ids = list(PRESERVED_HOUSES) + list(LOT_B1_IDS) + list(LOT_E1_CONTRACTS.keys()) + list(LOT_B2_IDS) + list(LOT_C1_IDS) + list(LOT_C2A_IDS)
    for mid in prev_ids:
        m = by_id.get(mid)
        if not m or len(m["levels"]) != 5:
            errors.append(f"Previous wave regression on {mid}")
        else:
            report["preserved_counts"][mid] = inst_counts.get(mid, 0)

    # Verify Lot E2 (5 major transit & spaceport furnished buildings)
    for mid, contract in LOT_E2_CONTRACTS.items():
        m = by_id.get(mid)
        if not m:
            errors.append(f"Lot E2 missing model: {mid}")
            continue
        lo, hi = m["bounds_z_up"]
        dx, dy = hi[0] - lo[0], hi[1] - lo[1]
        tris = [l["triangles"] for l in m["levels"]]
        if len(tris) != 5:
            errors.append(f"Lot E2 {mid}: expected 5 LODs, got {len(tris)}")
        if tris and tris[0] > 60000:
            errors.append(f"Lot E2 {mid}: LOD0={tris[0]} exceeds 60,000 budget")
        if m.get("prop_instances", 0) <= 0:
            errors.append(f"Lot E2 {mid}: expected furnished props > 0")
        if m.get("walk_triangles", 0) <= 0 or m.get("wall_triangles", 0) <= 0:
            errors.append(f"Lot E2 {mid}: missing walk/wall collision mesh")
        if not (contract["dx"][0] <= dx <= contract["dx"][1]):
            errors.append(f"Lot E2 {mid}: width {dx:.2f} m outside {contract['dx']}")
        if not (contract["dy"][0] <= dy <= contract["dy"][1]):
            errors.append(f"Lot E2 {mid}: depth {dy:.2f} m outside {contract['dy']}")
        if not (contract["lo_z"][0] <= lo[2] <= contract["lo_z"][1]):
            errors.append(f"Lot E2 {mid}: lo[2]={lo[2]:.3f} m outside {contract['lo_z']}")
        if not (contract["hi_z"][0] <= hi[2] <= contract["hi_z"][1]):
            errors.append(f"Lot E2 {mid}: hi[2]={hi[2]:.2f} m outside {contract['hi_z']}")
        if inst_counts.get(mid, 0) <= 0:
            errors.append(f"Lot E2 {mid}: 0 instances placed in layout.json")

        report["lot_e2"][mid] = {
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
    if report["doors_count"] < 42:
        errors.append(f"Expected >= 42 CITYDOR1 interactive doors (31 prev + >=11 Lot E2), got {report['doors_count']}")

    # Verify spaceport & cable car integrity in layout.json
    if not layout.get("cables"):
        errors.append("No cable car lines placed in layout.json")
    if inst_counts.get("landing_pad", 0) < 2 or inst_counts.get("space_terminal", 0) < 1:
        errors.append("Spaceport platform missing space_terminal or landing_pad")

    report["passed"] = len(errors) == 0
    return report


def vague3_views(bank: Path):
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

    # Pick deterministic instances in layout order
    by_type = {}
    for inst in layout["instances"]:
        by_type.setdefault(inst["id"], []).append(inst)

    cs0 = by_type["cable_station"][0]
    cs1 = by_type["cable_station"][1] if len(by_type["cable_station"]) > 1 else cs0
    gs0 = by_type["garden_station"][0]
    gs1 = by_type["garden_station"][1] if len(by_type["garden_station"]) > 1 else gs0
    is0 = by_type["interlaced_station"][0]
    ah0 = by_type["asymmetric_hangar"][0]
    st0 = by_type["space_terminal"][0]

    # --- Stations (cable_station, garden_station, interlaced_station) ---
    add_local("e2_cable_station_day", cs0, (18.0, -24.0, 8.0), (0.0, 0.0, 4.5), DAY, "E2 · cable_station (jour)")
    add_local("e2_cable_station_dusk", cs0, (-16.0, -22.0, 5.5), (0.0, 0.0, 4.2), DUSK, "E2 · cable_station (crepuscule)")
    add_local("e2_cable_station_top_cables", cs1, (-26.0, -14.0, 9.5), (0.0, 0.0, 5.4), DAY, "E2 · cable_station haute (cables -X)")

    add_local("e2_garden_station_day", gs0, (24.0, -34.0, 14.0), (0.0, 0.0, 14.5), DAY, "E2 · garden_station (jour)")
    add_local("e2_garden_station_dusk", gs0, (-22.0, -30.0, 11.0), (0.0, 0.0, 13.5), DUSK, "E2 · garden_station (crepuscule)")
    add_local("e2_garden_station_rail", gs1, (38.0, -8.0, 22.0), (0.0, 0.0, 21.5), DAY, "E2 · garden_station (tunnel rail)")

    add_local("e2_interlaced_station_day", is0, (34.0, -46.0, 17.0), (0.0, 0.0, 15.0), DAY, "E2 · interlaced_station (jour)")
    add_local("e2_interlaced_station_dusk", is0, (-34.0, -42.0, 14.0), (0.0, 0.0, 14.0), DUSK, "E2 · interlaced_station (crepuscule)")
    add_local("e2_interlaced_station_rail", is0, (36.0, -12.0, 22.0), (0.0, 0.0, 21.5), DAY, "E2 · interlaced_station (tunnel rail)")

    # --- Spaceport (asymmetric_hangar, space_terminal) ---
    # asymmetric_hangar front open shuttle bay & flight-control glazing face -Y (toward the spaceport pads!)
    add_local("e2_hangar_day", ah0, (22.0, -32.0, 9.5), (0.0, 0.0, 5.5), DAY, "E2 · asymmetric_hangar (jour)")
    add_local("e2_hangar_dusk", ah0, (-18.0, -28.0, 6.5), (0.0, 0.0, 4.8), DUSK, "E2 · asymmetric_hangar (crepuscule)")
    add_local("e2_hangar_bay_close", ah0, (5.5, -24.0, 4.2), (5.5, 6.0, 5.5), DAY, "E2 · asymmetric_hangar (baie & pont roulant)")

    add_local("e2_terminal_day", st0, (28.0, -56.0, 13.0), (0.0, 0.0, 5.5), DAY, "E2 · space_terminal airside (jour)")
    add_local("e2_terminal_dusk", st0, (-24.0, -50.0, 9.5), (0.0, 0.0, 5.2), DUSK, "E2 · space_terminal airside (crepuscule)")
    add_local("e2_terminal_landside", st0, (-28.0, 52.0, 12.0), (0.0, 0.0, 5.5), DAY, "E2 · space_terminal ville (jour)")

    # --- Walk-level / Close Interior Previews ---
    add_local("e2_cable_interior", cs0, (4.2, -4.4, 2.3), (-3.5, 0.0, 3.8), DUSK, "E2 · cable_station (quai & roue)")
    add_local("e2_garden_interior", gs0, (0.0, -14.0, 2.2), (0.0, 2.0, 6.0), DUSK, "E2 · garden_station (parvis & rampe)")
    add_local("e2_interlaced_interior", is0, (-6.0, -18.0, 2.4), (4.0, 2.0, 7.5), DUSK, "E2 · interlaced_station (atrium & verrieres)")
    add_local("e2_hangar_interior", ah0, (5.0, -11.5, 2.4), (-2.0, 5.0, 4.8), DUSK, "E2 · asymmetric_hangar (interieur baie)")
    add_local("e2_terminal_interior", st0, (0.0, -18.0, 2.4), (0.0, 6.0, 4.2), DUSK, "E2 · space_terminal (hall depart)")

    return layout, views


def build_contact_sheets(before_pngs: dict, after_pngs: dict, views: list, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    groups = [
        ("sheet_lot_e2_stations.png", [v for v in views if any(v[0].startswith(p) for p in ("e2_cable_station_", "e2_garden_station_", "e2_interlaced_station_"))]),
        ("sheet_lot_e2_spaceport.png", [v for v in views if any(v[0].startswith(p) for p in ("e2_hangar_", "e2_terminal_")) and not v[0].endswith("_interior")]),
        ("sheet_lot_e2_interiors.png", [v for v in views if v[0].endswith("_interior")]),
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
    p.add_argument("--filter", default="", help="Optional substring filter on view names (for targeted --before-only recapture)")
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
        _, views = vague3_views(a.bank)
        if a.filter:
            views = [v for v in views if a.filter in v[0]]
        print(f"Capturing BEFORE baseline ({len(views)} views) from {a.bank} ...", flush=True)
        capture_dx12(a.bank, views, a.out / "before", exe, a.size, a.lock, "vague3-before")
        print(f"BEFORE baseline complete in {a.out / 'before'}", flush=True)
        return

    report = audit_bank(a.bank)
    (a.out / "audit-vague3.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(f"Wave 3 bank audit: {'PASS' if report['passed'] else 'FAIL'} ({len(report['errors'])} error(s))", flush=True)
    for err in report["errors"]:
        print("  ERROR:", err, flush=True)
    if not report["passed"]:
        raise SystemExit(1)
    if a.audit_only:
        return

    exe = resolve_exe(a.exe)
    _, views = vague3_views(a.bank)
    before_pngs = {}
    if a.before_dir and a.before_dir.is_dir():
        for v in views:
            png = a.before_dir / f"{v[0]}.png"
            if png.is_file():
                before_pngs[v[0]] = png
        print(f"Reused {len(before_pngs)}/{len(views)} BEFORE PNGs from {a.before_dir}", flush=True)
    elif a.before_bank:
        print(f"Capturing BEFORE baseline ({len(views)} views) from {a.before_bank} ...", flush=True)
        before_pngs, _ = capture_dx12(a.before_bank, views, a.out / "before", exe, a.size, a.lock, "vague3-before")

    print(f"Capturing AFTER Wave 3 ({len(views)} views) from {a.bank} ...", flush=True)
    after_pngs, actual_route = capture_dx12(a.bank, views, a.out / "after", exe, a.size, a.lock, "vague3-after")
    sheets = build_contact_sheets(before_pngs, after_pngs, views, a.out / "compare")
    print("Contact sheets written:", [str(s) for s in sheets], flush=True)

    f12_pick = [
        "e2_terminal_day",
        "e2_terminal_dusk",
        "e2_terminal_interior",
        "e2_hangar_day",
        "e2_hangar_dusk",
        "e2_hangar_bay_close",
        "e2_interlaced_station_day",
        "e2_interlaced_station_dusk",
        "e2_garden_station_day",
        "e2_garden_station_rail",
        "e2_cable_station_day",
        "e2_cable_station_dusk",
    ]
    by_name = {v[0]: line for v, line in zip(views, actual_route)}
    f12_lines = [by_name[k] for k in f12_pick if k in by_name]
    if a.route_out:
        a.route_out.parent.mkdir(parents=True, exist_ok=True)
        a.route_out.write_text("\n".join(f12_lines) + "\n", encoding="utf8")
        print(f"F1-F12 route written: {a.route_out} ({len(f12_lines)} stops)", flush=True)
    if a.cmd_out:
        a.cmd_out.parent.mkdir(parents=True, exist_ok=True)
        rel_route = a.route_out.relative_to(ROOT) if a.route_out and a.route_out.is_relative_to(ROOT) else (a.route_out or Path("tools/tests/2026-12-14-vague3-e2.txt"))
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
