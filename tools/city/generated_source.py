"""Turn a generated first draft into a metric city source. Runs in background Blender.

The generated mesh keeps its form. This stage orients it, sets its metric
scale and ground datum, bounds its triangle count, separates the entrance leaf
and fits a threshold and a pull on it. A tube with `"glaze": "portholes"` gets a pane
in each opening through its wall; a building with `"glaze": "niches"` gets one
across each window niche, where its draft modelled a room; `"hatch": true` closes
the airlock collars on its ends with a steel hatch. It writes master.glb and source.json for
the common cooker. It never marks art or performance accepted.
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


GLAZE_STEP_M, GLAZE_SIDES, GLAZE_OVERLAP_M = 0.03, 24, 0.01
# Window niches: depth-map cell, the span of the closing that fills a niche, the depth that makes one,
# the closing (cells) that joins a room's painted furniture to it, and the size of a room behind the pane.
# A window's room lies NICHE_ROOM_M deep (median); the window spans NICHE_SIZE_M each way and fills NICHE_FILL
# of its bounds. Its opening is what lies NICHE_BEHIND_M behind the frame, up to NICHE_MARGIN cells beyond the room.
NICHE_STEP_M, NICHE_SPAN_M, NICHE_DEPTH_M, NICHE_CLOSE, ROOM_M = 0.04, 1.6, 0.25, 7, (3.0, 2.8)
NICHE_ROOM_M, NICHE_SIZE_M, NICHE_FILL, NICHE_MARGIN, NICHE_BEHIND_M = 0.42, 0.5, 0.6, 8, 0.05
NICHE_SIDEWAYS = 2.0  # depth gained per metre across the surround of a collar seen from aside
# A room's deep core grows back NICHE_REGROW cells into its shallow rim; a surround cell NICHE_OCCLUDER_M in front of
# the others is a strap or an eave passing before the frame, not the frame.
NICHE_REGROW, NICHE_OCCLUDER_M = 3, 0.15
NICHE_LEAN = 0.6  # a window on a curved wing leans 0.45 at most, depth per metre
# Airlock collars on the ends (X): a round opening HATCH_SIZE_M across at least, under a closing of HATCH_SPAN_M.
HATCH_SIZE_M, HATCH_SPAN_M, HATCH_TILT = 1.0, 3.6, 2.0


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def triangles(objects):
    for obj in objects:
        obj.data.calc_loop_triangles()
    return sum(len(obj.data.loop_triangles) for obj in objects)


def load(path):
    """Import the draft as one mesh object with applied transforms."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    bpy.ops.object.select_all(action='DESELECT')
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for other in list(bpy.context.scene.objects):
        if other != obj:
            bpy.data.objects.remove(other, do_unlink=True)
    return obj


def normalize(obj, yaw_degrees, height_m, stretch=(1.0, 1.0, 1.0), length_m=None, anchor='ground', align=False):
    """Entrance towards -Y, metric size, footprint centred, lowest point on the ground datum.

    `length_m` scales by the X extent instead of the height (a beam segment); `anchor`
    'top' hangs the model from z = 0 (a suspended cabin under its guide beam), 'centre' centres it."""
    mesh = obj.data
    mesh.transform(Matrix.Rotation(math.radians(yaw_degrees), 4, 'Z'))
    if align:
        # An object drafted in three-quarter view can come out turned: square it to its
        # smallest bounding rectangle, long side along X.
        xy = np.array([v.co[:2] for v in mesh.vertices])[::max(1, len(mesh.vertices) // 20000)]
        def extent(a):
            c, s = math.cos(a), math.sin(a)
            r = xy @ np.array([[c, -s], [s, c]])
            return np.ptp(r[:, 0]), np.ptp(r[:, 1])
        best = min(np.radians(np.arange(0, 90, .5)), key=lambda a: np.prod(extent(a)))
        w, d = extent(best)
        mesh.transform(Matrix.Rotation(-(best + (math.pi / 2 if d > w else 0)), 4, 'Z'))
    points = np.array([v.co for v in mesh.vertices])
    lo, hi = points.min(0), points.max(0)
    scale = length_m / (hi[0] - lo[0]) if length_m else height_m / (hi[2] - lo[2])
    centre = (lo + hi) / 2
    mesh.transform(Matrix.Translation((-centre[0], -centre[1], -{'top': hi[2], 'centre': centre[2]}.get(anchor, lo[2]))))
    mesh.transform(Matrix.Diagonal((scale * stretch[0], scale * stretch[1], scale * stretch[2], 1.0)))
    mesh.update()
    return float(scale)


def reduce(obj, limit):
    """Weld import seams, collapse to `limit` triangles and keep area-weighted normals with crisp creases."""
    before = triangles([obj])
    bpy.context.view_layer.objects.active = obj
    modifier = obj.modifiers.new('Recover geometric adjacency', 'WELD')
    modifier.merge_threshold = 1e-5
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    if before > limit:
        modifier = obj.modifiers.new('Bounded source reduction', 'DECIMATE')
        modifier.ratio = limit / before
        modifier.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    return before, triangles([obj])


def probe(obj, entry, heights=(0.3, 1.1, 2.0)):
    """The built surface met from the front, the standing line in front of its nearest point, and the ground there.

    `heights` above the floor sample the facade; an open entrance samples above furniture seen through its glazing.
    """
    tree = BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get())
    x, floor = entry['x'], entry['z_floor']

    def surface(px, pz):
        """Depth of the first surface met from the front at (px, pz)."""
        hit = tree.ray_cast(Vector((px, -200.0, pz)), Vector((0, 1, 0)), 400.0)
        if hit[0] is None:
            raise ValueError('No surface in front of the declared entrance')
        return hit[0].y

    # A generated wall is rarely square to the facade: stand in front of its nearest point.
    # A reduced glazed front can keep small holes: a ray through one is ignored, not fatal.
    hits = [tree.ray_cast(Vector((x + dx, -200.0, floor + dz)), Vector((0, 1, 0)), 400.0)[0]
            for dx in (-0.6, -0.3, 0.0, 0.3, 0.6) for dz in heights]
    hits = [h.y for h in hits if h is not None]
    if len(hits) < 3:
        raise ValueError('No surface in front of the declared entrance')
    front = min(hits)
    down = tree.ray_cast(Vector((x, front - 0.35, floor + 1.0)), Vector((0, 0, -1)), 5.0)
    ground = down[0].z if down[0] is not None else floor
    return surface, front, ground


def separate_door(obj, entry):
    """Split the generated door leaf from the shell; return it with a probe of the built surface."""
    surface, front, ground = probe(obj, entry)
    x, floor, width, height = entry['x'], entry['z_floor'], entry['width'], entry['height']
    plane = surface(x, floor + height * 0.5)
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bpy.ops.object.mode_set(mode='OBJECT')
    count = 0
    for poly in obj.data.polygons:
        c = poly.center
        poly.select = (abs(c.x - x) <= width / 2 and floor <= c.z <= floor + height and abs(c.y - plane) <= 0.3
                       and poly.normal.y < -0.35)
        count += poly.select
    if count < 2:
        raise ValueError('Declared entrance does not match a door surface')
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.separate(type='SELECTED')
    bpy.ops.object.mode_set(mode='OBJECT')
    leaf = next(o for o in bpy.context.selected_objects if o != obj)
    leaf.name = 'entry_door_leaf'
    return leaf, surface, front, ground


def box(name, centre, size, material, tags):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bmesh.ops.translate(bm, vec=centre, verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(material)
    layer = mesh.uv_layers.new(name='UVMap')
    for loop in mesh.loops:
        p = mesh.vertices[loop.vertex_index].co
        layer.data[loop.index].uv = (p.x * 0.5 + p.y * 0.5, p.z * 0.5)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    for key, value in tags.items():
        obj[key] = value
    return obj


def prepare(spec, asset_id, model, out):
    import author
    import details
    folder = Path(out) / asset_id
    if (folder / 'source.json').exists():
        raise ValueError('Keep immutable source evidence; select a fresh output directory')
    folder.mkdir(parents=True, exist_ok=True)
    shell = load(model)
    source_triangles = triangles([shell])
    scale = normalize(shell, spec['yaw_degrees'], spec.get('height_m'), spec.get('stretch', (1.0, 1.0, 1.0)),
                      spec.get('length_m'), spec.get('anchor', 'ground'), spec.get('align', False))
    before, after = reduce(shell, spec.get('triangles', 56000))
    shell.name = 'generated_shell'
    for material in shell.data.materials:
        material['city_material'] = 'generated_shell'
    shell['city_part'] = 'shell'
    if 'entry' not in spec:
        # Furniture, canopies and transport structures have no entrance to fit.
        smooth(shell, spec)
        objects = [shell]
        if spec.get('glaze') == 'portholes' or spec.get('hatch'):
            author.materials()
        if spec.get('glaze') == 'portholes':
            objects.append(glaze(shell, next(m for m in author.MATS if m['city_material'] == 'cabin_glass')))
        if spec.get('hatch'):
            # A tube's ends are bores open through: a hatch closes each, as on a building's collars.
            objects.append(hatch_collars(shell, next(m for m in author.MATS if m['city_material'] == 'hatch_steel'))[0])
        return write(spec, asset_id, model, folder, objects, scale, source_triangles, before, after, details.audit(objects))
    entry = spec['entry']
    author.materials()
    metal = next(m for m in author.MATS if m['city_material'] == 'satin_metal')
    group = 'entry'
    tags = lambda role, detail: {'city_part': role, 'city_assembly': group, 'detail': detail}
    if entry.get('open'):
        # A patio or a glazed lobby has no generated leaf to separate: fit a timber leaf, as on the
        # boards, at the nearest facade point, so the entrance keeps a readable door, pull and threshold.
        # The facade is sampled above furniture: a table seen through the glazing is not the front.
        surface, front, ground = probe(shell, entry, (1.3, 1.7, 2.1))
        timber = next(m for m in author.MATS if m['city_material'] == 'timber')
        leaf = box('entry_door_leaf', (entry['x'], front - 0.04, ground + entry['height'] / 2),
                   (entry['width'], 0.06, entry['height']), timber, {})
        surface = lambda px, pz: front - 0.07
    else:
        leaf, surface, front, ground = separate_door(shell, entry)
    details.mark(leaf, 'door', group)
    leaf['city_primary_entry'] = [entry['x'], front - 0.10, ground]
    pull_x = entry['x'] + entry['width'] * 0.32
    pull_y = surface(pull_x, ground + 1.08)
    parts = [
        box('entry_threshold', (entry['x'], front - 0.02, ground + 0.012), (entry['width'] + 0.10, 0.30, 0.024), metal,
            tags('threshold', 1)),
        box('entry_pull', (pull_x, pull_y - 0.055, ground + 1.08), (0.028, 0.028, 0.62), metal, tags('handle', 2)),
        box('entry_pull_upper_standoff', (pull_x, pull_y - 0.028, ground + 1.32), (0.02, 0.055, 0.02), metal, tags('handle', 2)),
        box('entry_pull_lower_standoff', (pull_x, pull_y - 0.028, ground + 0.84), (0.02, 0.055, 0.02), metal, tags('handle', 2)),
    ]
    for obj in (shell,) if entry.get('open') else (shell, leaf):
        smooth(obj, spec)
    objects = [shell, leaf, *parts]
    shut = []
    if spec.get('hatch'):
        hatch, shut = hatch_collars(shell, next(m for m in author.MATS if m['city_material'] == 'hatch_steel'))
        objects.append(hatch)
    if spec.get('glaze') == 'niches':
        objects.append(glaze_niches(shell, next(m for m in author.MATS if m['city_material'] == 'room_glass'), entry, shut))
    fittings = details.audit(objects)
    if not fittings['approach_clear']:
        raise ValueError('Entrance approach obstructed: ' + json.dumps(fittings['approach_obstructions'][:6]))
    write(spec, asset_id, model, folder, objects, scale, source_triangles, before, after, fittings)


def smooth(obj, spec):
    """Area-weighted normals on generated geometry; creases sharper than the limit stay crisp."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    limit = math.radians(spec.get('sharp_degrees', 42.0))
    for edge in bm.edges:
        edge.smooth = len(edge.link_faces) == 2 and edge.calc_face_angle(0.0) < limit
    for face in bm.faces:
        face.smooth = True
    bm.to_mesh(obj.data)
    bm.free()
    bpy.context.view_layer.objects.active = obj
    modifier = obj.modifiers.new('Area-weighted normals', 'WEIGHTED_NORMAL')
    modifier.keep_sharp = True
    bpy.ops.object.modifier_apply(modifier=modifier.name)


def closing(height, span):
    """Grey closing with a square of `span` cells: pits narrower than the square fill to their rim."""
    def window(a, reduce):
        pad = np.pad(a, span // 2, mode='edge')
        rows = reduce(np.lib.stride_tricks.sliding_window_view(pad, span, axis=0), axis=-1)
        return reduce(np.lib.stride_tricks.sliding_window_view(rows, span, axis=1), axis=-1)
    return window(window(height, np.max), np.min)


def regions(mask):
    """Four-connected regions of a boolean grid, as lists of (row, column)."""
    seen, found = np.zeros(mask.shape, bool), []
    for start in zip(*np.nonzero(mask)):
        if seen[start]:
            continue
        stack, cells = [start], []
        seen[start] = True
        while stack:
            i, j = stack.pop()
            cells.append((i, j))
            for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if 0 <= a < mask.shape[0] and 0 <= b < mask.shape[1] and mask[a, b] and not seen[a, b]:
                    seen[a, b] = True
                    stack.append((a, b))
        found.append(cells)
    return found


def front_off(rows, cols, depth):
    """Surround cells without those NICHE_OCCLUDER_M in front of the others: a strap or an eave before the frame."""
    d = depth[rows, cols]
    keep = d >= np.median(d) - NICHE_OCCLUDER_M if len(d) else d.astype(bool)
    return (rows[keep], cols[keep]) if keep.sum() >= 8 else (rows, cols)


def hatch_collars(obj, steel):
    """A steel hatch across each airlock collar on the ends (X): a tube plugs into one, the others stay shut.

    Rays along X map each end's depth. A collar is a round opening under a grey closing over HATCH_SPAN_M, at least
    HATCH_SIZE_M across and filling NICHE_FILL of its bounds: a pit, or a bore open through, as a tube's end. An
    opening that reaches the map's border is the space around the piece. The hatch lies on the plane of the collar's
    ring, 2 cm in, over the whole opening and one cell beyond, like a pane.
    """
    mesh = obj.data
    vertices = [v.co.copy() for v in mesh.vertices]
    tree = BVHTree.FromPolygons(vertices, [p.vertices[:] for p in mesh.polygons])
    points = np.array([tuple(v) for v in vertices])
    lo, hi = points.min(0), points.max(0)
    ys = np.arange(lo[1], hi[1], NICHE_STEP_M)
    zs = np.arange(lo[2], hi[2], NICHE_STEP_M)
    span = int(HATCH_SPAN_M / NICHE_STEP_M) | 1
    hatches = bmesh.new()
    count, shut = 0, []
    for side in (-1, 1):  # the -X end, then the +X end
        origin_x = lo[0] - 1 if side < 0 else hi[0] + 1
        direction = Vector((-side, 0, 0))
        depth = np.full((len(zs), len(ys)), np.inf)
        for j, z in enumerate(zs):
            for i, y in enumerate(ys):
                location, normal, index, distance = tree.ray_cast(Vector((origin_x, y, z)), direction, hi[0] - lo[0] + 2)
                if location is not None:
                    depth[j, i] = distance
        surface = np.where(np.isfinite(depth), -depth, -(hi[0] - lo[0] + 2))
        pit = closing(surface, span) - surface > NICHE_DEPTH_M
        for cells in regions(pit):
            rows, cols = np.array(cells).T
            if rows.min() == 0 or cols.min() == 0 or rows.max() == len(zs) - 1 or cols.max() == len(ys) - 1:
                continue
            w, h = np.ptp(ys[cols]) + NICHE_STEP_M, np.ptp(zs[rows]) + NICHE_STEP_M
            if min(w, h) < HATCH_SIZE_M or max(w, h) > 2 * min(w, h) or len(cells) * NICHE_STEP_M ** 2 < NICHE_FILL * w * h:
                continue
            inside = np.zeros(pit.shape, bool)
            inside[rows, cols] = True
            grown = inside.copy()
            for _ in range(2):
                grown |= np.roll(grown, 1, 0) | np.roll(grown, -1, 0) | np.roll(grown, 1, 1) | np.roll(grown, -1, 1)
            rj, ri = front_off(*np.nonzero(grown & ~inside & ~pit & np.isfinite(depth)), depth)
            if len(rj) < 8:
                continue
            a, b, c = np.linalg.lstsq(np.c_[ys[ri], zs[rj], np.ones(len(ri))], depth[rj, ri], rcond=None)[0]
            if abs(a) > HATCH_TILT or abs(b) > HATCH_TILT:  # a collar on a curved end may lean; a cavity's floor does not
                continue
            cover = inside | np.roll(inside, 1, 0) | np.roll(inside, -1, 0) | np.roll(inside, 1, 1) | np.roll(inside, -1, 1)
            half = NICHE_STEP_M / 2
            corners = []
            for j, i in zip(*np.nonzero(cover)):
                quad = []
                for dy, dz in ((-half, -half), (half, -half), (half, half), (-half, half)):
                    y, z = ys[i] + dy, zs[j] + dz
                    quad.append(hatches.verts.new((origin_x - side * (a * y + b * z + c + .02), y, z)))
                    corners.append(quad[-1].co.copy())
                # The hatch faces out of its end.
                hatches.faces.new(quad if side > 0 else quad[::-1])
            box = np.array([tuple(v) for v in corners])
            shut.append((box.min(0) - .3, box.max(0) + .3))   # a collar shut by a hatch takes no pane
            count += 1
    if not count:
        raise ValueError('Hatching found no airlock collar on the ends')
    bmesh.ops.remove_doubles(hatches, verts=hatches.verts, dist=1e-4)
    bmesh.ops.dissolve_limit(hatches, angle_limit=math.radians(1), verts=hatches.verts, edges=hatches.edges)
    data = bpy.data.meshes.new('airlock_hatch')
    hatches.to_mesh(data)
    hatches.free()
    data.materials.append(steel)
    layer = data.uv_layers.new(name='UVMap')
    for loop in data.loops:
        p = data.vertices[loop.vertex_index].co
        layer.data[loop.index].uv = (p.y * .5, p.z * .5)
    hatch = bpy.data.objects.new('airlock_hatch', data)
    bpy.context.collection.objects.link(hatch)
    hatch['city_part'] = 'hatch'
    print('HATCH', count, 'collars', flush=True)
    return hatch, shut


def glaze_niches(obj, glass, entry, shut=()):
    """A pane across each window niche of the front and back: the draft modelled a lit room in an open niche.

    Rays along Y map each facade's depth. A pit is deeper than NICHE_DEPTH_M under the surface that a grey
    closing over NICHE_SPAN_M lays across it. A room is the pit's warm paint, the draft's lit interior, closed
    over NICHE_CLOSE cells and filled, so its darker furniture belongs to it. Pits between straps stay open:
    they are painted steel. A lit strip, an eave or an airlock collar seen from aside is warm too, but shallow,
    narrow or curved: a room lies NICHE_ROOM_M deep at its median, and its window spans NICHE_SIZE_M each way
    and fills NICHE_FILL of its bounds. The entrance keeps its door. The pane lies on the plane of the room's rim, where
    the facade stands outside the pit, 2 cm in, and overlaps the rim by one cell so its edge hides in the
    reveal. A plane turned more than 45 degrees from the facade is an airlock collar seen from aside: no pane.
    Its texture coordinates span one room of ROOM_M per unit, for the interior mapping.
    """
    mesh = obj.data
    vertices = [v.co.copy() for v in mesh.vertices]
    tree = BVHTree.FromPolygons(vertices, [p.vertices[:] for p in mesh.polygons])
    material = mesh.materials[0]
    links = [l for l in material.node_tree.links if l.to_socket.name == 'Base Color' and l.from_node.type == 'TEX_IMAGE']
    image = links[0].from_node.image
    width, height = image.size
    paint = np.empty(width * height * 4, 'f4')
    image.pixels.foreach_get(paint)
    paint = paint.reshape(height, width, 4)
    uv = mesh.uv_layers.active.data
    points = np.array([tuple(v) for v in vertices])
    lo, hi = points.min(0), points.max(0)
    xs = np.arange(lo[0], hi[0], NICHE_STEP_M)
    zs = np.arange(lo[2], hi[2], NICHE_STEP_M)
    span = int(NICHE_SPAN_M / NICHE_STEP_M) | 1

    def warm(location, index):
        """The draft's paint where a ray met the shell: orange or amber, the colour of its lit rooms."""
        poly = mesh.polygons[index]
        corners = [vertices[v] for v in poly.vertices[:3]]
        a, b, c = corners
        v0, v1, v2 = b - a, c - a, location - a
        d00, d01, d11, d20, d21 = v0.dot(v0), v0.dot(v1), v1.dot(v1), v2.dot(v0), v2.dot(v1)
        den = d00 * d11 - d01 * d01 or 1e-12
        w1, w2 = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
        loops = list(poly.loop_indices)[:3]
        u = (1 - w1 - w2) * uv[loops[0]].uv + w1 * uv[loops[1]].uv + w2 * uv[loops[2]].uv
        r, g, b_, _ = paint[min(int(u.y % 1 * height), height - 1), min(int(u.x % 1 * width), width - 1)]
        return r - b_ > .15 and r > .35

    panes = bmesh.new()
    for side in (-1, 1):  # the front faces -Y, the back +Y
        origin_y = lo[1] - 1 if side < 0 else hi[1] + 1
        direction = Vector((0, -side, 0))
        depth = np.full((len(zs), len(xs)), np.inf)
        hits = {}
        for j, z in enumerate(zs):
            for i, x in enumerate(xs):
                location, normal, index, distance = tree.ray_cast(Vector((x, origin_y, z)), direction, hi[1] - lo[1] + 2)
                if location is not None:
                    depth[j, i] = distance
                    hits[j, i] = (location, index)
        surface = np.where(np.isfinite(depth), -depth, -(hi[1] - lo[1] + 2))
        lift = closing(surface, span) - surface
        pit = (lift > NICHE_DEPTH_M) & np.isfinite(depth)
        lit = np.zeros(pit.shape, bool)
        for cell in zip(*np.nonzero(np.isfinite(depth))):
            lit[cell] = warm(*hits[cell])
        room = pit & (closing((lit & pit).astype('f4'), NICHE_CLOSE) > .5)
        # A room is deep: its core lies NICHE_ROOM_M deep and grows back into its shallow rim. A lit strip under an
        # eave beside it is shallow: it stays apart.
        core = room & (lift >= NICHE_ROOM_M)
        for _ in range(NICHE_REGROW):
            core |= (np.roll(core, 1, 0) | np.roll(core, -1, 0) | np.roll(core, 1, 1) | np.roll(core, -1, 1)) & room
        for cells in regions(core):
            rows, cols = np.array(cells).T
            if not .15 <= len(cells) * NICHE_STEP_M ** 2 <= 12:
                continue
            w, h = np.ptp(xs[cols]) + NICHE_STEP_M, np.ptp(zs[rows]) + NICHE_STEP_M
            if min(w, h) < NICHE_SIZE_M or len(cells) * NICHE_STEP_M ** 2 < NICHE_FILL * w * h:
                continue
            cx, cz = xs[cols].mean(), zs[rows].mean()
            if side < 0 and entry and abs(cx - entry['x']) < entry['width'] / 2 + .3 \
                    and entry['z_floor'] - .3 < cz < entry['z_floor'] + entry['height'] + .3:
                continue
            if any(lo[0] <= cx <= hi[0] and lo[2] <= cz <= hi[2] for lo, hi in shut):
                continue
            # The frame's plane, depth = a x + b z + c: the unlit surface just around the room, outside the pit.
            seed = np.zeros(pit.shape, bool)
            seed[rows, cols] = True
            grown = seed.copy()
            for _ in range(2):
                grown |= np.roll(grown, 1, 0) | np.roll(grown, -1, 0) | np.roll(grown, 1, 1) | np.roll(grown, -1, 1)
            rim = grown & ~seed & ~pit & ~lit & np.isfinite(depth)
            if rim.sum() < 8:
                rim = grown & ~seed & ~pit & np.isfinite(depth)
            a = b = c = None
            if rim.sum() >= 8:
                # An eave over the frame tilts the plane backwards: then the frame below the room's middle gives a
                # vertical plane.
                rj, ri = front_off(*np.nonzero(rim), depth)
                a, b, c = np.linalg.lstsq(np.c_[xs[ri], zs[rj], np.ones(len(ri))], depth[rj, ri], rcond=None)[0]
                low = zs[rj] <= cz
                if abs(b) > 1 and low.sum() >= 8:
                    (a, c), b = np.linalg.lstsq(np.c_[xs[ri[low]], np.ones(low.sum())], depth[rj[low], ri[low]], rcond=None)[0], 0.0
            if a is None or abs(a) > NICHE_LEAN or abs(b) > NICHE_LEAN:
                # No clean frame: a recess or a strap all round the room, or a frame leaning more than a window does.
                # The pane faces the facade, on the room's own shallow border.
                edge = seed & ~(np.roll(seed, 1, 0) & np.roll(seed, -1, 0) & np.roll(seed, 1, 1) & np.roll(seed, -1, 1))
                a, b, c = 0.0, 0.0, float(np.percentile(depth[edge], 20))
            # The whole surround, lit or not, tells a niche turned sideways: an airlock collar seen from aside.
            sj, si = front_off(*np.nonzero(grown & ~seed & np.isfinite(depth)), depth)
            if abs(np.linalg.lstsq(np.c_[xs[si], zs[sj], np.ones(len(si))], depth[sj, si], rcond=None)[0][0]) > NICHE_SIDEWAYS:
                continue
            # The opening: the pit and the room's paint behind the frame's face, within the room's bounds, joined to
            # the room, and the holes they enclose. Furniture against the glass is behind the pane too; the steel
            # frame and a wall curving away are not.
            m = NICHE_MARGIN
            j0, j1 = max(rows.min() - m, 0), min(rows.max() + m + 1, pit.shape[0])
            i0, i1 = max(cols.min() - m, 0), min(cols.max() + m + 1, pit.shape[1])
            gx, gz = np.meshgrid(xs[i0:i1], zs[j0:j1])
            box = np.zeros((j1 - j0 + 2, i1 - i0 + 2), bool)  # one cell of padding all round
            near = depth[j0:j1, i0:i1]
            box[1:-1, 1:-1] = (np.isfinite(near) & (near > a * gx + b * gz + c + NICHE_BEHIND_M)
                               & (pit | lit)[j0:j1, i0:i1])
            seeds = np.zeros(box.shape, bool)
            seeds[rows - j0 + 1, cols - i0 + 1] = True
            box |= seeds
            opening = np.zeros(box.shape, bool)
            for part in regions(box):
                pj, pi = np.array(part).T
                if seeds[pj, pi].any():
                    opening[pj, pi] = True
            filled = np.ones(box.shape, bool)
            for j, i in regions(~opening)[0]:  # the padding's region: everything outside the opening
                filled[j, i] = False
            inside = np.zeros(pit.shape, bool)
            fj, fi = np.nonzero(filled[1:-1, 1:-1])
            inside[fj + j0, fi + i0] = True
            cover = inside.copy()
            cover |= np.roll(cover, 1, 0) | np.roll(cover, -1, 0) | np.roll(cover, 1, 1) | np.roll(cover, -1, 1)
            half = NICHE_STEP_M / 2
            for j, i in zip(*np.nonzero(cover)):
                quad = []
                for dx, dz in ((-half, -half), (half, -half), (half, half), (-half, half)):
                    x, z = xs[i] + dx, zs[j] + dz
                    quad.append(panes.verts.new((x, origin_y - side * (a * x + b * z + c + .02), z)))
                panes.faces.new(quad if side < 0 else quad[::-1])  # the pane faces out of the facade
    bmesh.ops.remove_doubles(panes, verts=panes.verts, dist=1e-4)
    bmesh.ops.dissolve_limit(panes, angle_limit=math.radians(1), verts=panes.verts, edges=panes.edges)
    data = bpy.data.meshes.new('window_glass')
    panes.to_mesh(data)
    panes.free()
    data.materials.append(glass)
    layer = data.uv_layers.new(name='UVMap')
    for loop in data.loops:
        p = data.vertices[loop.vertex_index].co
        layer.data[loop.index].uv = (p.x / ROOM_M[0], p.z / ROOM_M[1])
    pane = bpy.data.objects.new('window_glass', data)
    bpy.context.collection.objects.link(pane)
    pane['city_part'] = 'glazing'
    print('GLAZE', len(data.polygons), 'window panes', flush=True)
    return pane


def glaze(obj, glass):
    """A recessed pane in each opening through the wall of a tube that runs along X (portholes).

    Rays along X that cross the whole tube find its passage; their centroid is the axis. Rays cast from
    the axis that leave the tube mark the openings. Each pane sits mid-wall and reaches the opening's
    reveal in every direction, so it closes an irregular section too.
    """
    tree = BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get())
    points = np.array([v.co for v in obj.data.vertices])
    lo, hi = points.min(0), points.max(0)
    passage = [(y, z) for y in np.arange(lo[1], hi[1], .05) for z in np.arange(lo[2], hi[2], .05)
               if tree.ray_cast(Vector((lo[0] - 1, y, z)), Vector((1, 0, 0)))[0] is None]
    if not passage:
        raise ValueError('Glazing needs an open tube: no passage along X')
    axis = np.mean(passage, 0)
    reach = float(np.hypot(*(np.abs(np.stack([lo[1:], hi[1:]]) - axis).max(0)))) + .5

    def ray(x, a, inward=False):
        """Distance from the axis to the first wall met outwards, or from outside inwards; None if the ray escapes."""
        d = Vector((0, math.cos(a), math.sin(a)))
        start = Vector((x, *axis)) + (d * reach if inward else Vector())
        hit = tree.ray_cast(start, -d if inward else d, reach + 1)
        return None if hit[0] is None else (reach - hit[3] if inward else hit[3])

    xs = np.arange(lo[0] + .3, hi[0] - .3, GLAZE_STEP_M)
    angles = np.arange(0, math.tau, GLAZE_STEP_M / reach)
    out = np.array([[ray(x, a) is None for a in angles] for x in xs])
    # An opening never straddles the seam of the angle grid: start it at a closed column.
    roll = int(np.argmin(out.sum(0)))
    out = np.roll(out, -roll, 1)
    labels, count = np.zeros(out.shape, 'i4'), 0
    for start in zip(*np.nonzero(out)):
        if labels[start]:
            continue
        count += 1
        stack = [start]
        while stack:
            i, j = stack.pop()
            if 0 <= i < out.shape[0] and 0 <= j < out.shape[1] and out[i, j] and not labels[i, j]:
                labels[i, j] = count
                stack += [(i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)]
    vertices, faces = [], []
    for k in range(1, count + 1):
        rows, cols = np.nonzero(labels == k)
        if len(rows) < 3:
            continue
        x = float(xs[rows].mean())
        a = float(angles[(int(round(cols.mean())) + roll) % len(angles)])
        # The wall just around the opening: its inner face seen from the axis, its outer face from outside.
        half_x, half_a = np.ptp(xs[rows]) / 2 + .1, (np.ptp(cols) / 2 + 3) * GLAZE_STEP_M / reach
        ring = [(x + sx * half_x, a + sa * half_a) for sx in (-1, 0, 1) for sa in (-1, 0, 1) if sx or sa]
        inner = [h for h in (ray(rx, ra) for rx, ra in ring) if h is not None]
        outer = [h for h in (ray(rx, ra, True) for rx, ra in ring) if h is not None]
        if not inner or not outer:
            continue
        d = Vector((0, math.cos(a), math.sin(a)))
        centre = Vector((x, *axis)) + d * float((np.median(inner) + np.median(outer)) / 2)
        u, w = Vector((1, 0, 0)), d.cross(Vector((1, 0, 0)))
        rim = []
        for step in range(GLAZE_SIDES):
            t = math.tau * step / GLAZE_SIDES
            direction = u * math.cos(t) + w * math.sin(t)
            hit = tree.ray_cast(centre, direction, 1.5)
            if hit[0] is None:
                break
            rim.append(centre + direction * (hit[3] + GLAZE_OVERLAP_M))
        else:
            first = len(vertices)
            vertices += [tuple(p) for p in rim]
            loop = list(range(first, first + GLAZE_SIDES))
            # The pane faces out of the tube.
            faces.append(loop if (rim[1] - rim[0]).cross(rim[2] - rim[0]).dot(d) > 0 else loop[::-1])
    if not faces:
        raise ValueError('Glazing found no opening through the wall')
    mesh = bpy.data.meshes.new('porthole_glass')
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(glass)
    layer = mesh.uv_layers.new(name='UVMap')
    for poly in mesh.polygons:
        centre = poly.center
        radius = max((mesh.vertices[v].co - centre).length for v in poly.vertices)
        u = Vector((1, 0, 0))
        w = poly.normal.cross(u)
        for index in poly.loop_indices:
            p = mesh.vertices[mesh.loops[index].vertex_index].co - centre
            layer.data[index].uv = (.5 + p.dot(u) / (2 * radius), .5 + p.dot(w) / (2 * radius))
    pane = bpy.data.objects.new('porthole_glass', mesh)
    bpy.context.collection.objects.link(pane)
    pane['city_part'] = 'glazing'
    print('GLAZE', len(faces), 'panes of', count, 'openings', flush=True)
    return pane


def write(spec, asset_id, model, folder, objects, scale, source_triangles, before, after, fittings=None):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj['asset_id'] = asset_id
        obj.select_set(True)
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / 'master.blend'))
    bpy.ops.export_scene.gltf(filepath=str(folder / 'master.glb'), export_format='GLB', use_selection=True,
                              export_extras=True, export_tangents=False, export_yup=True, export_cameras=False,
                              export_lights=False)
    points = np.array([o.matrix_world @ v.co for o in objects for v in o.data.vertices])
    lo, hi = points.min(0), points.max(0)
    source = {'id': asset_id, 'kind': spec['kind'], 'floors': spec.get('floors', 1),
              'backend': 'Generated first draft; local metric fitting, bounded reduction and fitted entrance hardware',
              'neural_mesh': True, 'draft': spec['draft'], 'draft_sha256': digest(model),
              'draft_triangles': source_triangles, 'metric_scale': scale, 'reduction': {'before': before, 'after': after},
              'bounds_z_up': [lo.tolist(), hi.tolist()], 'triangles': triangles(objects), 'fittings': fittings,
              'master_sha256': digest(folder / 'master.glb'),
              'tools': {name: digest(HERE / name) for name in ['generated_source.py', 'author.py', 'details.py']},
              'art_accepted': False, 'performance_accepted': False}
    (folder / 'source.json').write_text(json.dumps(source, indent=2) + '\n', encoding='utf8')
    print('SOURCE', asset_id, source['triangles'], 'triangles', [round(v, 2) for v in (hi - lo)], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--spec', type=Path, default=HERE.parents[1] / 'assets/city/generated-buildings.json')
    parser.add_argument('--asset', required=True)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--entry-x', type=float, help='Try another entrance position along the front; record it in the spec once it passes')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    spec = json.loads(args.spec.read_text(encoding='utf8'))['assets'][args.asset]
    if args.entry_x is not None:
        spec['entry']['x'] = args.entry_x
    prepare(spec, args.asset, args.model, args.out)


if __name__ == '__main__':
    main()
