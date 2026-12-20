"""Blender 5.2 review and GLB export of the exact LVR production meshes."""
from pathlib import Path
import hashlib
import json
import struct
import sys
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vaisseau/navette_aaa"))
from review import aim, area_light, flat_material

PARTS = (["Shell"] + [f"Wheel_{i}" for i in range(6)] +
         [f"Hub_{i}" for i in range(6)] +
         ["Yoke", "Door", "Sill", "Middle", "Lower", "Upper_link", "Lower_link"] + [f"{kind}_{i}" for kind in ("Ram", "Rod") for i in range(6)])


def material(key):
    r, g, b, rough, metal, emit, role = key
    name = ["Enamel", "Canopy", "Speed", "Nav", "Attitude", "Tyre", "Seat"][int(role)]
    mat = flat_material(name, (r,g,b), rough, emit * 4.)
    tree = mat.node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    bsdf.inputs["Metallic"].default_value = metal
    if role == 1:
        # Thin, coated glazing. Alpha remains portable in the review GLB.
        bsdf.inputs["Base Color"].default_value = (.085,.227,.294,1.)
        bsdf.inputs["Metallic"].default_value = .38
        bsdf.inputs["Alpha"].default_value = .24
        mat.surface_render_method = 'DITHERED'
    return mat


def build(path):
    with open(path,"rb") as f:
        nv, ni = np.fromfile(f,"<u4",2)
        v = np.fromfile(f,"<f4",int(nv)*16).reshape((-1,16))
        faces = np.fromfile(f,"<u4",ni).reshape((-1,3))
        poses = np.fromfile(f,"<f8").reshape((49,6,4))
    ids = v[:,14:].view("<u4")
    parts = ids[faces[:,0],0]
    finishes, inds = np.unique(np.column_stack((v[:,6:12], ids[:,1])), axis=0, return_inverse=True)
    materials = [material(m) for m in finishes]
    for part in np.unique(parts):
        idx = faces[parts==part]
        sub, tri = np.unique(idx, return_inverse=True)
        tri = tri.reshape((-1,3))
        mesh = bpy.data.meshes.new(PARTS[part])
        mesh.from_pydata(v[sub,:3].tolist(), [], tri.tolist())
        mats, mi = np.unique(inds.ravel()[idx[:,0]], return_inverse=True)
        for k in mats:
            mesh.materials.append(materials[k])
        mesh.polygons.foreach_set('material_index',mi.astype(np.int32).ravel())
        mesh.polygons.foreach_set('use_smooth',np.ones(len(idx),dtype=bool))
        mesh.normals_split_custom_set_from_vertices(v[sub,3:6].tolist())
        uv = mesh.uv_layers.new()
        uv.data.foreach_set("uv", v[idx.ravel(),12:14].astype(np.float32).ravel())
        mesh.update()
        obj = bpy.data.objects.new(mesh.name, mesh)
        bpy.context.collection.objects.link(obj)
        if 14 <= part < 20:
            for frame, pose in enumerate(poses[:,part-14]):
                obj.location = pose[:3]
                obj.rotation_euler.x = pose[3]
                obj.keyframe_insert("location", frame=frame)
                obj.keyframe_insert("rotation_euler", frame=frame)
    scene = bpy.context.scene
    scene["runtime_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    scene.frame_start,scene.frame_end = 0,48
    scene.frame_set(0)
    return scene


def studio(scene, size):
    scene.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons["cycles"].preferences
    if prefs.get_device_types(bpy.context) and any(x[0]=="OPTIX" for x in prefs.get_device_types(bpy.context)):
        prefs.compute_device_type = 'OPTIX'
        prefs.refresh_devices()
        for device in prefs.devices:
            device.use = device.type == 'OPTIX'
        if any(d.use for d in prefs.devices):
            scene.cycles.device = 'GPU'
    scene.cycles.samples = 12 if size<=1060 else 32
    scene.cycles.use_denoising = True
    scene.cycles.transparent_max_bounces = 14
    scene.render.resolution_x, scene.render.resolution_y = size, round(size*9/16)
    scene.render.resolution_percentage = 100
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (.78,.80,.85,1.)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = .73
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    bpy.ops.mesh.primitive_plane_add(size=800, location=(0,0,-.001))
    bpy.context.object.data.materials.append(flat_material("Stage",(.58,.59,.63), emit=.38))
    for i, (loc, power, width, tint) in enumerate((
        ((4,3,7),610,5,(1,.9,.82)), ((-3,-3,6),900,4,(.86,.94,1)),
        ((1,-5,4),720,5,(1.,.98,.97)), ((-4,5,4),450,4,(.94,.97,1)))):
        light=area_light(scene, "Softbox"+str(i),loc,(.5,0,1.3),power,width,tint)
        light.data.shape = 'RECTANGLE'
        light.data.size_y = width*.32
    bpy.ops.object.camera_add()
    scene.camera = bpy.context.object
    scene.camera.data.clip_start = .016


def check_packet(raw, packet):
    """Read back the buffer counts and the six moving pieces of the clip."""
    data = packet.read_bytes()
    magic, version, length, size, chunk = struct.unpack_from("<4sIII4s", data)
    assert (magic, version, length, chunk) == (b"glTF", 2, len(data), b"JSON")
    doc = json.loads(data[20:20+size])
    count = sum(doc["accessors"][p["indices"]]["count"]
                for m in doc["meshes"] for p in m["primitives"])
    with raw.open("rb") as f:
        assert count == struct.unpack("<II",f.read(8))[1]
    nodes = doc["nodes"]
    wheels = {n["name"][6:] for n in nodes if n["name"].startswith("Wheel_")}
    assert wheels == (set("0145") if raw.stem=="LVR-04" else set("012345"))
    for kind in ("Ram", "Rod", "Hub"):
        assert {n["name"].split("_")[1] for n in nodes if n["name"].startswith(kind+"_")} == wheels
    clip, = doc["animations"]
    driven = {nodes[c["target"]["node"]]["name"] for c in clip["channels"]}
    assert driven == set(PARTS[14:20])
    print(packet.name, count//3, "triangles", len(nodes), "nodes, one access clip",
          hashlib.sha256(data).hexdigest())


def run(root, size, views):
    for name in ("LVR-04","LVR-06"):
        small = name=="LVR-04"
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene=build(root/(name+".raw"))
        if "save" in views:
            bpy.ops.wm.save_as_mainfile(filepath=str(root/(name+".blend")))
            bpy.ops.export_scene.gltf(filepath=str(root/(name+".glb")),export_format='GLB',
                                      export_animation_mode="SCENE", export_frame_range=True,
                                      export_anim_scene_split_object=False)
            check_packet(root/(name+".raw"),root/(name+".glb"))
            if views == ["save"]:
                continue
        studio(scene,size)
        mid=(.69 if small else .12,0,1.34)
        for view,loc,target,lens in (
            ("concept",(8.13,11.38,2.55) if small else (8.92,12.85,2.62),mid,66),
            ("rear",(-6.8,9.2,4.24),mid,50),
            ("side",(mid[0],13,1.4),mid,78 if small else 63),
            ("entry",(4.6,6.8,2.05),(1.2,0,1.4),52),
            ("cockpit",(1.57,.44,2.08),(3.1,.44,1.39),15),
            ("detail",(4.66,3.8,1.11),(2.34,1.,.98),62)):
            if view not in views:
                continue
            scene.frame_set(48 if view=="entry" else 0)
            aim(scene.camera,loc,target)
            scene.camera.data.lens=lens
            scene.render.filepath=str(root/(name+"-"+view+".png"))
            bpy.ops.render.render(write_still=True)


output, width, *modes = sys.argv[sys.argv.index("--")+1:]
run(Path(output), int(width), modes)
