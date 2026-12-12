"""Check the exact hollow draft and its fitted solar and joinery contacts.

Run with Blender on an exported master.blend. Keep the report beside the GLB.
"""
from pathlib import Path
import hashlib
import json
import bpy
import bmesh
from mathutils.bvhtree import BVHTree


def pieces(mesh):
    """Map all polygons to connected pieces, independently of face order."""
    sets = list(range(len(mesh.vertices)))

    def root(k):
        while sets[k] != k:
            sets[k] = sets[sets[k]]
            k = sets[k]
        return k

    for edge in mesh.edges:
        i,j = edge.vertices
        sets[root(i)] = root(j)
    return [root(p.vertices[0]) for p in mesh.polygons]


def seated_ends(mesh, ids, reveal):
    """Trace the longitudinal edges of each scribed blade in both directions."""
    hits = set()
    for poly, blade in zip(mesh.polygons,ids):
        for a,b in poly.edge_keys:
            p,q = mesh.vertices[a].co,mesh.vertices[b].co
            span = q-p
            if abs(span.z) < .98*span.length or span.length < .02:
                continue
            for direction in (span,-span):
                if reveal.ray_cast((p+q)*.5,direction,span.length*.5+1e-5)[0] is not None:
                    hits.add((blade,direction.z>0))
    return len(hits)


def rear_fit(objects, shell):
    """Check both returns on the installed window, including between stations."""
    from math import radians, sin, cos
    from mathutils import Vector
    from statistics import median
    axis = Vector((-sin(radians(4)), cos(radians(4)), 0.))
    glass = objects['architectural_glass'].data
    rear = max(glass.polygons,key=lambda f: f.center.y)
    origin, normal = rear.center, rear.normal
    error = max(abs((glass.vertices[k].co-origin).dot(normal)) for k in rear.vertices)
    # The kitchen pane and the two lips are one swept section per station.
    # Find this connected reveal geometrically, without mesh index offsets.
    reveal = objects['teal_reveals'].data
    ids = pieces(reveal)
    pick = max(reveal.polygons,key=lambda f: f.center.y)
    indices = sorted({i for face,key in zip(reveal.polygons,ids)
                      if key == ids[pick.index] for i in face.vertices})
    count = len(rear.vertices)
    if count < 32 or len(indices) != 7*count:
        raise ValueError('Missing the kitchen surround or its planar glazing')
    rim = [reveal.vertices[k].co.copy() for k in indices]
    front, back = [], []
    for k in range(count):
        for j in range(10):
            def pt(slot):
                return rim[k*7+slot].lerp(rim[((k+1)%count)*7+slot], j/10)
            p, q = pt(0), pt(6)
            a = shell.ray_cast(p+axis,-axis,2.)[0]
            b = shell.ray_cast(q-axis,axis,2.)[0]
            if a is None or b is None:
                raise ValueError('No support under the window return')
            front.append((p-a).dot(axis))
            back.append((b-q).dot(axis))
    return dict(stations=count, samples=len(front), glass_max_error_mm=1000.*error,
                front_min_mm=1000.*min(front), front_median_mm=1000.*median(front),
                back_min_mm=1000.*min(back),
                passed=error<.0001 and min(front)>0 and min(back)>0)


def main():
    directory = Path(bpy.data.filepath).parent
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    meta = json.loads((directory/'source.json').read_text(encoding='utf8'))
    library = Path(__file__).parent
    if any(sha(library/name) != digest for name,digest in meta['tools'].items()):
        raise ValueError('Different source recipe')
    if sha(directory/'master.glb') != meta['master_sha256']:
        raise ValueError('Stale GLB')
    objects = bpy.context.scene.objects
    shell = objects['Tripo_Carved_Shell']
    bm = bmesh.new()
    bm.from_mesh(shell.data)
    bmesh.ops.triangulate(bm,faces=list(bm.faces))
    bm.faces.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm)
    intersections = sum(i < j and not set(bm.faces[i].verts).intersection(bm.faces[j].verts)
                        for i,j in tree.overlap(tree))
    report = dict(master=sha(directory/'master.glb'), blend=sha(directory/'master.blend'),
                  checker=sha(Path(__file__)), components=len(set(pieces(shell.data))),
                  shell_triangles=len(bm.faces), shell_self_intersections=intersections,
                  non_manifold_edges=sum(not edge.is_manifold for edge in bm.edges))
    bm.free()
    deps = bpy.context.evaluated_depsgraph_get()
    def bvh(name):
        return BVHTree.FromObject(objects[name], deps)
    fins = bvh('cedar_louvers')
    ids = pieces(objects['cedar_louvers'].data)
    report['blades'] = len(set(ids))
    report['seated_ends'] = seated_ends(objects['cedar_louvers'].data,ids,bvh('teal_reveals'))
    for name in ('Tripo_Carved_Shell','teal_reveals','glazing_frames'):
        report[name+'_blade_contacts'] = len({ids[i] for i,j in fins.overlap(bvh(name))})
    report['solar_intersections'] = len(bvh('solar_pv_arrays').overlap(bvh(shell.name)))
    if 'shell_finish' in meta:
        report['rear_window'] = rear_fit(objects,bvh(shell.name))
    report['structure_triangles'] = sum(len(o.data.loop_triangles) for o in objects if o.type=='MESH')
    passed = (report['components']==1 and not intersections and not report['non_manifold_edges']
              and not report['solar_intersections'] and not report['Tripo_Carved_Shell_blade_contacts']
              and report['blades']==report['teal_reveals_blade_contacts']==report['glazing_frames_blade_contacts']>0
              and report['seated_ends']==2*report['blades']
              and report.get('rear_window',{}).get('passed',True)
              and report['structure_triangles']==meta['triangles']<=60000)
    report['passed'] = passed
    print(report,flush=True)
    (directory/'joinery.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    if not passed:
        raise ValueError('Fitted shell audit failed')


if __name__ == '__main__':
    main()
