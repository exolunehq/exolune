"""Light, export standalone GLB/blend, and render Cycles review photography for `patio_house`.

Acquires the shared `.gpu.lock` ONLY around Cycles OPTIX GPU rendering so parallel workers
never contend on the single RTX 4070 Ti.
"""
import argparse
import hashlib
import json
import math
import random
import struct
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_patio_house as bph
import check_furnished_export
import house_garden as hg
import review_furnished as rf
from grading import distance, envelope, pad, soft_clamp

DEFAULT_CITY_BANK = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/v10/livraison/bank")


def locate_foliage_bank() -> Path:
    candidates = [
        hg.BANK,
        Path(r"C:/Users/etien/Documents/repos/Exolune-main/assets/banks/vegetation"),
        Path(r"C:/Users/etien/.gemini/antigravity/worktrees/Exolune/fps_optimization_iterative_rendering/assets/banks/vegetation"),
    ]
    for c in candidates:
        if c.is_dir() and (c / "temperate_birch" / "mesh.bin").exists():
            return c
    return hg.BANK


class PatioSite:
    """Read an actual graded `patio_house` garden site from Exolune's city bank."""

    def __init__(self, bank: Path, index: int = 0):
        self.bank = Path(bank)
        report = json.loads((self.bank / "layout.json").read_text(encoding="utf8"))
        self.anchor = report["anchor"]
        self.houses = [p for p in report["instances"] if p["id"] == "patio_house" and p.get("zone") == "garden"]
        if not self.houses:
            self.houses = [p for p in report["instances"] if p["id"] == "patio_house"]
        self.house = self.houses[min(index, len(self.houses) - 1)]
        self.origin = np.array(self.house["position"], dtype="f8")
        self.yaw = self.house["yaw"]
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        self.axes = np.array(((c, -s), (s, c)))
        data = Path(report["terrain_source"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != report["terrain_sha256"]:
            raise ValueError("Ground source changed")
        magic, side, _, *anchor, step = struct.unpack_from("<8s2I3d", data)
        assert magic == b"CITYGRD1" and np.allclose(anchor, self.anchor)
        self.cell = step
        self.heights = np.frombuffer(data, "<f4", offset=40).reshape(side, side)
        raw = (self.bank / "grading.bin").read_bytes()
        tag, count, _, _, knee, rounding, *_ = struct.unpack_from("<8s2I6f", raw)
        assert tag == b"CITYPAD2" and knee == 1.5 and rounding == 2.0
        self.pads = [
            pad(cx, cy, yaw, a, b, h, r, talus)
            for cx, cy, yaw, talus, a, b, r, h in np.frombuffer(raw, "<f4", count * 8, 40).reshape(-1, 8).astype(float)
        ]

    def ground(self, x, y):
        xy = np.stack(np.broadcast_arrays(x, y), axis=-1) @ self.axes.T + self.origin[:2]
        gx, gy = np.moveaxis(xy / self.cell + len(self.heights) // 2, -1, 0)
        i, j = np.floor(gx).astype(int), np.floor(gy).astype(int)
        i = np.clip(i, 0, len(self.heights) - 2)
        j = np.clip(j, 0, len(self.heights) - 2)
        u, v = np.clip(gx - i, 0.0, 1.0), np.clip(gy - j, 0.0, 1.0)
        h = sum(self.heights[j + b, i + a] * (u if a else 1 - u) * (v if b else 1 - v) for a in range(2) for b in range(2))
        x_w, y_w = np.moveaxis(xy, -1, 0)
        xmin, xmax, ymin, ymax = x_w.min(), x_w.max(), y_w.min(), y_w.max()
        for p in self.pads:
            cx, cy, _, _, a, b, _, level, talus = p
            r = math.hypot(a, b) + 60.0
            if cx < xmin - r or cx > xmax + r or cy < ymin - r or cy > ymax + r:
                continue
            nearby = (np.abs(x_w - cx) < r) & (np.abs(y_w - cy) < r)
            if np.ndim(h) == 0:
                h = level + soft_clamp(h - level, envelope(distance(p, x_w, y_w), talus))
            elif np.any(nearby):
                h[nearby] = level + soft_clamp(h[nearby] - level, envelope(distance(p, x_w[nearby], y_w[nearby]), talus))
        # Blend gently near the scaled house footprint (r < 9.5*S) to flat datum Z=0 so entry steps sit cleanly!
        r_loc = np.hypot(x, y)
        blend = np.clip((r_loc - 9.2 * bph.SCALE) / 4.2, 0.0, 1.0)
        return (h - self.origin[2]) * blend


def apply_patio_accents():
    """Attach procedural 8x8 PV cell map and clean architectural glass shader."""
    solar = bpy.data.materials.get("solar")
    if solar and solar.node_tree:
        nt = solar.node_tree
        bs = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bs:
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = rf.pv_cells()
            nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
            bs.inputs["Metallic"].default_value = 0.35
            bs.inputs["Roughness"].default_value = 0.20
            bs.inputs["Coat Weight"].default_value = 0.28
            bs.inputs["Coat Roughness"].default_value = 0.12

    glass = bpy.data.materials.get("arch_glass")
    if glass and glass.node_tree:
        bs = next((n for n in glass.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bs:
            bs.inputs["Base Color"].default_value = (0.89, 0.96, 0.96, 1.0)
            bs.inputs["Transmission Weight"].default_value = 0.91
            bs.inputs["Alpha"].default_value = 0.28
            bs.inputs["Roughness"].default_value = 0.038
        glass.use_backface_culling = False
        glass.surface_render_method = "BLENDED"


def export_standalone_glb(out: Path, profiles: dict):
    """Export clean standalone `PatioHouse.glb` (without buried retaining skirt) and verify with Khronos gate."""
    bpy.ops.object.select_all(action="SELECT")
    plinth = bpy.data.objects.get("foundation_plinth")
    if plinth:
        plinth.select_set(False)
    original = []
    for obj in bpy.context.selected_objects:
        if obj.type != "MESH" or not any(p.loop_total > 4 for p in obj.data.polygons):
            continue
        original.append((obj, obj.data))
        obj.data = obj.data.copy()
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new("GLB triangulation", "TRIANGULATE")
        mod.min_vertices = 5
        if hasattr(mod, "keep_custom_normals"):
            mod.keep_custom_normals = True
        bpy.ops.object.modifier_apply(modifier=mod.name)

    restore = rf.pack_materials(profiles)
    glb_path = out / "PatioHouse.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_animations=False,
        export_lights=False,
        export_cameras=False,
        export_tangents=True,
        export_extras=False,
        export_image_format="JPEG",
        export_image_quality=95,
    )
    for nt, node, image, target, old_socket in restore:
        baked = node.image
        node.image = image
        nt.links.new(old_socket, target)
        bpy.data.images.remove(baked)
    for obj, mesh in original:
        copy = obj.data
        obj.data = mesh
        bpy.data.meshes.remove(copy)

    rep = check_furnished_export.check(glb_path, repair=True)
    print(f"EXPORTED & VERIFIED {glb_path}: {rep['triangles']:,} tris, {rep['meshes']} meshes, repaired={len(rep['repaired'])}", flush=True)
    return rep


def stage_garden(site: PatioSite):
    """Stage Exolune garden ground, approach walk, trees, shrubs & meadow flora around patio_house."""
    rng = random.Random(527)
    review = bpy.data.collections.new("Site · Cycles")
    bpy.context.scene.collection.children.link(review)

    def mesh_obj(name, vertices, faces, mat):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(vertices.tolist(), [], faces.tolist())
        mesh.materials.append(mat)
        mesh.update()
        uv = mesh.uv_layers.new(name="UVMap")
        ix = np.empty(len(mesh.loops), "i4")
        mesh.loops.foreach_get("vertex_index", ix)
        uv.data.foreach_set("uv", (vertices[ix, :2] * 0.38).astype("f4").ravel())
        obj = bpy.data.objects.new(name, mesh)
        review.objects.link(obj)
        return obj

    axis = np.r_[np.arange(-80, -18, 2.0), np.arange(-18, 18, 0.5), np.arange(18, 82, 2.0)]
    x, y = np.meshgrid(axis, axis)
    elev = site.ground(x, y)
    grid = np.stack([x, y, elev], axis=-1).reshape(-1, 3)
    side = len(axis)
    i = np.arange(side * side).reshape(side, side)[:-1, :-1].ravel()

    ground = bpy.data.materials.new("Garden · soil")
    nt = ground.node_tree
    bs = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.9
    noise.inputs["Detail"].default_value = 7
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["UV"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.27
    ramp.color_ramp.elements[0].color = (0.028, 0.044, 0.014, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.18, 0.24, 0.055, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.95
    mesh_obj("Site · relief", grid, np.stack([i, i + 1, i + 1 + side, i + side], 1), ground)

    # Smooth architectural travertine stepping pavers curving gently to the 3-step front entry!
    import bmesh
    S = bph.SCALE
    bm_path = bmesh.new()
    for k in range(11):
        yk = -10.35 - k * 1.12
        xk = 0.22 * math.sin(k * 0.34)
        z_g = float(site.ground(xk, yk))
        pw = 1.56 - 0.02 * k
        pd = 0.44
        ring = []
        for i_a in range(28):
            a = math.tau * i_a / 28
            ca, sa = math.cos(a), math.sin(a)
            px = xk + pw * (abs(ca) ** 0.55) * (1.0 if ca >= 0 else -1.0)
            py = yk + pd * (abs(sa) ** 0.55) * (1.0 if sa >= 0 else -1.0)
            ring.append(Vector((px, py, 0.0)))
        bph.joinery.top_slab(bm_path, ring, z_g + 0.055, z_g - 0.06, bevel=0.015)
    bmesh.ops.recalc_face_normals(bm_path, faces=bm_path.faces)
    pm = bpy.data.meshes.new("Site · stepping_stones")
    bm_path.to_mesh(pm)
    bm_path.free()
    pm.materials.append(bpy.data.materials["stone"])
    p_obj = bpy.data.objects.new("Site · stepping_stones", pm)
    review.objects.link(p_obj)
    bph.v10.box_project_uv(p_obj, scale=0.45)

    fbank = locate_foliage_bank()
    hg.BANK = fbank
    models = {}
    trees = ("temperate_birch", "oak_spreading")
    shrubs = ("temperate_shrub_hazel", "tropical_shrub_piper")
    for name in trees + shrubs + hg.PLANTS:
        if (fbank / name / "mesh.bin").exists():
            models[name] = hg.foliage(name)
    print(f"Loaded {len(models)} Exolune foliage species from {fbank}", flush=True)

    def place_flora(items):
        if not items:
            return
        arr = np.array([row[1:3] for row in items])
        levels = site.ground(arr[:, 0], arr[:, 1])
        for (name, px, py, h), z in zip(items, levels):
            if name not in models:
                continue
            obj = bpy.data.objects.new(name, models[name])
            obj.location = (px, py, z - min(0.075, h * 0.05))
            obj.scale = (h, h, h)
            obj.rotation_euler.z = rng.random() * math.tau
            review.objects.link(obj)

    grove = []
    # Background trees framing the rear panoramic window and flanking left/right sides (clear front camera lane!)
    for _ in range(95):
        a = rng.uniform(-0.38, 3.52)
        r = rng.uniform(14.5 * S, 48.0 * S)
        grove.append((rng.choice(trees), r * math.cos(a), r * math.sin(a), rng.uniform(6.5, 12.0)))
    # Carefully positioned hero framing trees scaled clear of the 1.15x house footprint
    for px, py, h in (
        (-13.4 * S, -5.2 * S, 10.5), (13.8 * S, -4.8 * S, 11.0),
        (-5.8 * S, 13.0 * S, 9.5), ( 5.6 * S, 13.2 * S, 9.8), (0.2 * S, 14.8 * S, 10.8),
        (-11.2 * S, 8.5 * S, 9.8), (11.5 * S,  8.0 * S, 10.0),
    ):
        grove.append((trees[0], px, py, h))
    for _ in range(240):
        a = rng.uniform(-0.42, 3.56)
        r = rng.uniform(11.8 * S, 24.0 * S)
        grove.append((rng.choice(shrubs), r * math.cos(a), r * math.sin(a), rng.uniform(0.9, 2.7)))
    place_flora(grove)

    detail = []
    for _ in range(11000):
        px, py = rng.uniform(-16.5 * S, 16.5 * S), rng.uniform(-17.0 * S, 13.5 * S)
        # Keep interior, patio, and stepping-stone entry lane clean of tall grass!
        if (-9.1 * S) < px < (9.1 * S) and (-7.8 * S) < py < (8.4 * S):
            continue
        if py < (-7.5 * S) and abs(px) < 2.25:
            continue
        wild = abs(px) > (9.8 * S) or py > (8.6 * S)
        name = rng.choice(hg.PLANTS if wild and rng.random() < 0.58 else hg.PLANTS[:3])
        h = rng.uniform(0.14, 0.36) if wild else rng.uniform(0.08, 0.19)
        detail.append((name, px, py, h))
    place_flora(detail)
    return {name: hg.sha(fbank / name / "mesh.bin") for name in models}


def setup_patio_lighting(scene):
    """Architectural thin-pane glass (LayerWeight Fresnel = ZERO grazing backface TIR!)
    + warm photometric interior light support + Nishita sky."""
    nt = bpy.data.materials["arch_glass"].node_tree
    bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Alpha"].default_value = 1.0
    bs.inputs["Metallic"].default_value = 0.0
    bs.inputs["Transmission Weight"].default_value = 0.0
    bs.inputs["Roughness"].default_value = 0.032
    transparent = nt.nodes.new("ShaderNodeBsdfTransparent")
    transparent.inputs[0].default_value = (0.935, 0.975, 0.980, 1.0)
    # LayerWeight Fresnel is symmetric front & back (never causes opaque Total Internal Reflection on single panes!)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.095
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lw.outputs["Fresnel"], mix.inputs[0])
    nt.links.new(transparent.outputs[0], mix.inputs[1])
    nt.links.new(bs.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])

    for m in bpy.data.materials:
        if not m.users or not m.node_tree:
            continue
        bs = next((b for b in m.node_tree.nodes if b.type == "BSDF_PRINCIPLED"), None)
        if not bs:
            continue
        if any(s in m.name.lower() for s in ("linen", "pillow", "bedding", "throw", "fabric")):
            bs.inputs["Sheen Weight"].default_value = 0.24
            bs.inputs["Sheen Roughness"].default_value = 0.58
        if m.name.startswith("garden_"):
            bs.inputs["Subsurface Weight"].default_value = 0.025

    # Warm photometric lights aligned with V6 installed pendants & alcoves (scaled S, wattage S^2)
    S = bph.SCALE
    S2 = S * S
    for title, pos, watts, radius in [
        ("Dining_1",    (-6.72,     -3.25 * S, 3.05), 85 * S2, 0.22),
        ("Dining_2",    (-6.72,     -2.55 * S, 3.05), 85 * S2, 0.22),
        ("Dining_3",    (-6.72,     -1.85 * S, 3.05), 85 * S2, 0.22),
        ("Dining_Rear", (-6.25 * S,  1.10 * S, 3.05), 110 * S2, 0.45),
        ("Lounge_L",    (-2.15 * S,  5.10 * S, 3.05), 165 * S2, 0.45),
        ("Lounge_C",    ( 0.00,      5.20 * S, 3.20), 190 * S2, 0.65),
        ("Lounge_R",    ( 2.15 * S,  5.10 * S, 3.25), 165 * S2, 0.45),
        ("Study_Desk",  ( 6.05 * S, -2.55 * S, 3.80), 150 * S2, 0.35),
        ("Study_Read",  ( 5.85 * S,  1.25 * S, 3.65), 140 * S2, 0.40),
        ("Pilaster_L",  (-4.25 * S,  2.95 * S, 2.05), 55 * S2, 0.25),
        ("Pilaster_R",  ( 4.35 * S,  2.95 * S, 2.05), 55 * S2, 0.25),
        ("Patio_Soffit",( 0.25 * S, -5.20 * S, 3.55), 80 * S2, 0.60),
    ]:
        light = bpy.data.lights.new(title, "POINT")
        light.energy = watts
        light.shadow_soft_size = radius
        light.color = (1.0, 0.66, 0.34)
        obj = bpy.data.objects.new(title, light)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = pos
        obj.visible_glossy = False
        obj.visible_transmission = False

    world = bpy.data.worlds.new("Patio sky")
    scene.world = world
    nt = world.node_tree
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_size = math.radians(1.6)
    sky.sun_rotation = math.radians(148)
    nt.links.new(sky.outputs[0], nt.nodes["Background"].inputs["Color"])
    return sky, nt.nodes["Background"]


# 11 comprehensive hero, dusk, eye-level (Z = floor + 1.68 m) interior, joinery, roof PV & grazing views!
# Exact Exolune Walk-Mode eye heights:
#   EYE_PATIO_Z = FLOOR_PATIO_Z + 1.68 = 2.002 m
#   EYE_INT_Z   = FLOOR_INT_Z   + 1.68 = 2.025 m
# Format: name: (cam_pos, aim_pos, lens_mm, sun_elev_deg, sun_rot_deg, exposure, fstop)
_S = bph.SCALE
EYE_PATIO_Z = round(bph.FLOOR_PATIO_Z + 1.68, 3)  # 2.002 m
EYE_INT_Z = round(bph.FLOOR_INT_Z + 1.68, 3)      # 2.025 m

VIEWS = {
    "01_hero_front":        ((  0.00,    -22.50 * _S,  2.45), ( 0.00,  0.20 * _S, 2.35), 38, 28.0, 148.0, -1.55, 0.0),
    "02_dusk_hero":         (( -1.80 * _S,-22.20 * _S, 2.40), ( 0.05,  0.20 * _S, 2.35), 38,  1.2, 235.0,  0.35, 0.0),
    "03_hero_3quarter":     ((  9.50 * _S,-19.80 * _S, 3.55), ( 0.20, -0.50 * _S, 2.45), 35, 26.0, 142.0, -1.50, 0.0),
    "04_oculus_patio":      (( -0.90,     -7.20, EYE_PATIO_Z),( 0.25,  2.10,      2.15), 22, 30.0, 150.0, -1.10, 0.0),
    "05_interior_dining":   (( -5.90,      1.95, EYE_INT_Z),  (-6.85, -3.10,      1.98), 24, 24.0, 148.0, -0.45, 5.6),
    "06_interior_lounge":   (( -4.15,      4.85, EYE_INT_Z),  ( 2.15,  6.20,      1.92), 24, 24.0, 148.0, -0.40, 5.6),
    "07_louvers_study":     ((  7.45 * _S,-11.60 * _S, 2.05), ( 5.75 * _S,-4.20 * _S, 2.05), 36, 26.0, 138.0, -1.35, 0.0),
    "08_rear_elevation":    (( -3.20 * _S, 19.80 * _S, 3.25), ( 0.00,  2.50 * _S, 2.40), 36, 26.0,  24.0, -1.40, 0.0),
    "09_roof_pv_overview":  (( -7.80 * _S,-18.50 * _S,15.20), ( 0.20, -0.50 * _S, 2.75), 32, 32.0, 148.0, -1.65, 0.0),
    "10_grazing_shell":     ((-13.50 * _S,-11.50 * _S, 2.80), (-3.80 * _S,-3.50 * _S, 2.25), 40, 16.0, 128.0, -1.25, 0.0),
    "11_eye_study":         ((  6.05,      2.35, EYE_INT_Z),  ( 6.95, -3.05,      2.05), 24, 24.0, 148.0, -0.45, 5.6),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank", type=Path, default=DEFAULT_CITY_BANK)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--views", default=",".join(VIEWS))
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--samples", type=int, default=64)
    parser.add_argument("--export", action="store_true")
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    bpy.data.orphans_purge(do_recursive=True)

    meta = json.loads((Path(bpy.data.filepath).parent / "source.json").read_text(encoding="utf8"))
    for image in bpy.data.images:
        if not image.users or image.source != "FILE" or image.packed_file:
            continue
        path = Path(bpy.path.abspath(image.filepath))
        if not path.is_file():
            path = Path(meta["scans_dir"]) / path.parent.name / path.name
            if not path.is_file():
                raise FileNotFoundError(path)
            image.filepath = str(path)
            image.reload()

    apply_patio_accents()
    export_report = None
    if args.export:
        export_report = export_standalone_glb(out, meta["material_profiles"])

    sources = stage_garden(PatioSite(args.bank))
    sky, background = setup_patio_lighting(scene)

    scene.render.engine = "CYCLES"
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 10
    scene.cycles.sample_clamp_indirect = 7.0
    scene.cycles.adaptive_threshold = 0.015
    scene.render.image_settings.file_format = "PNG"
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = args.width
    scene.render.resolution_y = round(args.width / 1.78)
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.film_transparent = False
    scene.render.image_settings.color_mode = "RGB"

    shotnames = [s.strip() for s in args.views.split(",") if s.strip()]
    scene.frame_start = 1
    scene.frame_end = len(VIEWS)

    for idx, (name, (pos, aim, lens, sun, srot, exposure, fstop)) in enumerate(VIEWS.items(), 1):
        cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        scene.collection.objects.link(cam)
        cam.location = pos
        delta = Vector(aim) - Vector(pos)
        cam.rotation_euler = delta.to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = lens
        cam.data.dof.use_dof = fstop > 0
        if fstop > 0:
            cam.data.dof.focus_distance = delta.length
            cam.data.dof.aperture_fstop = fstop
        scene.timeline_markers.new(name, frame=idx).camera = cam
        sky.sun_elevation = math.radians(sun)
        sky.keyframe_insert(data_path="sun_elevation", frame=idx)
        sky.sun_rotation = math.radians(srot)
        sky.keyframe_insert(data_path="sun_rotation", frame=idx)
        strength = background.inputs["Strength"]
        strength.default_value = 0.34 if sun > 4.0 else 0.22
        strength.keyframe_insert(data_path="default_value", frame=idx)
        scene.view_settings.exposure = exposure
        scene.view_settings.keyframe_insert(data_path="exposure", frame=idx)

    if args.save:
        scene.frame_set(1)
        scene.camera = bpy.data.objects[list(VIEWS)[0]]
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=str(out / "PatioHouse.blend"), compress=True)
        print(f"SAVED {out / 'PatioHouse.blend'}", flush=True)

    # Acquire exclusive GPU lock ONLY around the Cycles OPTIX render loop!
    with bph.gpu_lock("patio-house-render"):
        prefs = bpy.context.preferences.addons["cycles"].preferences
        try:
            prefs.compute_device_type = "OPTIX"
            prefs.get_devices()
            for dev in prefs.devices:
                dev.use = (dev.type == "OPTIX")
            scene.cycles.device = "GPU" if any(d.use for d in prefs.devices) else "CPU"
        except Exception:
            scene.cycles.device = "CPU"
        for name in shotnames:
            scene.frame_set(list(VIEWS).index(name) + 1)
            scene.camera = bpy.data.objects[name]
            scene.render.filepath = str(out / (name + ".png"))
            print("RENDER", name, flush=True)
            bpy.ops.render.render(write_still=True)

    (out / "review_manifest.json").write_text(
        json.dumps(
            dict(
                views=shotnames,
                export=export_report,
                foliage=sources,
                script=hg.sha(Path(__file__)),
            ),
            indent=2,
        )
        + "\n",
        encoding="utf8",
    )


if __name__ == "__main__":
    main()
