"""Light and photograph a furnished house. Export the asset before adding the review garden."""
import argparse
import json
import math
from pathlib import Path
import random
import sys
import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0,str(Path(__file__).resolve().parent))
from house_garden import foliage, PLANTS, BANK, sha
from house_site import Site


def image_data(name, rgb, linear=False):
    height, width = rgb.shape[:2]
    image = bpy.data.images.new(name, width, height, alpha=False)
    if linear:
        image.colorspace_settings.name = 'Non-Color'
    data = np.ones((height,width,4),dtype='f4')
    data[:,:,:3] = rgb if linear else np.where(rgb<=.0031308,12.92*rgb,1.055*rgb**(1/2.4)-.055)
    image.pixels.foreach_set(data.ravel())
    image.pack()
    return image


def pv_cells():
    """Match the eight cells per local UV used by the city shader."""
    y,x = np.mgrid[0:1024,0:1024]
    i,j = x//128,y//128
    u,v = abs(x%128-63.5),abs(y%128-63.5)
    crystal = np.random.default_rng(413).uniform(.82,1.,(8,8))[i,j]
    cell = np.array([.012,.052,.134])*crystal[:,:,None]
    cell[(x%16)==0] *= 1.36
    cell[(x%128==32)|(x%128==96)] = (.095,.174,.26)
    cell[(u+v>117)|(u>62)|(v>62)] = (.24,.39,.47)
    cell[(abs((x+256)%512-256)<3)|(abs((y+256)%512-256)<3)] = (.012,.024,.038)
    return image_data('PV · 8 x 8',cell)


def accents():
    solar = bpy.data.materials['solar']
    nt = solar.node_tree
    bs = nt.nodes['Principled BSDF']
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = pv_cells()
    nt.links.new(tex.outputs['Color'],bs.inputs['Base Color'])
    bs.inputs['Metallic'].default_value = .35
    bs.inputs['Roughness'].default_value = .20
    bs.inputs['Coat Weight'].default_value = .26
    bs.inputs['Coat Roughness'].default_value = .12

    # The catch pond is a single interface. Assign a shallow wave normal with
    # a radial disturbance at the actual impact point and directional capillaries.
    obj = bpy.data.objects['pond_waterfall_water']
    mesh = obj.data
    coords = np.array([v.co[:] for v in mesh.vertices])
    extent = coords.max(0)-coords.min(0)
    width = max(extent[0],extent[1])+.18
    start = coords.min(0)[:2]-.09
    flow = coords[coords[:,2]>.09]
    near = flow[flow[:,2]<flow[:,2].min()+.065]
    impact = near[:,:2].mean(0)-start
    for loop in mesh.loops:
        mesh.uv_layers[0].data[loop.index].uv = (coords[loop.vertex_index,:2]-start)/width
    y,x = np.mgrid[0:1024,0:1024]*width/1024.
    r = np.hypot(x-impact[0],y-impact[1])
    wave = .004*np.sin(r*46.+1.8*np.sin(x*5+y*3))*np.exp(-1.75*r)
    rng = np.random.default_rng(982)
    for k in range(24):
        freq = rng.uniform(17.,220.)
        ang = rng.uniform(0,math.tau)
        wave += .013/freq*np.sin((x*math.cos(ang)+y*math.sin(ang))*freq+rng.random()*6)
    dy,dx = np.gradient(wave,width/1024.)
    n = np.stack([-dx,-dy,np.ones_like(dx)],axis=-1)
    n = n / np.linalg.norm(n,axis=-1,keepdims=True)
    nt = bpy.data.materials['arch_water'].node_tree
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = image_data('Spillway · capillary waves',n*.5+.5,True)
    normal = nt.nodes.new('ShaderNodeNormalMap')
    nt.links.new(tex.outputs['Color'],normal.inputs['Color'])
    nt.links.new(normal.outputs['Normal'],nt.nodes['Principled BSDF'].inputs['Normal'])
    for name in ('arch_glass','arch_water'):
        m = bpy.data.materials[name]
        bs = m.node_tree.nodes['Principled BSDF']
        water = name=='arch_water'
        bs.inputs['Base Color'].default_value = (.085,.29,.26,1) if water else (.89,.96,.96,1)
        bs.inputs['Transmission Weight'].default_value = .64 if water else .91
        bs.inputs['Alpha'].default_value = .79 if water else .29
        bs.inputs['Roughness'].default_value = .081 if water else .041
        m.use_backface_culling = False
        m.surface_render_method = 'BLENDED'


def pack_materials(profiles):
    """Translate the authoring graph into the two textures understood by glTF."""
    restore = []
    for key in profiles:
        mat = bpy.data.materials[key]
        if not mat.get('city_scan'):
            continue
        nt = mat.node_tree
        bs = nt.nodes['Principled BSDF']
        for name in ('Base Color','Roughness'):
            target = bs.inputs[name]
            if not target.is_linked:
                raise ValueError(f'Missing scan for {mat.name}, {name}')
            # Resolve the scan through the tint and range nodes.
            queue = [target.links[0].from_node]
            while queue:
                node = queue.pop()
                if node.type == 'TEX_IMAGE':
                    break
                queue.extend(link.from_node for s in node.inputs for link in s.links)
            if node.type != 'TEX_IMAGE':
                raise ValueError(f'No scan for {mat.name}, {name}')
            image = node.image
            width,height = image.size[:]
            raw = np.empty((height,width,4),'f4')
            image.pixels.foreach_get(raw.ravel())
            source = raw[:,:,:3]
            rough = name=='Roughness'
            if rough:
                r = mat['city_rough']
                low,high = max(.06,r-.12),min(.98,r+.12)
                rgb = low + source*(high-low)
            else:
                s = mat['city_tex_mix']
                if not image.is_float:
                    source = np.where(source<=.04045,source/12.92,((source+.055)/1.055)**2.4)
                rgb = (1-s + s*source)*np.array(mat['city_tint'],'f4')
            restore.append((nt,node,node.image,target,target.links[0].from_socket))
            node.image = image_data(f'{mat.name}_{name}',rgb,rough)
            nt.links.new(node.outputs['Color'],target)
    return restore


def export_model(out, profiles):
    bpy.ops.object.select_all(action='SELECT')
    # Keep the below-grade retaining skirt in the engine and site scene.
    # It would obscure the underside when orbiting the isolated GLB.
    bpy.data.objects['foundation_plinth'].select_set(False)
    original = []
    for obj in bpy.context.selected_objects:
        if obj.type != 'MESH' or not any(p.loop_total>4 for p in obj.data.polygons):
            continue
        # Tangents require triangles or quads. Retain the editable polygons
        # and per-corner normals in the packaged Blender scene.
        original.append((obj,obj.data))
        obj.data = obj.data.copy()
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new('GLB triangulation','TRIANGULATE')
        mod.min_vertices = 5
        if hasattr(mod,'keep_custom_normals'):
            mod.keep_custom_normals = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
    restore = pack_materials(profiles)
    bpy.ops.export_scene.gltf(filepath=str(out/'Maison.glb'), export_format='GLB', use_selection=True,
                              export_yup=True,export_animations=False,export_lights=False,
                              export_cameras=False,export_tangents=True,export_extras=False,
                              export_image_format='JPEG',export_image_quality=95)
    for nt,node,image,target,old_socket in restore:
        baked = node.image
        node.image = image
        nt.links.new(old_socket,target)
        bpy.data.images.remove(baked)
    for obj, mesh in original:
        copy = obj.data
        obj.data = mesh
        bpy.data.meshes.remove(copy)


def stage(site):
    rng = random.Random(401)
    review = bpy.data.collections.new('Site · Cycles')
    bpy.context.scene.collection.children.link(review)

    def mesh_obj(name, vertices, faces, mat):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(vertices.tolist(),[],faces.tolist())
        mesh.materials.append(mat)
        mesh.update()
        uv = mesh.uv_layers.new(name='UVMap')
        ix = np.empty(len(mesh.loops),'i4')
        mesh.loops.foreach_get('vertex_index',ix)
        uv.data.foreach_set('uv',(vertices[ix,:2]*.38).astype('f4').ravel())
        obj = bpy.data.objects.new(name,mesh)
        review.objects.link(obj)
        return obj

    # Cycles isolation on the exported natural relief and the native footpath.
    axis = np.r_[np.arange(-88,-18,2),np.arange(-18,18,.4),np.arange(18,89,2)]
    x,y = np.meshgrid(axis,axis)
    elev = site.ground(x,y)
    grid = np.stack([x,y,elev],axis=-1).reshape(-1,3)
    side = len(axis)
    i = np.arange(side*side).reshape(side,side)[:-1,:-1].ravel()
    ground = bpy.data.materials.new('Garden · soil')
    nt = ground.node_tree
    bs = nt.nodes['Principled BSDF']
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 1.9
    noise.inputs['Detail'].default_value = 7
    tc = nt.nodes.new('ShaderNodeTexCoord')
    nt.links.new(tc.outputs['UV'],noise.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = .27
    ramp.color_ramp.elements[0].color = (.027,.041,.013,1)
    ramp.color_ramp.elements[1].position = .72
    ramp.color_ramp.elements[1].color = (.19,.24,.055,1)
    nt.links.new(noise.outputs['Fac'],ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'],bs.inputs['Base Color'])
    bs.inputs['Roughness'].default_value = .95
    mesh_obj('Site · relief',grid,np.stack([i,i+1,i+1+side,i+side],1),ground)
    v,tri = site.paths()
    mesh_obj('Site · walk',v,tri,bpy.data.materials['stone'])
    from mathutils.bvhtree import BVHTree
    paving = BVHTree.FromPolygons(v.tolist(),tri.tolist(),all_triangles=True)

    models = {}
    trees = ('temperate_birch','oak_spreading')
    shrubs = ('temperate_shrub_hazel','tropical_shrub_piper')
    for name in trees+shrubs+PLANTS:
        models[name] = foliage(name)

    def place(items):
        arr = np.array([row[1:3] for row in items])
        levels = site.ground(arr[:,0],arr[:,1])
        for (name,x,y,h),z in zip(items,levels):
            obj=bpy.data.objects.new(name,models[name])
            obj.location = (x,y,z-min(.075,h*.05))
            obj.scale = (h,h,h)
            obj.rotation_euler.z = rng.random()*math.tau
            review.objects.link(obj)

    grove=[]
    for _ in range(110):
        a = rng.uniform(-.63,3.98)
        r = rng.uniform(15,55)
        grove.append((rng.choice(trees),r*math.cos(a),r*math.sin(a),rng.uniform(6.,12.)))
    for x,y,h in ((-13.4,-5.7,10.),(13.9,-4.8,11.),(8.7,11.4,8.3),(-7,12.7,7.5)):
        grove.append((trees[0],x,y,h))
    for _ in range(280):
        a = rng.uniform(-.60,3.95)
        r = rng.uniform(14.1,26.8)
        if math.sin(a)<-.35 and math.cos(a)<0:
            continue
        grove.append((rng.choice(shrubs),r*math.cos(a),r*math.sin(a),rng.uniform(.8,3.)))
    for _ in range(56):
        a = rng.uniform(-1.6,-.64)
        r = rng.uniform(24.,38.)
        grove.append((rng.choice(trees),r*math.cos(a),r*math.sin(a),rng.uniform(7.,13.)))
    place(grove)
    detail=[]
    for _ in range(5400):
        x,y = rng.uniform(-15,15),rng.uniform(-13,10)
        if (-9.3<x<9.4 and -5.8<y<6.9) or (y<-5.0 and -9.45<x<-4.4 and y>-7.8):
            continue
        if paving.ray_cast((x,y,3.),(0,0,-1),6.)[0] is not None:
            continue
        wild = abs(x)>9.7 or y>6.9 or (y>-8.1 and y<-5.5)
        name = rng.choice(PLANTS if wild and rng.random()<.54 else PLANTS[:2])
        h = rng.uniform(.14,.37) if wild else rng.uniform(.07,.16)
        detail.append((name,x,y,h))
    for _ in range(14800):
        x,y = rng.uniform(-12.,12.),rng.uniform(-14.6,-5.7)
        if (-9.45<x<-4.4 and y>-7.8) or (-1.6<x<3.6 and y>-7.68):
            continue
        if paving.ray_cast((x,y,3.),(0,0,-1),6.)[0] is not None:
            continue
        h = rng.uniform(.071,.151)*(.91+.17*math.sin(1.7*x-2*y))
        detail.append((rng.choice(PLANTS[:2]),x,y,h))
    place(detail)
    return {name:sha(BANK/name/'mesh.bin') for name in models}


def lighting(scene):
    # A thin pane gets the same transmitted direction on exit. A glossy
    # Fresnel reflection keeps the garden legible in the exterior silhouette.
    nt = bpy.data.materials['arch_glass'].node_tree
    bs = nt.nodes['Principled BSDF']
    bs.inputs['Alpha'].default_value = 1.
    bs.inputs['Metallic'].default_value = 1.
    bs.inputs['Transmission Weight'].default_value = 0.
    transparent = nt.nodes.new('ShaderNodeBsdfTransparent')
    transparent.inputs[0].default_value = (.924,.972,.978,1.)
    fresnel = nt.nodes.new('ShaderNodeFresnel')
    fresnel.inputs[0].default_value = 1.47
    mix = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(fresnel.outputs[0],mix.inputs[0])
    nt.links.new(transparent.outputs[0],mix.inputs[1])
    nt.links.new(bs.outputs[0],mix.inputs[2])
    nt.links.new(mix.outputs[0],nt.nodes['Material Output'].inputs['Surface'])
    for m in bpy.data.materials:
        if not m.users:
            continue
        bs = next((b for b in m.node_tree.nodes if b.type=='BSDF_PRINCIPLED'),None)
        if not bs:
            continue
        if any(s in m.name.lower() for s in ('linen','pillow','bedding','throw','duvet','fabric')):
            bs.inputs['Sheen Weight'].default_value=.24
            bs.inputs['Sheen Roughness'].default_value=.58
        if m.name.startswith('garden_'):
            bs.inputs['Subsurface Weight'].default_value = .025
    # Photometric support from the locations of the installed fittings.
    for title, pos, watts, radius in [
            ('Salon',(-3.35,1.65,3.19),190,.60),('Table',(-5.15,1.35,2.51),85,.18),
            ('Cuisine',(-1.45,4.12,2.68),145,.31),('Porche',(2.55,-1.62,2.97),86,.43),
            ('Vélos',(6.34,-2.37,2.1),54,.25),('Lit',(3.44,-.48,5.97),133,.42),
            ('Chevet gauche',(1.72,1.04,4.85),29,.15),('Chevet droit',(4.42,.02,4.85),29,.15)]:
        light = bpy.data.lights.new(title,'POINT')
        light.energy = watts
        light.shadow_soft_size = radius
        light.color = (1,.65,.345)
        obj = bpy.data.objects.new(title,light)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = pos
        obj.visible_glossy = False
        obj.visible_transmission = False
    world = bpy.data.worlds.new('Garden sky')
    scene.world = world
    nt = world.node_tree
    sky = nt.nodes.new('ShaderNodeTexSky')
    sky.sky_type = 'MULTIPLE_SCATTERING'
    sky.sun_size = math.radians(1.6)
    sky.sun_rotation = math.radians(154)
    nt.links.new(sky.outputs[0],nt.nodes['Background'].inputs['Color'])
    return sky,nt.nodes['Background']


VIEWS = {
    '01_jardin':((-4.55,-24.95,3.42),(.18,-.1,3.46),37,29,-1.63,0),
    '02_heure_bleue':((-7.55,-24.75,3.25),(.27,-.35,3.55),37,2.4,.02,0),
    '03_salon':((-.52,-.30,1.79),(-2.46,1.39,1.12),25,24,-.60,6.3),
    '04_sejour':((-6.88,-.36,1.85),(-2.1,2.57,1.47),25,24,-.27,0),
    '05_chambre':((.54,-1.68,5.18),(3.84,-.58,4.73),25,24,-.32,0),
    '06_porche':((.60,-7.95,1.61),(3.92,-1.4,1.88),31,27,-.87,0),
    '07_bassin':((-8.72,-9.44,1.29),(-5.84,-5.24,.72),31,28,-1.31,6.3),
    '08_lecture':((2.3,.04,5.17),(5.09,-2.62,4.99),30,24,-.57,0),
    '09_toitures':((-9.2,-21.7,13.64),(.64,-.36,3.21),33,29,-1.72,0),
    '10_escalier':((-.44,.31,2.13),(.96,2.47,2.29),20,24,-.15,0),
    '11_table':((-3.71,-.68,1.94),(-5.25,1.46,1.42),43,24,-.59,4),
    '12_terrasse':((-7.95,-7.37,1.76),(-2.06,-2.65,1.47),29,18,-.52,0),
    '13_rive_basse':((-7.32,-5.95,6.70),(-4.83,-.55,4.14),45,23,-1.47,0),
    '14_rive_haute':((-.46,-9.6,10.48),(3.8,-2.18,7.36),40,23,-1.65,0),
    '15_brise_soleil':((4.55,-11.88,5.51),(4.33,-3.04,5.18),45,26,-1.39,0),
    '16_jonction':((-4.55,-10.65,5.33),(-.54,-2.24,3.98),51,15,-.93,0),
    '17_baie':((-4.20,13.68,2.52),(-1.85,6.42,1.96),38,27,-1.25,0),
    '18_appui':((-6.15,10.02,1.57),(-2.87,6.46,1.85),43,15,-.85,0),
    '19_retour':((12.80,6.46,5.53),(5.50,-.94,4.92),40,23,-1.20,0),
    '20_voute':((1.45,-8.70,1.66),(4.86,-3.91,1.76),30,4.,-.25,0),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bank',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--views',default=','.join(VIEWS))
    parser.add_argument('--width',type=int,default=2400)
    parser.add_argument('--samples',type=int,default=96)
    parser.add_argument('--export',action='store_true')
    parser.add_argument('--save',action='store_true')
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    out = args.out
    out.mkdir(parents=True,exist_ok=True)
    scene = bpy.context.scene
    bpy.data.orphans_purge(do_recursive=True)
    # Moving an assembly across volumes can invalidate Blender's relative
    # links. Only relink from the exact scan directory in the source record.
    meta = json.loads((Path(bpy.data.filepath).parent/'source.json').read_text(encoding='utf8'))
    for image in bpy.data.images:
        if not image.users or image.source!='FILE' or image.packed_file:
            continue
        path=Path(bpy.path.abspath(image.filepath))
        if not path.is_file():
            path=Path(meta['scans_dir'])/path.parent.name/path.name
            if not path.is_file():
                raise FileNotFoundError(path)
            image.filepath=str(path)
            image.reload()
    accents()
    if args.export:
        export_model(out, meta['material_profiles'])
    sources = stage(Site(args.bank))
    sky,background = lighting(scene)
    scene.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'OPTIX'
    prefs.get_devices()
    for dev in prefs.devices:
        dev.use = dev.type=='OPTIX'
    scene.cycles.device = 'GPU' if any(d.use for d in prefs.devices) else 'CPU'
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 9
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 7
    scene.cycles.transparent_max_bounces = 12
    scene.cycles.sample_clamp_indirect = 7
    scene.cycles.adaptive_threshold = .012
    scene.render.image_settings.file_format = 'PNG'
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = args.width
    scene.render.resolution_y = round(args.width/1.82)
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.render.film_transparent = False
    scene.render.image_settings.color_mode = 'RGB'
    shotnames = args.views.split(',')
    scene.frame_start = 1
    scene.frame_end = len(VIEWS)
    for idx, (name,(pos,aim,lens,sun,exposure,fstop)) in enumerate(VIEWS.items(),1):
        cam = bpy.data.objects.new(name,bpy.data.cameras.new(name))
        scene.collection.objects.link(cam)
        cam.location = pos
        delta = Vector(aim)-Vector(pos)
        cam.rotation_euler = delta.to_track_quat('-Z','Y').to_euler()
        cam.data.lens = lens
        cam.data.dof.use_dof = fstop>0
        if fstop:
            cam.data.dof.focus_distance = delta.length
            cam.data.dof.aperture_fstop = fstop
        scene.timeline_markers.new(name,frame=idx).camera = cam
        sky.sun_elevation = math.radians(sun)
        sky.keyframe_insert(data_path='sun_elevation',frame=idx)
        sky.sun_rotation = math.radians(22 if name in ('17_baie','18_appui','19_retour') else 154)
        sky.keyframe_insert(data_path='sun_rotation',frame=idx)
        strength = background.inputs['Strength']
        strength.default_value = .32 if sun>4 else .39
        strength.keyframe_insert(data_path='default_value',frame=idx)
        scene.view_settings.exposure = exposure
        scene.view_settings.keyframe_insert(data_path='exposure',frame=idx)
    for idx,name in enumerate(shotnames):
        scene.frame_set(list(VIEWS).index(name)+1)
        scene.camera = bpy.data.objects[name]
        scene.render.filepath = str(out/(name+'.png'))
        if args.save and idx==0:
            for screen in bpy.data.screens:
                for area in screen.areas:
                    if area.type == 'VIEW_3D':
                        area.spaces.active.region_3d.view_perspective = 'CAMERA'
                        area.spaces.active.overlay.show_overlays = False
            bpy.ops.file.pack_all()
            bpy.ops.wm.save_as_mainfile(filepath=str(out/'Maison.blend'),compress=True)
        print('RENDER',name,flush=True)
        bpy.ops.render.render(write_still=True)
    (out/'site.json').write_text(json.dumps(dict(terrain=sha(args.bank/'grading.bin'),
        scene=sha(args.bank/'scene.bin'),foliage=sources,script=sha(Path(__file__))),indent=2)+'\n')


if __name__=='__main__':
    main()
