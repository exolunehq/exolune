"""Shared Blender authoring helpers for interactive hinged and sliding city doors.

Each door leaf is exported into `doors/<door_id>.glb` in door-local coordinates
(origin at hinge axis for hinged leaves or closed leaf anchor for sliding leaves,
local +X along the leaf width, local +Z up) and registered in `doors.json` for
`tools/city/materials.py` and `tools/city/cook.py` (`CITYDOR1` `doors.bin`).
"""
import hashlib
import json
import math
from pathlib import Path

import bpy
import bmesh
from mathutils import Matrix, Vector


Z_AXIS = Vector((0.0, 0.0, 1.0))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_sliding_glass_leaf_bms(
    p0: Vector,
    p1: Vector,
    z_bot: float,
    z_top: float,
    out_n: Vector,
    track_offset: float = -0.055,
    handle_height: float = 1.05,
    handle_side: float = 0.22,
):
    """Build world-space bmeshes (bm_frame, bm_glass, bm_steel) for a bronze-framed sliding glass bay leaf.

    `p0 -> p1` spans the bay opening along its planar chord; `out_n` points outward.
    The leaf sits slightly inside (`out_n * track_offset`) so it glides behind the
    adjacent fixed glass pane with zero z-fighting.
    """
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_steel = bmesh.new()

    chord = Vector((p1.x - p0.x, p1.y - p0.y, 0.0))
    width = chord.length
    u = chord.normalized()
    n = Vector((out_n.x, out_n.y, 0.0)).normalized()
    h = max(0.5, z_top - z_bot)

    c0 = Vector((p0.x, p0.y, z_bot)) + n * track_offset
    c1 = Vector((p1.x, p1.y, z_bot)) + n * track_offset

    def add_box(bm, a: Vector, b: Vector, thick_n: float, width_z: float):
        d = b - a
        ln = d.length
        if ln < 1e-5:
            return
        du = d / ln
        # Local frame: X along beam, Y along n, Z perpendicular
        dz = du.cross(n)
        if dz.length < 1e-4:
            dz = u
        else:
            dz.normalize()
        dn = dz.cross(du).normalized()
        mid = 0.5 * (a + b)
        rot = Matrix((
            (du.x, dn.x, dz.x, 0.0),
            (du.y, dn.y, dz.y, 0.0),
            (du.z, dn.z, dz.z, 0.0),
            (0.0, 0.0, 0.0, 1.0),
        ))
        res = bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.transform(
            bm,
            matrix=Matrix.Translation(mid) @ rot @ Matrix.Diagonal((ln, thick_n, width_z, 1.0)),
            verts=res["verts"],
        )

    stile_w = 0.042
    rail_h = 0.052
    thick = 0.044

    # Vertical left & right bronze stiles
    add_box(bm_frame, c0 + u * (stile_w * 0.5) + Z_AXIS * 0.010, c0 + u * (stile_w * 0.5) + Z_AXIS * (h - 0.012), thick, stile_w)
    add_box(bm_frame, c1 - u * (stile_w * 0.5) + Z_AXIS * 0.010, c1 - u * (stile_w * 0.5) + Z_AXIS * (h - 0.012), thick, stile_w)
    # Bottom & top bronze horizontal rails
    add_box(bm_frame, c0 + Z_AXIS * (0.010 + rail_h * 0.5), c1 + Z_AXIS * (0.010 + rail_h * 0.5), thick, rail_h)
    add_box(bm_frame, c0 + Z_AXIS * (h - 0.012 - rail_h * 0.5), c1 + Z_AXIS * (h - 0.012 - rail_h * 0.5), thick, rail_h)

    # Clear architectural glass pane inset cleanly inside the stiles & rails
    g0 = c0 + u * (stile_w - 0.004)
    g1 = c1 - u * (stile_w - 0.004)
    gz0 = 0.010 + rail_h - 0.004
    gz1 = h - 0.012 - rail_h + 0.004
    bm_glass.faces.new((
        bm_glass.verts.new(g0 + Z_AXIS * gz0),
        bm_glass.verts.new(g1 + Z_AXIS * gz0),
        bm_glass.verts.new(g1 + Z_AXIS * gz1),
        bm_glass.verts.new(g0 + Z_AXIS * gz1),
    ))

    # Brushed stainless-steel vertical pull bar on BOTH faces at true 1:1 adult height (1.05 m above floor)
    hx = min(max(handle_side, 0.10), max(0.12, width - 0.10))
    hp = c0 + u * hx
    hc_z = min(max(handle_height, 0.85), h - 0.50)
    for sign in (-1.0, 1.0):
        off = n * (sign * (thick * 0.5 + 0.036))
        add_box(bm_steel, hp + off + Z_AXIS * (hc_z - 0.28), hp + off + Z_AXIS * (hc_z + 0.28), 0.016, 0.016)
        for dz in (-0.21, 0.21):
            add_box(bm_steel, hp + n * (sign * (thick * 0.5 - 0.004)) + Z_AXIS * (hc_z + dz),
                    hp + off + Z_AXIS * (hc_z + dz), 0.012, 0.012)

    for bm in (bm_frame, bm_glass, bm_steel):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return bm_frame, bm_glass, bm_steel


def export_door_glb(
    out_dir: Path,
    door_id: str,
    parts: list[tuple[str, bmesh.types.BMesh, bpy.types.Material, bool, float, float]],
    pivot: Vector,
    closed_yaw_rad: float,
    link_mesh_fn,
) -> tuple[Path, str]:
    """Export one door leaf's bmeshes into `out_dir/doors/<door_id>.glb` in door-local coordinates.

    `parts`: list of `(name, bm, mat, smooth, sharp_deg, uv_scale)` built in building world space.
    Each bmesh is transformed into door-local space around `pivot` / `closed_yaw_rad`, linked as a
    temporary object, exported to GLB, then removed so `master.glb` and the Cycles lightmap stay
    100% free of the movable door leaf.
    """
    doors_dir = out_dir / "doors"
    doors_dir.mkdir(parents=True, exist_ok=True)
    glb_path = doors_dir / f"{door_id}.glb"

    inv_xform = Matrix.Rotation(-closed_yaw_rad, 4, "Z") @ Matrix.Translation(-Vector(pivot))
    temp_objs = []
    for name, bm, mat, smooth, sharp_deg, uv_scale in parts:
        if len(bm.faces) == 0:
            bm.free()
            continue
        bmesh.ops.transform(bm, matrix=inv_xform, verts=bm.verts)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        obj = link_mesh_fn(f"door_{door_id}_{name}", bm, mat, smooth=smooth, sharp_deg=sharp_deg, uv_scale=uv_scale)
        temp_objs.append(obj)

    if not temp_objs:
        raise ValueError(f"Interactive door '{door_id}' has zero faces")

    bpy.ops.object.select_all(action="DESELECT")
    for obj in temp_objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = temp_objs[0]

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

    for obj in temp_objs:
        mesh = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)

    return glb_path, sha256_file(glb_path)


def write_doors_manifest(out_dir: Path, door_records: list[dict]) -> tuple[Path, str]:
    """Write `out_dir/doors.json` and return `(path, sha256)`."""
    doors_path = out_dir / "doors.json"
    doc = {"schema": 1, "doors": door_records}
    doors_path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf8")
    return doors_path, sha256_file(doors_path)
