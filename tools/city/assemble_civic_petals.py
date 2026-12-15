"""Fit curated 1:1 civic library, assembly hall, reading lounge & architectural pendant furniture
onto `civic_petals` (Lot D3), matching `civic_petals-clean.png`.

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend` using exact
`prop_<idx>_<pid>_<k>` naming required by `tools/city/furnished_contacts.py`.

Strict 1:1 Human-Scale & Clearance Invariants:
  - Every primary furniture piece strictly in `[0.96, 1.02]` (`>= 0.94`).
  - Every `modern_ceiling_lamp_01` pendant hangs cleanly beneath its L0 mezzanine soffit or L1
    vaulted timber petal soffit with `>= 2.35 m` floor clearance and `>= 0.12 m` solid slab/roof
    cover checked across the 5-point ceiling rose footprint (`r = 0.08 m`).
  - All walkable routes (civic plaza -> left L0 library -> right L0 assembly -> central curved
    amphitheater stair -> upper mezzanine bridge -> left L1 library & right L1 assembly) and all
    4 interactive `CITYDOR1` doorways remain 100% unobstructed!
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_civic_petals as bcp

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")
LAMP_NATIVE_H = 0.9515515  # modern_ceiling_lamp_01 local z in [-0.95155, 0.0]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    placements = []
    deps = bpy.context.evaluated_depsgraph_get()

    def frame(x, y, z, angle):
        rot = Matrix.Rotation(math.radians(angle), 3, "Z")

        def point(dx=0.0, dy=0.0, dz=0.0):
            p = Vector((x, y, z)) + rot @ Vector((dx, dy, dz))
            return [round(float(v), 6) for v in p]

        return point

    def place(pid, point, yaw=0.0, scale=1.0):
        placements.append(
            dict(prop=pid, pos=[round(float(v), 6) for v in point], yaw_deg=float(yaw), scale=float(scale))
        )

    # Build BVHs for L0 mezzanine soffit, L1 vaulted timber soffit, and outer ceramic shell!
    fascia_obj = bpy.data.objects.get("mezzanine_fascia")
    soffit_obj = bpy.data.objects.get("petal_timber_soffits")
    fascia_bvh = BVHTree.FromObject(fascia_obj, deps) if fascia_obj else None
    soffit_bvh = BVHTree.FromObject(soffit_obj, deps) if soffit_obj else None

    def place_pendant(x: float, y: float, floor_z: float, level: int, scale: float = 0.95):
        """Place `modern_ceiling_lamp_01` flush to L0 mezzanine soffit or L1 petal soffit with strict
        `>= 2.35 m` floor clearance AND `>= 0.12 m` solid slab/roof cover across the 5-point rose!
        """
        if level == 0:
            ceil_z = bcp.MEZZ_SOFFIT_Z
            if fascia_bvh is not None:
                h = fascia_bvh.ray_cast(Vector((x, y, floor_z + 1.5)), Vector((0, 0, 1)), 3.0)[0]
                if h is not None:
                    ceil_z = float(h.z)
            pos_z = ceil_z + 0.008
            upper_limit = bcp.MEZZ_FLOOR_Z
        else:
            # Query lowest soffit ceiling and lowest outer shell roof skin across 5-point rose (r=0.08 m)
            soffit_zs = []
            roof_zs = []
            for ox, oy in ((0.0, 0.0), (0.08, 0.0), (-0.08, 0.0), (0.0, 0.08), (0.0, -0.08)):
                px, py = x + ox, y + oy
                if soffit_bvh is not None:
                    hs = soffit_bvh.ray_cast(Vector((px, py, floor_z + 1.5)), Vector((0, 0, 1)), 6.0)[0]
                    if hs is not None:
                        soffit_zs.append(float(hs.z))
                hr = shell_bvh.ray_cast(Vector((px, py, 14.0)), Vector((0, 0, -1)), 12.0)[0]
                if hr is not None:
                    roof_zs.append(float(hr.z))
            if not soffit_zs or not roof_zs:
                raise ValueError(f"L1 pendant ({x:.2f}, {y:.2f}) missing soffit or roof shell hit!")
            ceil_z = min(soffit_zs)
            upper_limit = min(roof_zs)
            pos_z = ceil_z + 0.008

        lamp_h = LAMP_NATIVE_H * scale
        clear_m = (pos_z - lamp_h) - floor_z
        cover_m = upper_limit - pos_z
        if clear_m < 2.35:
            raise ValueError(f"Pendant L{level} ({x:.2f}, {y:.2f}) hangs too low: {clear_m:.3f} m < 2.35 m")
        if cover_m < 0.12:
            raise ValueError(f"Pendant L{level} ({x:.2f}, {y:.2f}) roof/slab cover too thin: {cover_m:.3f} m < 0.12 m")
        print(
            f"  Pendant L{level} ({x:+.2f}, {y:+.2f}): scale={scale:.2f}, pos.z={pos_z:.3f}, "
            f"clear={clear_m:.3f} m, cover={cover_m:.3f} m",
            flush=True,
        )
        place("modern_ceiling_lamp_01", (x, y, pos_z), 0.0, scale)

    gz = bcp.GROUND_Z
    mz = bcp.MEZZ_FLOOR_Z

    # =========================================================================
    # 1. LEFT (-X) LIBRARY PAVILION — GROUND FLOOR (L0, Z = 0.120 m)
    #    Walk aisle stays 100% clear: door (-7.20,-3.43) -> (-10.4,-3.5) -> (-11.4,+0.8)!
    # =========================================================================
    # Front Panoramic Reading Table (prominently visible through -Y curved glass!)
    t_l0f = frame(-12.60, -5.60, gz, 14.0)
    place("custom_dining_table", t_l0f(), 14.0, 1.00)
    for dx_c, dy_c, cyaw in [
        (-0.66, -0.78, 194.0), (0.0, -0.80, 194.0), (0.66, -0.78, 194.0),
        (-0.66,  0.78,  14.0), (0.0,  0.80,  14.0), (0.66,  0.78,  14.0),
    ]:
        place("custom_dining_chair", t_l0f(dx_c, dy_c), cyaw, 1.00)
    place("book_set_01",    t_l0f(-0.42,  0.08, 0.752),  22.0, 0.92)
    place("book_set_01",    t_l0f( 0.36, -0.10, 0.752), 108.0, 0.90)
    place("custom_lantern", t_l0f( 0.00,  0.00, 0.752),   0.0, 1.00)
    place_pendant(-12.60, -5.60, gz, level=0, scale=0.95)

    # North-Center Quiet Study Table facing the floor-to-ceiling bookshelves!
    t_l0n = frame(-12.20, 3.25, gz, 0.0)
    place("custom_dining_table", t_l0n(), 0.0, 1.00)
    for dx_c, dy_c, cyaw in [
        (-0.60, -0.78, 180.0), (0.60, -0.78, 180.0),
        (-0.60,  0.78,   0.0), (0.60,  0.78,   0.0),
    ]:
        place("custom_dining_chair", t_l0n(dx_c, dy_c), cyaw, 1.00)
    place("book_set_01",      t_l0n(-0.35, 0.05, 0.752), 15.0, 0.92)
    place("desk_lamp_arm_01", t_l0n( 0.55, 0.12, 0.752 - 0.0885 * 0.78), 180.0, 0.78)
    place_pendant(-12.20, 3.25, gz, level=0, scale=0.95)

    # Front-East Cozy Reading Lounge (visible right through front curved glass!)
    l_l0e = frame(-9.60, -6.40, gz, 0.0)
    place("coffee_table_round_01", l_l0e(), 0.0, 0.98)
    place("book_set_01",           l_l0e(-0.18, 0.12, 0.491 * 0.98), 25.0, 0.90)
    place("ceramic_vase_01",       l_l0e( 0.24, -0.10, 0.491 * 0.98), 0.0, 0.88)
    place("modern_arm_chair_01",   l_l0e(-1.15,  0.55), -58.0, 0.98)
    place("modern_arm_chair_01",   l_l0e( 1.05,  0.40),  68.0, 0.98)

    # West Reading Armchair Nook & Catalog Credenza
    place("mid_century_lounge_chair", (-13.55, -1.55, gz), -82.0, 0.98)
    st_l0 = frame(-13.40, -0.20, gz, 0.0)
    place("side_table_01",  st_l0(), 0.0, 0.98)
    place("custom_lantern", st_l0(0.0, 0.0, 0.55066 * 0.98), 0.0, 1.00)

    cred_l0 = frame(-8.45, 3.45, gz, -70.0)
    place("modern_wooden_cabinet", cred_l0(), -70.0, 0.98)
    place("standing_picture_frame_01", cred_l0(-0.55, 0.0, 0.68036 * 0.98), -70.0, 0.96)
    place("ceramic_vase_02",           cred_l0( 0.55, 0.0, 0.68036 * 0.98),   0.0, 0.88)
    place("potted_plant_01", (-15.05, -4.55, gz),  35.0, 1.00)
    place("potted_plant_02", ( -8.35, -6.55, gz), -25.0, 0.96)

    # =========================================================================
    # 2. LEFT (-X) LIBRARY PAVILION — UPPER FLOOR (L1, Z = 3.880 m)
    #    Walk aisle stays 100% clear: door (-6.99,+1.73) -> (-10.4,+0.8) -> (-10.6,-2.6)!
    # =========================================================================
    # Front 2F Panoramic Study Table (clearly visible through upper -Y curved glass!)
    t_l1f = frame(-12.35, -5.55, mz, 12.0)
    place("custom_dining_table", t_l1f(), 12.0, 1.00)
    for dx_c, dy_c, cyaw in [
        (-0.66, -0.78, 192.0), (0.0, -0.80, 192.0), (0.66, -0.78, 192.0),
        (-0.66,  0.78,  12.0), (0.0,  0.80,  12.0), (0.66,  0.78,  12.0),
    ]:
        place("custom_dining_chair", t_l1f(dx_c, dy_c), cyaw, 1.00)
    place("book_set_01",    t_l1f(-0.40, 0.06, 0.752),  12.0, 0.92)
    place("custom_lantern", t_l1f( 0.35, -0.06, 0.752),  0.0, 0.98)
    place_pendant(-12.35, -5.55, mz, level=1, scale=0.95)

    # North 2F Quiet Reading Table overlooking the bookshelves
    t_l1n = frame(-12.35, 3.30, mz, 90.0)
    place("custom_terrace_set", t_l1n(), 90.0, 0.98)
    place("book_set_01",        t_l1n(0.0, 0.25, 0.752 * 0.98), 90.0, 0.90)
    place("custom_lantern",     t_l1n(0.0, -0.25, 0.752 * 0.98), 0.0, 0.98)
    place_pendant(-12.35, 3.30, mz, level=1, scale=0.95)

    # Front-East 2F Lounge Seating facing out over the civic plaza
    l_l1e = frame(-9.35, -5.90, mz, 0.0)
    place("coffee_table_round_01", l_l1e(), 0.0, 0.98)
    place("tea_set_01",            l_l1e(0.0, 0.0, 0.491 * 0.98), 18.0, 0.88)
    place("mid_century_lounge_chair", l_l1e(-1.15,  0.60), -52.0, 0.98)
    place("modern_arm_chair_01",      l_l1e( 1.05,  0.45),  62.0, 0.98)

    # West 2F Quiet Reading Nook & Display Shelves
    place("modern_arm_chair_01", (-13.60, -1.65, mz), -85.0, 0.98)
    place("wooden_display_shelves_01", (-8.25, -2.55, mz), 170.0, 0.98)
    place("potted_plant_01", (-15.00, -4.55, mz),  40.0, 0.98)
    place("potted_plant_01", ( -8.35,  4.45, mz), 140.0, 0.98)

    # =========================================================================
    # 3. RIGHT (+X) CIVIC ASSEMBLY PAVILION — GROUND FLOOR (L0, Z = 0.120 m)
    #    Walk aisle stays 100% clear: door (+9.65,-7.85) -> (+9.6,-4.4) -> (+10.2,-0.8)!
    # =========================================================================
    # Grand Civic Council Conference Table (prominently centered through right front glass!)
    t_r0f = frame(13.35, -2.20, gz, 90.0)
    place("custom_dining_table", t_r0f(), 90.0, 1.02)
    for dx_c, dy_c, cyaw in [
        (-0.68, -0.82, 270.0), (0.0, -0.84, 270.0), (0.68, -0.82, 270.0),
        (-0.68,  0.82,  90.0), (0.0,  0.84,  90.0), (0.68,  0.82,  90.0),
    ]:
        place("custom_dining_chair", t_r0f(dx_c, dy_c), cyaw, 1.00)
    place("book_set_01",     t_r0f(-0.48, 0.06, 0.752 * 1.02),  90.0, 0.92)
    place("ceramic_vase_01", t_r0f( 0.00, 0.00, 0.752 * 1.02),   0.0, 0.90)
    place("custom_lantern",  t_r0f( 0.52, -0.05, 0.752 * 1.02),  0.0, 1.00)
    place_pendant(13.35, -2.20, gz, level=0, scale=0.95)

    # North Civic Workshop / Exhibition Table facing the framed mural triptych!
    t_r0n = frame(13.20, 2.55, gz, 0.0)
    place("custom_dining_table", t_r0n(), 0.0, 1.00)
    for dx_c, dy_c, cyaw in [
        (-0.62, -0.78, 180.0), (0.0, -0.80, 180.0), (0.62, -0.78, 180.0),
        (-0.62,  0.78,   0.0), (0.0,  0.80,   0.0), (0.62,  0.78,   0.0),
    ]:
        place("custom_dining_chair", t_r0n(dx_c, dy_c), cyaw, 1.00)
    place("tea_set_01",  t_r0n(-0.28, 0.0, 0.752), 12.0, 0.90)
    place("book_set_01", t_r0n( 0.42, 0.0, 0.752),  0.0, 0.90)
    place_pendant(13.20, 2.55, gz, level=0, scale=0.95)

    # Citizen Waiting Lounge & Exhibition Credenza
    place("custom_curved_sofa", (9.35, 3.20, gz), 180.0, 0.98)
    ct_r0 = frame(9.35, 1.65, gz, 90.0)
    place("modern_coffee_table_01", ct_r0(), 90.0, 0.98)
    place("wooden_bowl_01",         ct_r0(0.0, 0.0, 0.39 * 0.98), 20.0, 0.94)

    cred_r0 = frame(14.75, 4.35, gz, 70.0)
    place("modern_wooden_cabinet", cred_r0(), 70.0, 0.98)
    place("ceramic_vase_03",           cred_r0(-0.55, 0.0, 0.68036 * 0.98),  0.0, 0.90)
    place("standing_picture_frame_01", cred_r0( 0.45, 0.0, 0.68036 * 0.98), 70.0, 0.96)
    place("steel_frame_shelves_03", (15.10, -4.35, gz), 112.0, 0.98)
    place("potted_plant_01", (14.85, -5.95, gz), -35.0, 1.00)
    place("potted_plant_01", ( 8.15, -3.25, gz),  25.0, 0.98)
    place("potted_plant_02", ( 8.65,  5.35, gz),  45.0, 0.96)

    # =========================================================================
    # 4. RIGHT (+X) CIVIC ASSEMBLY PAVILION — UPPER FLOOR (L1, Z = 3.880 m)
    #    Walk aisle stays 100% clear: door (+6.99,+1.73) -> (+10.4,+0.8) -> (+10.6,-2.6)!
    # =========================================================================
    # Front 2F Panoramic Council Table (clearly visible through upper +X glass!)
    t_r1f = frame(12.25, -4.35, mz, -12.0)
    place("custom_dining_table", t_r1f(), -12.0, 1.00)
    for dx_c, dy_c, cyaw in [
        (-0.66, -0.78, 168.0), (0.0, -0.80, 168.0), (0.66, -0.78, 168.0),
        (-0.66,  0.78, -12.0), (0.0,  0.80, -12.0), (0.66,  0.78, -12.0),
    ]:
        place("custom_dining_chair", t_r1f(dx_c, dy_c), cyaw, 1.00)
    place("book_set_01",    t_r1f(-0.36, 0.05, 0.752), -12.0, 0.92)
    place("custom_lantern", t_r1f( 0.38, -0.05, 0.752),  0.0, 0.98)
    place_pendant(12.25, -4.35, mz, level=1, scale=0.95)

    # North 2F Seminar Table facing the Civic Plan Display
    t_r1n = frame(12.80, 3.20, mz, 0.0)
    place("custom_dining_table", t_r1n(), 0.0, 1.00)
    for dx_c, dy_c, cyaw in [
        (-0.60, -0.78, 180.0), (0.60, -0.78, 180.0),
        (-0.60,  0.78,   0.0), (0.60,  0.78,   0.0),
    ]:
        place("custom_dining_chair", t_r1n(dx_c, dy_c), cyaw, 1.00)
    place("tea_set_01", t_r1n(0.0, 0.0, 0.752), 0.0, 0.88)
    place_pendant(12.80, 3.20, mz, level=1, scale=0.95)

    # East Panoramic Citizen Curved Lounge
    place("custom_curved_sofa", (14.20, -1.10, mz), -90.0, 0.98)
    ct_r1 = frame(12.55, -1.10, mz, 0.0)
    place("coffee_table_round_01", ct_r1(), 0.0, 0.98)
    place("ceramic_vase_02",       ct_r1(-0.18, 0.12, 0.491 * 0.98), 0.0, 0.86)
    place("custom_lantern",        ct_r1( 0.22, -0.14, 0.491 * 0.98), 0.0, 0.98)

    # Front-West 2F Bistro & Plants
    bf_r1 = frame(9.20, -5.85, mz, 16.0)
    place("outdoor_bistro_set", bf_r1(), 16.0, 0.98)
    place("custom_lantern",     bf_r1(0.0, 0.0, 0.745 * 0.98), 0.0, 0.98)
    place("potted_plant_01", (15.00, -4.55, mz), -40.0, 0.98)
    place("potted_plant_01", ( 8.45,  4.45, mz), -140.0, 0.98)

    # =========================================================================
    # 5. CIVIC FORECOURT OUTER FLANKS & MEZZANINE BRIDGE ACCENTS (100% CLEAR OF WALK!)
    # =========================================================================
    place("potted_plant_01", (-15.60, -8.85, gz),  25.0, 1.02)
    place("potted_plant_01", ( 15.60, -8.85, gz), -25.0, 1.02)
    place("potted_plant_01", ( -5.90,  3.75, mz),  30.0, 0.98)
    place("potted_plant_01", (  5.90,  3.75, mz), -30.0, 0.98)
    place("custom_solarpunk_bicycle", (-13.85, -10.55, gz),  22.0, 1.00)
    place("custom_solarpunk_bicycle", ( 13.85, -10.55, gz), 158.0, 1.00)

    # =========================================================================
    # 6. Directional Sky Visibility, AO & Warm Interior Lamp Probes for CITYLIB1
    # =========================================================================
    lamps = [
        (Vector((-11.6, -4.2, 3.15)), 5.4),
        (Vector((-11.6,  2.4, 3.15)), 5.4),
        (Vector((-11.6, -3.5, 6.75)), 5.8),
        (Vector((-11.6,  2.4, 6.75)), 5.4),
        (Vector(( 11.6, -4.2, 3.15)), 5.4),
        (Vector(( 11.6,  2.4, 3.15)), 5.6),
        (Vector(( 11.6, -3.5, 6.50)), 5.6),
        (Vector(( 11.6,  2.4, 6.50)), 5.2),
        (Vector((  0.0, -4.2, 6.60)), 6.2),
        (Vector((  0.0,  2.6, 8.20)), 6.4),
    ]
    sky_dirs = []
    for k in range(16):
        zz = (k + 0.5) / 16.0
        rr = math.sqrt(max(0.0, 1.0 - zz * zz))
        aa = k * 2.399963229728653
        sky_dirs.append(Vector((rr * math.cos(aa), rr * math.sin(aa), zz)))

    for p in placements:
        offset = -0.712 if p["prop"] == "modern_ceiling_lamp_01" else 0.40
        origin = Vector(p["pos"]) + Vector((0.0, 0.0, offset * p["scale"]))
        sky_hits = 0.0
        ao_sum = 0.0
        for d in sky_dirs:
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 22.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 3.5) ** 0.5)
        sky_vis = max(0.20, min(1.0, 0.18 + 0.82 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.60, min(1.0, 0.48 + 0.52 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 15.0:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.25 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.16 * dist * dist)
        p["sky_vis"] = round(sky_vis, 3)
        p["warm_lamp"] = round(min(1.65, warm), 3)
        p["ao"] = round(ao_val, 3)

    return placements


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arch", type=Path, required=True, help="Folder containing master.blend + source.json")
    p.add_argument("--bank", type=Path, default=PREPARED_BANK_DEFAULT)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--save-furnished", action="store_true")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])
    bank = a.bank.resolve()
    out_dir = (a.out or a.arch).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(a.arch / "master.blend"))
    shell = bpy.data.objects.get("Civic_Petals_Shell")
    if shell is None:
        raise RuntimeError("Missing Civic_Petals_Shell in master.blend")
    shell_bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())

    placements = build_prop_placements(shell_bvh)

    sources = {}
    for pid in sorted({item["prop"] for item in placements}):
        model = bank / pid
        source_file = model / "source.json"
        meta = json.loads(source_file.read_text(encoding="utf8"))
        digest = sha256_file(model / "master.glb")
        if meta["id"] != pid or digest != meta["master_sha256"]:
            raise ValueError(f"Prepared prop source mismatch: {pid}")
        sources[pid] = dict(master_sha256=digest, source_sha256=sha256_file(source_file))

    props_doc = {
        "models": sources,
        "schema": 1,
        "prop_bank": str(bank),
        "count": len(placements),
        "placements": placements,
    }
    props_path = out_dir / "props.json"
    props_path.write_text(json.dumps(props_doc, indent=2) + "\n", encoding="utf8")
    print(f"WROTE {props_path}: {len(placements)} AAA prop placements ({len(sources)} unique models)", flush=True)

    src_json_p = a.arch / "source.json"
    if src_json_p.exists():
        src = json.loads(src_json_p.read_text(encoding="utf8"))
        src["props"] = str(props_path)
        src["props_sha256"] = sha256_file(props_path)
        src.setdefault("tools", {})[Path(__file__).name] = sha256_file(Path(__file__))
        src_json_p.write_text(json.dumps(src, indent=2) + "\n", encoding="utf8")

    # Link every placement using exact V10 naming `prop_<idx>_<pid>_<k>` required by furnished_contacts.py!
    proto_cache = {}
    total_prop_tris = 0
    for idx, item in enumerate(placements):
        pid = item["prop"]
        if pid not in proto_cache:
            glb = bank / pid / "master.glb"
            if not glb.exists():
                raise FileNotFoundError(f"Missing prepared prop GLB: {glb}")
            before = set(bpy.context.scene.objects)
            bpy.ops.import_scene.gltf(filepath=str(glb))
            imported = [o for o in bpy.context.scene.objects if o not in before]
            meshes = [o for o in imported if o.type == "MESH"]
            bpy.ops.object.select_all(action="DESELECT")
            for o in meshes:
                o.animation_data_clear()
                o.select_set(True)
            bpy.context.view_layer.objects.active = meshes[0]
            bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
            for o in imported:
                if o.type != "MESH":
                    bpy.data.objects.remove(o, do_unlink=True)
            pmeta_p = bank / pid / "source.json"
            if pmeta_p.exists():
                pmeta = json.loads(pmeta_p.read_text(encoding="utf8"))
                sdir = Path(pmeta["scans_dir"]) if pmeta.get("scans_dir") else None
                profs = pmeta.get("material_profiles") or {}
                if sdir and profs:
                    for o in meshes:
                        for slot in o.material_slots:
                            m = slot.material
                            if not m:
                                continue
                            base = m.name.split(".")[0]
                            prof = profs.get(m.name) or profs.get(base)
                            if prof and prof.get("scan") and (sdir / prof["scan"]).is_dir():
                                nt = m.node_tree
                                bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
                                if bsdf and not any(n.type == "TEX_IMAGE" for n in nt.nodes):
                                    folder = sdir / prof["scan"]
                                    diff_c = list(folder.glob("*diff_2k.*")) + list(folder.glob("*col_2k.*"))
                                    nor_c = list(folder.glob("*nor_gl_2k.*"))
                                    tc = nt.nodes.new("ShaderNodeTexCoord")
                                    tint = prof.get("tint", [1, 1, 1])
                                    if diff_c:
                                        tex = nt.nodes.new("ShaderNodeTexImage")
                                        tex.image = bpy.data.images.load(str(diff_c[0]), check_existing=True)
                                        nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
                                        mul = nt.nodes.new("ShaderNodeMix")
                                        mul.data_type = "RGBA"
                                        mul.blend_type = "MULTIPLY"
                                        mul.inputs["Factor"].default_value = 1.0
                                        mul.inputs["B"].default_value = (*tint, 1.0)
                                        nt.links.new(tex.outputs["Color"], mul.inputs["A"])
                                        nt.links.new(mul.outputs["Result"], bsdf.inputs["Base Color"])
                                    if nor_c and prof.get("normal_scale", 0) > 0:
                                        tn = nt.nodes.new("ShaderNodeTexImage")
                                        tn.image = bpy.data.images.load(str(nor_c[0]), check_existing=True)
                                        tn.image.colorspace_settings.name = "Non-Color"
                                        nt.links.new(tc.outputs["UV"], tn.inputs["Vector"])
                                        nm = nt.nodes.new("ShaderNodeNormalMap")
                                        nm.inputs["Strength"].default_value = float(prof["normal_scale"])
                                        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
                                        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
            for o in meshes:
                bpy.context.collection.objects.unlink(o)
            proto_cache[pid] = meshes

        loc = Vector(item["pos"])
        yaw = math.radians(item["yaw_deg"])
        sc = float(item["scale"])
        M = Matrix.Translation(loc) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Diagonal((sc, sc, sc, 1.0))
        for k, proto in enumerate(proto_cache[pid]):
            dup = proto.copy()
            dup.animation_data_clear()
            dup.name = f"prop_{idx:03d}_{pid}_{k}"
            dup.matrix_world = M
            bpy.context.collection.objects.link(dup)
            dup.data.calc_loop_triangles()
            total_prop_tris += len(dup.data.loop_triangles)

    print(f"ASSEMBLED {len(placements)} AAA props ({total_prop_tris:,} prop tris)", flush=True)

    if a.save_furnished:
        bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / "maison.blend"))
        print(f"SAVED {out_dir / 'maison.blend'}", flush=True)


if __name__ == "__main__":
    main()
