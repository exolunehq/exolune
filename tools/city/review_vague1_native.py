"""Wave 1 (Lots A, B1, E1) native DX12 audit, BEFORE/AFTER visual comparison, and F1-F12 route generator.

Audits the cooked city bank for:
  - Lot A: 5 ground PBR materials (permeable, path_border, common_paving, masonry, crop) in CITYATL1 (2K BC1/BC5).
  - Lot B1: 6 urban furniture models (growing_bed, planted_bench, agri_canopy, planted_bench_wild, insect_hotel, rain_garden).
  - Lot E1: 8 transit & spaceport models (canopy_guideway, viaduct_ring, cable_pylon, landing_pad, runway_beacon,
            panoramic_train, cable_cabin, civil_shuttle) with strict attachment-contract tolerances.
  - Preservation of all 4 furnished AAA houses + 11 CITYDOR1 interactive doors.

Captures pixel-aligned DX12 screenshots (optionally comparing --before-bank vs --bank), builds
BEFORE/AFTER contact sheets for visual inspection, and writes an F1-F12 in-flight review route.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from review_batch_native import BankContext, DEFAULT_GPU_LOCK, gpu_lock, resolve_exe, resolve_scans
from review_native import ROOT, geographical, sha


LOT_A_ROLES = {
    "permeable": 12,
    "path_border": 13,
    "common_paving": 14,
    "masonry": 26,
    "crop": 27,
}

LOT_B1_IDS = [
    "growing_bed",
    "planted_bench",
    "agri_canopy",
    "planted_bench_wild",
    "insect_hotel",
    "rain_garden",
]

LOT_B1_PLANTED = {"growing_bed", "planted_bench", "planted_bench_wild", "rain_garden"}

LOT_E1_CONTRACTS = {
    "canopy_guideway": {"dx": (13.50, 0.08), "zlo": (-0.69, 0.05), "zhi": (0.69, 0.05), "max_tris": 12000},
    "viaduct_ring": {"dy": (30.50, 1.50), "zlo": (0.00, 0.15), "zhi": (27.00, 0.40), "max_tris": 35000},
    "cable_pylon": {"dx": (24.98, 0.50), "zlo": (0.00, 0.15), "zhi": (24.00, 0.35), "max_tris": 30000},
    "landing_pad": {"dx": (30.00, 0.50), "zlo": (0.00, 0.15), "zhi": (4.56, 0.20), "max_tris": 35000},
    "runway_beacon": {"zlo": (0.00, 0.10), "zhi": (3.00, 0.20), "max_tris": 12000},
    "panoramic_train": {"dx": (16.97, 0.40), "zlo": (-5.30, 0.20), "zhi": (0.00, 0.05), "max_tris": 55000},
    "cable_cabin": {"dx": (3.60, 0.20), "zlo": (0.00, 0.05), "zhi": (2.85, 0.10), "max_tris": 12000},
    "civil_shuttle": {"dx": (16.00, 0.45), "zlo": (0.00, 0.05), "zhi": (6.68, 0.30), "max_tris": 58000},
}

PRESERVED_HOUSES = ("shell_house", "patio_house", "shell_duplex", "shell_tall")


def audit_bank(bank: Path) -> dict:
    """Strictly verify Lot A, Lot B1, Lot E1, and preserved AAA houses in a cooked bank."""
    library = json.loads((bank / "library.json").read_text(encoding="utf8"))
    materials = json.loads((bank / "materials.json").read_text(encoding="utf8"))
    layout = json.loads((bank / "layout.json").read_text(encoding="utf8"))
    by_id = {m["id"]: m for m in library["models"]}
    mat_by_name = {m["name"]: m for m in materials["materials"]}
    inst_counts = {}
    for inst in layout["instances"]:
        inst_counts[inst["id"]] = inst_counts.get(inst["id"], 0) + 1

    errors = []
    report = {"bank": str(bank), "lot_a": {}, "lot_b1": {}, "lot_e1": {}, "houses": {}, "errors": errors}

    # Lot A: 5 ground materials in CITYATL1 (2K BC1/BC5)
    for name, role in LOT_A_ROLES.items():
        m = mat_by_name.get(name)
        if not m:
            errors.append(f"Lot A missing material: {name}")
            continue
        actual_role = int(round(m["properties"][3]))
        in_atlas = m["texture"][3] < -0.5
        if actual_role != role:
            errors.append(f"Lot A {name}: role={actual_role}, expected {role}")
        if not in_atlas:
            errors.append(f"Lot A {name}: not in CITYATL1 2K scan array (texture={m['texture']})")
        report["lot_a"][name] = {
            "role": actual_role,
            "in_atlas": in_atlas,
            "layer": int(round(m["texture"][0])),
            "normal_scale": round(float(m["texture"][1]), 3),
            "rough": round(float(m["properties"][0]), 3),
        }
    report["lot_a_ground_scans"] = materials.get("ground_scans") or {}
    if len(report["lot_a_ground_scans"]) < 5:
        errors.append(f"Lot A expected 5 ground_scans entries in materials.json, got {len(report['lot_a_ground_scans'])}")

    # Lot B1: 6 urban furniture models
    for mid in LOT_B1_IDS:
        m = by_id.get(mid)
        if not m:
            errors.append(f"Lot B1 missing model: {mid}")
            continue
        lo, hi = m["bounds_z_up"]
        tris = [l["triangles"] for l in m["levels"]]
        if len(tris) != 5:
            errors.append(f"Lot B1 {mid}: expected 5 LODs, got {len(tris)}")
        if tris and tris[0] > 12000:
            errors.append(f"Lot B1 {mid}: LOD0={tris[0]} exceeds 12,000 furniture budget")
        if lo[2] < -0.15 or lo[2] > 0.05:
            errors.append(f"Lot B1 {mid}: z_min={lo[2]:.3f} outside [-0.15, 0.05]")
        if mid in LOT_B1_PLANTED and m.get("prop_instances", 0) <= 0:
            errors.append(f"Lot B1 {mid}: planted asset has 0 Exolune flora prop_instances")
        report["lot_b1"][mid] = {
            "instances": inst_counts.get(mid, 0),
            "levels": tris,
            "size_m": [round(hi[i] - lo[i], 3) for i in range(3)],
            "z_range": [round(lo[2], 3), round(hi[2], 3)],
            "prop_instances": m.get("prop_instances", 0),
            "source_sha256": m["source_sha256"],
        }

    # Lot E1: 8 transit & spaceport models
    for mid, spec in LOT_E1_CONTRACTS.items():
        m = by_id.get(mid)
        if not m:
            errors.append(f"Lot E1 missing model: {mid}")
            continue
        lo, hi = m["bounds_z_up"]
        dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
        tris = [l["triangles"] for l in m["levels"]]
        if len(tris) != 5:
            errors.append(f"Lot E1 {mid}: expected 5 LODs, got {len(tris)}")
        if tris and tris[0] > spec["max_tris"]:
            errors.append(f"Lot E1 {mid}: LOD0={tris[0]} exceeds {spec['max_tris']}")
        if "dx" in spec and abs(dx - spec["dx"][0]) > spec["dx"][1]:
            errors.append(f"Lot E1 {mid}: dx={dx:.3f} outside {spec['dx'][0]}±{spec['dx'][1]}")
        if "dy" in spec and abs(dy - spec["dy"][0]) > spec["dy"][1]:
            errors.append(f"Lot E1 {mid}: dy={dy:.3f} outside {spec['dy'][0]}±{spec['dy'][1]}")
        if "zlo" in spec and abs(lo[2] - spec["zlo"][0]) > spec["zlo"][1]:
            errors.append(f"Lot E1 {mid}: z_lo={lo[2]:.3f} outside {spec['zlo'][0]}±{spec['zlo'][1]}")
        if "zhi" in spec and abs(hi[2] - spec["zhi"][0]) > spec["zhi"][1]:
            errors.append(f"Lot E1 {mid}: z_hi={hi[2]:.3f} outside {spec['zhi'][0]}±{spec['zhi'][1]}")
        report["lot_e1"][mid] = {
            "instances": inst_counts.get(mid, 0),
            "levels": tris,
            "size_m": [round(dx, 3), round(dy, 3), round(dz, 3)],
            "z_range": [round(lo[2], 3), round(hi[2], 3)],
            "source_sha256": m["source_sha256"],
        }

    # Preserved 4 AAA houses + 11 interactive doors
    for hid in PRESERVED_HOUSES:
        m = by_id.get(hid)
        if not m:
            errors.append(f"Missing preserved house: {hid}")
            continue
        if len(m["levels"]) != 5 or m["prop_instances"] <= 0 or m["walk_triangles"] <= 0 or m["wall_triangles"] <= 0:
            errors.append(f"Preserved house {hid} regressed in library.json")
        report["houses"][hid] = {
            "instances": inst_counts.get(hid, 0),
            "levels": [l["triangles"] for l in m["levels"]],
            "props": m["prop_instances"],
            "walk_tris": m["walk_triangles"],
            "wall_tris": m["wall_triangles"],
            "source_sha256": m["source_sha256"],
        }
    report["doors_count"] = library.get("doors_count", 0)
    if report["doors_count"] != 11:
        errors.append(f"Expected 11 CITYDOR1 interactive doors preserved, got {report['doors_count']}")

    report["passed"] = len(errors) == 0
    return report


def pick_clear_instance(layout: dict, model_id: str, prefer_near_center: bool = True):
    """Pick a representative placed instance of model_id."""
    hits = [p for p in layout["instances"] if p["id"] == model_id]
    if not hits:
        raise ValueError(f"No placed instance for {model_id}")
    if prefer_near_center:
        hits.sort(key=lambda p: math.hypot(p["position"][0], p["position"][1]))
    return hits[0]


def vague1_views(bank: Path):
    """Return list of (name, x, y, h_above_terrain, pitch_deg, heading_deg, sun_lat_off, sun_lon_off, label)."""
    ctx = BankContext(bank)
    layout = ctx.layout

    DAY = (5.0, -30.0)
    DUSK = (-1.5, -78.0)
    views = []

    def add_look(name: str, cam_xyz, tgt_xyz, sun=DAY, label: str = ""):
        cx, cy, cz = cam_xyz
        tx, ty, tz = tgt_xyz
        ground_c = ctx.ground_world(cx, cy)
        h_above = max(0.5, cz - ground_c)
        horiz = max(0.25, math.hypot(tx - cx, ty - cy))
        # Positive pitch looks DOWN in MyPlanetEngine batch format (see review_native.py line 114).
        pitch = math.degrees(math.atan2(cz - tz, horiz))
        heading = math.degrees(math.atan2(tx - cx, ty - cy))
        views.append((name, cx, cy, h_above, pitch, heading, sun[0], sun[1], label or name))

    def add_around_instance(name: str, inst: dict, dist: float, side: float, cam_z_off: float, tgt_z_off: float, sun=DAY, label: str = ""):
        x, y, z = inst["position"]
        yaw = inst["yaw"]
        # Rotate (side, -dist) by yaw so camera sits in front-quarter of the instance
        cx = x + side * math.cos(yaw) + dist * math.sin(yaw)
        cy = y + side * math.sin(yaw) - dist * math.cos(yaw)
        add_look(name, (cx, cy, z + cam_z_off), (x, y, z + tgt_z_off), sun=sun, label=label)

    # --- LOT A: Grounds, paths, plazas, stairs, masonry, crops ---
    # 1. Plaza + curb + permeable path near habitat centre 0
    cx0, cy0 = layout["habitat_centres"][0]
    gz0 = ctx.ground_world(cx0, cy0)
    add_look("lot_a_plaza_paths", (cx0 + 7.5, cy0 - 9.5, gz0 + 2.4), (cx0 + 1.0, cy0 - 1.0, gz0 + 0.2), DAY, "Lot A · Plaza, bordure & chemin")

    # 2. Stairs & masonry risers: pick a dense cluster of stairs from layout['foundations']
    foundations = layout.get("foundations", [])
    if foundations:
        best_step = min(foundations, key=lambda f: math.hypot(f["outline"][0][0], f["outline"][0][1]))
        pts = np.asarray(best_step["outline"], float)
        sx, sy = float(pts[:, 0].mean()), float(pts[:, 1].mean())
        sz = float(best_step["top"])
        candidates = [(sx + dx, sy + dy) for dx, dy in [(4.5, 0), (-4.5, 0), (0, 4.5), (0, -4.5)]]
        low_xy = min(candidates, key=lambda q: ctx.ground_world(q[0], q[1]))
        add_look("lot_a_stairs_masonry", (low_xy[0], low_xy[1], ctx.ground_world(*low_xy) + 1.9), (sx, sy, sz - 0.1), DAY, "Lot A · Escaliers & maconnerie")

    # 3. Agricultural crop fields (find a food/farm district)
    crop_d = next((d for d in layout["districts"] if d["role"] in ("food", "farm")), layout["districts"][0])
    fx, fy = crop_d["centre"]
    fz = ctx.ground_world(fx, fy)
    add_look("lot_a_crops_aerial", (fx + 36.0, fy - 42.0, fz + 24.0), (fx, fy, fz + 0.5), DAY, "Lot A · Champs en terrasses")

    # --- LOT B1: All 6 top urban furniture models ---
    b1_rigs = [
        ("lot_b1_growing_bed", "growing_bed", 5.8, 3.2, 1.95, 0.75, "Lot B1 · Bac potager"),
        ("lot_b1_planted_bench", "planted_bench", 4.2, 2.2, 1.55, 0.55, "Lot B1 · Banc plante"),
        ("lot_b1_agri_canopy", "agri_canopy", 14.5, 7.0, 3.80, 2.50, "Lot B1 · Ombriere agricole"),
        ("lot_b1_planted_bench_wild", "planted_bench_wild", 4.3, 2.3, 1.55, 0.55, "Lot B1 · Banc plante sauvage"),
        ("lot_b1_insect_hotel", "insect_hotel", 3.8, 1.8, 1.65, 1.25, "Lot B1 · Hotel a insectes"),
        ("lot_b1_rain_garden", "rain_garden", 4.2, 2.2, 1.65, 0.40, "Lot B1 · Jardin de pluie"),
    ]
    for vname, mid, dist, side, cz, tz, label in b1_rigs:
        inst = pick_clear_instance(layout, mid)
        add_around_instance(vname, inst, dist, side, cz, tz, DAY, label)

    # --- LOT E1: All 8 transit & spaceport models in situ ---
    # Guideway + viaduct_ring + panoramic_train (pick urban train closest to a viaduct_ring)
    urban_trains = [p for p in layout["instances"] if p["id"] == "panoramic_train" and not p.get("intercity")]
    train = urban_trains[0] if urban_trains else pick_clear_instance(layout, "panoramic_train")
    add_around_instance("lot_e1_guideway_train", train, 20.0, 12.0, -1.5, -2.2, DAY, "Lot E1 · Train suspendu & rail")
    add_around_instance("lot_e1_guideway_dusk", train, 22.0, -12.0, -1.2, -2.2, DUSK, "Lot E1 · Transit crepuscule")

    ring = pick_clear_instance(layout, "viaduct_ring")
    add_around_instance("lot_e1_viaduct_ring", ring, 30.0, 18.0, 16.0, 16.5, DAY, "Lot E1 · Anneau viaduc")

    # Cable pylon + cable cabin
    pylon = pick_clear_instance(layout, "cable_pylon")
    add_around_instance("lot_e1_cable_pylon", pylon, 32.0, 14.0, 18.0, 15.5, DAY, "Lot E1 · Pylone telepherique")

    cabin = pick_clear_instance(layout, "cable_cabin")
    add_around_instance("lot_e1_cable_cabin", cabin, 7.5, 4.2, 1.2, 1.4, DAY, "Lot E1 · Cabine telepherique")

    # Spaceport: landing_pad + civil_shuttle + runway_beacon
    shuttle = pick_clear_instance(layout, "civil_shuttle")
    add_around_instance("lot_e1_spaceport_shuttle", shuttle, 22.0, 14.0, 6.0, 2.5, DAY, "Lot E1 · Navette & pad")
    add_around_instance("lot_e1_spaceport_dusk", shuttle, 28.0, -16.0, 7.5, 2.0, DUSK, "Lot E1 · Spatioport crepuscule")

    beacon = pick_clear_instance(layout, "runway_beacon")
    add_around_instance("lot_e1_runway_beacon", beacon, 5.5, 2.8, 1.9, 1.5, DUSK, "Lot E1 · Balise piste crepuscule")

    return layout, views


def capture_dx12(bank: Path, views: list, out_dir: Path, exe: Path, size: str, lock_path: Path | None, owner: str):
    """Run headless MyPlanetEngine.exe batch capture for all views."""
    out_dir.mkdir(parents=True, exist_ok=True)
    layout = json.loads((bank / "layout.json").read_text(encoding="utf8"))
    lat, lon = layout["anchor"]
    lines = []
    route = []
    for name, x, y, h, pitch, heading, slat, slon, label in views:
        la, lo = geographical(lat, lon, x, y)
        lines.append(f"{out_dir / name}.bmp natural {h:.3f} {la:.10f} {lo:.10f} {pitch:.3f} {heading:.3f} 2 0 {lat + slat:.6f} {lon + slon:.6f}")
        route.append(f"{label} | {34.0 + h:.3f} {la:.10f} {lo:.10f} {pitch:.2f} {heading:.2f} | {lat + slat:.4f} {lon + slon:.4f}")
    jobs = out_dir / "views.txt"
    jobs.write_text("\n".join(lines) + "\n", encoding="utf8")

    scans_dir = resolve_scans(None)
    env = {k: v for k, v in os.environ.items() if not k.startswith("MYPLANETENGINE_")}
    env.update(
        MYPLANETENGINE_BATCH=str(jobs),
        MYPLANETENGINE_CITY_ASSETS=str(bank),
        MYPLANETENGINE_RESOLUTION=size,
        MYPLANETENGINE_FULLSCREEN="0",
        MYPLANETENGINE_VSYNC="0",
        MYPLANETENGINE_SCANS=str(scans_dir),
        MYPLANETENGINE_TIME="0 0",
        MYPLANETENGINE_TAA="1",
        MYPLANETENGINE_FOLIAGE_WARMUP="64",
        MYPLANETENGINE_FOLIAGE_SAMPLES="1",
    )

    with gpu_lock(lock_path, owner=owner):
        with (out_dir / "engine.log").open("w", encoding="utf8") as log:
            res = subprocess.run(
                [str(exe)],
                cwd=exe.parent,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                timeout=900,
            )
    if res.returncode:
        raise RuntimeError(f"Native capture failed ({res.returncode}); inspect {out_dir / 'engine.log'}")

    pngs = {}
    actual_route = []
    for (name, *_rest, label), rline in zip(views, route):
        bmp = out_dir / f"{name}.bmp"
        im = Image.open(bmp).convert("RGB")
        arr = np.asarray(im)
        if arr.std() < 1.0:
            raise ValueError(f"Blank native capture: {name}")
        png = bmp.with_suffix(".png")
        im.save(png)
        pngs[name] = png
        txt = bmp.with_suffix(".bmp.txt")
        if txt.exists():
            title = txt.read_text(encoding="utf8", errors="replace")
            m = re.search(r"\| position ([\d.\-]+)", title)
            if m:
                rline = re.sub(r"(\| )[-\d.]+", lambda mm: mm.group(1) + m.group(1), rline, count=1)
        actual_route.append(rline)
    (out_dir / "route.txt").write_text("\n".join(actual_route) + "\n", encoding="utf8")
    return pngs, actual_route


def build_contact_sheets(before_pngs: dict, after_pngs: dict, views: list, out_dir: Path):
    """Build crisp side-by-side BEFORE/AFTER comparison grids grouped by lot (A, B1, E1)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    groups = [
        ("sheet_lot_a_grounds.png", [v for v in views if v[0].startswith("lot_a_")]),
        ("sheet_lot_b1_furniture.png", [v for v in views if v[0].startswith("lot_b1_")]),
        ("sheet_lot_e1_transit.png", [v for v in views if v[0].startswith("lot_e1_")]),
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
    p.add_argument("--bank", type=Path, required=True, help="Wave 1 cooked bank directory")
    p.add_argument("--before-bank", type=Path, help="Optional baseline bank for side-by-side BEFORE/AFTER DX12 captures")
    p.add_argument("--out", type=Path, required=True, help="Output directory for audit, screenshots, and contact sheets")
    p.add_argument("--exe", type=Path, help="MyPlanetEngine.exe path")
    p.add_argument("--size", default="1280 720")
    p.add_argument("--audit-only", action="store_true", help="Run structural bank audit only (no DX12 captures)")
    p.add_argument("--route-out", type=Path, help="Write curated 12-stop F1-F12 review route text file here")
    p.add_argument("--cmd-out", type=Path, help="Write quick-launch Visiter-vague1.cmd here")
    p.add_argument("--lock", type=Path, default=DEFAULT_GPU_LOCK)
    a = p.parse_args()

    a.out.mkdir(parents=True, exist_ok=True)
    report = audit_bank(a.bank)
    (a.out / "audit-vague1.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(f"Wave 1 bank audit: {'PASS' if report['passed'] else 'FAIL'} ({len(report['errors'])} error(s))", flush=True)
    for err in report["errors"]:
        print("  ERROR:", err, flush=True)
    if not report["passed"]:
        raise SystemExit(1)

    if a.audit_only:
        return

    exe = resolve_exe(a.exe)
    _, views = vague1_views(a.bank)
    before_pngs = {}
    if a.before_bank:
        print(f"Capturing BEFORE baseline ({len(views)} views) from {a.before_bank} ...", flush=True)
        before_pngs, _ = capture_dx12(a.before_bank, views, a.out / "before", exe, a.size, a.lock, "vague1-before")

    print(f"Capturing AFTER Wave 1 ({len(views)} views) from {a.bank} ...", flush=True)
    after_pngs, actual_route = capture_dx12(a.bank, views, a.out / "after", exe, a.size, a.lock, "vague1-after")
    sheets = build_contact_sheets(before_pngs, after_pngs, views, a.out)
    print("Contact sheets written:", [str(s) for s in sheets], flush=True)

    # Curated 12-stop F1-F12 route for interactive user review (covers A, B1, E1 day + dusk)
    f12_pick = [
        "lot_a_plaza_paths",
        "lot_a_stairs_masonry",
        "lot_a_crops_aerial",
        "lot_b1_growing_bed",
        "lot_b1_planted_bench",
        "lot_b1_agri_canopy",
        "lot_b1_insect_hotel",
        "lot_b1_rain_garden",
        "lot_e1_guideway_train",
        "lot_e1_viaduct_ring",
        "lot_e1_cable_pylon",
        "lot_e1_spaceport_shuttle",
    ]
    by_name = {v[0]: line for v, line in zip(views, actual_route)}
    f12_lines = [by_name[k] for k in f12_pick if k in by_name]
    if a.route_out:
        a.route_out.parent.mkdir(parents=True, exist_ok=True)
        a.route_out.write_text("\n".join(f12_lines) + "\n", encoding="utf8")
        print(f"F1-F12 route written: {a.route_out} ({len(f12_lines)} stops)", flush=True)
    if a.cmd_out:
        a.cmd_out.parent.mkdir(parents=True, exist_ok=True)
        rel_route = a.route_out.relative_to(ROOT) if a.route_out and a.route_out.is_relative_to(ROOT) else (a.route_out or Path("tools/tests/2026-12-13-vague1-a-b1-e1.txt"))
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
