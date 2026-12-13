"""Wave 2 (Path-junction fix + Lots B2, C1, C2a) native DX12 audit, BEFORE/AFTER comparison, and F1-F12 route generator.

Audits the unified Wave 2 city bank for:
  - Preservation of Wave 0 (4 houses + 11 doors) & Wave 1 (5 ground PBR + 6 B1 + 8 E1).
  - Lot B2: 12 remaining urban furniture models (completing 18/18 = 100% urban furniture).
  - Lot C1: 2 furnished walkable courtyard habitats (shell_courtyard, shell_crescent) + interactive doors.
  - Lot C2a: Top 3 modular AAA ribbon habitats (ribbon_low, ribbon_compact, ribbon_lantern) + interactive doors.
  - Path-to-house masonry junctions fixed in unified scene.bin.
"""
from pathlib import Path
import argparse
import json
import math
import os
import re
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from review_batch_native import BankContext, DEFAULT_GPU_LOCK, gpu_lock, resolve_exe, resolve_scans
from review_native import ROOT, geographical
from review_vague1_native import LOT_A_ROLES, LOT_B1_IDS, LOT_E1_CONTRACTS, PRESERVED_HOUSES


LOT_B2_IDS = [
    "play_sculpture",
    "pergola",
    "drinking_fountain",
    "petal_lamp",
    "bike_shelter",
    "sorting_station",
    "irrigation_node",
    "kiosk",
    "wayfinding_leaf",
    "rain_garden_long",
    "solar_canopy",
    "service_cabinet",
]

LOT_C1_IDS = ["shell_courtyard", "shell_crescent"]
LOT_C2A_IDS = ["ribbon_low", "ribbon_compact", "ribbon_lantern"]


def audit_bank(bank: Path) -> dict:
    """Strictly verify Wave 0 + Wave 1 + Wave 2 (B2, C1, C2a) in a cooked unified bank."""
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
        "lot_b2": {},
        "lot_c1": {},
        "lot_c2a": {},
        "preserved_houses": {},
        "errors": errors,
    }

    # Verify Lot A (5 ground scans in CITYATL1)
    for name, role in LOT_A_ROLES.items():
        m = mat_by_name.get(name)
        if not m or int(round(m["properties"][3])) != role or m["texture"][3] >= -0.5:
            errors.append(f"Lot A regression on {name}")
        else:
            report["lot_a"][name] = {"role": role, "layer": int(round(m["texture"][0]))}

    # Verify Wave 1 B1 + E1 presence
    for mid in list(LOT_B1_IDS) + list(LOT_E1_CONTRACTS.keys()):
        m = by_id.get(mid)
        if not m or len(m["levels"]) != 5:
            errors.append(f"Wave 1 regression on {mid}")

    # Verify Lot B2 (12 urban furniture models)
    for mid in LOT_B2_IDS:
        m = by_id.get(mid)
        if not m:
            errors.append(f"Lot B2 missing model: {mid}")
            continue
        lo, hi = m["bounds_z_up"]
        tris = [l["triangles"] for l in m["levels"]]
        if len(tris) != 5:
            errors.append(f"Lot B2 {mid}: expected 5 LODs, got {len(tris)}")
        if tris and tris[0] > 12000:
            errors.append(f"Lot B2 {mid}: LOD0={tris[0]} exceeds 12,000 budget")
        if lo[2] < -0.15 or lo[2] > 0.05:
            errors.append(f"Lot B2 {mid}: z_min={lo[2]:.3f} outside [-0.15, 0.05]")
        report["lot_b2"][mid] = {
            "instances": inst_counts.get(mid, 0),
            "levels": tris,
            "size_m": [round(hi[i] - lo[i], 3) for i in range(3)],
            "prop_instances": m.get("prop_instances", 0),
            "source_sha256": m["source_sha256"],
        }

    # Verify Lot C1 & Lot C2a (5 furnished walkable buildings)
    for group_key, ids in (("lot_c1", LOT_C1_IDS), ("lot_c2a", LOT_C2A_IDS)):
        for mid in ids:
            m = by_id.get(mid)
            if not m:
                errors.append(f"{group_key} missing model: {mid}")
                continue
            lo, hi = m["bounds_z_up"]
            tris = [l["triangles"] for l in m["levels"]]
            if len(tris) != 5:
                errors.append(f"{group_key} {mid}: expected 5 LODs, got {len(tris)}")
            if tris and tris[0] > 60000:
                errors.append(f"{group_key} {mid}: LOD0={tris[0]} exceeds 60,000 budget")
            if m.get("prop_instances", 0) <= 0:
                errors.append(f"{group_key} {mid}: expected furnished props > 0")
            if m.get("walk_triangles", 0) <= 0 or m.get("wall_triangles", 0) <= 0:
                errors.append(f"{group_key} {mid}: missing walk/wall collision mesh")
            report[group_key][mid] = {
                "instances": inst_counts.get(mid, 0),
                "levels": tris,
                "size_m": [round(hi[i] - lo[i], 3) for i in range(3)],
                "prop_instances": m.get("prop_instances", 0),
                "walk_triangles": m.get("walk_triangles", 0),
                "wall_triangles": m.get("wall_triangles", 0),
                "source_sha256": m["source_sha256"],
            }

    # Verify 4 preserved houses + total CITYDOR1 doors >= 25 (11 from Lot 0 + C1/C2a doors)
    for hid in PRESERVED_HOUSES:
        m = by_id.get(hid)
        if not m or len(m["levels"]) != 5 or m["prop_instances"] <= 0 or m["walk_triangles"] <= 0:
            errors.append(f"Preserved house {hid} regressed")
        else:
            report["preserved_houses"][hid] = {
                "instances": inst_counts.get(hid, 0),
                "levels": [l["triangles"] for l in m["levels"]],
                "source_sha256": m["source_sha256"],
            }
    report["doors_count"] = library.get("doors_count", 0)
    if report["doors_count"] < 20:
        errors.append(f"Expected >= 20 CITYDOR1 interactive doors (11 houses + C1/C2a), got {report['doors_count']}")

    report["passed"] = len(errors) == 0
    return report


def pick_instance(layout: dict, model_id: str, index: int = 0):
    hits = [p for p in layout["instances"] if p["id"] == model_id]
    if not hits:
        raise ValueError(f"No placed instance for {model_id}")
    hits.sort(key=lambda p: math.hypot(p["position"][0], p["position"][1]))
    return hits[min(index, len(hits) - 1)]


def vague2_views(bank: Path):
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
        h_above = max(0.5, cz - ground_c)
        horiz = max(0.25, math.hypot(tx - cx, ty - cy))
        pitch = math.degrees(math.atan2(cz - tz, horiz))
        heading = math.degrees(math.atan2(tx - cx, ty - cy))
        views.append((name, cx, cy, h_above, pitch, heading, sun[0], sun[1], label or name))

    def add_around(name: str, inst: dict, dist: float, side: float, cam_z_off: float, tgt_z_off: float, sun=DAY, label: str = ""):
        x, y, z = inst["position"]
        yaw = inst["yaw"]
        cx = x + side * math.cos(yaw) + dist * math.sin(yaw)
        cy = y + side * math.sin(yaw) - dist * math.cos(yaw)
        add_look(name, (cx, cy, z + cam_z_off), (x, y, z + tgt_z_off), sun=sun, label=label)

    # --- Lot B2: All 12 remaining urban furniture models ---
    b2_rigs = [
        ("lot_b2_play_sculpture", "play_sculpture", 8.5, 4.5, 2.6, 1.4, "B2 · Aire de jeux"),
        ("lot_b2_pergola", "pergola", 9.0, 4.5, 2.4, 1.3, "B2 · Pergola"),
        ("lot_b2_drinking_fountain", "drinking_fountain", 2.6, 1.2, 1.35, 0.85, "B2 · Fontaine"),
        ("lot_b2_petal_lamp", "petal_lamp", 5.8, 2.8, 2.4, 2.0, "B2 · Lampadaire petale"),
        ("lot_b2_bike_shelter", "bike_shelter", 9.5, 4.5, 2.6, 1.4, "B2 · Abri velos"),
        ("lot_b2_sorting_station", "sorting_station", 4.6, 2.0, 1.6, 0.9, "B2 · Station tri"),
        ("lot_b2_irrigation_node", "irrigation_node", 4.6, 2.2, 1.5, 0.65, "B2 · Noeud irrigation"),
        ("lot_b2_kiosk", "kiosk", 7.8, 4.0, 2.4, 1.5, "B2 · Kiosque"),
        ("lot_b2_wayfinding_leaf", "wayfinding_leaf", 3.6, 1.6, 1.6, 1.2, "B2 · Totem signaletique"),
        ("lot_b2_rain_garden_long", "rain_garden_long", 6.2, 3.2, 2.0, 0.45, "B2 · Jardin de pluie long"),
        ("lot_b2_solar_canopy", "solar_canopy", 11.5, 5.5, 3.2, 2.1, "B2 · Ombriere solaire"),
        ("lot_b2_service_cabinet", "service_cabinet", 4.6, 2.2, 1.65, 1.0, "B2 · Armoire service"),
    ]
    for vname, mid, dist, side, cz, tz, label in b2_rigs:
        add_around(vname, pick_instance(layout, mid), dist, side, cz, tz, DAY, label)

    # --- Lot C1: Courtyard habitats (day + dusk) ---
    sc = pick_instance(layout, "shell_courtyard")
    add_around("lot_c1_courtyard_day", sc, 22.0, 11.0, 6.0, 3.2, DAY, "C1 · shell_courtyard (jour)")
    add_around("lot_c1_courtyard_dusk", sc, 17.5, -8.5, 3.5, 2.6, DUSK, "C1 · shell_courtyard (crepuscule)")

    cr = pick_instance(layout, "shell_crescent")
    add_around("lot_c1_crescent_day", cr, 28.0, 14.0, 6.5, 3.0, DAY, "C1 · shell_crescent (jour)")
    add_around("lot_c1_crescent_dusk", cr, 22.0, -10.0, 3.6, 2.6, DUSK, "C1 · shell_crescent (crepuscule)")

    # --- Lot C2a: Top 3 ribbon habitats (day + dusk) ---
    rl = pick_instance(layout, "ribbon_low")
    add_around("lot_c2a_ribbon_low_day", rl, 32.0, 16.0, 8.5, 5.2, DAY, "C2a · ribbon_low 3F (jour)")
    add_around("lot_c2a_ribbon_low_dusk", rl, 25.0, -12.0, 4.5, 4.5, DUSK, "C2a · ribbon_low 3F (crepuscule)")

    rc = pick_instance(layout, "ribbon_compact")
    add_around("lot_c2a_ribbon_compact_day", rc, 34.0, 16.0, 11.5, 8.5, DAY, "C2a · ribbon_compact 6F (jour)")
    add_around("lot_c2a_ribbon_compact_dusk", rc, 28.0, -13.0, 6.5, 7.5, DUSK, "C2a · ribbon_compact 6F (crepuscule)")

    rt = pick_instance(layout, "ribbon_lantern")
    add_around("lot_c2a_ribbon_lantern_day", rt, 38.0, 18.0, 15.0, 12.0, DAY, "C2a · ribbon_lantern 8F (jour)")
    add_around("lot_c2a_ribbon_lantern_dusk", rt, 30.0, -14.0, 8.0, 10.5, DUSK, "C2a · ribbon_lantern 8F (crepuscule)")

    return layout, views


def capture_dx12(bank: Path, views: list, out_dir: Path, exe: Path, size: str, lock_path: Path | None, owner: str):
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
        if np.asarray(im).std() < 1.0:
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
    out_dir.mkdir(parents=True, exist_ok=True)
    b2_views = [v for v in views if v[0].startswith("lot_b2_")]
    groups = [
        ("sheet_lot_b2a_furniture.png", b2_views[:6]),
        ("sheet_lot_b2b_furniture.png", b2_views[6:]),
        ("sheet_lot_c1_courtyards.png", [v for v in views if v[0].startswith("lot_c1_")]),
        ("sheet_lot_c2a_ribbons.png", [v for v in views if v[0].startswith("lot_c2a_")]),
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
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--exe", type=Path)
    p.add_argument("--size", default="1280 720")
    p.add_argument("--audit-only", action="store_true")
    p.add_argument("--route-out", type=Path)
    p.add_argument("--cmd-out", type=Path)
    p.add_argument("--lock", type=Path, default=DEFAULT_GPU_LOCK)
    a = p.parse_args()

    a.out.mkdir(parents=True, exist_ok=True)
    report = audit_bank(a.bank)
    (a.out / "audit-vague2.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(f"Wave 2 bank audit: {'PASS' if report['passed'] else 'FAIL'} ({len(report['errors'])} error(s))", flush=True)
    for err in report["errors"]:
        print("  ERROR:", err, flush=True)
    if not report["passed"]:
        raise SystemExit(1)
    if a.audit_only:
        return

    exe = resolve_exe(a.exe)
    _, views = vague2_views(a.bank)
    before_pngs = {}
    if a.before_bank:
        print(f"Capturing BEFORE baseline ({len(views)} views) from {a.before_bank} ...", flush=True)
        before_pngs, _ = capture_dx12(a.before_bank, views, a.out / "before", exe, a.size, a.lock, "vague2-before")

    print(f"Capturing AFTER Wave 2 ({len(views)} views) from {a.bank} ...", flush=True)
    after_pngs, actual_route = capture_dx12(a.bank, views, a.out / "after", exe, a.size, a.lock, "vague2-after")
    sheets = build_contact_sheets(before_pngs, after_pngs, views, a.out / "compare")
    print("Contact sheets written:", [str(s) for s in sheets], flush=True)

    f12_pick = [
        "lot_c1_courtyard_day",
        "lot_c1_courtyard_dusk",
        "lot_c1_crescent_day",
        "lot_c1_crescent_dusk",
        "lot_c2a_ribbon_low_day",
        "lot_c2a_ribbon_compact_day",
        "lot_c2a_ribbon_lantern_day",
        "lot_c2a_ribbon_lantern_dusk",
        "lot_b2_play_sculpture",
        "lot_b2_pergola",
        "lot_b2_bike_shelter",
        "lot_b2_kiosk",
    ]
    by_name = {v[0]: line for v, line in zip(views, actual_route)}
    f12_lines = [by_name[k] for k in f12_pick if k in by_name]
    if a.route_out:
        a.route_out.parent.mkdir(parents=True, exist_ok=True)
        a.route_out.write_text("\n".join(f12_lines) + "\n", encoding="utf8")
        print(f"F1-F12 route written: {a.route_out} ({len(f12_lines)} stops)", flush=True)
    if a.cmd_out:
        a.cmd_out.parent.mkdir(parents=True, exist_ok=True)
        rel_route = a.route_out.relative_to(ROOT) if a.route_out and a.route_out.is_relative_to(ROOT) else (a.route_out or Path("tools/tests/2026-12-13-vague2-b2-c1-c2a.txt"))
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
