"""Lot E1b — AAA Class-A Transit & Spaceport Vehicles Builder (Blender 5.2 CLI).

Builds three hero solarpunk vehicles with seamless Class-A parametric shells,
furnished interiors behind transparent `arch_glass` (role 28), 2K Poly Haven CC0
PBR material profiles, strict attachment contracts, automated geometry audits,
and GPU-locked Cycles BEFORE vs AFTER comparison proofs:

  1. `panoramic_train` (`kind=suspended_train`, Z in [-5.300, 0.000], 22k-38k tris)
  2. `cable_cabin`     (`kind=cable_cabin`,     Z in [0.000, 2.850], grip at (0,0,2.850), <=12k tris)
  3. `civil_shuttle`   (`kind=shuttle`,         nose -X, Z in [0.000, 6.680], pads at Z=0, 28k-45k tris)

Usage (either Python wrapper or directly via Blender 5.2 CLI):
  C:\\Python313\\python.exe tools/city/build_transit_vehicles_e1.py
  C:\\Python313\\python.exe tools/city/build_transit_vehicles_e1.py --only civil_shuttle --proof
  "C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe" -b --factory-startup -t 4 \\
      --python tools/city/build_transit_vehicles_e1.py -- --proof
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

BLENDER_EXE = Path(r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")
DEFAULT_OUT = Path(r"G:\ExoluneAssets\vague1-aaa-2026-12-13\e1")
DEFAULT_SCANS = Path(r"G:\ExoluneAssets\arch-scans")
DEFAULT_GPU_LOCK = Path(r"G:\ExoluneAssets\batiments-aaa-2026-12-12\.gpu.lock")

ASSET_SPECS = {
    "panoramic_train": {
        "kind": "suspended_train",
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\panoramic_train\tripo-out\panoramic-train-95c5949c\model.glb",
        "tripo_sha": "02fceaa731f85560ee4819bbdfb1a3b2329d4133970faf961bf6cd14479decb6",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\panoramic_train\master.glb",
        "ref_png": r"E:\ExoluneAssets\city-tripo-2026-11-11\inputs\panoramic_train-clean.png",
        "tri_min": 22000,
        "tri_max": 38000,
        "tri_hard_max": 60000,
    },
    "cable_cabin": {
        "kind": "cable_cabin",
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\cable_cabin\tripo-out\cable-cabin-f206316a\model.glb",
        "tripo_sha": "80e717a1924d98b635ebd23ca6df859054753add6769dbaa249c6ba7650adc1b",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-05\models\cable_cabin\master.glb",
        "ref_png": r"E:\ExoluneAssets\city-tripo-2026-11-11\inputs\cable_cabin-clean.png",
        "tri_min": 6000,
        "tri_max": 11500,
        "tri_hard_max": 12000,
    },
    "civil_shuttle": {
        "kind": "shuttle",
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\civil_shuttle\tripo-out\civil-shuttle-c247631f\model.glb",
        "tripo_sha": "05420f5d42ae9e9d390f90f0692e99285e5db88606a385ca43f7f609bdb06596",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-05\models\civil_shuttle\master.glb",
        "ref_png": r"E:\ExoluneAssets\city-tripo-2026-11-11\inputs\civil_shuttle-clean.png",
        "tri_min": 28000,
        "tri_max": 45000,
        "tri_hard_max": 60000,
    },
}

ALL_IDS = ["panoramic_train", "cable_cabin", "civil_shuttle"]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# =============================================================================
# Outer Python launcher (spawns Blender 5.2 CLI with -t 4 and manages GPU lock)
# =============================================================================
def run_outer_cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--scans", type=Path, default=DEFAULT_SCANS)
    parser.add_argument("--only", choices=ALL_IDS, default=None)
    parser.add_argument("--proof", action="store_true", help="Render Cycles BEFORE vs AFTER proof sheet")
    parser.add_argument("--proof-only", action="store_true", help="Skip rebuild and render proofs only")
    parser.add_argument("--samples", type=int, default=48)
    parser.add_argument("--res", default="960x640")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--proof-copy", type=Path, default=None, help="Optional extra path to copy final proof sheet")
    args = parser.parse_args()

    ids = [args.only] if args.only else list(ALL_IDS)
    args.out.mkdir(parents=True, exist_ok=True)

    if not args.proof_only:
        for aid in ids:
            cmd = [
                str(BLENDER_EXE), "-b", "--factory-startup", "-t", str(args.threads),
                "--python-exit-code", "1",
                "--python", str(Path(__file__).resolve()), "--",
                "--mode", "build", "--only", aid,
                "--out", str(args.out), "--scans", str(args.scans),
            ]
            print(f"[E1b] Building {aid}...", flush=True)
            subprocess.run(cmd, check=True)

    if args.proof or args.proof_only:
        import review_batch_native
        proof_dir = args.out / "_proofs"
        proof_dir.mkdir(parents=True, exist_ok=True)
        with review_batch_native.gpu_lock(DEFAULT_GPU_LOCK, owner="transit-vehicles"):
            cmd = [
                str(BLENDER_EXE), "-b", "--factory-startup", "-t", str(args.threads),
                "--python-exit-code", "1",
                "--python", str(Path(__file__).resolve()), "--",
                "--mode", "proof",
                "--out", str(args.out), "--scans", str(args.scans),
                "--samples", str(args.samples), "--res", args.res,
            ]
            if args.only:
                cmd += ["--only", args.only]
            print("[E1b] Rendering Cycles BEFORE vs AFTER proofs under GPU lock...", flush=True)
            subprocess.run(cmd, check=True)

        assemble_contact_sheet(args.out, ids, args.proof_copy)


def assemble_contact_sheet(out_root: Path, ids: list[str], extra_copy: Path | None = None):
    from PIL import Image, ImageDraw, ImageFont

    proof_dir = out_root / "_proofs"
    rows = []
    for aid in ids:
        b_path = proof_dir / f"{aid}_before.png"
        a1_path = proof_dir / f"{aid}_after_hero.png"
        a2_path = proof_dir / f"{aid}_after_alt.png"
        if not (b_path.exists() and a1_path.exists()):
            continue
        imgs = [Image.open(b_path).convert("RGB"), Image.open(a1_path).convert("RGB")]
        if a2_path.exists():
            imgs.append(Image.open(a2_path).convert("RGB"))
        rows.append((aid, imgs))

    if not rows:
        print("[E1b] No proof images found to assemble.", flush=True)
        return

    w, h = rows[0][1][0].size
    ncols = max(len(r[1]) for r in rows)
    pad = 16
    hdr = 38
    sheet_w = ncols * w + (ncols + 1) * pad
    sheet_h = len(rows) * (h + hdr) + (len(rows) + 1) * pad + 44
    sheet = Image.new("RGB", (sheet_w, sheet_h), (18, 22, 26))
    draw = ImageDraw.Draw(sheet)

    try:
        font_lg = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 24)
        font_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 19)
    except Exception:
        font_lg = ImageFont.load_default()
        font_sm = ImageFont.load_default()

    draw.text(
        (pad, 10),
        "Exolune Lot E1b — Transit & Spaceport Vehicles (Cycles BEFORE Legacy Tripo vs AFTER AAA Class-A)",
        fill=(235, 232, 224),
        font=font_lg,
    )

    col_titles = ["BEFORE (Legacy Tripo)", "AFTER AAA (Hero 3/4)", "AFTER AAA (Rear / Detail)"]
    for ri, (aid, imgs) in enumerate(rows):
        y0 = 44 + pad + ri * (h + hdr + pad)
        meta_p = out_root / aid / "source.json"
        meta_txt = ""
        if meta_p.exists():
            m = json.loads(meta_p.read_text(encoding="utf8"))
            lo, hi = m["bounds_z_up"]
            sz = [hi[i] - lo[i] for i in range(3)]
            meta_txt = f"  |  {m['triangles']:,} tris  |  {sz[0]:.2f}x{sz[1]:.2f}x{sz[2]:.2f} m  |  Z=[{lo[2]:.3f}, {hi[2]:.3f}]"
        for ci, im in enumerate(imgs):
            x0 = pad + ci * (w + pad)
            label = f"{aid} — {col_titles[ci]}" + (meta_txt if ci == 1 else "")
            col_fill = (255, 198, 130) if ci > 0 else (180, 192, 200)
            draw.text((x0 + 4, y0 + 6), label, fill=col_fill, font=font_sm)
            sheet.paste(im, (x0, y0 + hdr))

    sheet_path = proof_dir / "lot_e1b_before_after_proof.png"
    sheet.save(sheet_path)
    print(f"[E1b] Saved contact sheet: {sheet_path}", flush=True)
    if extra_copy is not None:
        extra_copy.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(extra_copy)
        print(f"[E1b] Copied contact sheet: {extra_copy}", flush=True)


# =============================================================================
# Inside-Blender 5.2 implementation
# =============================================================================
if "bpy" not in sys.modules:
    try:
        import bpy  # noqa: F401
    except ImportError:
        if __name__ == "__main__":
            run_outer_cli()
        sys.exit(0)

import bmesh  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Euler, Matrix, Vector  # noqa: E402


# -----------------------------------------------------------------------------
# Scene & Mesh Utilities
# -----------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_smooth_weighted(obj, sharp_deg=36.0):
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    limit = math.radians(sharp_deg)
    for e in bm.edges:
        e.smooth = (len(e.link_faces) == 2 and e.calc_face_angle(0.0) < limit)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(mesh)
    bm.free()
    bpy.context.view_layer.objects.active = obj
    mod = obj.modifiers.new("WN", "WEIGHTED_NORMAL")
    mod.keep_sharp = True
    bpy.ops.object.modifier_apply(modifier=mod.name)


def box_project_uv(obj, scale=0.5, layer_name="UVMap"):
    mesh = obj.data
    uv_layer = mesh.uv_layers.get(layer_name) or mesh.uv_layers.new(name=layer_name)
    for poly in mesh.polygons:
        n = poly.normal
        ax = max(range(3), key=lambda k: abs(n[k]))
        for li in poly.loop_indices:
            p = mesh.vertices[mesh.loops[li].vertex_index].co
            if ax == 2:
                uv = (p.x * scale, p.y * scale)
            elif ax == 1:
                uv = (p.x * scale, p.z * scale)
            else:
                uv = (p.y * scale, p.z * scale)
            uv_layer.data[li].uv = uv


def clean_bmesh(bm, merge_dist=1e-5, recalc_normals=True):
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=merge_dist)
    bm.faces.ensure_lookup_table()
    bad = [f for f in bm.faces if f.calc_area() < 1e-8]
    if bad:
        bmesh.ops.delete(bm, geom=bad, context="FACES")
    if recalc_normals and len(bm.faces) > 0:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.normal_update()


def link_mesh(
    name: str,
    bm: bmesh.types.BMesh,
    mat,
    smooth=True,
    sharp_deg=38.0,
    uv_scale=0.5,
    auto_uv=True,
    recalc_normals=True,
    detail: int = 0,
):
    clean_bmesh(bm, recalc_normals=recalc_normals)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if isinstance(mat, (list, tuple)):
        for m in mat:
            mesh.materials.append(m)
    elif mat is not None:
        mesh.materials.append(mat)
    if auto_uv:
        box_project_uv(obj, scale=uv_scale)
    if smooth:
        set_smooth_weighted(obj, sharp_deg=sharp_deg)
    else:
        for p in mesh.polygons:
            p.use_smooth = False
    if detail > 0:
        obj["detail"] = int(detail)
    return obj


# -----------------------------------------------------------------------------
# PBR Material Library (2K Poly Haven CC0 scans -> materials.py profiles)
# Linear PBR albedo calibrated cleanly for both AgX Cycles and Exolune DX12!
# -----------------------------------------------------------------------------
def load_image(path: Path, colorspace="sRGB"):
    img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def make_pbr_material(
    name: str,
    city_mat: str,
    tint=(1.0, 1.0, 1.0),
    rough=0.45,
    metal=0.0,
    scan_dir: Path | None = None,
    scan_prefix: str | None = None,
    normal_strength=0.25,
    tex_mix=1.0,
    emission=None,
    emission_strength=0.0,
    alpha=1.0,
    ior=1.52,
    is_thin_glass=False,
):
    mat = bpy.data.materials.new(name)
    mat["city_material"] = city_mat
    mat["city_scan"] = scan_prefix or ""
    mat["city_tint"] = [float(c) for c in tint]
    mat["city_rough"] = float(rough)
    mat["city_metal"] = float(metal)
    mat["city_normal_scale"] = float(normal_strength)
    mat["city_tex_mix"] = float(tex_mix)
    mat["city_emission"] = [float(c) for c in emission] if emission else [0.0, 0.0, 0.0]
    mat["city_emission_strength"] = float(emission_strength)

    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")

    if is_thin_glass:
        # Realistic curved automotive/aerospace tinted panoramic glass for Cycles:
        # crisp blue-teal sky Fresnel reflections while keeping warm cabins super clear!
        mix = nt.nodes.new("ShaderNodeMixShader")
        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        ramp = nt.nodes.new("ShaderNodeMapRange")

        transp.inputs["Color"].default_value = (0.58, 0.74, 0.78, 1.0)
        glossy.inputs["Color"].default_value = (0.76, 0.90, 0.96, 1.0)
        glossy.inputs["Roughness"].default_value = max(0.015, rough)
        lw.inputs["Blend"].default_value = 0.26
        ramp.inputs["From Min"].default_value = 0.0
        ramp.inputs["From Max"].default_value = 1.0
        ramp.inputs["To Min"].default_value = 0.12
        ramp.inputs["To Max"].default_value = 0.78
        nt.links.new(lw.outputs["Fresnel"], ramp.inputs["Value"])
        nt.links.new(ramp.outputs["Result"], mix.inputs["Fac"])
        nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
        nt.links.new(glossy.outputs["BSDF"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
        mat.diffuse_color = (*tint, alpha)
        return mat

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (*tint, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["IOR"].default_value = ior
    if "Coat Weight" in bsdf.inputs and city_mat == "ceramic" and rough < 0.32:
        bsdf.inputs["Coat Weight"].default_value = 0.30
        bsdf.inputs["Coat Roughness"].default_value = 0.08
    if emission is not None and emission_strength > 0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength

    if scan_dir and scan_prefix and (scan_dir / scan_prefix).is_dir():
        folder = scan_dir / scan_prefix
        diff_c = sorted(folder.glob("*diff_2k.*")) + sorted(folder.glob("*col_2k.*"))
        nor_c = sorted(folder.glob("*nor_gl_2k.*"))
        rough_c = sorted(folder.glob("*rough_2k.*"))

        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

        if diff_c:
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = load_image(diff_c[0], "sRGB")
            nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
            mul = nt.nodes.new("ShaderNodeMix")
            mul.data_type = "RGBA"
            mul.blend_type = "MULTIPLY"
            mul.inputs["Factor"].default_value = 1.0
            mul.inputs["B"].default_value = (*tint, 1.0)
            nt.links.new(tex.outputs["Color"], mul.inputs["A"])
            if tex_mix < 0.99:
                bl = nt.nodes.new("ShaderNodeMix")
                bl.data_type = "RGBA"
                bl.blend_type = "MIX"
                bl.inputs["Factor"].default_value = tex_mix
                bl.inputs["A"].default_value = (*tint, 1.0)
                nt.links.new(mul.outputs["Result"], bl.inputs["B"])
                nt.links.new(bl.outputs["Result"], bsdf.inputs["Base Color"])
            else:
                nt.links.new(mul.outputs["Result"], bsdf.inputs["Base Color"])

        if rough_c:
            tr = nt.nodes.new("ShaderNodeTexImage")
            tr.image = load_image(rough_c[0], "Non-Color")
            nt.links.new(mp.outputs["Vector"], tr.inputs["Vector"])
            rm = nt.nodes.new("ShaderNodeMapRange")
            rm.inputs["To Min"].default_value = max(0.06, rough - 0.08)
            rm.inputs["To Max"].default_value = min(0.98, rough + 0.08)
            nt.links.new(tr.outputs["Color"], rm.inputs["Value"])
            nt.links.new(rm.outputs["Result"], bsdf.inputs["Roughness"])

        if nor_c and normal_strength > 0:
            tn = nt.nodes.new("ShaderNodeTexImage")
            tn.image = load_image(nor_c[0], "Non-Color")
            nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nm.inputs["Strength"].default_value = normal_strength
            nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    mat.diffuse_color = (*tint, alpha)
    return mat


def build_materials(scans: Path, negative_z_vehicle: bool = False):
    # Linear PBR calibrated so satin ivory never clips while deep teal, warm caramel-ochre
    # upholstery, warm oak timber, dark titanium bogies, and glowing amber LEDs pop vividly!
    cer_tint = (0.88, 0.85, 0.79) if negative_z_vehicle else (0.83, 0.80, 0.74)
    cer_rough = 0.22 if negative_z_vehicle else 0.26
    return {
        "ceramic": make_pbr_material(
            "vehicle_ceramic", "ceramic", tint=cer_tint, rough=cer_rough, metal=0.03,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.022, tex_mix=0.06,
        ),
        "teal": make_pbr_material(
            "vehicle_teal", "teal", tint=(0.015, 0.072, 0.082), rough=0.30, metal=0.22,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.05, tex_mix=0.20,
        ),
        "teal_gloss": make_pbr_material(
            "vehicle_teal_visor", "teal", tint=(0.010, 0.042, 0.055), rough=0.14, metal=0.25,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.02, tex_mix=0.12,
        ),
        "teal_matte": make_pbr_material(
            "vehicle_teal_matte", "teal", tint=(0.022, 0.050, 0.058), rough=0.68, metal=0.10,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.09, tex_mix=0.26,
        ),
        "metal_dark": make_pbr_material(
            "vehicle_metal_dark", "bronze", tint=(0.048, 0.056, 0.064), rough=0.28, metal=0.86,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.35,
        ),
        "titanium": make_pbr_material(
            "vehicle_titanium", "satin_metal", tint=(0.56, 0.59, 0.62), rough=0.24, metal=0.94,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.055, tex_mix=0.28,
        ),
        "bronze": make_pbr_material(
            "vehicle_bronze", "bronze", tint=(0.54, 0.36, 0.18), rough=0.26, metal=0.90,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.055, tex_mix=0.28,
        ),
        "floor": make_pbr_material(
            "cabin_floor", "timber", tint=(0.58, 0.39, 0.21), rough=0.44, metal=0.0,
            scan_dir=scans, scan_prefix="plank_flooring_04", normal_strength=0.30, tex_mix=0.78,
        ),
        "oak": make_pbr_material(
            "cabin_oak", "timber", tint=(0.54, 0.35, 0.18), rough=0.38, metal=0.0,
            scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.22, tex_mix=0.65,
        ),
        "seat": make_pbr_material(
            "cabin_seat_ochre", "linen", tint=(0.58, 0.26, 0.040), rough=0.78, metal=0.0,
            scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.30, tex_mix=0.38,
        ),
        "liner": make_pbr_material(
            "cabin_liner", "ceramic", tint=(0.76, 0.68, 0.56), rough=0.48, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.035, tex_mix=0.08,
        ),
        "glass": make_pbr_material(
            "arch_glass", "arch_glass", tint=(0.45, 0.74, 0.80), rough=0.022, metal=0.0,
            alpha=0.18, ior=1.52, is_thin_glass=True,
        ),
        "solar": make_pbr_material(
            "vehicle_solar", "solar", tint=(0.012, 0.052, 0.140), rough=0.18, metal=0.38,
        ),
        "led_amber": make_pbr_material(
            "vehicle_led_amber", "light", tint=(1.0, 0.52, 0.10), rough=0.18, metal=0.0,
            emission=(1.0, 0.44, 0.06), emission_strength=9.5,
        ),
        "led_white": make_pbr_material(
            "vehicle_led_white", "light", tint=(1.0, 0.94, 0.82), rough=0.14, metal=0.0,
            emission=(1.0, 0.90, 0.72), emission_strength=11.0,
        ),
        "screen": make_pbr_material(
            "cockpit_screen", "control_screen", tint=(0.10, 0.72, 0.70), rough=0.18, metal=0.10,
            emission=(0.14, 0.82, 0.78), emission_strength=6.0,
        ),
    }


def collect_material_profiles():
    profiles = {}
    for m in bpy.data.materials:
        if "city_material" in m:
            profiles[m.name] = {
                "city_material": str(m["city_material"]),
                "scan": str(m.get("city_scan", "")),
                "tint": list(m.get("city_tint", [1.0, 1.0, 1.0])),
                "rough": float(m.get("city_rough", 0.5)),
                "metal": float(m.get("city_metal", 0.0)),
                "normal_scale": float(m.get("city_normal_scale", 0.25)),
                "tex_mix": float(m.get("city_tex_mix", 1.0)),
                "emission": list(m.get("city_emission", [0.0, 0.0, 0.0])),
                "emission_strength": float(m.get("city_emission_strength", 0.0)),
            }
    return profiles


# -----------------------------------------------------------------------------
# Class-A Parametric Geometry Primitives
# -----------------------------------------------------------------------------
def smoothstep(e0: float, e1: float, x: float) -> float:
    if abs(e1 - e0) < 1e-12:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def signed_pow(v: float, p: float) -> float:
    return math.copysign(abs(v) ** p, v)


def _safe_face(bm: bmesh.types.BMesh, verts):
    uniq = []
    for v in verts:
        if not uniq or v != uniq[-1]:
            uniq.append(v)
    if len(uniq) > 1 and uniq[0] == uniq[-1]:
        uniq.pop()
    if len(uniq) < 3:
        return None
    p0 = uniq[0].co
    area2 = 0.0
    for i in range(1, len(uniq) - 1):
        area2 += (uniq[i].co - p0).cross(uniq[i + 1].co - p0).length
    if area2 < 1e-8:
        return None
    try:
        return bm.faces.new(uniq)
    except ValueError:
        return None


def add_quad_grid(bm: bmesh.types.BMesh, pts_grid, closed_u=False, closed_v=False, flip=False):
    nu = len(pts_grid)
    nv = len(pts_grid[0])
    vgrid = [[bm.verts.new(p) for p in row] for row in pts_grid]
    u_end = nu if closed_u else nu - 1
    v_end = nv if closed_v else nv - 1
    for i in range(u_end):
        i2 = (i + 1) % nu
        for j in range(v_end):
            j2 = (j + 1) % nv
            quad = [vgrid[i][j], vgrid[i2][j], vgrid[i2][j2], vgrid[i][j2]]
            if flip:
                quad.reverse()
            _safe_face(bm, quad)
    return vgrid


def add_thick_surface(
    bm: bmesh.types.BMesh,
    outer_grid,
    inner_grid,
    closed_u=False,
    closed_v=False,
    cap_u0=True,
    cap_u1=True,
    cap_v0=True,
    cap_v1=True,
    bevel_edge=0.0,
):
    nu = len(outer_grid)
    nv = len(outer_grid[0])
    if bevel_edge > 0.0:
        og = [[p.copy() for p in row] for row in outer_grid]
        if not closed_u and cap_u0 and nu >= 2:
            for j in range(nv):
                og[0][j] = og[0][j].lerp(inner_grid[0][j], bevel_edge)
        if not closed_u and cap_u1 and nu >= 2:
            for j in range(nv):
                og[-1][j] = og[-1][j].lerp(inner_grid[-1][j], bevel_edge)
        if not closed_v and cap_v0 and nv >= 2:
            for i in range(nu):
                og[i][0] = og[i][0].lerp(inner_grid[i][0], bevel_edge)
        if not closed_v and cap_v1 and nv >= 2:
            for i in range(nu):
                og[i][-1] = og[i][-1].lerp(inner_grid[i][-1], bevel_edge)
        outer_grid = og

    vo = add_quad_grid(bm, outer_grid, closed_u=closed_u, closed_v=closed_v, flip=False)
    vi = add_quad_grid(bm, inner_grid, closed_u=closed_u, closed_v=closed_v, flip=True)
    u_end = nu if closed_u else nu - 1
    v_end = nv if closed_v else nv - 1

    if not closed_u and cap_u0:
        for j in range(v_end):
            j2 = (j + 1) % nv
            _safe_face(bm, [vo[0][j], vo[0][j2], vi[0][j2], vi[0][j]])
    if not closed_u and cap_u1:
        for j in range(v_end):
            j2 = (j + 1) % nv
            _safe_face(bm, [vo[-1][j2], vo[-1][j], vi[-1][j], vi[-1][j2]])
    if not closed_v and cap_v0:
        for i in range(u_end):
            i2 = (i + 1) % nu
            _safe_face(bm, [vo[i2][0], vo[i][0], vi[i][0], vi[i2][0]])
    if not closed_v and cap_v1:
        for i in range(u_end):
            i2 = (i + 1) % nu
            _safe_face(bm, [vo[i][-1], vo[i2][-1], vi[i2][-1], vi[i][-1]])


def add_sweep_tube(
    bm: bmesh.types.BMesh,
    pts: list[Vector],
    rx: float,
    ry: float | None = None,
    n_seg: int = 10,
    closed_loop: bool = False,
    cap_ends: bool = True,
    super_p: float = 2.0,
    up_hint: Vector = Vector((0, 0, 1)),
    radii_scale: list[float] | None = None,
):
    if ry is None:
        ry = rx
    n = len(pts)
    if n < 2:
        return
    tangents = []
    for i in range(n):
        if closed_loop:
            t = pts[(i + 1) % n] - pts[(i - 1) % n]
        elif i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        t = t.normalized() if t.length > 1e-9 else Vector((1, 0, 0))
        tangents.append(t)

    t0 = tangents[0]
    hint = up_hint if abs(t0.dot(up_hint)) < 0.92 else Vector((0, 1, 0))
    b0 = t0.cross(hint)
    if b0.length < 1e-8:
        b0 = t0.cross(Vector((1, 0, 0)))
    b0.normalize()
    n0 = b0.cross(t0).normalized()

    frames = [(n0, b0)]
    for i in range(1, n):
        tp, tc = tangents[i - 1], tangents[i]
        np_, bp_ = frames[-1]
        axis = tp.cross(tc)
        if axis.length > 1e-7:
            angle = math.acos(max(-1.0, min(1.0, tp.dot(tc))))
            q = Matrix.Rotation(angle, 3, axis.normalized())
            nc = (q @ np_).normalized()
            bc = tc.cross(nc).normalized()
            nc = bc.cross(tc).normalized()
        else:
            nc, bc = np_, bp_
        frames.append((nc, bc))

    rings = []
    for i, p in enumerate(pts):
        sc = radii_scale[i] if radii_scale is not None else 1.0
        nc, bc = frames[i]
        ring = []
        for k in range(n_seg):
            ang = math.tau * k / n_seg
            ca = signed_pow(math.cos(ang), 2.0 / super_p)
            sa = signed_pow(math.sin(ang), 2.0 / super_p)
            ring.append(bm.verts.new(p + bc * (ca * rx * sc) + nc * (sa * ry * sc)))
        rings.append(ring)

    end_i = n if closed_loop else n - 1
    for i in range(end_i):
        i2 = (i + 1) % n
        r1, r2 = rings[i], rings[i2]
        for k in range(n_seg):
            k2 = (k + 1) % n_seg
            _safe_face(bm, [r1[k], r2[k], r2[k2], r1[k2]])

    if cap_ends and not closed_loop:
        c0 = bm.verts.new(pts[0])
        c1 = bm.verts.new(pts[-1])
        for k in range(n_seg):
            k2 = (k + 1) % n_seg
            _safe_face(bm, [c0, rings[0][k2], rings[0][k]])
            _safe_face(bm, [c1, rings[-1][k], rings[-1][k2]])


def add_beveled_box(bm: bmesh.types.BMesh, center, size, bevel=0.02, segments=2, rot_euler=(0.0, 0.0, 0.0)):
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    sx, sy, sz = size
    for v in tmp.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    bv = min(bevel, min(sx, sy, sz) * 0.42)
    if bv > 1e-4:
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=bv, segments=segments, affect="EDGES", clamp_overlap=True)
    M = Matrix.Translation(Vector(center)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(tmp, matrix=M, verts=tmp.verts[:])
    _merge_bmesh(bm, tmp)
    tmp.free()


def add_rounded_deck(bm: bmesh.types.BMesh, x_vals: list[float], half_w_fn, z_top: float, thickness: float = 0.08):
    """Build a strictly contoured interior cabin deck slab that NEVER pokes outside curved hulls."""
    top_r = [bm.verts.new(Vector((x, +half_w_fn(x), z_top))) for x in x_vals]
    top_l = [bm.verts.new(Vector((x, -half_w_fn(x), z_top))) for x in x_vals]
    bot_r = [bm.verts.new(Vector((x, +half_w_fn(x) * 0.94, z_top - thickness))) for x in x_vals]
    bot_l = [bm.verts.new(Vector((x, -half_w_fn(x) * 0.94, z_top - thickness))) for x in x_vals]
    for i in range(len(x_vals) - 1):
        _safe_face(bm, [top_l[i], top_l[i + 1], top_r[i + 1], top_r[i]])
        _safe_face(bm, [bot_r[i], bot_r[i + 1], bot_l[i + 1], bot_l[i]])
        _safe_face(bm, [top_r[i], top_r[i + 1], bot_r[i + 1], bot_r[i]])
        _safe_face(bm, [top_l[i + 1], top_l[i], bot_l[i], bot_l[i + 1]])
    _safe_face(bm, [top_r[0], bot_r[0], bot_l[0], top_l[0]])
    _safe_face(bm, [top_l[-1], bot_l[-1], bot_r[-1], top_r[-1]])


def add_cylinder_part(bm: bmesh.types.BMesh, p0, p1, r0: float, r1: float | None = None, segs: int = 16, cap=True):
    if r1 is None:
        r1 = r0
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    L = d.length
    if L < 1e-6:
        return
    axis = d / L
    hint = Vector((0, 0, 1)) if abs(axis.z) < 0.92 else Vector((1, 0, 0))
    u = axis.cross(hint).normalized()
    v = axis.cross(u).normalized()
    ring0, ring1 = [], []
    for k in range(segs):
        ang = math.tau * k / segs
        ca, sa = math.cos(ang), math.sin(ang)
        ring0.append(bm.verts.new(p0 + (u * ca + v * sa) * r0))
        ring1.append(bm.verts.new(p1 + (u * ca + v * sa) * r1))
    for k in range(segs):
        k2 = (k + 1) % segs
        _safe_face(bm, [ring0[k], ring1[k], ring1[k2], ring0[k2]])
    if cap:
        c0 = bm.verts.new(p0)
        c1 = bm.verts.new(p1)
        for k in range(segs):
            k2 = (k + 1) % segs
            _safe_face(bm, [c0, ring0[k2], ring0[k]])
            _safe_face(bm, [c1, ring1[k], ring1[k2]])


def add_lathe(bm: bmesh.types.BMesh, profile_rz: list[tuple[float, float]], center, axis="Z", segs: int = 24, closed_profile=False):
    c = Vector(center)
    ax = {"X": Vector((1, 0, 0)), "Y": Vector((0, 1, 0)), "Z": Vector((0, 0, 1))}[axis]
    u = Vector((0, 1, 0)) if axis == "X" else Vector((1, 0, 0))
    v = ax.cross(u).normalized()
    rings = []
    for r, z in profile_rz:
        if r <= 1e-5:
            rings.append([bm.verts.new(c + ax * z)])
        else:
            ring = []
            for k in range(segs):
                ang = math.tau * k / segs
                ring.append(bm.verts.new(c + ax * z + (u * math.cos(ang) + v * math.sin(ang)) * r))
            rings.append(ring)
    n = len(rings)
    end_i = n if closed_profile else n - 1
    for i in range(end_i):
        r1, r2 = rings[i], rings[(i + 1) % n]
        if len(r1) == 1 and len(r2) == 1:
            continue
        elif len(r1) == 1:
            for k in range(segs):
                _safe_face(bm, [r1[0], r2[(k + 1) % segs], r2[k]])
        elif len(r2) == 1:
            for k in range(segs):
                _safe_face(bm, [r2[0], r1[k], r1[(k + 1) % segs]])
        else:
            for k in range(segs):
                k2 = (k + 1) % segs
                _safe_face(bm, [r1[k], r2[k], r2[k2], r1[k2]])


def _merge_bmesh(dst: bmesh.types.BMesh, src: bmesh.types.BMesh):
    vmap = [dst.verts.new(v.co) for v in src.verts]
    for f in src.faces:
        _safe_face(dst, [vmap[v.index] for v in f.verts])


def add_ergonomic_seat(
    bm_wood: bmesh.types.BMesh,
    bm_cushion: bmesh.types.BMesh,
    pos,
    yaw: float = 0.0,
    width: float = 0.62,
    depth: float = 0.56,
    seat_h: float = 0.44,
    back_h: float = 0.94,
    arms: bool = True,
    low_poly: bool = False,
):
    seg = 1 if low_poly else 2
    M = Matrix.Translation(Vector(pos)) @ Matrix.Rotation(yaw, 4, "Z")

    def place_box(bm, c, s, bv, rx=0.0, ry=0.0):
        tmp = bmesh.new()
        add_beveled_box(tmp, (0, 0, 0), s, bevel=bv, segments=seg, rot_euler=(rx, ry, 0.0))
        bmesh.ops.transform(tmp, matrix=M @ Matrix.Translation(Vector(c)), verts=tmp.verts[:])
        _merge_bmesh(bm, tmp)
        tmp.free()

    place_box(bm_wood, (0.0, 0.0, seat_h * 0.36), (depth * 0.64, width * 0.70, seat_h * 0.72), 0.038)
    place_box(bm_wood, (0.02, 0.0, seat_h - 0.045), (depth * 0.90, width * 0.96, 0.085), 0.028)
    place_box(bm_wood, (-depth * 0.39, 0.0, seat_h + (back_h - seat_h) * 0.48),
              (0.075, width * 0.94, back_h - seat_h + 0.04), 0.030, ry=-0.18)

    place_box(bm_cushion, (0.05, 0.0, seat_h + 0.058), (depth * 0.84, width * 0.88, 0.13), 0.046)
    place_box(bm_cushion, (-depth * 0.29, 0.0, seat_h + (back_h - seat_h) * 0.43),
              (0.135, width * 0.86, (back_h - seat_h) * 0.82), 0.050, ry=-0.18)
    place_box(bm_cushion, (-depth * 0.36, 0.0, back_h - 0.045),
              (0.115, width * 0.64, 0.175), 0.045, ry=-0.12)

    if arms:
        for sy in (-1.0, 1.0):
            place_box(bm_wood, (-0.02, sy * (width * 0.50), seat_h + 0.18), (depth * 0.74, 0.058, 0.056), 0.020)
            place_box(bm_wood, (0.19, sy * (width * 0.50), seat_h + 0.08), (0.058, 0.052, 0.20), 0.016)


def add_lounge_bench(
    bm_wood: bmesh.types.BMesh,
    bm_cushion: bmesh.types.BMesh,
    pos,
    yaw: float = 0.0,
    length: float = 1.80,
    depth: float = 0.58,
    seat_h: float = 0.43,
    back_h: float = 0.92,
    cushions: int = 3,
    low_poly: bool = False,
):
    seg = 1 if low_poly else 2
    M = Matrix.Translation(Vector(pos)) @ Matrix.Rotation(yaw, 4, "Z")

    def place_box(bm, c, s, bv, rx=0.0):
        tmp = bmesh.new()
        add_beveled_box(tmp, (0, 0, 0), s, bevel=bv, segments=seg, rot_euler=(rx, 0.0, 0.0))
        bmesh.ops.transform(tmp, matrix=M @ Matrix.Translation(Vector(c)), verts=tmp.verts[:])
        _merge_bmesh(bm, tmp)
        tmp.free()

    place_box(bm_wood, (0.0, -0.04, seat_h * 0.38), (length * 0.94, depth * 0.70, seat_h * 0.76), 0.032)
    place_box(bm_wood, (0.0, 0.0, seat_h - 0.035), (length, depth * 0.96, 0.075), 0.026)
    for sx in (-1.0, 1.0):
        place_box(bm_wood, (sx * (length * 0.48), -0.02, seat_h + 0.12), (0.075, depth * 0.88, 0.28), 0.028)
    place_box(bm_wood, (0.0, -depth * 0.42, seat_h + (back_h - seat_h) * 0.46),
              (length * 0.96, 0.068, back_h - seat_h + 0.04), 0.026, rx=-0.16)

    cw = (length - 0.16) / cushions
    for k in range(cushions):
        cx = -0.5 * (length - 0.16) + (k + 0.5) * cw
        place_box(bm_cushion, (cx, 0.05, seat_h + 0.055), (cw * 0.94, depth * 0.80, 0.13), 0.045)
        place_box(bm_cushion, (cx, -depth * 0.27, seat_h + (back_h - seat_h) * 0.47),
                  (cw * 0.93, 0.145, (back_h - seat_h) * 0.88), 0.050, rx=-0.16)


def add_sculpted_bogie_pod(
    bm_cer: bmesh.types.BMesh,
    bm_dark: bmesh.types.BMesh,
    bm_ti: bmesh.types.BMesh,
    bm_amber: bmesh.types.BMesh,
    cx: float,
    z_roof: float,
    z_top: float,
    scale: float = 1.0,
    low_poly: bool = False,
):
    """Sculpted aerodynamic Solarpunk Y-arch suspension pylon + rounded twin-pod linear-motor rail carriage.

    Exact top wheel/clamp crown touches `z_top` centered on `(cx, 0.0)`!
    """
    h_span = z_top - z_roof
    z_neck_top = z_top - 0.52 * scale
    seg_t = 8 if low_poly else 12

    # 1. Organic curved Y-arch ceramic suspension pylon flaring smoothly into roof
    for dx_l in (-1.0, 1.0):
        pts, scs = [], []
        n_k = 8 if low_poly else 11
        for k in range(n_k):
            t = k / (n_k - 1)
            lx = cx + dx_l * lerp(0.86 * scale, 0.30 * scale, t ** 0.72)
            lz = lerp(z_roof - 0.05 * scale, z_neck_top, t)
            pts.append(Vector((lx, 0.0, lz)))
            scs.append(lerp(1.26, 0.84, t))
        add_sweep_tube(bm_cer, pts, rx=0.44 * scale, ry=0.16 * scale, n_seg=seg_t,
                       super_p=2.6, up_hint=Vector((1, 0, 0)), radii_scale=scs)

    # Rounded sculpted ceramic saddle collar with recessed glowing amber side accent
    add_beveled_box(bm_cer, (cx, 0.0, z_neck_top - 0.04 * scale),
                    (1.12 * scale, 0.88 * scale, 0.22 * scale), bevel=0.065 * scale, segments=2)
    for sy in (-1.0, 1.0):
        add_beveled_box(bm_amber, (cx, sy * 0.445 * scale, z_neck_top - 0.04 * scale),
                        (0.42 * scale, 0.025 * scale, 0.045 * scale), bevel=0.010 * scale, segments=1)

    # 2. Exposed brushed-titanium hydraulic damper core & cross-yoke inside open ceramic arch
    for sy in (-1.0, 1.0):
        add_cylinder_part(bm_ti, (cx, sy * 0.22 * scale, z_roof), (cx, sy * 0.22 * scale, z_top - 0.40 * scale),
                          0.072 * scale, 0.072 * scale, segs=seg_t)
        add_cylinder_part(bm_dark, (cx, sy * 0.22 * scale, lerp(z_roof, z_neck_top, 0.28)),
                          (cx, sy * 0.22 * scale, lerp(z_roof, z_neck_top, 0.74)),
                          0.112 * scale, 0.112 * scale, segs=seg_t)
        if not low_poly:
            for dx_b in (-0.38 * scale, 0.38 * scale):
                add_cylinder_part(bm_ti, (cx + dx_b, sy * 0.28 * scale, z_roof + 0.04 * scale),
                                  (cx + dx_b * 0.32, sy * 0.20 * scale, z_neck_top),
                                  0.036 * scale, 0.036 * scale, segs=8)
    add_cylinder_part(bm_dark, (cx, 0.0, z_neck_top - 0.10 * scale), (cx, 0.0, z_top - 0.28 * scale),
                      0.24 * scale, 0.26 * scale, segs=seg_t + 2)

    # 3. Sculpted Rounded Dark-Gunmetal Twin-Pod Rail-Clamping Carriage (matching reference PNG!)
    # Sleek rounded stadium/racetrack outer bumper pods with wrap-around glowing amber strips
    z_pod = z_top - 0.30 * scale
    pod_r = 0.20 * scale
    pod_len = 1.92 * scale
    pod_w = 1.12 * scale
    # Sculpted rounded oval carriage body (built as smooth rounded racetrack loop + beveled core)
    add_beveled_box(bm_dark, (cx, 0.0, z_pod), (pod_len, pod_w, 0.30 * scale), bevel=0.11 * scale, segments=2 if low_poly else 3)
    # Sculpted outer rounded side bumper cowlings
    for sy in (-1.0, 1.0):
        bumper_pts = []
        for k in range(9):
            t = k / 8.0
            bx_p = cx + lerp(-0.88 * scale, 0.88 * scale, t)
            by_p = sy * (0.48 * scale + 0.09 * scale * math.sin(math.pi * t))
            bumper_pts.append(Vector((bx_p, by_p, z_pod)))
        add_sweep_tube(bm_dark, bumper_pts, rx=0.14 * scale, ry=0.12 * scale, n_seg=8, super_p=2.4)
        # Glowing wrap-around amber LED status accent hugging bumper
        led_pts = [p + Vector((0.0, sy * 0.125 * scale, 0.0)) for p in bumper_pts[1:-1]]
        add_sweep_tube(bm_amber, led_pts, rx=0.022 * scale, ry=0.018 * scale, n_seg=6)

    # Upper center rail-clamping guide block & twin flanged steel roller wheels touching EXACTLY z_top!
    wheel_r = 0.218 * scale
    wheel_z = z_top - wheel_r  # exact wheel top = z_top!
    add_beveled_box(bm_dark, (cx, 0.0, z_top - 0.100 * scale),
                    (1.56 * scale, 0.44 * scale, 0.200 * scale), bevel=0.03 * scale, segments=2)
    for dx_w in (-0.64 * scale, +0.64 * scale):
        add_cylinder_part(bm_ti, (cx + dx_w, -0.46 * scale, wheel_z), (cx + dx_w, +0.46 * scale, wheel_z),
                          0.056 * scale, 0.056 * scale, segs=8)
        for sy in (-1.0, 1.0):
            wy = sy * 0.30 * scale
            prof = [
                (0.0, -0.068 * scale), (wheel_r * 0.88, -0.068 * scale), (wheel_r, -0.048 * scale),
                (wheel_r, +0.048 * scale), (wheel_r * 0.88, +0.068 * scale), (0.0, +0.068 * scale),
            ]
            # Multiple-of-4 segments guarantees a vertex lands at exact +Z crown = z_top!
            add_lathe(bm_ti, prof, (cx + dx_w, wy, wheel_z), axis="Y", segs=16 if low_poly else 20)


# =============================================================================
# VEHICLE 1: `panoramic_train` (Articulated 2-car suspended panoramic train)
# Contract: X in [-8.485, +8.485], Y in [-2.218, +2.218], Z in [-5.300, 0.000]
# =============================================================================
def _train_car_pt(s: float, theta: float, sign_x: float = 1.0, offset_n: float = 0.0) -> Vector:
    x_gang = 0.560
    x_nose_start = 5.950
    x_nose_end = 8.455
    s_nose = 0.70

    if s <= s_nose:
        t_body = s / s_nose
        ax = lerp(x_gang, x_nose_start, t_body)
        g_taper = 0.90 + 0.10 * smoothstep(0.0, 0.10, t_body)
        n_taper = 1.0 - 0.03 * smoothstep(0.75, 1.0, t_body)
        rx = 2.170 * g_taper * n_taper
        rz_top = 1.910 * (0.94 + 0.06 * smoothstep(0.0, 0.10, t_body))
        rz_bot = 1.910 * (0.91 + 0.09 * smoothstep(0.0, 0.12, t_body))
        zc = -3.390 + 0.06 * (1.0 - smoothstep(0.0, 0.12, t_body))
    else:
        t = (s - s_nose) / (1.0 - s_nose)
        ang = t * (math.pi * 0.5)
        ax = x_nose_start + (x_nose_end - x_nose_start) * (max(0.0, math.sin(ang)) ** 0.88)
        ca = max(0.0, math.cos(ang))
        rx = 2.170 * (ca ** 0.62) * 0.97
        rz_top = 1.910 * (ca ** 0.66)
        rz_bot = 1.910 * (ca ** 0.72)
        zc = -3.390 - 0.42 * (t ** 1.45)

    cy = math.cos(theta)
    sz = math.sin(theta)
    p = 2.30 if sz >= 0.0 else 2.50
    y = rx * signed_pow(cy, 2.0 / p)
    z = zc + (rz_top if sz >= 0.0 else rz_bot) * signed_pow(sz, 2.0 / p)

    if s > 0.62 and sz < 0.0:
        z += 0.24 * smoothstep(0.62, 0.98, s) * ((-sz) ** 1.3)

    if abs(offset_n) > 1e-7:
        ny = cy / max(rx, 0.15)
        nz = sz / max(rz_top if sz >= 0 else rz_bot, 0.15)
        nx = 1.45 * (((s - s_nose) / (1.0 - s_nose)) ** 1.6) if s > s_nose else 0.0
        nvec = Vector((nx, ny, nz))
        if nvec.length > 1e-8:
            nvec.normalize()
        ax += nvec.x * offset_n
        y += nvec.y * offset_n
        z += nvec.z * offset_n

    return Vector((sign_x * ax, y, z))


def _train_surface_patch(bm, s_vals, theta_fn, sign_x, thickness, outer_off=0.0, bevel_edge=0.14):
    outer_g, inner_g = [], []
    for s in s_vals:
        thetas = theta_fn(s)
        outer_g.append([_train_car_pt(s, th, sign_x, outer_off) for th in thetas])
        inner_g.append([_train_car_pt(s, th, sign_x, outer_off - thickness) for th in thetas])
    add_thick_surface(bm, outer_g, inner_g, bevel_edge=bevel_edge)


def build_panoramic_train(mats: dict) -> list:
    objs = []
    bm_cer = bmesh.new()
    bm_teal = bmesh.new()
    bm_tmatte = bmesh.new()
    bm_dark = bmesh.new()
    bm_ti = bmesh.new()
    bm_brz = bmesh.new()
    bm_floor = bmesh.new()
    bm_oak = bmesh.new()
    bm_seat = bmesh.new()
    bm_liner = bmesh.new()
    bm_glass = bmesh.new()
    bm_amber = bmesh.new()
    bm_white = bmesh.new()

    TH_ROOF_R = math.radians(56.0)
    TH_ROOF_L = math.radians(124.0)
    TH_SILL_R = math.radians(-22.0)
    TH_SILL_L = math.radians(202.0)

    for sign_x in (-1.0, 1.0):
        # 1. Ivory Ceramic Roof Crown Cap (tapers gracefully into rounded panoramic brow — zero square corner!)
        s_roof = [lerp(0.0, 0.78, i / 20) for i in range(21)]
        def roof_thetas(s):
            narrow = math.radians(28.0) * (smoothstep(0.46, 0.78, s) ** 1.2)
            return [lerp(TH_ROOF_R + narrow, TH_ROOF_L - narrow, j / 10) for j in range(11)]
        _train_surface_patch(bm_cer, s_roof, roof_thetas, sign_x, thickness=0.14, outer_off=0.0, bevel_edge=0.16)

        # 2. Ivory Ceramic Lower Belly Hull (s in [0.0, 0.845], exact bottom touches Z = -5.300!)
        # Clean angular separation from dark-teal side fairing -> ZERO coplanar jagged grazing!
        s_belly = [lerp(0.0, 0.845, i / 22) for i in range(23)]
        def belly_thetas(s):
            return [lerp(math.radians(216.0), math.radians(324.0), j / 16) for j in range(17)]
        _train_surface_patch(bm_cer, s_belly, belly_thetas, sign_x, thickness=0.15, outer_off=0.0, bevel_edge=0.14)

        # Smooth curved ivory chin keel underneath the nose headlamp bezel (strictly below teal bezel!)
        s_scoop = [lerp(0.840, 0.965, i / 7) for i in range(8)]
        _train_surface_patch(
            bm_cer, s_scoop,
            lambda s: [lerp(math.radians(238.0), math.radians(302.0), j / 10) for j in range(11)],
            sign_x, thickness=0.11, outer_off=0.006, bevel_edge=0.15,
        )

        # 3. Inner Gangway Ivory Ceramic Collar Frame (s in [0.0, 0.11], wraps down to belly keel — zero slit!)
        s_col = [lerp(0.0, 0.11, i / 5) for i in range(6)]
        for side_th in (
            [lerp(math.radians(-38.0), TH_ROOF_R + 0.04, j / 10) for j in range(11)],
            [lerp(TH_ROOF_L - 0.04, math.radians(218.0), j / 10) for j in range(11)],
        ):
            _train_surface_patch(bm_cer, s_col, lambda s, th=side_th: th, sign_x, thickness=0.15, outer_off=0.008, bevel_edge=0.16)

        # 4. Iconic Sweeping Diagonal Ivory Ceramic A-Pillar Ribbons (tapered flush into roof & belly!)
        for sy in (-1.0, 1.0):
            pts_pil = []
            for k in range(16):
                t = k / 15.0
                s_c = lerp(0.50, 0.78, t ** 0.90)
                th = lerp(TH_ROOF_R + 0.08, TH_SILL_R - 0.14, t) if sy > 0 else lerp(TH_ROOF_L - 0.08, TH_SILL_L + 0.14, t)
                pts_pil.append(_train_car_pt(s_c, th, sign_x, offset_n=-0.012))
            add_sweep_tube(bm_cer, pts_pil, rx=0.078, ry=0.118, n_seg=10, super_p=2.8,
                           radii_scale=[0.48 + 0.62 * max(0.0, math.sin(math.pi * k / 15.0)) for k in range(16)])

        # 5. Deep Dark-Teal Recessed Lower Side Chassis Fairing & Nose Headlamp Bezel (starts at s=0.0!)
        s_skirt = [lerp(0.00, 0.855, i / 20) for i in range(21)]
        for a0, a1 in ((math.radians(-40.0), math.radians(-19.0)), (math.radians(199.0), math.radians(220.0))):
            _train_surface_patch(
                bm_teal, s_skirt,
                lambda s, a0=a0, a1=a1: [lerp(a0, a1, j / 4) for j in range(5)],
                sign_x, thickness=0.08, outer_off=-0.016, bevel_edge=0.12,
            )

        # Clean non-overlapping dark-teal nose headlamp bezel (above ivory chin keel!)
        s_chin = [lerp(0.845, 0.985, i / 8) for i in range(9)]
        _train_surface_patch(
            bm_teal, s_chin,
            lambda s: [lerp(math.radians(196.0), math.radians(242.0), j / 6) for j in range(7)],
            sign_x, thickness=0.08, outer_off=-0.008, bevel_edge=0.10,
        )
        _train_surface_patch(
            bm_teal, s_chin,
            lambda s: [lerp(math.radians(298.0), math.radians(344.0), j / 6) for j in range(7)],
            sign_x, thickness=0.08, outer_off=-0.008, bevel_edge=0.10,
        )
        # Central dark-teal front nose bumper bridge above amber smile
        _train_surface_patch(
            bm_teal, [lerp(0.920, 0.990, i / 5) for i in range(6)],
            lambda s: [lerp(math.radians(235.0), math.radians(305.0), j / 8) for j in range(9)],
            sign_x, thickness=0.075, outer_off=0.002, bevel_edge=0.10,
        )

        # Sculpted Twin LED Headlight/Taillight Clusters + Sweeping Amber Nose Chin Contour
        for sy in (-1.0, 1.0):
            th_hl = math.radians(-26.0 if sy > 0 else 206.0)
            p_hl = _train_car_pt(0.920, th_hl, sign_x, offset_n=-0.015)
            p_hl_out = _train_car_pt(0.920, th_hl, sign_x, offset_n=0.032)
            add_cylinder_part(bm_dark, p_hl, p_hl_out, 0.14, 0.12, segs=14)
            add_cylinder_part(bm_white, p_hl.lerp(p_hl_out, 0.35), p_hl_out + Vector((sign_x * 0.012, 0, 0)), 0.095, 0.082, segs=12)

            p_mk = _train_car_pt(0.875, math.radians(-25.0 if sy > 0 else 205.0), sign_x, offset_n=-0.012)
            p_mk_out = _train_car_pt(0.875, math.radians(-25.0 if sy > 0 else 205.0), sign_x, offset_n=0.024)
            add_cylinder_part(bm_white, p_mk, p_mk_out, 0.052, 0.045, segs=10)

        chin_led = [_train_car_pt(0.945, math.radians(lerp(202.0, 338.0, k / 18)), sign_x, offset_n=0.018) for k in range(19)]
        add_sweep_tube(bm_amber, chin_led, rx=0.024, ry=0.020, n_seg=6)

        for sy in (-1.0, 1.0):
            th_led = math.radians(-30.0 if sy > 0 else 210.0)
            flank_led = [_train_car_pt(lerp(0.15, 0.62, k / 10), th_led, sign_x, offset_n=0.008) for k in range(11)]
            add_sweep_tube(bm_amber, flank_led, rx=0.025, ry=0.018, n_seg=6)

        # 6. Flush Continuous Curved Panoramic Tinted Glazing (arch_glass, role 28)
        s_gl = [lerp(0.09, 0.980, i / 24) for i in range(25)]
        for side_g0, side_g1 in ((TH_SILL_R - 0.02, TH_ROOF_R + 0.04), (TH_ROOF_L - 0.04, TH_SILL_L + 0.02)):
            g_grid = []
            for s in s_gl:
                extra = math.radians(16.0) * smoothstep(0.62, 0.94, s)
                a0 = side_g0 - (extra if side_g0 > 1.0 else 0.0)
                a1 = side_g1 + (extra if side_g0 < 0.5 else 0.0)
                g_grid.append([_train_car_pt(s, lerp(a0, a1, j / 8), sign_x, offset_n=-0.028) for j in range(9)])
            add_quad_grid(bm_glass, g_grid, flip=(sign_x < 0))

        s_dome = [lerp(0.76, 0.992, i / 10) for i in range(11)]
        dome_grid = [[_train_car_pt(s, lerp(math.radians(52.0), math.radians(128.0), j / 8), sign_x, -0.028) for j in range(9)] for s in s_dome]
        add_quad_grid(bm_glass, dome_grid, flip=(sign_x < 0))

        apex_v = bm_glass.verts.new(_train_car_pt(1.0, math.pi * 0.5, sign_x, -0.028))
        cap_ring = [bm_glass.verts.new(_train_car_pt(0.985, lerp(TH_SILL_R, TH_SILL_L, j / 14), sign_x, -0.028)) for j in range(15)]
        for j in range(14):
            tri = [cap_ring[j], apex_v, cap_ring[j + 1]]
            if sign_x < 0:
                tri.reverse()
            _safe_face(bm_glass, tri)

        # 7. Sleek Minimal Dark-Teal Double Sliding Door Frames & Nose Dome Mullions
        #    (Wide uninterrupted panoramic windows — zero clutter!)
        for sy in (-1.0, 1.0):
            # Center double sliding doors ONLY (s in [0.27, 0.45])
            for s_post, rx_p in [(0.27, 0.046), (0.36, 0.032), (0.45, 0.046)]:
                post_pts = [
                    _train_car_pt(
                        s_post,
                        lerp(TH_SILL_R if sy > 0 else TH_SILL_L, TH_ROOF_R if sy > 0 else TH_ROOF_L, k / 9),
                        sign_x, offset_n=-0.008,
                    )
                    for k in range(10)
                ]
                add_sweep_tube(bm_teal, post_pts, rx=rx_p, ry=0.040, n_seg=8, super_p=2.8)

            # Vertical glowing warm-amber LED door-edge status strips
            for ds in (-0.011, +0.011):
                led_pts = [
                    _train_car_pt(
                        0.36 + ds,
                        lerp(math.radians(-10.0 if sy > 0 else 190.0), math.radians(24.0 if sy > 0 else 156.0), k / 6),
                        sign_x, offset_n=0.016,
                    )
                    for k in range(7)
                ]
                add_sweep_tube(bm_amber, led_pts, rx=0.016, ry=0.014, n_seg=6)

            # Clean upper & lower window perimeter tracks
            for th_bar in (TH_ROOF_R if sy > 0 else TH_ROOF_L, TH_SILL_R if sy > 0 else TH_SILL_L):
                bar_pts = [_train_car_pt(lerp(0.10, 0.72, k / 10), th_bar, sign_x, offset_n=-0.012) for k in range(11)]
                add_sweep_tube(bm_teal, bar_pts, rx=0.038, ry=0.036, n_seg=6, super_p=2.5)

        # Continuous Nose Dome Curved Dark-Teal Mullions (start cleanly INSIDE roof brow s=0.72, end INSIDE nose bezel s=0.985!)
        for th_rib in (math.radians(34.0), math.radians(146.0)):
            rib_pts = []
            for k in range(13):
                t = k / 12.0
                s_r = lerp(0.72, 0.985, t)
                # Curve from roof brow edge down into lower nose corner
                th_c = lerp(math.radians(66.0 if th_rib < 1.5 else 114.0),
                            math.radians(-18.0 if th_rib < 1.5 else 198.0), t ** 0.95)
                rib_pts.append(_train_car_pt(s_r, th_c, sign_x, offset_n=-0.008))
            add_sweep_tube(bm_teal, rib_pts, rx=0.034, ry=0.038, n_seg=6, super_p=2.4)

        # 8. Visible Furnished Interior Cabin (Contoured Oak Deck — ZERO hull pokethrough!)
        z_fl = -4.52
        xs_deck = [sign_x * lerp(0.55, 7.82, i / 16) for i in range(17)]
        if sign_x < 0:
            xs_deck.reverse()

        def train_deck_hw(x_abs_val: float) -> float:
            ax = abs(x_abs_val)
            if ax < 1.0:
                return 1.55
            if ax <= 5.95:
                return 1.72
            t = max(0.0, min(1.0, (ax - 5.95) / 2.25))
            return max(0.28, 1.72 * ((1.0 - t * t) ** 0.72))

        add_rounded_deck(bm_floor, xs_deck, train_deck_hw, z_top=z_fl, thickness=0.09)

        # Warm interior ceiling liner & organic curved oak structural rib arches
        z_ceil = -1.78
        add_beveled_box(bm_liner, (sign_x * 4.05, 0.0, z_ceil + 0.07), (6.30, 1.95, 0.07), bevel=0.02, segments=1)
        for s_arch in (0.18, 0.46, 0.64):
            arch_pts = [_train_car_pt(s_arch, lerp(TH_SILL_R + 0.06, TH_SILL_L - 0.06, k / 16), sign_x, offset_n=-0.16) for k in range(17)]
            add_sweep_tube(bm_oak, arch_pts, rx=0.052, ry=0.062, n_seg=6, super_p=2.2)

        # Glowing warm-amber circular overhead ceiling light rings + longitudinal cove strips
        for x_ring in (2.30, 4.75, 6.55):
            r_pts = [Vector((sign_x * (x_ring + 0.54 * math.cos(math.tau * k / 16)), 0.50 * math.sin(math.tau * k / 16), z_ceil - 0.015)) for k in range(16)]
            add_sweep_tube(bm_amber, r_pts, rx=0.024, ry=0.018, n_seg=6, closed_loop=True)
        for sy in (-1.0, 1.0):
            cove_pts = [Vector((sign_x * lerp(1.10, 6.10, k / 6), sy * 0.85, z_ceil - 0.02)) for k in range(7)]
            add_sweep_tube(bm_amber, cove_pts, rx=0.022, ry=0.016, n_seg=6)

        # Rich Golden-Ochre & Warm Oak Passenger Lounge Seating
        for sy in (-1.0, 1.0):
            yaw_f = 0.0 if sign_x > 0 else math.pi
            add_ergonomic_seat(
                bm_oak, bm_seat,
                pos=(sign_x * 6.55, sy * 0.64, z_fl),
                yaw=yaw_f, width=0.64, depth=0.58, seat_h=0.44, back_h=0.96, arms=True, low_poly=True,
            )
            add_beveled_box(bm_oak, (sign_x * 5.82, sy * 0.78, z_fl + 0.40), (0.32, 0.88, 0.80), bevel=0.035, segments=1)

        for sy in (-1.0, 1.0):
            yaw_b = math.pi if sy > 0 else 0.0
            add_lounge_bench(
                bm_oak, bm_seat,
                pos=(sign_x * 1.98, sy * 1.28, z_fl),
                yaw=yaw_b, length=1.82, depth=0.56, seat_h=0.43, back_h=0.94, cushions=3, low_poly=True,
            )
            add_lounge_bench(
                bm_oak, bm_seat,
                pos=(sign_x * 5.05, sy * 1.24, z_fl),
                yaw=yaw_b, length=1.18, depth=0.54, seat_h=0.43, back_h=0.94, cushions=2, low_poly=True,
            )

        # Brushed-bronze vertical grab poles & titanium overhead aisle handrails
        for x_pole in (2.85, 4.45):
            for sy in (-1.0, 1.0):
                add_cylinder_part(bm_brz, (sign_x * x_pole, sy * 0.68, z_fl), (sign_x * x_pole, sy * 0.68, z_ceil + 0.02), 0.022, 0.022, segs=8)
        for sy in (-1.0, 1.0):
            add_cylinder_part(bm_ti, (sign_x * 1.15, sy * 0.66, z_ceil - 0.24), (sign_x * 5.95, sy * 0.66, z_ceil - 0.24), 0.018, 0.018, segs=8)

        # 9. Sculpted Rounded Dual-Bogie Overhead Suspension Pod (exact top Z = 0.000!)
        add_sculpted_bogie_pod(
            bm_cer, bm_dark, bm_ti, bm_amber,
            cx=sign_x * 4.25, z_roof=-1.52, z_top=0.000, scale=1.0, low_poly=False,
        )

    # 10. Central Corrugated Accordion Articulation Bellows (x in [-0.62, +0.62])
    n_pleats = 7
    nx_b = n_pleats * 2 + 1
    nt_b = 28
    bellow_grid = []
    for i in range(nx_b):
        t = i / (nx_b - 1)
        bx_p = lerp(-0.60, 0.60, t)
        pleat = 0.072 if (i % 2 == 1) else -0.042
        row = []
        for j in range(nt_b):
            th = math.tau * j / nt_b
            p0 = _train_car_pt(0.0, th, 1.0, offset_n=-0.04 + pleat)
            row.append(Vector((bx_p, p0.y, p0.z)))
        bellow_grid.append(row)
    add_quad_grid(bm_tmatte, bellow_grid, closed_u=False, closed_v=True, flip=False)
    # Contoured inner vestibule floor strictly inside bellows
    add_rounded_deck(bm_floor, [-0.60, 0.0, 0.60], lambda x: 1.48, z_top=-4.52, thickness=0.09)

    parts = [
        ("Train_Ceramic_Shell", bm_cer, mats["ceramic"], True, 36.0, 0.45, 0),
        ("Train_Teal_Mullions_Fairing", bm_teal, mats["teal"], True, 34.0, 0.65, 0),
        ("Train_Articulation_Bellows", bm_tmatte, mats["teal_matte"], True, 48.0, 0.80, 0),
        ("Train_Bogie_Housings", bm_dark, mats["metal_dark"], True, 34.0, 0.80, 0),
        ("Train_Bogie_Wheels_Rails", bm_ti, mats["titanium"], True, 36.0, 1.0, 1),
        ("Train_Grab_Poles", bm_brz, mats["bronze"], True, 40.0, 1.0, 3),
        ("Train_Cabin_Floor", bm_floor, mats["floor"], True, 30.0, 0.70, 1),
        ("Train_Cabin_Oak_Trim", bm_oak, mats["oak"], True, 34.0, 0.85, 2),
        ("Train_Cabin_Seats", bm_seat, mats["seat"], True, 42.0, 1.20, 2),
        ("Train_Cabin_Liner", bm_liner, mats["liner"], True, 38.0, 0.50, 1),
        ("Train_Panoramic_Glass", bm_glass, mats["glass"], True, 55.0, 0.50, 0),
        ("Train_Amber_LEDs", bm_amber, mats["led_amber"], True, 45.0, 1.0, 2),
        ("Train_Headlamps", bm_white, mats["led_white"], True, 45.0, 1.0, 2),
    ]
    for name, bm, mat, sm, deg, uvs, det in parts:
        if len(bm.faces) > 0:
            rn = (name != "Train_Panoramic_Glass")
            objs.append(link_mesh(name, bm, mat, smooth=sm, sharp_deg=deg, uv_scale=uvs, recalc_normals=rn, detail=det))
        else:
            bm.free()

    return objs


# =============================================================================
# VEHICLE 2: `cable_cabin` (Suspended organic solarpunk cable-car pod)
# Contract: X in [-1.800, +1.800], Y in [-1.000, +1.000], Z in [0.000, 2.850]
#           Cable grip centered EXACTLY at (0.000, 0.000, 2.850), <= 12,000 tris!
# =============================================================================
def _cabin_pod_pt(u: float, theta: float, offset_n: float = 0.0) -> Vector:
    au = abs(u)
    sx = 1.0 if u >= 0.0 else -1.0
    ang = au * (math.pi * 0.5)
    x = sx * 1.785 * (max(0.0, math.sin(ang)) ** 0.84)
    ca = max(0.0, math.cos(ang))
    ry = 0.985 * (ca ** 0.56)
    rz = 0.960 * (ca ** 0.58)
    zc = 0.960

    cy = math.cos(theta)
    sz = math.sin(theta)
    p = 2.35 if sz >= 0.0 else 2.50
    y = ry * signed_pow(cy, 2.0 / p)
    z = zc + rz * signed_pow(sz, 2.0 / p)

    if abs(offset_n) > 1e-7:
        nx = sx * 1.35 * (au ** 1.8)
        ny = cy / max(ry, 0.14)
        nz = sz / max(rz, 0.14)
        nv = Vector((nx, ny, nz))
        if nv.length > 1e-8:
            nv.normalize()
        x += nv.x * offset_n
        y += nv.y * offset_n
        z += nv.z * offset_n

    return Vector((x, y, z))


def _cabin_patch(bm, u_vals, theta_fn, thickness, outer_off=0.0, bevel_edge=0.14):
    og, ig = [], []
    for u in u_vals:
        ths = theta_fn(u)
        og.append([_cabin_pod_pt(u, th, outer_off) for th in ths])
        ig.append([_cabin_pod_pt(u, th, outer_off - thickness) for th in ths])
    add_thick_surface(bm, og, ig, bevel_edge=bevel_edge)


def build_cable_cabin(mats: dict) -> list:
    objs = []
    bm_cer = bmesh.new()
    bm_teal = bmesh.new()
    bm_dark = bmesh.new()
    bm_ti = bmesh.new()
    bm_brz = bmesh.new()
    bm_floor = bmesh.new()
    bm_oak = bmesh.new()
    bm_seat = bmesh.new()
    bm_liner = bmesh.new()
    bm_glass = bmesh.new()
    bm_solar = bmesh.new()
    bm_amber = bmesh.new()
    bm_white = bmesh.new()

    TH_ROOF_R = math.radians(56.0)
    TH_ROOF_L = math.radians(124.0)
    TH_SILL_R = math.radians(-22.0)
    TH_SILL_L = math.radians(202.0)

    # 1. Monolithic Ivory Ceramic Roof Crown Cap (tapers smoothly into rounded panoramic brows!)
    u_roof = [lerp(-0.70, 0.70, i / 20) for i in range(21)]
    def c_roof_th(u):
        narrow = math.radians(24.0) * (smoothstep(0.30, 0.70, abs(u)) ** 1.2)
        return [lerp(TH_ROOF_R + narrow, TH_ROOF_L - narrow, j / 8) for j in range(9)]
    _cabin_patch(bm_cer, u_roof, c_roof_th, thickness=0.085, outer_off=0.0, bevel_edge=0.16)

    # 2. Monolithic Ivory Ceramic Lower Belly Hull (touches EXACT Z = 0.000!)
    u_belly = [lerp(-0.78, 0.78, i / 20) for i in range(21)]
    def c_belly_th(u):
        return [lerp(math.radians(216.0), math.radians(324.0), j / 12) for j in range(13)]
    _cabin_patch(bm_cer, u_belly, c_belly_th, thickness=0.090, outer_off=0.0, bevel_edge=0.14)

    # Clean ivory chin keel under both nose bezels (strictly below teal bezel -> zero grazing!)
    for sx in (-1.0, 1.0):
        u_sc = [sx * lerp(0.77, 0.95, i / 5) for i in range(6)]
        if sx < 0:
            u_sc.reverse()
        _cabin_patch(bm_cer, u_sc, lambda u: [lerp(math.radians(240.0), math.radians(300.0), j / 6) for j in range(7)],
                     thickness=0.075, outer_off=0.006, bevel_edge=0.14)

    # 3. Four Iconic Sweeping Diagonal Ceramic A-Pillar Ribbons (smoothly tapered into roof & belly!)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            pts = []
            for k in range(11):
                t = k / 10.0
                uc = sx * lerp(0.18, 0.64, t ** 0.90)
                th = lerp(TH_ROOF_R + 0.10, TH_SILL_R - 0.16, t) if sy > 0 else lerp(TH_ROOF_L - 0.10, TH_SILL_L + 0.16, t)
                pts.append(_cabin_pod_pt(uc, th, offset_n=-0.010))
            add_sweep_tube(bm_cer, pts, rx=0.052, ry=0.068, n_seg=8, super_p=2.6,
                           radii_scale=[0.42 + 0.68 * max(0.0, math.sin(math.pi * k / 10.0)) for k in range(11)])

    # 4. Flush Curved Roof Solar Cap (role 3, inset neatly fore & aft of hanger base!)
    for sx in (-1.0, 1.0):
        u_sol = [sx * lerp(0.26, 0.58, i / 5) for i in range(6)]
        if sx < 0:
            u_sol.reverse()
        s_og = [[_cabin_pod_pt(u, lerp(math.radians(68.0), math.radians(112.0), j / 4), 0.012) for j in range(5)] for u in u_sol]
        s_ig = [[_cabin_pod_pt(u, lerp(math.radians(68.0), math.radians(112.0), j / 4), -0.010) for j in range(5)] for u in u_sol]
        add_thick_surface(bm_solar, s_og, s_ig, bevel_edge=0.15)

    # 5. Deep Dark-Teal Lower Fairing, Nose Headlamp Bezels, Mullions & Center Sliding Doors
    u_sk = [lerp(-0.79, 0.79, i / 16) for i in range(17)]
    for a0, a1 in ((math.radians(-40.0), math.radians(-19.0)), (math.radians(199.0), math.radians(220.0))):
        _cabin_patch(bm_teal, u_sk, lambda u, a0=a0, a1=a1: [lerp(a0, a1, j / 2) for j in range(3)],
                     thickness=0.05, outer_off=-0.014, bevel_edge=0.10)

    for sx in (-1.0, 1.0):
        u_ch = [sx * lerp(0.77, 0.975, i / 5) for i in range(6)]
        if sx < 0:
            u_ch.reverse()
        for a0, a1 in ((math.radians(196.0), math.radians(242.0)), (math.radians(298.0), math.radians(344.0))):
            _cabin_patch(bm_teal, u_ch, lambda u, a0=a0, a1=a1: [lerp(a0, a1, j / 4) for j in range(5)],
                         thickness=0.052, outer_off=-0.006, bevel_edge=0.10)
        u_br = [sx * lerp(0.89, 0.985, i / 4) for i in range(5)]
        if sx < 0:
            u_br.reverse()
        _cabin_patch(bm_teal, u_br, lambda u: [lerp(math.radians(235.0), math.radians(305.0), j / 6) for j in range(7)],
                     thickness=0.050, outer_off=0.001, bevel_edge=0.10)
        for sy in (-1.0, 1.0):
            th_h = math.radians(-26.0 if sy > 0 else 206.0)
            p0 = _cabin_pod_pt(sx * 0.89, th_h, -0.010)
            p1 = _cabin_pod_pt(sx * 0.89, th_h, +0.022)
            add_cylinder_part(bm_dark, p0, p1, 0.068, 0.060, segs=10)
            add_cylinder_part(bm_white, p0.lerp(p1, 0.35), p1 + Vector((sx * 0.008, 0, 0)), 0.046, 0.038, segs=10)
        smile = [_cabin_pod_pt(sx * 0.92, math.radians(lerp(205.0, 335.0, k / 10)), 0.014) for k in range(11)]
        add_sweep_tube(bm_amber, smile, rx=0.016, ry=0.013, n_seg=5)

    for sy in (-1.0, 1.0):
        th_l = math.radians(-30.0 if sy > 0 else 210.0)
        add_sweep_tube(bm_amber, [_cabin_pod_pt(lerp(-0.46, 0.46, k / 6), th_l, 0.008) for k in range(7)], rx=0.016, ry=0.012, n_seg=5)

        # Center double sliding doors: crisp sleek dark-teal stiles
        for u_st, r_st in [(-0.24, 0.032), (0.0, 0.022), (+0.24, 0.032)]:
            st_pts = [_cabin_pod_pt(u_st, lerp(TH_SILL_R if sy > 0 else TH_SILL_L, TH_ROOF_R if sy > 0 else TH_ROOF_L, k / 7), -0.006) for k in range(8)]
            add_sweep_tube(bm_teal, st_pts, rx=r_st, ry=0.028, n_seg=6, super_p=2.5)
        # Vertical glowing amber door-split edge strips
        for du in (-0.020, +0.020):
            ld_pts = [_cabin_pod_pt(du, lerp(math.radians(-8.0 if sy > 0 else 188.0), math.radians(26.0 if sy > 0 else 154.0), k / 4), 0.014) for k in range(5)]
            add_sweep_tube(bm_amber, ld_pts, rx=0.011, ry=0.010, n_seg=5)

    # Continuous curved nose dome dark-teal mullions (start cleanly inside roof brow, terminate cleanly in nose bezel!)
    for sx in (-1.0, 1.0):
        for side_rib in (-1.0, 1.0):
            r_pts = []
            for k in range(9):
                t = k / 8.0
                uc = sx * lerp(0.65, 0.975, t)
                th_c = lerp(math.radians(66.0 if side_rib > 0 else 114.0),
                            math.radians(-18.0 if side_rib > 0 else 198.0), t ** 0.95)
                r_pts.append(_cabin_pod_pt(uc, th_c, -0.006))
            add_sweep_tube(bm_teal, r_pts, rx=0.022, ry=0.024, n_seg=6)

    # 6. Wrap-Around Flush Panoramic Tinted Glazing (arch_glass, role 28)
    u_gl = [lerp(-0.975, 0.975, i / 20) for i in range(21)]
    for g0, g1 in ((TH_SILL_R - 0.02, TH_ROOF_R + 0.03), (TH_ROOF_L - 0.03, TH_SILL_L + 0.02)):
        grid = []
        for u in u_gl:
            ext = math.radians(15.0) * smoothstep(0.56, 0.94, abs(u))
            a0 = g0 - (ext if g0 > 1.0 else 0.0)
            a1 = g1 + (ext if g0 < 0.5 else 0.0)
            grid.append([_cabin_pod_pt(u, lerp(a0, a1, j / 5), -0.018) for j in range(6)])
        add_quad_grid(bm_glass, grid, flip=False)

    for sx in (-1.0, 1.0):
        u_d = [sx * lerp(0.66, 0.985, i / 5) for i in range(6)]
        if sx < 0:
            u_d.reverse()
        dgrid = [[_cabin_pod_pt(u, lerp(math.radians(52.0), math.radians(128.0), j / 5), -0.018) for j in range(6)] for u in u_d]
        add_quad_grid(bm_glass, dgrid, flip=False)
        ap = bm_glass.verts.new(_cabin_pod_pt(sx * 1.0, math.pi * 0.5, -0.018))
        ring = [bm_glass.verts.new(_cabin_pod_pt(sx * 0.975, lerp(TH_SILL_R, TH_SILL_L, j / 8), -0.018)) for j in range(9)]
        for j in range(8):
            tri = [ring[j], ap, ring[j + 1]] if sx > 0 else [ring[j + 1], ap, ring[j]]
            _safe_face(bm_glass, tri)

    # 7. Visible Furnished Interior Cabin (Contoured Elliptical Oak Deck — ZERO hull pokethrough!)
    z_fl = 0.34
    xs_fl = [lerp(-1.46, 1.46, i / 12) for i in range(13)]
    add_rounded_deck(bm_floor, xs_fl, lambda x: max(0.22, 0.78 * (max(0.0, 1.0 - (x / 1.54) ** 2) ** 0.62)), z_top=z_fl, thickness=0.07)

    # Warm interior ceiling liner + glowing overhead circular dome LED ring
    z_cl = 1.76
    add_beveled_box(bm_liner, (0.0, 0.0, z_cl + 0.04), (1.80, 0.88, 0.055), bevel=0.02, segments=1)
    ring_l = [Vector((0.36 * math.cos(math.tau * k / 12), 0.32 * math.sin(math.tau * k / 12), z_cl - 0.01)) for k in range(12)]
    add_sweep_tube(bm_amber, ring_l, rx=0.018, ry=0.014, n_seg=5, closed_loop=True)

    # Dual Sleek Golden-Ochre & Oak Lounge Benches in asymmetric panoramic vis-a-vis layout:
    # -X half bench hugs +Y wall facing -Y; +X half bench hugs -Y wall facing +Y ->
    # keeps BOTH panoramic nose domes AND both center sliding doors 100% open while
    # showing rich warm golden-ochre tufted seats from EVERY viewing angle!
    add_lounge_bench(
        bm_oak, bm_seat,
        pos=(-0.76, +0.34, z_fl),
        yaw=math.pi, length=0.98, depth=0.44, seat_h=0.39, back_h=0.80, cushions=3, low_poly=True,
    )
    add_lounge_bench(
        bm_oak, bm_seat,
        pos=(+0.76, -0.34, z_fl),
        yaw=0.0, length=0.98, depth=0.44, seat_h=0.39, back_h=0.80, cushions=3, low_poly=True,
    )

    # Central sculpted oak pedestal console + glowing amber base halo + brushed-bronze vertical grab stanchion
    add_cylinder_part(bm_oak, (0.0, 0.0, z_fl), (0.0, 0.0, z_fl + 0.54), 0.15, 0.13, segs=12)
    add_cylinder_part(bm_amber, (0.0, 0.0, z_fl + 0.02), (0.0, 0.0, z_fl + 0.055), 0.158, 0.158, segs=12)
    add_cylinder_part(bm_brz, (0.0, 0.0, z_fl + 0.54), (0.0, 0.0, z_cl + 0.02), 0.020, 0.020, segs=8)

    # 8. Sculpted Central Gooseneck Hanger Neck & Rounded Twin-Sheave Cable Grip Trolley
    #    EXACT ATTACHMENT: centered at (x = 0.000, y = 0.000, z = 2.850)!
    add_sculpted_bogie_pod(
        bm_cer, bm_dark, bm_ti, bm_amber,
        cx=0.000, z_roof=1.88, z_top=2.850, scale=0.495, low_poly=True,
    )
    # Central spring-loaded steel cable grip jaw embracing cable along X at (y=0, z=2.850)
    for sy in (-1.0, 1.0):
        add_beveled_box(bm_ti, (0.0, sy * 0.038, 2.820), (0.18, 0.036, 0.060), bevel=0.008, segments=1)

    parts = [
        ("Cabin_Ceramic_Shell", bm_cer, mats["ceramic"], True, 36.0, 0.60, 0),
        ("Cabin_Teal_Mullions", bm_teal, mats["teal"], True, 34.0, 0.80, 0),
        ("Cabin_Grip_Housing", bm_dark, mats["metal_dark"], True, 34.0, 1.0, 0),
        ("Cabin_Grip_Steel", bm_ti, mats["titanium"], True, 36.0, 1.0, 0),
        ("Cabin_Stanchion", bm_brz, mats["bronze"], True, 40.0, 1.0, 3),
        ("Cabin_Floor", bm_floor, mats["floor"], True, 30.0, 0.90, 1),
        ("Cabin_Oak_Furniture", bm_oak, mats["oak"], True, 34.0, 1.0, 2),
        ("Cabin_Seat_Cushions", bm_seat, mats["seat"], True, 42.0, 1.30, 2),
        ("Cabin_Ceiling_Liner", bm_liner, mats["liner"], True, 38.0, 0.60, 1),
        ("Cabin_Panoramic_Glass", bm_glass, mats["glass"], True, 55.0, 0.60, 0),
        ("Cabin_Roof_Solar", bm_solar, mats["solar"], True, 32.0, 1.0, 1),
        ("Cabin_Amber_LEDs", bm_amber, mats["led_amber"], True, 45.0, 1.0, 2),
        ("Cabin_Headlamps", bm_white, mats["led_white"], True, 45.0, 1.0, 2),
    ]
    for name, bm, mat, sm, deg, uvs, det in parts:
        if len(bm.faces) > 0:
            rn = (name != "Cabin_Panoramic_Glass")
            objs.append(link_mesh(name, bm, mat, smooth=sm, sharp_deg=deg, uv_scale=uvs, recalc_normals=rn, detail=det))
        else:
            bm.free()

    return objs


# =============================================================================
# VEHICLE 3: `civil_shuttle` (Hero aerodynamic solarpunk civil orbital shuttle)
# Contract: Nose at -X (-8.000), Tail at +X (+8.000), Y in [-3.600, +3.600],
#           Z in [0.000, 6.680] with all 3 landing gear pads flat at Z = 0.000!
# =============================================================================
def _piecewise_smooth(x: float, knots: list[tuple[float, float]]) -> float:
    if x <= knots[0][0]:
        return knots[0][1]
    if x >= knots[-1][0]:
        return knots[-1][1]
    n = len(knots)
    for i in range(n - 1):
        x0, y0 = knots[i]
        x1, y1 = knots[i + 1]
        if x0 <= x <= x1:
            t = (x - x0) / max(x1 - x0, 1e-9)
            m0 = (y1 - y0) / (x1 - x0)
            m1 = m0
            if i > 0:
                xm, ym = knots[i - 1]
                s_prev = (y0 - ym) / (x0 - xm)
                m0 = 0.5 * (s_prev + m0) if (s_prev * m0 > 0) else 0.0
            if i + 2 < n:
                x2, y2 = knots[i + 2]
                s_next = (y2 - y1) / (x2 - x1)
                m1 = 0.5 * (m1 + s_next) if (m1 * s_next > 0) else 0.0
            dx = x1 - x0
            h00 = 2 * t**3 - 3 * t**2 + 1
            h10 = t**3 - 2 * t**2 + t
            h01 = -2 * t**3 + 3 * t**2
            h11 = t**3 - t**2
            return h00 * y0 + h10 * dx * m0 + h01 * y1 + h11 * dx * m1
    return knots[-1][1]


_SH_W_KNOTS = [
    (-8.00, 0.00), (-7.82, 0.72), (-7.10, 1.48), (-5.90, 2.04), (-4.20, 2.54),
    (-2.00, 2.90), (0.00, 3.12), (1.80, 3.34), (3.40, 3.52), (4.60, 3.56),
    (5.80, 3.44), (6.90, 3.04), (7.65, 2.40), (8.00, 1.72),
]
_SH_ZTOP_KNOTS = [
    (-8.00, 1.38), (-7.72, 1.66), (-6.80, 2.55), (-5.40, 3.66), (-3.70, 4.34),
    (-2.00, 4.60), (0.00, 4.66), (1.60, 4.62), (3.20, 4.38), (4.80, 3.94),
    (6.40, 3.42), (7.50, 3.10), (8.00, 2.88),
]
_SH_ZBOT_KNOTS = [
    (-8.00, 1.34), (-7.65, 1.06), (-6.50, 0.86), (-4.50, 0.84), (-1.50, 0.84),
    (1.80, 0.85), (3.40, 1.15), (4.80, 1.72), (6.40, 2.24), (7.60, 2.48), (8.00, 2.64),
]
_SH_ZCHINE_KNOTS = [
    (-8.00, 1.36), (-7.00, 1.42), (-4.80, 1.54), (-2.00, 1.72), (0.50, 2.02),
    (2.60, 2.48), (4.50, 2.74), (6.40, 2.78), (8.00, 2.78),
]


def _nacelle_recess_depth(x: float, theta: float) -> float:
    """Smooth analytical 3D carved thruster-intake cavity depth on both aft shuttle flanks!"""
    # Normalize angle relative to nearest horizontal flank (+Y=0, -Y=pi)
    ang = ((theta + math.pi) % math.tau) - math.pi
    d_side = min(abs(ang), abs(abs(ang) - math.pi))  # 0 at horizontal flank, pi/2 at top/bottom
    # Cavity sits in x in [1.15, 5.55], vertically centered slightly below upper chine lip (theta ~ -6 deg)
    signed_a = ang if abs(ang) < math.pi * 0.5 else (math.pi - ang if ang > 0 else -math.pi - ang)
    # Vertical window sweeps gently up toward aft (matching civil_shuttle-clean.png chevron!)
    t_x = (x - 1.15) / 4.40
    if t_x <= 0.0 or t_x >= 1.0:
        return 0.0
    a_center = math.radians(lerp(-14.0, 2.0, t_x))
    # Tapered chevron vertical aperture
    a_half = math.radians(lerp(6.0, 20.0, smoothstep(0.0, 0.35, t_x)) * (1.0 - 0.55 * smoothstep(0.55, 1.0, t_x)))
    v_dist = abs(signed_a - a_center) / max(a_half, 1e-4)
    if v_dist >= 1.0:
        return 0.0
    env_x = smoothstep(0.0, 0.18, t_x) * (1.0 - smoothstep(0.72, 1.0, t_x))
    env_v = (1.0 - smoothstep(0.58, 1.0, v_dist))
    return 0.62 * env_x * env_v


def _shuttle_hull_pt(x: float, theta: float, offset_n: float = 0.0, with_recess: bool = True) -> Vector:
    hw = _piecewise_smooth(x, _SH_W_KNOTS)
    zt = _piecewise_smooth(x, _SH_ZTOP_KNOTS)
    zb = _piecewise_smooth(x, _SH_ZBOT_KNOTS)
    zc = _piecewise_smooth(x, _SH_ZCHINE_KNOTS)

    cy = math.cos(theta)
    sz = math.sin(theta)

    if sz >= 0.0:
        aft = smoothstep(0.4, 3.8, x)
        p_up = lerp(2.05, 2.55, aft)
        y = hw * signed_pow(cy, 2.0 / p_up)
        shoulder = 0.24 * aft * (math.sin(2.0 * theta) ** 2) * (1.0 - smoothstep(6.2, 7.9, x))
        z = zc + (zt - zc) * (sz ** (2.0 / p_up)) + shoulder
    else:
        p_lo = 2.65
        y = hw * signed_pow(cy, 2.0 / p_lo)
        z = zc - (zc - zb) * ((-sz) ** (2.0 / p_lo))

    # Carve genuine 3D recessed side thruster intake pockets directly into the fuselage!
    if with_recess:
        rec = _nacelle_recess_depth(x, theta)
        if rec > 0.0:
            y -= math.copysign(rec, cy)

    if abs(offset_n) > 1e-7:
        ny = cy / max(hw, 0.20)
        nz = sz / max((zt - zc) if sz >= 0 else (zc - zb), 0.18)
        nx = -0.95 * smoothstep(-6.8, -8.0, x) + 0.55 * smoothstep(6.8, 8.0, x)
        nv = Vector((nx, ny, nz))
        if nv.length > 1e-8:
            nv.normalize()
        x += nv.x * offset_n
        y += nv.y * offset_n
        z += nv.z * offset_n

    return Vector((x, y, z))


def _shuttle_canopy_sill_theta(x: float) -> float:
    if x <= -7.55:
        return math.radians(15.0)
    if x >= 1.05:
        return math.radians(82.0)
    rear_sweep = smoothstep(-1.35, 1.05, x)
    front_dip = 1.0 - smoothstep(-7.55, -6.00, x)
    deg = 14.0 + 3.0 * front_dip + 66.0 * (rear_sweep ** 1.40)
    return math.radians(deg)


def build_civil_shuttle(mats: dict) -> list:
    objs = []
    bm_cer = bmesh.new()
    bm_teal = bmesh.new()
    bm_tgloss = bmesh.new()
    bm_tmatte = bmesh.new()
    bm_dark = bmesh.new()
    bm_ti = bmesh.new()
    bm_brz = bmesh.new()
    bm_floor = bmesh.new()
    bm_oak = bmesh.new()
    bm_seat = bmesh.new()
    bm_liner = bmesh.new()
    bm_glass = bmesh.new()
    bm_amber = bmesh.new()
    bm_white = bmesh.new()
    bm_screen = bmesh.new()

    # -------------------------------------------------------------------------
    # 1. Seamless Faired Ivory Ceramic Lifting-Body Fuselage (high-res Class-A!)
    # -------------------------------------------------------------------------
    # 1a. Forward hull below curved canopy sill (x in [-7.95, +1.05])
    xs_fwd = [lerp(-7.95, 1.05, i / 32) for i in range(33)]
    outer_f, inner_f = [], []
    for x in xs_fwd:
        th_r = _shuttle_canopy_sill_theta(x)
        th_l = math.pi - th_r
        ths = [lerp(th_l, math.tau + th_r, j / 28) for j in range(29)]
        outer_f.append([_shuttle_hull_pt(x, th, 0.0, with_recess=False) for th in ths])
        inner_f.append([_shuttle_hull_pt(x, th, -0.12, with_recess=False) for th in ths])
    add_thick_surface(bm_cer, outer_f, inner_f, cap_u0=True, cap_u1=False, cap_v0=True, cap_v1=True, bevel_edge=0.14)

    # Sleek rounded aerodynamic nose splitter tip (x = -8.000 -> -7.95)
    nose_tip = bm_cer.verts.new(Vector((-8.000, 0.0, 1.36)))
    n_ring = [bm_cer.verts.new(_shuttle_hull_pt(-7.95, math.tau * j / 24, 0.0, with_recess=False)) for j in range(24)]
    for j in range(24):
        _safe_face(bm_cer, [nose_tip, n_ring[(j + 1) % 24], n_ring[j]])

    # 1b. Full closed aft fuselage body (x in [+1.05, +7.25]) WITH carved 3D nacelle intake pockets!
    # Partition quads directly into ivory ceramic vs dark-teal recessed nacelle liner -> ZERO Z-fighting!
    xs_aft = [lerp(1.05, 7.25, i / 30) for i in range(31)]
    n_circ = 52
    aft_pts = [[_shuttle_hull_pt(x, math.tau * j / n_circ, 0.0, with_recess=True) for j in range(n_circ)] for x in xs_aft]
    aft_rec = [[_nacelle_recess_depth(x, math.tau * j / n_circ) for j in range(n_circ)] for x in xs_aft]
    v_cer = [[bm_cer.verts.new(p) for p in row] for row in aft_pts]
    v_tea = [[bm_teal.verts.new(p) for p in row] for row in aft_pts]
    for i in range(len(xs_aft) - 1):
        for j in range(n_circ):
            j2 = (j + 1) % n_circ
            r_avg = 0.25 * (aft_rec[i][j] + aft_rec[i + 1][j] + aft_rec[i + 1][j2] + aft_rec[i][j2])
            if r_avg > 0.035:
                _safe_face(bm_teal, [v_tea[i][j], v_tea[i + 1][j], v_tea[i + 1][j2], v_tea[i][j2]])
            else:
                _safe_face(bm_cer, [v_cer[i][j], v_cer[i + 1][j], v_cer[i + 1][j2], v_cer[i][j2]])

    # Clean rear transom closure at x = +7.25 into dark gunmetal propulsion bay (NO white hull crossing exhaust bells!)
    tc_d = bm_dark.verts.new(Vector((7.25, 0.0, 2.74)))
    tr_d = [bm_dark.verts.new(p) for p in aft_pts[-1]]
    for j in range(n_circ):
        _safe_face(bm_dark, [tr_d[j], tr_d[(j + 1) % n_circ], tc_d])

    # Sculpted ivory upper-tail aerodynamic dorsal beaver-tail spine smoothly tapering above/between nozzles to x=+7.98!
    xs_bt = [lerp(6.85, 7.98, i / 8) for i in range(9)]
    bt_og, bt_ig = [], []
    for x in xs_bt:
        t = (x - 6.85) / 1.13
        hw_b = lerp(1.05, 0.34, t ** 0.85)
        zt_b = lerp(3.28, 2.98, t)
        zb_b = lerp(3.04, 2.86, t)
        bt_og.append([Vector((x, lerp(-hw_b, hw_b, j / 6), zt_b - 0.06 * ((2 * j / 6 - 1) ** 2))) for j in range(7)])
        bt_ig.append([Vector((x, lerp(-hw_b * 0.86, hw_b * 0.86, j / 6), zb_b)) for j in range(7)])
    add_thick_surface(bm_cer, bt_og, bt_ig, bevel_edge=0.16)

    # -------------------------------------------------------------------------
    # 2. Dark-Teal Thermal Belly Keel, Flush Gloss Nose Visor & Airlock Details
    # -------------------------------------------------------------------------
    xs_th = [lerp(-7.88, 7.20, i / 34) for i in range(35)]
    th_o, th_i = [], []
    for x in xs_th:
        spread = math.radians(lerp(52.0, 62.0, smoothstep(1.5, 6.0, x)))
        ths = [lerp(1.5 * math.pi - spread, 1.5 * math.pi + spread, j / 14) for j in range(15)]
        th_o.append([_shuttle_hull_pt(x, th, 0.022, with_recess=False) for th in ths])
        th_i.append([_shuttle_hull_pt(x, th, -0.020, with_recess=False) for th in ths])
    add_thick_surface(bm_teal, th_o, th_i, bevel_edge=0.15)

    # Flush glossy dark aero nose visor seamlessly meeting nose prow (x = -7.95 -> -6.72, ZERO gap at nose tip!)
    xs_vis = [lerp(-7.95, -6.72, i / 10) for i in range(11)]
    vo_g = [[_shuttle_hull_pt(x, lerp(_shuttle_canopy_sill_theta(x) - 0.03, math.pi - _shuttle_canopy_sill_theta(x) + 0.03, j / 14), 0.008, False) for j in range(15)] for x in xs_vis]
    vi_g = [[_shuttle_hull_pt(x, lerp(_shuttle_canopy_sill_theta(x) - 0.03, math.pi - _shuttle_canopy_sill_theta(x) + 0.03, j / 14), -0.045, False) for j in range(15)] for x in xs_vis]
    add_thick_surface(bm_tgloss, vo_g, vi_g, bevel_edge=0.14)

    # Glowing warm-amber lower chine accent line + recessed side RCS vent + flush boarding airlock seam
    for sy in (-1.0, 1.0):
        th_ch = math.radians(-58.0 if sy > 0 else 238.0)
        chine_led = [_shuttle_hull_pt(lerp(-5.80, 2.40, k / 16), th_ch, 0.030, False) for k in range(17)]
        add_sweep_tube(bm_amber, chine_led, rx=0.022, ry=0.016, n_seg=6)

        # Sleek recessed forward lateral RCS vent louvre (exact detail from civil_shuttle-clean.png!)
        v_pts = [_shuttle_hull_pt(lerp(-5.05, -3.35, k / 7), math.radians(-10.0 if sy > 0 else 190.0), 0.006, False) for k in range(8)]
        add_sweep_tube(bm_teal, v_pts, rx=0.048, ry=0.030, n_seg=6, super_p=3.0)
        add_sweep_tube(bm_ti, [_shuttle_hull_pt(lerp(-4.92, -3.48, k / 6), math.radians(-10.0 if sy > 0 else 190.0), 0.018, False) for k in range(7)], rx=0.014, ry=0.010, n_seg=6)

        # Crisp flush-recessed side boarding airlock door frame seam (x in [-2.65, -1.30])
        d_top = [_shuttle_hull_pt(lerp(-2.65, -1.30, k / 6), math.radians(10.0 if sy > 0 else 170.0), 0.006, False) for k in range(7)]
        d_bot = [_shuttle_hull_pt(lerp(-2.65, -1.30, k / 6), math.radians(-26.0 if sy > 0 else 206.0), 0.006, False) for k in range(7)]
        d_fr = [_shuttle_hull_pt(-2.65, math.radians(lerp(-26.0, 10.0, k / 6) if sy > 0 else lerp(206.0, 170.0, k / 6)), 0.006, False) for k in range(7)]
        d_bk = [_shuttle_hull_pt(-1.30, math.radians(lerp(-26.0, 10.0, k / 6) if sy > 0 else lerp(206.0, 170.0, k / 6)), 0.006, False) for k in range(7)]
        for bar in (d_top, d_bot, d_fr, d_bk):
            add_sweep_tube(bm_teal, bar, rx=0.016, ry=0.012, n_seg=6, super_p=2.8)

    # -------------------------------------------------------------------------
    # 3. Deep Sculpted 3D Side Vectoring Thruster Nacelle Cavities (BOTH SIDES!)
    #    (Clean dark-teal carved pocket + recessed brushed-titanium aero vanes + smooth amber chevron!)
    # -------------------------------------------------------------------------
    for sy in (-1.0, 1.0):
        # Dark-gunmetal recessed intake plenum & 4 sleek horizontal brushed-titanium guide vanes
        for k_lv in range(4):
            z_lv = 2.02 + k_lv * 0.21
            x_a = 2.15 + k_lv * 0.24
            x_b = 4.90 - abs(k_lv - 1.5) * 0.26
            lv_pts = []
            for m in range(8):
                xl = lerp(x_a, x_b, m / 7.0)
                yl = sy * (_piecewise_smooth(xl, _SH_W_KNOTS) - 0.36)
                lv_pts.append(Vector((xl, yl, z_lv)))
            add_sweep_tube(bm_ti, lv_pts, rx=0.020, ry=0.044, n_seg=6, super_p=2.6)
        # Internal recessed dark-gunmetal vectoring stator core
        add_cylinder_part(bm_dark, (3.10, sy * 2.86, 2.38), (4.85, sy * 2.94, 2.50), 0.34, 0.28, segs=16)

        # Molded Smooth Dark-Teal Aerodynamic Intake Surround Bezel framing the carved cavity perimeter
        # (completely hides grid quad steps with a razor-clean swept aerospace nacelle cowl lip!)
        bezel_pts = []
        n_bz = 32
        for k in range(n_bz):
            ang = math.tau * k / n_bz
            t_x = 0.5 + 0.46 * math.cos(ang)
            xb = 1.15 + t_x * 4.40
            a_center = math.radians(lerp(-14.0, 2.0, t_x))
            a_half = math.radians(lerp(6.0, 20.0, smoothstep(0.0, 0.35, t_x)) * (1.0 - 0.55 * smoothstep(0.55, 1.0, t_x)))
            sa = a_center + a_half * 0.96 * math.sin(ang)
            th_b = sa if sy > 0 else (math.pi - sa)
            bezel_pts.append(_shuttle_hull_pt(xb, th_b, 0.022, with_recess=False))
        add_sweep_tube(bm_teal, bezel_pts, rx=0.16, ry=0.14, n_seg=10, closed_loop=True, super_p=2.6)

        # Swept aerodynamic ivory ceramic over-arch winglet brow cleanly framing the top of the recess
        cowl_pts = []
        for k in range(14):
            t = k / 13.0
            xc = lerp(0.55, 6.20, t)
            th_c = math.radians(lerp(18.0, 14.0, t) if sy > 0 else lerp(162.0, 166.0, t))
            cowl_pts.append(_shuttle_hull_pt(xc, th_c, 0.035 * max(0.0, math.sin(math.pi * t)), with_recess=False))
        add_sweep_tube(bm_cer, cowl_pts, rx=0.11, ry=0.085, n_seg=10, super_p=2.6,
                       radii_scale=[0.38 + 0.65 * max(0.0, math.sin(math.pi * k / 13.0)) for k in range(14)])

        # RAZOR-SHARP GLOWING WARM-AMBER CHEVRON THRUSTER INTAKE RIM (cleanly seated inside cavity lip!)
        def rim_pt(xr: float, zr: float, inset_y: float = 0.20) -> Vector:
            return Vector((xr, sy * (_piecewise_smooth(xr, _SH_W_KNOTS) - inset_y), zr))

        chev_pts = [
            rim_pt(1.92, 1.92, 0.20),
            rim_pt(2.68, 2.48, 0.16),
            rim_pt(4.82, 2.80, 0.16),
            rim_pt(4.36, 2.34, 0.18),
            rim_pt(3.05, 1.98, 0.20),
            rim_pt(1.98, 1.86, 0.20),
        ]
        dense_chev = []
        for a, b in zip(chev_pts, chev_pts[1:]):
            for m in range(6):
                dense_chev.append(a.lerp(b, m / 6.0))
        dense_chev.append(chev_pts[-1])
        add_sweep_tube(bm_amber, dense_chev, rx=0.028, ry=0.022, n_seg=8)

        # Wingtip Navigation Strobe sitting cleanly at exact |y| = 3.600
        add_beveled_box(bm_dark, (4.65, sy * 3.54, 2.74), (0.54, 0.08, 0.10), bevel=0.02, segments=1)
        add_beveled_box(bm_amber, (4.65, sy * 3.588, 2.74), (0.36, 0.02, 0.052), bevel=0.008, segments=1)

    # -------------------------------------------------------------------------
    # 4. Twin Rear Vectoring Propulsion Exhaust Bells (clean dark tail transom!)
    # -------------------------------------------------------------------------
    # Recessed dark-gunmetal twin-engine tail transom (x in [6.65, 7.62], zero white ceramic crossing nozzles!)
    add_beveled_box(bm_dark, (7.14, 0.0, 2.66), (0.98, 3.60, 1.16), bevel=0.22, segments=2)
    for sy in (-1.0, 1.0):
        ey = sy * 1.18
        ez = 2.66
        prof_shroud = [
            (0.0, 6.45), (0.68, 6.55), (0.72, 7.20), (0.68, 7.78),
            (0.56, 7.82), (0.60, 7.22), (0.50, 6.60), (0.0, 6.60),
        ]
        add_lathe(bm_dark, prof_shroud, (0.0, ey, ez), axis="X", segs=24)

        prof_bell = [
            (0.42, 6.68), (0.59, 7.28), (0.55, 7.98), (0.48, 8.00),
            (0.52, 7.30), (0.37, 6.72),
        ]
        add_lathe(bm_brz, prof_bell, (0.0, ey, ez), axis="X", segs=24, closed_profile=True)

        prof_ring = [(0.56, 7.48), (0.63, 7.53), (0.63, 7.70), (0.55, 7.75)]
        add_lathe(bm_ti, prof_ring, (0.0, ey, ez), axis="X", segs=24, closed_profile=True)

        add_cylinder_part(bm_screen, (6.60, ey, ez), (6.80, ey, ez), 0.35, 0.29, segs=18)
        glow_ring = [Vector((7.20, ey + 0.41 * math.cos(math.tau * k / 18), ez + 0.41 * math.sin(math.tau * k / 18))) for k in range(18)]
        add_sweep_tube(bm_amber, glow_ring, rx=0.024, ry=0.020, n_seg=6, closed_loop=True)

    # Aft dorsal dark-teal radiator/RCS deck panel behind fin (stops cleanly before tail transom!)
    xs_rad = [lerp(5.25, 7.12, i / 7) for i in range(8)]
    r_og = [[_shuttle_hull_pt(x, lerp(math.radians(68.0), math.radians(112.0), j / 6), 0.024, False) for j in range(7)] for x in xs_rad]
    r_ig = [[_shuttle_hull_pt(x, lerp(math.radians(68.0), math.radians(112.0), j / 6), -0.020, False) for j in range(7)] for x in xs_rad]
    add_thick_surface(bm_teal, r_og, r_ig, bevel_edge=0.14)

    # -------------------------------------------------------------------------
    # 5. Swept Aerodynamic Dorsal Stabilizer Fin (exact crest Z = 6.680, rooted cleanly in spine!)
    # -------------------------------------------------------------------------
    xs_fil = [lerp(0.85, 5.45, i / 12) for i in range(13)]
    f_og, f_ig = [], []
    for x in xs_fil:
        t = max(0.0, min(1.0, (x - 0.85) / 4.60))
        st = max(0.0, math.sin(math.pi * t))
        span_deg = lerp(8.0, 28.0, st)
        lift = 0.20 * (st ** 1.2)
        ths = [lerp(math.radians(90.0 - span_deg), math.radians(90.0 + span_deg), j / 10) for j in range(11)]
        f_og.append([_shuttle_hull_pt(x, th, 0.03 + lift * max(0.0, math.sin(math.pi * j / 10)), False) for j, th in enumerate(ths)])
        f_ig.append([_shuttle_hull_pt(x, th, -0.06, False) for th in ths])
    add_thick_surface(bm_teal, f_og, f_ig, bevel_edge=0.14)

    # Swept NACA-airfoil dorsal fin deeply rooted into aft spine (Z=3.85..6.61 -> zero root shadow gap!)
    n_zf, n_pf = 16, 24
    fin_grid = []
    for i in range(n_zf):
        t = i / (n_zf - 1)
        zf = lerp(3.85, 6.61, t)
        x_le = lerp(1.75, 6.00, t ** 0.92)
        x_te = lerp(5.25, 7.46, t ** 1.04)
        chord = x_te - x_le
        half_th = lerp(0.70, 0.25, t ** 0.72)
        ring = []
        for j in range(n_pf):
            ang = math.tau * j / n_pf
            uc = 0.5 * (1.0 - math.cos(ang))
            sy_f = math.sin(ang)
            thick = half_th * max(0.0, math.sin(math.pi * (max(0.0, uc) ** 0.72))) * (1.0 - 0.18 * uc)
            yf = math.copysign(thick, sy_f) if abs(sy_f) > 1e-6 else 0.0
            ring.append(Vector((x_le + uc * chord, yf, zf)))
        fin_grid.append(ring)
    add_quad_grid(bm_cer, fin_grid, closed_u=False, closed_v=True, flip=False)

    # Flared horizontal dorsal fin tip cap touching EXACTLY Z = 6.680
    add_beveled_box(bm_cer, (6.76, 0.0, 6.630), (1.70, 0.58, 0.100), bevel=0.036, segments=2)
    le_pts = [Vector((lerp(2.12, 5.96, k / 12), 0.0, lerp(4.48, 6.60, k / 12))) for k in range(13)]
    add_sweep_tube(bm_teal, le_pts, rx=0.22, ry=0.13, n_seg=8, super_p=2.2,
                   radii_scale=[lerp(1.32, 0.68, k / 12) for k in range(13)])
    add_sweep_tube(bm_amber, [p + Vector((-0.07, 0.0, 0.03)) for p in le_pts[2:-1]], rx=0.022, ry=0.018, n_seg=6)
    add_beveled_box(bm_white, (7.54, 0.0, 6.640), (0.16, 0.10, 0.056), bevel=0.015, segments=1)

    # -------------------------------------------------------------------------
    # 6. Flush Panoramic Tinted Canopy (arch_glass, role 28) + Sleek Swept Canopy Arches
    # -------------------------------------------------------------------------
    xs_can = [lerp(-6.80, 1.04, i / 26) for i in range(27)]
    can_grid = []
    for x in xs_can:
        th_r = _shuttle_canopy_sill_theta(x) - 0.02
        th_l = math.pi - th_r
        can_grid.append([_shuttle_hull_pt(x, lerp(th_r, th_l, j / 18), -0.024, False) for j in range(19)])
    add_quad_grid(bm_glass, can_grid, flip=False)

    # 3 Sleek Swept Dark-Teal Structural Canopy Arches (NO protruding front loop at visor!)
    for x_arch, sweep_top in [(-5.15, 0.72), (-3.15, 0.68), (-1.15, 0.56)]:
        arch_pts = []
        for k in range(17):
            t = k / 16.0
            arch_x = x_arch + sweep_top * math.sin(math.pi * t)
            th_r = _shuttle_canopy_sill_theta(arch_x) - 0.03
            th_l = math.pi - th_r
            arch_pts.append(_shuttle_hull_pt(arch_x, lerp(th_r, th_l, t), 0.004, False))
        add_sweep_tube(bm_teal, arch_pts, rx=0.038, ry=0.038, n_seg=8, super_p=2.6)

    # Flush canopy sill perimeter bezel + dorsal centerline mullion
    for sy in (-1.0, 1.0):
        sill_pts = []
        for k in range(22):
            x = lerp(-6.80, 1.05, k / 21.0)
            th = _shuttle_canopy_sill_theta(x) if sy > 0 else (math.pi - _shuttle_canopy_sill_theta(x))
            sill_pts.append(_shuttle_hull_pt(x, th, 0.006, False))
        add_sweep_tube(bm_teal, sill_pts, rx=0.044, ry=0.040, n_seg=8, super_p=2.6)

    spine_pts = [_shuttle_hull_pt(lerp(-6.80, 1.05, k / 14), math.pi * 0.5, 0.004, False) for k in range(15)]
    add_sweep_tube(bm_teal, spine_pts, rx=0.038, ry=0.034, n_seg=6, super_p=2.4)

    # -------------------------------------------------------------------------
    # 7. Detailed Visible Cockpit & Passenger Cabin Interior (behind arch_glass!)
    # -------------------------------------------------------------------------
    z_deck = 1.72
    xs_sh_fl = [lerp(-6.85, 1.00, i / 16) for i in range(17)]
    add_rounded_deck(bm_floor, xs_sh_fl, lambda x: max(0.95, _piecewise_smooth(x, _SH_W_KNOTS) - 0.65), z_top=z_deck, thickness=0.10)

    # Contoured interior oak sill trim hugging strictly INSIDE the tapering hull -> ZERO pokethrough!
    for sy in (-1.0, 1.0):
        trim_pts = [
            _shuttle_hull_pt(lerp(-5.40, 0.92, k / 14),
                             _shuttle_canopy_sill_theta(lerp(-5.40, 0.92, k / 14)) - 0.08 if sy > 0 else (math.pi - _shuttle_canopy_sill_theta(lerp(-5.40, 0.92, k / 14)) + 0.08),
                             -0.16, False)
            for k in range(15)
        ]
        add_sweep_tube(bm_oak, trim_pts, rx=0.065, ry=0.055, n_seg=6, super_p=2.6)

    # Hull-conforming contoured Pressurized Rear Cabin Bulkhead at x = +1.05 (ZERO corners poking out!)
    bh_c_f = bm_liner.verts.new(Vector((0.98, 0.0, 2.95)))
    bh_c_b = bm_liner.verts.new(Vector((1.12, 0.0, 2.95)))
    bh_r_f = [bm_liner.verts.new(_shuttle_hull_pt(0.98, math.tau * j / 28, -0.15, False)) for j in range(28)]
    bh_r_b = [bm_liner.verts.new(_shuttle_hull_pt(1.12, math.tau * j / 28, -0.15, False)) for j in range(28)]
    for j in range(28):
        j2 = (j + 1) % 28
        _safe_face(bm_liner, [bh_c_f, bh_r_f[j2], bh_r_f[j]])
        _safe_face(bm_liner, [bh_c_b, bh_r_b[j], bh_r_b[j2]])
        _safe_face(bm_liner, [bh_r_f[j], bh_r_f[j2], bh_r_b[j2], bh_r_b[j]])
    add_beveled_box(bm_teal, (0.94, 0.0, 2.86), (0.06, 1.22, 2.02), bevel=0.05, segments=1)
    add_beveled_box(bm_ti, (0.91, 0.0, 2.86), (0.05, 1.00, 1.80), bevel=0.04, segments=1)
    add_beveled_box(bm_amber, (0.87, 0.0, 3.72), (0.03, 0.48, 0.045), bevel=0.008, segments=1)

    ceil_pts_c = [_shuttle_hull_pt(lerp(-5.30, 0.96, k / 12), math.pi * 0.5, -0.18, False) for k in range(13)]
    add_sweep_tube(bm_liner, ceil_pts_c, rx=0.44, ry=0.08, n_seg=8, super_p=2.6)
    for sy in (-1.0, 1.0):
        led_c = [_shuttle_hull_pt(lerp(-5.00, 0.85, k / 12), math.pi * 0.5 + sy * 0.16, -0.17, False) for k in range(13)]
        add_sweep_tube(bm_amber, led_c, rx=0.026, ry=0.018, n_seg=6)

    # Forward Cockpit: Curved Dark-Teal Flight Console + Glowing Cyan Instrument Screens + Yokes
    add_beveled_box(bm_teal, (-6.22, 0.0, z_deck + 0.48), (0.86, 2.12, 0.66), bevel=0.08, segments=2)
    add_beveled_box(bm_teal, (-5.54, 0.0, z_deck + 0.40), (0.80, 0.40, 0.54), bevel=0.05, segments=1)
    add_beveled_box(bm_screen, (-5.86, 0.0, z_deck + 0.78), (0.08, 0.70, 0.28), bevel=0.012, segments=1, rot_euler=(0.0, -0.45, 0.0))
    for sy in (-1.0, 1.0):
        add_beveled_box(bm_screen, (-5.90, sy * 0.64, z_deck + 0.76), (0.08, 0.52, 0.26), bevel=0.012, segments=1, rot_euler=(0.0, -0.45, -sy * 0.24))
        add_cylinder_part(bm_ti, (-5.78, sy * 0.64, z_deck + 0.42), (-5.50, sy * 0.64, z_deck + 0.64), 0.024, 0.022, segs=8)
        add_beveled_box(bm_dark, (-5.46, sy * 0.64, z_deck + 0.66), (0.06, 0.34, 0.10), bevel=0.02, segments=1)

    for sy in (-1.0, 1.0):
        add_ergonomic_seat(
            bm_oak, bm_seat,
            pos=(-4.90, sy * 0.66, z_deck),
            yaw=math.pi, width=0.62, depth=0.58, seat_h=0.45, back_h=1.08, arms=True, low_poly=False,
        )

    seat_rows = [
        (-3.55, [0.56, 1.32]),
        (-2.15, [0.60, 1.44]),
        (-0.75, [0.62, 1.46]),
    ]
    for rx_s, ys_row in seat_rows:
        for y_off in ys_row:
            for sy in (-1.0, 1.0):
                add_ergonomic_seat(
                    bm_oak, bm_seat,
                    pos=(rx_s, sy * y_off, z_deck),
                    yaw=math.pi, width=0.60, depth=0.56, seat_h=0.44, back_h=1.06, arms=True, low_poly=False,
                )

    # -------------------------------------------------------------------------
    # 8. Articulated Tricycle Brushed-Titanium Landing Gear (ALL PADS FLAT AT Z = 0.000!)
    # -------------------------------------------------------------------------
    def add_footpad(cx: float, cy: float, lx: float, ly: float, h_pad: float = 0.24):
        add_beveled_box(bm_tmatte, (cx, cy, 0.040), (lx, ly, 0.080), bevel=0.020, segments=2)
        add_beveled_box(bm_dark, (cx, cy, 0.128), (lx * 0.90, ly * 0.88, 0.115), bevel=0.028, segments=2)
        add_beveled_box(bm_ti, (cx, cy, 0.215), (lx * 0.54, ly * 0.56, 0.085), bevel=0.022, segments=2)
        add_cylinder_part(bm_dark, (cx, cy - ly * 0.18, 0.27), (cx, cy + ly * 0.18, 0.27), 0.075, 0.075, segs=12)

    fx, fy = -4.80, 0.00
    add_footpad(fx, fy, lx=1.28, ly=0.98, h_pad=0.24)
    add_beveled_box(bm_dark, (fx + 0.35, fy, 0.96), (1.35, 0.92, 0.28), bevel=0.04, segments=1)
    for sy in (-1.0, 1.0):
        add_cylinder_part(bm_ti, (fx, sy * 0.18, 0.26), (fx + 0.38, sy * 0.24, 0.98), 0.068, 0.076, segs=14)
        add_cylinder_part(bm_dark, (fx + 0.16, sy * 0.21, 0.58), (fx + 0.34, sy * 0.23, 0.90), 0.095, 0.098, segs=14)
        add_cylinder_part(bm_ti, (fx + 0.08, sy * 0.12, 0.30), (fx + 0.86, sy * 0.28, 0.98), 0.038, 0.042, segs=10)
    add_cylinder_part(bm_brz, (fx + 0.22, 0.0, 0.64), (fx + 0.72, 0.0, 0.94), 0.036, 0.042, segs=10)

    rx_g = 2.15
    for sy in (-1.0, 1.0):
        ry_g = sy * 2.82
        add_footpad(rx_g, ry_g, lx=1.36, ly=1.02, h_pad=0.26)
        add_beveled_box(bm_dark, (rx_g - 0.55, sy * 2.18, 1.24), (1.42, 0.96, 0.34), bevel=0.04, segments=1)
        for dx_p in (-0.16, +0.16):
            p_lo = Vector((rx_g + dx_p, ry_g - sy * 0.04, 0.27))
            p_hi = Vector((rx_g - 0.52 + dx_p * 0.8, sy * 2.22, 1.24))
            add_cylinder_part(bm_ti, p_lo, p_hi, 0.072, 0.082, segs=14)
            add_cylinder_part(bm_dark, p_lo.lerp(p_hi, 0.44), p_lo.lerp(p_hi, 0.86), 0.104, 0.108, segs=14)
        add_cylinder_part(bm_ti, (rx_g - 0.12, ry_g - sy * 0.14, 0.32), (rx_g - 1.18, sy * 2.02, 1.16), 0.046, 0.050, segs=10)
        add_cylinder_part(bm_brz, (rx_g + 0.10, ry_g - sy * 0.12, 0.34), (rx_g - 0.65, sy * 1.92, 1.18), 0.038, 0.042, segs=10)
        add_cylinder_part(bm_dark, (rx_g - 0.38, sy * 2.55, 0.72), (rx_g - 0.08, sy * 2.55, 0.72), 0.048, 0.048, segs=10)

    parts = [
        ("Shuttle_Ceramic_Fuselage", bm_cer, mats["ceramic"], True, 35.0, 0.38, 0),
        ("Shuttle_Teal_Thermal_Fairings", bm_teal, mats["teal"], True, 34.0, 0.55, 0),
        ("Shuttle_Gloss_Nose_Visor", bm_tgloss, mats["teal_gloss"], True, 42.0, 0.55, 0),
        ("Shuttle_Footpad_Soles", bm_tmatte, mats["teal_matte"], True, 36.0, 1.0, 0),
        ("Shuttle_Nacelles_Gear_Housings", bm_dark, mats["metal_dark"], True, 34.0, 0.80, 0),
        ("Shuttle_Titanium_Gear_Louvres", bm_ti, mats["titanium"], True, 36.0, 1.0, 0),
        ("Shuttle_Bronze_Nozzles_Actuators", bm_brz, mats["bronze"], True, 36.0, 1.0, 1),
        ("Shuttle_Cabin_Floor", bm_floor, mats["floor"], True, 30.0, 0.70, 1),
        ("Shuttle_Cabin_Oak_Trim", bm_oak, mats["oak"], True, 34.0, 0.85, 2),
        ("Shuttle_Cabin_Seats", bm_seat, mats["seat"], True, 42.0, 1.25, 2),
        ("Shuttle_Cabin_Liner_Bulkhead", bm_liner, mats["liner"], True, 38.0, 0.50, 1),
        ("Shuttle_Panoramic_Canopy", bm_glass, mats["glass"], True, 55.0, 0.45, 0),
        ("Shuttle_Amber_Accents_Strobes", bm_amber, mats["led_amber"], True, 45.0, 1.0, 2),
        ("Shuttle_Dorsal_Strobe", bm_white, mats["led_white"], True, 45.0, 1.0, 3),
        ("Shuttle_Cockpit_Displays_Core", bm_screen, mats["screen"], True, 35.0, 1.0, 2),
    ]
    for name, bm, mat, sm, deg, uvs, det in parts:
        if len(bm.faces) > 0:
            rn = (name != "Shuttle_Panoramic_Canopy")
            objs.append(link_mesh(name, bm, mat, smooth=sm, sharp_deg=deg, uv_scale=uvs, recalc_normals=rn, detail=det))
        else:
            bm.free()

    return objs


# =============================================================================
# Geometry & Attachment Self-Audit
# =============================================================================
def audit_vehicle(aid: str, objs: list) -> dict:
    spec = ASSET_SPECS[aid]
    total_tris = 0
    degen_tris = 0
    bad_normals = 0
    all_pts = []

    for obj in objs:
        mesh = obj.data
        mesh.calc_loop_triangles()
        n_tri = len(mesh.loop_triangles)
        total_tris += n_tri
        verts = np.empty((len(mesh.vertices), 3), dtype="f4")
        mesh.vertices.foreach_get("co", verts.ravel())
        M = np.array(obj.matrix_world, dtype="f4")
        wverts = verts @ M[:3, :3].T + M[:3, 3]
        all_pts.append(wverts)

        if not np.isfinite(wverts).all():
            raise ValueError(f"{aid}/{obj.name}: non-finite vertex coordinates!")

        loops = np.empty((n_tri, 3), dtype="i4")
        mesh.loop_triangles.foreach_get("loops", loops.ravel())
        vidx = np.empty(len(mesh.loops), dtype="i4")
        mesh.loops.foreach_get("vertex_index", vidx)
        tri_p = wverts[vidx[loops]]
        cross = np.cross(tri_p[:, 1] - tri_p[:, 0], tri_p[:, 2] - tri_p[:, 0])
        areas = 0.5 * np.linalg.norm(cross, axis=1)
        degen_tris += int((areas < 1e-8).sum())

        cn = np.empty((len(mesh.loops), 3), dtype="f4")
        mesh.corner_normals.foreach_get("vector", cn.ravel())
        nlen = np.linalg.norm(cn, axis=1)
        bad_normals += int(((~np.isfinite(nlen)) | (np.abs(nlen - 1.0) > 1e-2)).sum())

    pts = np.vstack(all_pts)
    lo = pts.min(axis=0)
    hi = pts.max(axis=0)
    sz = hi - lo

    errors = []
    if degen_tris > 0:
        errors.append(f"degenerate tris: {degen_tris}")
    if bad_normals > 0:
        errors.append(f"invalid corner normals: {bad_normals}")
    if total_tris > spec["tri_hard_max"]:
        errors.append(f"triangles {total_tris} > hard max {spec['tri_hard_max']}")
    if total_tris < spec["tri_min"] or total_tris > spec["tri_max"]:
        print(f"  [WARN] {aid}: triangles={total_tris} outside preferred [{spec['tri_min']}, {spec['tri_max']}] (hard max {spec['tri_hard_max']})", flush=True)

    if aid == "panoramic_train":
        if abs(lo[2] - (-5.300)) > 0.03:
            errors.append(f"z_min={lo[2]:.4f} != -5.300")
        if abs(hi[2] - 0.000) > 0.015:
            errors.append(f"z_max={hi[2]:.4f} != 0.000")
        if abs(sz[0] - 16.970) > 0.15 or abs(sz[1] - 4.436) > 0.12:
            errors.append(f"XY size {sz[:2].tolist()} drifted from [16.97, 4.44]")
        top_pts = pts[pts[:, 2] > -0.05]
        if len(top_pts) < 20 or abs(float(top_pts[:, 1].mean())) > 0.08:
            errors.append(f"top bogie contact misaligned: n={len(top_pts)} y_mean={top_pts[:,1].mean() if len(top_pts) else 0:.3f}")
    elif aid == "cable_cabin":
        if abs(lo[2] - 0.000) > 0.015:
            errors.append(f"z_min={lo[2]:.4f} != 0.000")
        if abs(hi[2] - 2.850) > 0.015:
            errors.append(f"z_max={hi[2]:.4f} != 2.850")
        grip_pts = pts[pts[:, 2] > 2.80]
        gx = float(0.5 * (grip_pts[:, 0].min() + grip_pts[:, 0].max())) if len(grip_pts) else 99.0
        gy = float(0.5 * (grip_pts[:, 1].min() + grip_pts[:, 1].max())) if len(grip_pts) else 99.0
        if abs(gx) > 0.02 or abs(gy) > 0.02:
            errors.append(f"cable grip center ({gx:.4f}, {gy:.4f}) != (0, 0)")
    elif aid == "civil_shuttle":
        if abs(lo[2] - 0.000) > 0.010:
            errors.append(f"z_min={lo[2]:.4f} != 0.000")
        if abs(hi[2] - 6.680) > 0.04:
            errors.append(f"z_max={hi[2]:.4f} != 6.680")
        if abs(lo[0] - (-8.000)) > 0.08 or abs(hi[0] - 8.000) > 0.08:
            errors.append(f"X bounds [{lo[0]:.3f}, {hi[0]:.3f}] != [-8.00, +8.00]")
        if abs(sz[1] - 7.200) > 0.25:
            errors.append(f"Y span {sz[1]:.3f} drifted from 7.20 m")
        pad_pts = pts[pts[:, 2] < 0.03]
        nose_p = pad_pts[pad_pts[:, 0] < -2.0]
        rear_l = pad_pts[(pad_pts[:, 0] > 0.0) & (pad_pts[:, 1] < -1.0)]
        rear_r = pad_pts[(pad_pts[:, 0] > 0.0) & (pad_pts[:, 1] > 1.0)]
        for pname, subset in [("nose", nose_p), ("rear_left", rear_l), ("rear_right", rear_r)]:
            if len(subset) < 4 or float(subset[:, 2].min()) > 0.005:
                errors.append(f"landing pad '{pname}' not grounded at Z=0.000 (n={len(subset)})")
        fin_pts = pts[pts[:, 2] > 5.5]
        if len(fin_pts) == 0 or float(fin_pts[:, 0].mean()) < 3.0:
            errors.append("dorsal tail fin not on +X tail side!")

    report = {
        "id": aid,
        "triangles": total_tris,
        "degenerate_tris": degen_tris,
        "bad_normals": bad_normals,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "size_m": sz.tolist(),
        "errors": errors,
    }
    print(
        f"[AUDIT] {aid}: tris={total_tris:,} (degen={degen_tris}, bad_n={bad_normals}) "
        f"bounds={np.round(lo, 4).tolist()}..{np.round(hi, 4).tolist()} "
        f"size={np.round(sz, 3).tolist()} -> {'PASS' if not errors else 'FAIL: ' + '; '.join(errors)}",
        flush=True,
    )
    if errors:
        raise ValueError(f"Audit failed for {aid}: {errors}")
    return report


def export_asset(aid: str, out_root: Path, scans: Path):
    spec = ASSET_SPECS[aid]
    out_dir = out_root / aid
    out_dir.mkdir(parents=True, exist_ok=True)

    clear_scene()
    mats = build_materials(scans, negative_z_vehicle=(aid == "panoramic_train"))

    if aid == "panoramic_train":
        objs = build_panoramic_train(mats)
    elif aid == "cable_cabin":
        objs = build_cable_cabin(mats)
    elif aid == "civil_shuttle":
        objs = build_civil_shuttle(mats)
    else:
        raise ValueError(f"Unknown asset: {aid}")

    for o in objs:
        o["asset_id"] = aid

    report = audit_vehicle(aid, objs)

    blend_path = out_dir / "model.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    glb_path = out_dir / "master.glb"
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_extras=True,
        export_tangents=False,
        export_yup=True,
        export_cameras=False,
        export_lights=False,
        export_image_format="NONE",
    )

    tripo_p = Path(spec["tripo_source"])
    tripo_sha = spec["tripo_sha"]
    if tripo_p.exists():
        actual_sha = sha256_file(tripo_p)
        if actual_sha != tripo_sha:
            raise ValueError(f"Tripo draft SHA mismatch for {aid}: {actual_sha} != {tripo_sha}")

    source = {
        "id": aid,
        "kind": spec["kind"],
        "floors": 1,
        "aaa_exterior": True,
        "backend": "AAA Class-A Blender 5.2 parametric vehicle + furnished cabin interior + 2K CC0 PBR scans",
        "neural_mesh": False,
        "tripo_source": spec["tripo_source"],
        "tripo_source_sha256": tripo_sha,
        "master_sha256": sha256_file(glb_path),
        "blend_sha256": sha256_file(blend_path),
        "scans_dir": str(scans).replace("\\", "/"),
        "material_profiles": collect_material_profiles(),
        "bounds_z_up": report["bounds_z_up"],
        "triangles": report["triangles"],
        "tools": {
            "build_transit_vehicles_e1.py": sha256_file(Path(__file__).resolve()),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (out_dir / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print(f"[E1b] Exported {aid} -> {out_dir}", flush=True)


# =============================================================================
# Cycles BEFORE vs AFTER Proof Renderer (Blender 5.2 OPTIX, physically exposed!)
# =============================================================================
def _configure_cycles_studio(samples: int, res: tuple[int, int], z_floor: float):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = (d.type == "OPTIX")
        scene.cycles.device = "GPU"
    except Exception:
        scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 8
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -0.35

    # Clean physically exposed daylight studio sky (zero highlight clipping!)
    world = bpy.data.worlds.new("ProofSky")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_elevation = math.radians(26.0)
    sky.sun_rotation = math.radians(146.0)
    bg.inputs["Strength"].default_value = 0.16
    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    # Clean mid-tone matte warm-neutral studio ground plane for crisp contact shadows
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=90.0)
    for v in bm_g.verts:
        v.co.z = z_floor
    g_mat = bpy.data.materials.new("StudioGround")
    g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.34, 0.35, 0.34, 1.0)
    g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.88
    link_mesh("_ProofGround", bm_g, g_mat, smooth=False)

    # Soft cool sky fill from opposite 3/4 to articulate ceramic curvature cleanly
    ld = bpy.data.lights.new("_Fill", "AREA")
    ld.energy = 380.0
    ld.size = 12.0
    ld.color = (0.86, 0.93, 1.0)
    lo = bpy.data.objects.new("_Fill", ld)
    lo.location = (14.0, 14.0, 8.5)
    lo.rotation_euler = (Vector((0, 0, z_floor + 1.8)) - lo.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(lo)

    cam_d = bpy.data.cameras.new("_ProofCam")
    cam = bpy.data.objects.new("_ProofCam", cam_d)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam
    return scene, cam, cam_d


def _add_interior_preview_lights(aid: str):
    """Tasteful warm amber interior lighting during Cycles studio proof."""
    specs = {
        "panoramic_train": [((-4.2, 0.0, -2.55), 110.0), ((4.2, 0.0, -2.55), 110.0), ((-6.8, 0.0, -3.10), 75.0), ((6.8, 0.0, -3.10), 75.0)],
        "cable_cabin": [((0.0, 0.0, 1.48), 32.0)],
        "civil_shuttle": [((-4.4, 0.0, 3.30), 75.0), ((-1.6, 0.0, 3.55), 95.0)],
    }
    for idx, (loc, energy) in enumerate(specs.get(aid, [])):
        ld = bpy.data.lights.new(f"_CabinFill_{idx}", "POINT")
        ld.energy = energy
        ld.color = (1.0, 0.72, 0.36)
        ld.shadow_soft_size = 0.55
        lo = bpy.data.objects.new(f"_CabinFill_{idx}", ld)
        lo.location = Vector(loc)
        lo.visible_glossy = False
        lo.visible_transmission = False
        bpy.context.collection.objects.link(lo)


def render_proofs(out_root: Path, ids: list[str], samples: int, res: tuple[int, int]):
    proof_dir = out_root / "_proofs"
    proof_dir.mkdir(parents=True, exist_ok=True)

    # Full-frame uncropped hero + rear/detail cameras for all 3 vehicles
    cam_poses = {
        "panoramic_train": {
            "z_floor": -6.00,
            "hero": ((-16.8, -12.6, -1.75), (-0.4, 0.0, -2.80), 46),
            "alt":  ((14.2, -9.2, -0.75), (2.2, 0.0, -2.40), 46),
        },
        "cable_cabin": {
            "z_floor": -0.35,
            "hero": ((-4.35, -4.05, 1.65), (0.0, 0.0, 1.42), 46),
            "alt":  ((3.85, -3.55, 2.35), (0.0, 0.0, 1.50), 46),
        },
        "civil_shuttle": {
            "z_floor": 0.00,
            "hero": ((-15.4, -12.8, 3.50), (-0.3, 0.0, 2.55), 48),
            "alt":  ((14.8, -11.6, 4.35), (0.8, 0.0, 2.65), 48),
        },
    }

    for aid in ids:
        spec = ASSET_SPECS[aid]
        cp = cam_poses[aid]

        # 1. BEFORE (legacy cooked Tripo GLB)
        clear_scene()
        bpy.ops.import_scene.gltf(filepath=spec["legacy_glb"])
        scene, cam, cam_d = _configure_cycles_studio(samples=max(28, samples // 2), res=res, z_floor=cp["z_floor"])
        pos, tgt, lens = cp["hero"]
        cam.location = Vector(pos)
        cam.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
        cam_d.lens = lens
        scene.render.filepath = str(proof_dir / f"{aid}_before.png")
        bpy.ops.render.render(write_still=True)

        # 2. AFTER (AAA model.blend with 2K PBR scans + curved tinted glass)
        blend_path = out_root / aid / "model.blend"
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene, cam, cam_d = _configure_cycles_studio(samples=samples, res=res, z_floor=cp["z_floor"])
        _add_interior_preview_lights(aid)

        for tag in ("hero", "alt"):
            pos, tgt, lens = cp[tag]
            cam.location = Vector(pos)
            cam.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
            cam_d.lens = lens
            scene.render.filepath = str(proof_dir / f"{aid}_after_{tag}.png")
            bpy.ops.render.render(write_still=True)


def run_blender_main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["build", "proof", "all"], default="all")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--scans", type=Path, default=DEFAULT_SCANS)
    parser.add_argument("--only", choices=ALL_IDS, default=None)
    parser.add_argument("--proof", action="store_true")
    parser.add_argument("--samples", type=int, default=48)
    parser.add_argument("--res", default="960x640")
    args = parser.parse_args(argv)

    ids = [args.only] if args.only else list(ALL_IDS)
    rw, rh = [int(x) for x in args.res.split("x")]

    if args.mode in ("build", "all"):
        for aid in ids:
            export_asset(aid, args.out, args.scans)

    if args.mode == "proof" or (args.mode == "all" and args.proof):
        render_proofs(args.out, ids, samples=args.samples, res=(rw, rh))


if __name__ == "__main__":
    run_blender_main()
