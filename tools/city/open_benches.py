r"""Open the two B1 bench seats in a furnished CITYLIB1 v5 bank, before layout.

blender -b --factory-startup --python-exit-code 1 -P tools/city/open_benches.py \
    -- --source PATH_TO_SEAT_GROUPS_OUTPUT --out PATH_TO_NEW_BANK [--check]

Keep the original footprint reservations, materials, planted surfaces at every
level, plant instances and source hashes. Fit the new rims to the actual soil.
Run the shared cooker's surface audit and visibility pass on the opened master.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cook

# The origin and handedness refer to these two reviewed planter masters.
SOURCES = {
    "planted_bench": "4f2e956be0aa38691d14834a77620968933d1edf43190384a8c496c05c6c25c2",
    "planted_bench_wild": "a4161700e84071fd21d082c9cd9c178c50223490092cabd483bced86d2233930",
}
SEATS = (.30, 1.03)
DEPTH_CENTRE = -.12
HEIGHT = .46


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def loft(rings, slots):
    """Sweep closed sections. Keep split caps and a continuous UV seam along the rail."""
    p = np.array(rings)
    rows, cols = p.shape[:2]
    along = np.diff(p, axis=0)
    around = np.roll(p, -1, axis=1) - p
    # Average unit tangents so a broad face does not flatten a narrow fillet.
    u = unit(around)
    v = unit(along)
    normal = unit(np.cross(u + np.roll(u, 1, axis=1),
                           np.vstack([v[:1], v]) + np.vstack([v, v[-1:]])))
    # Metres along the grain and around the profile, in native texture convention.
    s = np.r_[0., np.cumsum(np.linalg.norm(along, axis=2).mean(axis=1))]
    t = np.cumsum(np.r_[0., np.linalg.norm(around[rows//2], axis=1)])
    uv = np.stack(np.meshgrid(s, t, indexing="ij"), axis=-1)
    k, j = np.indices((rows-1, cols)).reshape(2, -1, 1)
    r = k + (0, 0, 1, 0, 1, 1)
    c = j + (0, 1, 1, 0, 1, 0)
    faces = p[r, c % cols]
    normals = normal[r, c % cols]
    if cols == 4:
        # Box sections at a distance retain a sharp silhouette.
        normals[:] = unit(np.cross(faces[:, 1]-faces[:, 0], faces[:, 5]-faces[:, 0]))[:, None]
    material = np.broadcast_to(slots, (rows-1,))[k]
    sides = np.concatenate([faces, normals, uv[r, c],
                            np.broadcast_to(material[:, :, None], (*r.shape, 1)), uv[r, c]], axis=2)
    result = [sides.reshape(-1, 11)]
    for level, order in [(0, -1), (-1, 1)]:
        cap = p[level, ::order]
        centre = cap.mean(axis=0)
        end = np.roll(cap, -1, axis=0)
        n = unit(np.cross(cap-centre, end-centre).sum(axis=0))
        xyz = np.stack([np.broadcast_to(centre, cap.shape), cap, end], axis=1).reshape(-1, 3)
        tex = np.delete(xyz, np.argmax(abs(n)), axis=1)
        result.append(np.column_stack([xyz, np.broadcast_to(n, xyz.shape), tex,
                                       np.full(len(xyz), material[level, 0]), tex]))
    return np.vstack(result).astype("<f4")


def profile(width, depth, radius, steps):
    """Rounded rectangle, counterclockwise in the plane normal to the sweep."""
    half = np.array([width, depth])*.5
    corners = np.array([(1, 1), (-1, 1), (-1, -1), (1, -1)])
    if not steps:
        return corners * half
    a = (np.arange(4)[:, None] + np.linspace(0, 1, steps+1))*np.pi*.5
    arc = np.stack([np.cos(a), np.sin(a)], axis=2)
    return (corners[:, None]*(half-radius) + arc*radius).reshape(-1, 2)


def frame(soil, slots, wild, level):
    """Construct in the left-planter frame. Reflect the complete wild assembly once."""
    sign = -1 if wild else 1
    ceramic, teal, amber, oak, cedar = (slots[name] for name in
        ("b1_ceramic", "b2b_teal", "b2b_led_amber", "b1_timber_oak", "b2b_timber_cedar"))
    steps = (3, 2, 1, 0, 0)[level]
    parts = []

    def rail(slot, centre, size, axis=0, radius=.009, lean=False, detail=steps):
        length, w, d = np.roll(size, -axis)
        inset = min(radius*.6, .004)
        bevel = [(0., inset), (.25*inset, .35*inset), (inset, 0.)]
        if level >= 2 or not detail:
            bevel = [(0., 0.)]
        elif level == 1:
            bevel = bevel[::2]
        rings = []
        for end in (-1, 1):
            for retreat, shrink in bevel[::-end]:
                section = profile(w-shrink*2, d-shrink*2, radius-shrink, detail)
                ring = np.column_stack([np.full(len(section), end*(length*.5-retreat)), section])
                ring = np.roll(ring, axis, axis=1) + centre
                if lean:
                    ring[:, 1] += .19*(ring[:, 2]-HEIGHT)
                rings.append(ring)
        part = loft(rings, slot)
        if slot in (oak, cedar):
            # Cut adjacent boards from distinct strips of the shared grain texture.
            x, y, z = centre
            part[:, 6:8] += (x+3*y+z, 2*x-y+2*z)
        parts.append(part)

    # Capture the original tilted edge, including its non-horizontal support plane.
    lo, hi = soil.min(axis=0), soil.max(axis=0)
    cx = sign*(hi[0]+lo[0])*.5
    rx, ry = (hi[:2]-lo[:2])*.5
    edge = soil[((soil[:, 0]*sign-cx)/rx)**2 + (soil[:, 1]/ry)**2 > .999]
    slope, base = np.polyfit(edge[:, 0]*sign-cx, edge[:, 2], 1)
    count = (40, 28, 20, 12, 8)[level]
    a = np.arange(count)*2*np.pi/count
    # A rolled lip above the soil returns into a shallow supporting dish.
    # (radius X, radius Y, central height, fraction of the existing bed slope)
    rim = [
        (rx-.19, ry+.01, .000, 0), (rx-.14, ry+.06, .016, 0),
        (rx-.06, ry+.11, .070, 0), (rx+.04, ry+.16, .19, .23),
        (rx+.105, ry+.18, base-.17, .85), (rx+.115, ry+.18, base-.072, 1),
        (rx+.115, ry+.18, base-.047, 1), (rx+.107, ry+.17, base-.010, 1),
        (rx+.084, ry+.14, base+.010, 1), (rx+.045, ry+.08, base+.018, 1),
        (rx+.006, ry+.01, base+.010, 1), (rx-.014, ry-.01, base-.020, 1),
        (rx-.060, ry-.05, base-.070, 1),
    ]
    retain = (range(len(rim)), range(len(rim)), [0, 2, 3, 5, 6, 8, 10, 11, 12],
              [0, 3, 5, 6, 8, 11], [0, 4, 8, 11])[level]
    rings = [np.column_stack([cx+x*np.cos(a), y*np.sin(a), z+tilt*slope*x*np.cos(a)])
             for x, y, z, tilt in (rim[i] for i in retain)]
    parts.append(loft(rings, [teal if i == 5 else ceramic for i in retain[:-1]]))

    # The stretcher penetrates the planter and the outboard trestle. The amber
    # diffuser sits in its front edge below the projecting seat nose.
    shoulder = [(-.48, -.008, .245, .090), (-.34, -.037, .438, .098),
                (-.19, -.061, .554, .107), (-.08, -.064, .590, .112),
                (1.485, -.064, .590, .112), (1.50, -.064, .580, .100),
                (1.51, -.064, .560, .083)]
    rings = []
    for i in ([0, 3, 4, 6] if level >= 3 else range(len(shoulder))):
        x, y, w, h = shoulder[i]
        section = profile(w, h, .026, steps)
        rings.append(np.column_stack([np.full(len(section), x), section + [y, .349]]))
    parts.append(loft(rings, teal))
    rail(amber, (.685, -.359, .345), (1.46, .012, .012), radius=.004, detail=min(steps, 1))
    foot = [(1.31, .224, .485, 0), (1.31, .25, .51, .024), (1.34, .24, .50, .070),
            (1.38, .174, .415, .213), (1.38, .207, .469, .27), (1.334, .290, .522, .328)]
    if wild:
        foot = [(1.5, .25, .48, 0), (1.5, .27, .495, .035), (1.477, .26, .489, .086),
                (1.344, .21, .415, .221), (1.305, .236, .442, .284), (1.29, .306, .503, .338)]
    rings = []
    for i in ([0, 3, 5] if level >= 3 else range(len(foot))):
        x, w, d, z = foot[i]
        p = profile(w, d, .067, steps)
        rings.append(np.column_stack([p + [x, -.077], np.full(len(p), z)]))
    parts.append(loft(rings, ceramic))

    # Five draining slats. A single remote deck has the same bearing height.
    seat_count = 1 if level == 4 else 5
    for i in range(seat_count):
        y = DEPTH_CENTRE + ((i+.5)/seat_count-.5)*.54
        rail(cedar if wild else oak, (.728 if wild else .67, y, HEIGHT-.031),
             (1.66 if wild else 1.54, .54/seat_count-.010, .062), radius=.012)

    # Matched post, rail and slat pitch. The cantilevered end grip belongs only
    # to the oak model. Both backs remain fully open above the shoulder.
    for x in (.035, 1.315):
        rail(teal, (x, .234 if wild else .204, .646), (.084, .075, .653),
             axis=2, lean=True, radius=.014)
    if wild:
        for h in (.57, .918):
            rail(oak, (.728, .19, h), (1.648, .050, .070), lean=True)
        n = (13, 13, 13, 7, 3)[level]
        for i in range(n):
            t = (i+.5)/n
            height = .482 + .075*np.sin(np.pi*t)
            rail(cedar, (.728+(t-.5)*1.62, .144, .504+height*.5),
                 (1.62/n-.014, .053, height), axis=2, lean=True, radius=.009,
                 detail=min(steps, 2))
    else:
        n = 2 if level == 4 else 4
        for i in range(n):
            rail(oak, (.67, .151, .508+(i+.5)*.52/n),
                 (1.54, .056, .52/n-.016), lean=True, radius=.012)
        rail(ceramic, (1.491, .131, .478), (.108, .17, .301), axis=2, radius=.032)
        rail(ceramic, (1.491, -.042, .633), (.111, .535, .075), axis=1, radius=.031)
        if level < 4:
            rail(oak, (1.491, -.062, .672), (.089, .45, .019), axis=1, radius=.008)
    out = np.vstack(parts)
    if wild:
        out[:, [0, 3]] *= -1
        out = out.reshape(-1, 3, 11)[:, ::-1].reshape(-1, 11)
    return out


def check_fit(raw, model, seats, slots):
    """Check actual triangles rather than accepting a nominal seat height."""
    poly = np.array(model["footprint_outline"])
    edges = np.roll(poly, -1, axis=0)-poly
    inward = unit(np.column_stack([-edges[:, 1], edges[:, 0]]))
    points = np.unique(raw[:, :2], axis=0)
    if np.min(points @ inward.T - (poly*inward).sum(axis=1)) < -.001:
        raise ValueError("The new frame leaves the reserved footprint")
    tree = cook.surface_tree(raw)
    for x, y, z in seats:
        # The former ceramic hood obstructed both head and shoulder clearance.
        for dx in (-.22, 0, .22):
            for dy in (-.216, 0, .108):
                hit, normal, face, _ = tree.ray_cast(Vector((x+dx, y+dy, 2.)), Vector((0, 0, -1)))
                if (hit is None or abs(hit.z-z) > .001 or normal.z < .98 or
                        raw[face*3, 8] not in (slots["b1_timber_oak"], slots["b2b_timber_cedar"])):
                    raise ValueError(f"Missing support or blocked seat at {x+dx}, {y+dy}")
            if tree.ray_cast(Vector((x+dx, -.445, 1.)), Vector((0, 0, -1)))[0] is not None:
                raise ValueError("Shin clearance")
            for h in (.57, .918):
                hit = tree.ray_cast(Vector((x+dx, y, h)), Vector((0, 1, 0)))[0]
                if hit is None or not .1 < hit.y < .31:
                    raise ValueError("Missing or obstructed backrest")
    if abs(raw[:, 2].min()) > .001:
        raise ValueError("Bench must bear on the local ground")


def replacement(model, levels, slots):
    if model["source_sha256"] != SOURCES[model["id"]] or len(levels) != 5:
        raise ValueError("Unexpected B1 master or LOD set")
    wild = model["id"] == "planted_bench_wild"
    seats = [[-x if wild else x, DEPTH_CENTRE, HEIGHT] for x in SEATS]
    planted = (slots["b1_soil"], slots["b1_moss"])
    soil = levels[0][levels[0][:, 8] == planted[0], :3]
    cache = {}
    output = []
    for level, old in enumerate(levels):
        frame_mesh = frame(soil, slots, wild, level)
        # Every profile is capped. Weld across UV and normal seams for this check.
        _, ix = np.unique(frame_mesh[:, :3], axis=0, return_inverse=True)
        tri = ix.reshape(-1, 3)
        edges = np.stack([tri, np.roll(tri, 1, axis=1)], axis=2).reshape(-1, 2)
        oriented = np.unique(edges, axis=0)
        if len(oriented) != len(edges) or not np.array_equal(oriented, np.unique(edges[:, ::-1], axis=0)):
            raise ValueError("Unclosed section")
        bed = old[np.isin(old[:, 8], planted)]
        raw = np.vstack([np.delete(bed, 9, axis=1), frame_mesh])
        if level == 0:
            master = raw
            tree, samples = cook.surface_tree(raw), cook.surface_samples(raw)
            lo, hi = raw[:, :3].min(axis=0), raw[:, :3].max(axis=0)
            model["bounds_z_up"] = [lo.tolist(), hi.tolist()]
        low, metrics = cook.audit(master, raw, float(np.linalg.norm(hi-lo)), tree, samples, level)
        if len(low) != len(raw) or len(low) > len(old) or (level and len(low) >= len(output[-1][1])):
            raise ValueError(f"{model['id']} LOD {level} degenerate or over budget")
        check_fit(low, model, seats, slots)
        ao = cook.ambient_visibility(low, tree, cache)
        packed = np.column_stack([low[:, :9], ao.reshape(-1), low[:, 9:]])
        verts, indices = np.unique(packed, axis=0, return_inverse=True)
        metrics.update(vertices=len(verts), indices=len(low), glass_indices=0,
                       ambient_visibility_min=float(ao.min()))
        output.append((verts, indices.ravel().astype("<u4"), metrics))
    print(model["id"], "triangles", [len(t)//3 for _, t, _ in output],
          "surface p95 mm", [round(m["sampled_surface_p95_m"]*1000, 2) for _, _, m in output])
    return output, {"centres_z_up": seats, "forward": [0, -1, 0]}


def stage(source, dest, check):
    if source.resolve() == dest.resolve():
        raise ValueError("Keep the parent bank immutable")
    parent = source/"library.bin"
    lib = json.loads((source/"library.json").read_text(encoding="utf-8"))
    if digest(parent) != lib["library_sha256"] or "benches" in lib or "seating" not in lib:
        raise ValueError("Expected the matching furnished library before opening the seats")
    offset = parent.stat().st_size-lib["geometry_bytes"]
    with parent.open("rb") as stream:
        header = bytearray(stream.read(offset))
    magic, version, count, nm, nv, ni = struct.unpack_from("<8s5I", header)
    if (magic, version, count, nv, ni) != (b"CITYLIB1", 5, len(lib["models"]),
                                           lib["vertices"], 3*lib["triangles_all_levels"]):
        raise ValueError("Unexpected CITYLIB1 format")
    v = np.memmap(parent, mode="r", offset=offset, dtype="<f4", shape=(nv, 12))
    t = np.memmap(parent, mode="r", offset=offset+v.nbytes, dtype="<u4", shape=(ni,))
    # Preserve the indivisible model, contact and instance sequence. Only bounds,
    # draw ranges and the two sets of vertex/index slices need replacing.
    cursor = 28
    old_v = old_i = new_v = new_i = 0
    vertices, indices = [], []
    changes = {}
    for model in lib["models"]:
        name = model["id"]
        levels = model["levels"]
        if (header[cursor:cursor+64].split(b"\0")[0].decode() != name or
                struct.unpack_from("<I", header, cursor+88)[0] != len(levels)):
            raise ValueError("Mismatched model directory")
        if name in SOURCES:
            old = [v[t[l["first_index"]:l["first_index"]+l["indices"]]] for l in levels]
            cooked, changes[name] = replacement(model, old, lib["material_slots"])
            struct.pack_into("<6f", header, cursor+64, *np.ravel(model["bounds_z_up"]))
        cursor += 92
        for level, lod in enumerate(levels):
            size = lod["indices"] + lod["glass_indices"]
            a, b = v[old_v:old_v+lod["vertices"]], t[old_i:old_i+size]
            if (struct.unpack_from("<4I", header, cursor) !=
                    (old_i, lod["indices"], old_i+lod["indices"], lod["glass_indices"])
                    or lod["first_index"] != old_i or b.min() != old_v or b.max() != old_v+len(a)-1):
                raise ValueError("Non-contiguous parent draw range")
            b = b-old_v
            old_v += len(a)
            old_i += size
            if name in SOURCES:
                a, b, metrics = cooked[level]
                lod.update(metrics)
            vertices.append(a)
            indices.append(b + new_v)
            lod.update(first_index=new_i, glass_first_index=new_i+lod["indices"])
            struct.pack_into("<4I", header, cursor, new_i, lod["indices"],
                             lod["glass_first_index"], lod["glass_indices"])
            cursor += 16
            new_v += len(a)
            new_i += len(b)
        walk, walls = struct.unpack_from("<2I", header, cursor)
        cursor += 8 + 36*(walk+walls)
        props, = struct.unpack_from("<I", header, cursor)
        cursor += 4 + 36*props
        if (walk, walls, props) != (model["walk_triangles"], model["wall_triangles"], model["prop_instances"]):
            raise ValueError("Contact or instance count mismatch")
    if (cursor+48*nm, old_v, old_i) != (offset, nv, ni) or changes.keys() != SOURCES.keys():
        raise ValueError("Incomplete library")
    struct.pack_into("<2I", header, 20, new_v, new_i)
    payload = [header, *vertices, *indices]
    sha = hashlib.sha256()
    for block in payload:
        sha.update(block)
    lib["benches"] = {"parent_sha256": lib["library_sha256"], "pass_sha256": digest(Path(__file__)),
                       "cooker_sha256": digest(Path(cook.__file__)), "models": changes}
    lib.update(library_sha256=sha.hexdigest(), vertices=new_v,
               triangles_all_levels=new_i//3, geometry_bytes=new_v*48+new_i*4)
    if not check:
        dest.mkdir(parents=True, exist_ok=True)
        temp = dest/"library.tmp"
        with temp.open("wb") as stream:
            for block in payload:
                stream.write(block)
        temp.replace(dest/"library.bin")
        (dest/"library.json").write_text(json.dumps(lib, indent=2)+"\n", encoding="utf-8")
    if (digest(dest/"library.bin") != lib["library_sha256"] or
            json.loads((dest/"library.json").read_text(encoding="utf-8")) != lib):
        raise ValueError("Bank differs from the checked reconstruction")
    print("Verified", lib["library_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="Reconstruct in memory and compare without writing")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    stage(args.source, args.out, args.check)
