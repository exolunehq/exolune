"""Reimport generated masters, reduce separate parts and pack a shared native library.

Blender CLI stage. This architectural branch retains the production contract of
immutable GLBs, source fingerprints, bounded LODs and independent native review.
"""
from pathlib import Path
import argparse
import hashlib
import json
import struct
import sys
import bpy
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import convex_hull_2d

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from author import MATERIALS
from surface_contacts import preserve as preserve_contacts
import roof_laminate
MATERIAL_MAP = None


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def extract(obj,repair_reduced_normals=False):
    mesh=obj.data;mesh.calc_loop_triangles()
    positions=np.empty((len(mesh.vertices),3),dtype='f4');mesh.vertices.foreach_get('co',positions.ravel())
    normals=np.empty((len(mesh.loops),3),dtype='f4');mesh.corner_normals.foreach_get('vector',normals.ravel())
    vertices=np.empty(len(mesh.loops),dtype='i4');mesh.loops.foreach_get('vertex_index',vertices)
    loops=np.empty((len(mesh.loop_triangles),3),dtype='i4');mesh.loop_triangles.foreach_get('loops',loops.ravel())
    materials=np.empty(len(mesh.loop_triangles),dtype='i4');mesh.loop_triangles.foreach_get('material_index',materials)
    mapping=[]
    for material in mesh.materials:
        name=material.name
        if MATERIAL_MAP is not None:
            if name not in MATERIAL_MAP and name.rsplit('.',1)[-1].isdigit():name=name.rsplit('.',1)[0]
            mapping.append(MATERIAL_MAP[name])
        else:mapping.append(next(i for i,m in enumerate(MATERIALS) if m[0]==name.split('.')[0]))
    if mesh.uv_layers.active:
        uv=np.empty((len(mesh.loops),2),dtype='f4');mesh.uv_layers.active.data.foreach_get('uv',uv.ravel())
    else:uv=positions[vertices][:,[0,2]]*.5
    uv2_layer=mesh.uv_layers.get('UVLightmap') or (mesh.uv_layers[1] if len(mesh.uv_layers)>=2 else None)
    if uv2_layer is not None:
        uv2=np.empty((len(mesh.loops),2),dtype='f4');uv2_layer.data.foreach_get('uv',uv2.ravel())
    else:uv2=uv
    matrix=np.array(obj.matrix_world);normal_matrix=np.linalg.inv(matrix[:3,:3]).T
    p=positions[vertices[loops.ravel()]]@matrix[:3,:3].T+matrix[:3,3]
    n=normals[loops.ravel()]@normal_matrix.T;n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-12)
    if repair_reduced_normals:
        invalid=(~np.isfinite(n).all(axis=1))|(np.linalg.norm(n,axis=1)<.5)
        if invalid.any():
            triangles=p.reshape(-1,3,3)
            face=np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])
            face/=np.maximum(np.linalg.norm(face,axis=1,keepdims=True),1e-12)
            n[invalid]=np.repeat(face,3,axis=0)[invalid]
    result=np.empty((len(p),11),dtype='<f4');result[:,:3]=p;result[:,3:6]=n;result[:,6:8]=uv[loops.ravel()]
    # Blender imports glTF's top-left texture coordinates into its bottom-left
    # UV convention. Native D3D samples the original PNG rows, like glTF.
    result[:,7]=1-result[:,7]
    result[:,8]=np.repeat(np.asarray(mapping)[materials],3)
    result[:,9:11]=uv2[loops.ravel()]
    result[:,10]=1-result[:,10]
    return result


def reduce_object(obj,ratio,level):
    # Footings, slab interfaces and reveal boundaries stay intact. Whole tiny
    # fittings retire only once subpixel, according to their authored detail tag.
    if level and (int(obj.get('detail',0))>=3 and level>=3 or int(obj.get('detail',0))==2 and level>=4):return None
    dup=obj.copy();dup.data=obj.data.copy();bpy.context.collection.objects.link(dup)
    bpy.context.view_layer.objects.active=dup
    keep=any(word in obj.name for word in ['foundation','plinth','podium','apron','entry_step'])
    if ratio<1 and not keep and len(dup.data.polygons)>24:
        # GLB splits vertices at normal and UV seams. Decimating those islands
        # independently deletes wall panels and ramp strips. Weld positions
        # within this part; UVs and split normals remain corner attributes.
        mod=dup.modifiers.new('Recover geometric adjacency','WELD');mod.merge_threshold=1e-6
        bpy.ops.object.modifier_apply(modifier=mod.name)
        bm=bmesh.new();bm.from_mesh(dup.data)
        closed=not any(edge.is_boundary for edge in bm.edges);bm.free()
        mod=dup.modifiers.new('Bounded source reduction','DECIMATE');mod.ratio=ratio
        mod.use_collapse_triangulate=True
        bpy.ops.object.modifier_apply(modifier=mod.name)
        if closed:
            bm=bmesh.new();bm.from_mesh(dup.data)
            opened=any(edge.is_boundary for edge in bm.edges) or not len(bm.faces);bm.free()
            if opened:
                bpy.data.objects.remove(dup,do_unlink=True)
                return extract(obj)
    result=extract(dup,repair_reduced_normals=level>0 or ratio<1.)
    bpy.data.objects.remove(dup,do_unlink=True)
    return result


def surface_tree(vertices):
    return BVHTree.FromPolygons([Vector(p) for p in vertices[:,:3]],np.arange(len(vertices)).reshape(-1,3).tolist(),all_triangles=True)


def surface_samples(vertices,count=512):
    triangles=vertices[:,:3].reshape(-1,3,3)
    areas=np.linalg.norm(np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0]),axis=1)
    cdf=np.cumsum(areas)
    indices=np.searchsorted(cdf,np.linspace(0,cdf[-1],count,endpoint=False)+cdf[-1]/(2*count))
    return triangles[indices].mean(1)


def ambient_visibility(vertices,tree,cache):
    """Short-range cosine-weighted visibility of the immutable master.

    Only indirect light uses this value. Reusing the source BVH at every LOD
    avoids baking a new dark silhouette each time geometry changes.
    """
    quantized=np.round(vertices[:,:6]*10)/10
    unique,first,inverse=np.unique(quantized,axis=0,return_index=True,return_inverse=True)
    values=np.ones(len(unique),dtype='f4')
    for i,row in enumerate(unique):
        key=tuple(row)
        if key not in cache:
            actual=vertices[first[i]]
            point=Vector(actual[:3]);normal=Vector(actual[3:6]).normalized()
            axis=Vector((0,0,1)) if abs(normal.z)<.9 else Vector((1,0,0))
            tangent=normal.cross(axis).normalized();bitangent=normal.cross(tangent)
            visibility=0.
            for j in range(8):
                radius=((j+.5)/8)**.5;angle=j*2.399963229728653
                direction=tangent*(radius*np.cos(angle))+bitangent*(radius*np.sin(angle))+normal*((1-radius*radius)**.5)
                hit=tree.ray_cast(point+normal*.018,direction,2.5)
                visibility+=1 if hit[0] is None else min(1,(hit[3]/2.5)**.55)
            cache[key]=visibility/8
        values[i]=cache[key]
    return values[inverse]


def audit(source,low,scale,source_tree,source_samples,level,relaxed=False):
    if not len(low) or not np.isfinite(low).all():raise ValueError('Empty or non-finite architecture')
    faces=np.arange(len(low),dtype=np.int32).reshape(-1,3)
    cross=np.cross(low[faces[:,1],:3]-low[faces[:,0],:3],low[faces[:,2],:3]-low[faces[:,0],:3])
    degenerate=np.linalg.norm(cross,axis=1)<1e-8
    # Authored glass closes to the footing at its two ends. Remove zero-area
    # end triangles before the payload, never an elongated valid wall triangle.
    clean=low[faces[~degenerate].reshape(-1)]
    if not len(clean):raise ValueError('All faces degenerate')
    n=np.linalg.norm(clean[:,3:6],axis=1)
    if np.max(np.abs(n-1))>1e-3:raise ValueError('Invalid normals on nondegenerate surfaces')
    tree=surface_tree(clean)
    distances=[source_tree.find_nearest(Vector(p))[3] for p in surface_samples(clean)]
    distances.extend(tree.find_nearest(Vector(p))[3] for p in source_samples)
    p95=float(np.percentile(distances,95));maximum=max(distances)
    # This sampled bidirectional check protects visible shells, not just their
    # bounding box. Visual review still checks openings, rails and backsides.
    limit=max(.035,scale*[.004,.025,.075,.12,.18][level]) if relaxed else max(.015,scale*[.001,.003,.008,.025,.065][level])
    if p95>limit:raise ValueError(f'LOD{level} surface deviation {p95:.4f} m exceeds {limit:.4f} m')
    return clean,{'triangles':len(clean)//3,'removed_zero_area':int(degenerate.sum()),
                  'sampled_surface_p95_m':p95,'sampled_surface_max_m':maximum,'surface_p95_limit_m':limit,
                  'bounds_error_m':float(np.max(np.abs(np.r_[clean[:,:3].min(0)-source[:,:3].min(0),clean[:,:3].max(0)-source[:,:3].max(0)])))}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recipe',type=Path,required=True);parser.add_argument('--sources',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    recipe=json.loads(args.recipe.read_text(encoding='utf8'));args.out.mkdir(parents=True,exist_ok=True)
    materials=json.loads((args.out/'materials.json').read_text()) if (args.out/'materials.json').exists() else None
    glass_slots=np.array([i for i,m in enumerate(materials['materials']) if int(round(m['properties'][3])) in (28,29)],dtype=np.int32) if materials else np.array([],dtype=np.int32)
    overrides=json.loads((args.out/'overrides.json').read_text()) if (args.out/'overrides.json').exists() else {}
    all_vertices=[];all_indices=[];models=[];model_collisions=[];model_prop_raw=[];vertex_first=index_first=0
    cache_dir=args.out/'cook-cache';cache_dir.mkdir(exist_ok=True)
    global MATERIAL_MAP
    prop_entries=[];seen_props=set();door_entries=[];seen_doors=set();model_doors_raw=[]
    for entry in recipe['assets']:
        source=Path(overrides.get(entry['id'],args.sources/entry['id']/'master.glb'))
        smeta_p=source.parent/'source.json'
        if smeta_p.exists():
            smeta=json.loads(smeta_p.read_text(encoding='utf8'))
            if smeta.get('props'):
                ppath=Path(smeta['props'])
                if smeta.get('props_sha256') and sha(ppath)!=smeta['props_sha256']:
                    raise ValueError('Props hash mismatch: '+str(ppath))
                pdoc=json.loads(ppath.read_text(encoding='utf8'))
                pbank=Path(pdoc['prop_bank'])
                for item in pdoc.get('placements',[]):
                    pid=item['prop']
                    if pid not in seen_props:
                        seen_props.add(pid)
                        prop_entries.append({'id':'prop_'+pid,'kind':'interior_prop','_override_path':str(pbank/pid/'master.glb'),'_ratios':[1.0,0.45,0.18]})
            if smeta.get('doors'):
                dpath=Path(smeta['doors'])
                if smeta.get('doors_sha256') and sha(dpath)!=smeta['doors_sha256']:
                    raise ValueError('Doors hash mismatch: '+str(dpath))
                ddoc=json.loads(dpath.read_text(encoding='utf8'))
                for d in ddoc.get('doors',[]):
                    did=f"door_{entry['id']}_{d['id']}"
                    dglb=Path(d['glb'])
                    if d.get('glb_sha256') and sha(dglb)!=d['glb_sha256']:
                        raise ValueError('Door GLB hash mismatch: '+str(dglb))
                    if did not in seen_doors:
                        seen_doors.add(did)
                        door_entries.append({'id':did,'kind':'interior_prop','_is_door':True,'_override_path':str(dglb),'_ratios':[1.0,0.55,0.25]})
    cook_entries=list(recipe['assets'])+prop_entries+door_entries
    for entry in cook_entries:
        is_door=bool(entry.get('_is_door'))
        is_prop=entry.get('kind')=='interior_prop'
        source=Path(entry['_override_path']) if '_override_path' in entry else Path(overrides.get(entry['id'],args.sources/entry['id']/'master.glb'))
        if not source.exists():raise ValueError('Missing generated master '+str(source))
        metadata={} if is_door else json.loads((source.parent/'source.json').read_text(encoding='utf8'))
        contacts=[] if is_prop else metadata.get('surface_contacts',[])
        laminate=metadata.get('roof_laminate')
        walk_tris=np.zeros((0,3,3),dtype='<f4');wall_tris=np.zeros((0,3,3),dtype='<f4')
        col_sha='';prop_placements=[];door_defs=[]
        if not is_prop and metadata.get('collision'):
            col_path=Path(metadata['collision'])
            col_sha=sha(col_path)
            if metadata.get('collision_sha256') and col_sha!=metadata['collision_sha256']:
                raise ValueError('Collision hash mismatch: '+str(col_path))
            col_data=json.loads(col_path.read_text(encoding='utf8'))
            if col_data.get('walk_triangles'):walk_tris=np.asarray(col_data['walk_triangles'],dtype='<f4').reshape(-1,3,3)
            if col_data.get('wall_triangles'):wall_tris=np.asarray(col_data['wall_triangles'],dtype='<f4').reshape(-1,3,3)
        if not is_prop and metadata.get('props'):
            pdoc=json.loads(Path(metadata['props']).read_text(encoding='utf8'))
            prop_placements=pdoc.get('placements',[])
        if not is_prop and metadata.get('doors'):
            ddoc=json.loads(Path(metadata['doors']).read_text(encoding='utf8'))
            door_defs=ddoc.get('doors',[])
        ratios=entry.get('_ratios',recipe['lod_ratios'])
        prop_limit=recipe.get('source_geometry_budgets',{}).get('furniture_lod0_triangles') if is_prop else None
        signature=hashlib.sha256(json.dumps({'source':sha(source),'recipe':entry,'ratios':ratios,
            'prop_limit':prop_limit,
            'roof_laminate':laminate,'roof_tool':sha(HERE/'roof_laminate.py') if laminate else None,
            'materials':materials['mapping'][entry['id']] if materials else None,'glass_slots':glass_slots.tolist(),
            'cooker':sha(__file__),'contact_tool':sha(HERE/'surface_contacts.py'),'surface_contacts':contacts,
            'collision_sha':col_sha},sort_keys=True).encode()).hexdigest()
        cache=cache_dir/(entry['id']+'.npz');meta=cache.with_suffix('.json')
        saved=json.loads(meta.read_text()) if meta.exists() else {}
        if cache.exists() and saved.get('signature')==signature and saved.get('sha256')==sha(cache):
            data=np.load(cache,allow_pickle=False);v=data['vertices'];ix=data['indices'];model=saved['model']
            for lod in model['levels']:
                lod['first_index']+=index_first
                lod['glass_first_index']=lod.get('glass_first_index',lod['first_index']+lod['indices'])+index_first if 'glass_first_index' in lod else lod['first_index']+lod['indices']
            all_vertices.append(v);all_indices.append(ix+vertex_first);vertex_first+=len(v);index_first+=len(ix);models.append(model);model_collisions.append((walk_tris,wall_tris));model_prop_raw.append(prop_placements);model_doors_raw.append(door_defs)
            print('CACHED',entry['id'],flush=True);continue
        start_part=len(all_vertices);base_vertex=vertex_first;base_index=index_first
        bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
        for data in [bpy.data.meshes,bpy.data.materials]:
            for item in list(data):
                if item.users==0:data.remove(item)
        bpy.ops.import_scene.gltf(filepath=str(source))
        MATERIAL_MAP=materials['mapping'][entry['id']] if materials else None
        objects=[o for o in bpy.context.scene.objects if o.type=='MESH']
        raw=np.concatenate([extract(o) for o in objects]);lo=raw[:,:3].min(0);hi=raw[:,:3].max(0)
        if prop_limit and len(raw)//3>prop_limit:
            # Keep full-resolution design sources. Reduce all three native
            # levels from those sources, reserving room for intact small parts.
            target=.975*prop_limit/(len(raw)//3)
            ratios=[r*target for r in ratios]
        tree=surface_tree(raw);samples=surface_samples(raw)
        points=[Vector((x,y)) for x,y in np.unique(raw[:,:2],axis=0)]
        outline=[list(points[i]) for i in convex_hull_2d(points)]
        model={'id':entry['id'],'kind':entry['kind'],'floors':entry.get('floors',1),
               'footprint_outline':outline,'bounds_z_up':[lo.tolist(),hi.tolist()],'source_sha256':sha(source),
               'walk_triangles':int(len(walk_tris)),'wall_triangles':int(len(wall_tris)),'prop_instances':len(prop_placements),'levels':[]}
        model['fittings']=metadata.get('fittings',{})
        entries=model['fittings'].get('primary_entries',[])
        if entries:model['entrance_z_up']=entries[0]
        previous=None;previous_interfaces=[];ao_cache={}
        for level,ratio in enumerate(ratios):
            coupled={laminate['cells'],laminate['edging']} if laminate else set()
            parts=[extract(o) if o.name in coupled else reduce_object(o,ratio,level) for o in objects]
            roof_report=roof_laminate.refit(objects,parts,laminate,level) if laminate else None
            try:
                interfaces=preserve_contacts(objects,parts,contacts,level,float(max(hi-lo))) if contacts else []
                rawlow=np.concatenate([p for p in parts if p is not None and len(p)])
                low,metrics=audit(raw,rawlow,float(np.linalg.norm(hi-lo)),tree,samples,level,relaxed=is_prop)
                if level==0 and prop_limit and metrics['triangles']>prop_limit:
                    raise ValueError(f"{entry['id']} needs a lower source budget or a separate reduction")
                if interfaces:metrics['surface_contacts']=interfaces
            except ValueError as error:
                if previous is None:raise
                low,metrics=audit(raw,previous,float(np.linalg.norm(hi-lo)),tree,samples,level,relaxed=is_prop)
                metrics['fallback']=str(error)+'; retained preceding accepted geometry'
                interfaces=previous_interfaces
                if interfaces:metrics['surface_contacts']=interfaces
            previous=low
            if roof_report:
                if 'fallback' in metrics:raise ValueError('Unverified roof fallback: '+metrics['fallback'])
                metrics['roof_laminate']=roof_report
            previous_interfaces=interfaces
            # Shared vertices include split normals, material, UV and lightmap UV2 seams (48 bytes).
            visibility=ambient_visibility(low,tree,ao_cache)
            packed_v=np.column_stack([low[:,:9],visibility,low[:,9:11]])
            unique,inverse=np.unique(packed_v,axis=0,return_inverse=True)
            tris=inverse.reshape(-1,3)
            if len(glass_slots):
                tri_mat=np.rint(low[0::3,8]).astype(np.int32)
                is_glass=np.isin(tri_mat,glass_slots)
                opaque_ix=tris[~is_glass].ravel().astype('<u4')+vertex_first
                glass_ix=tris[is_glass].ravel().astype('<u4')+vertex_first
                indices=np.concatenate([opaque_ix,glass_ix])
            else:
                opaque_ix=tris.ravel().astype('<u4')+vertex_first
                glass_ix=np.empty(0,dtype='<u4')
                indices=opaque_ix
            all_vertices.append(unique);all_indices.append(indices)
            model['levels'].append({'first_index':index_first,'indices':len(opaque_ix),
                                   'glass_first_index':index_first+len(opaque_ix),'glass_indices':len(glass_ix),
                                   'vertices':len(unique),
                                   'ambient_visibility_min':float(visibility.min()),**metrics})
            index_first+=len(indices);vertex_first+=len(unique)
        models.append(model);model_collisions.append((walk_tris,wall_tris));model_prop_raw.append(prop_placements);model_doors_raw.append(door_defs)
        cached_vertices=np.concatenate(all_vertices[start_part:]);cached_indices=np.concatenate(all_indices[start_part:])-base_vertex
        np.savez(cache,vertices=cached_vertices,indices=cached_indices)
        cached_model=json.loads(json.dumps(model))
        for lod in cached_model['levels']:
            lod['first_index']-=base_index
            lod['glass_first_index']-=base_index
        meta.write_text(json.dumps({'signature':signature,'sha256':sha(cache),'model':cached_model},indent=2)+'\n')
        print('COOKED',entry['id'],[x['triangles'] for x in model['levels']],flush=True)
    id_to_index={m['id']:i for i,m in enumerate(models)}
    vertices=np.concatenate(all_vertices).astype('<f4');indices=np.concatenate(all_indices).astype('<u4')
    with (args.out/'library.bin').open('wb') as stream:
        stream.write(struct.pack('<8s5I',b'CITYLIB1',5,len(models),len(materials['materials']) if materials else len(MATERIALS),len(vertices),len(indices)))
        for model,(walk_tris,wall_tris),prop_list in zip(models,model_collisions,model_prop_raw):
            stream.write(model['id'].encode().ljust(64,b'\0'))
            stream.write(struct.pack('<6fI',*model['bounds_z_up'][0],*model['bounds_z_up'][1],len(model['levels'])))
            for lod in model['levels']:
                stream.write(struct.pack('<4I',lod['first_index'],lod['indices'],lod['glass_first_index'],lod['glass_indices']))
            stream.write(struct.pack('<2I',len(walk_tris),len(wall_tris)))
            if len(walk_tris):stream.write(walk_tris.astype('<f4').tobytes())
            if len(wall_tris):stream.write(wall_tris.astype('<f4').tobytes())
            stream.write(struct.pack('<I',len(prop_list)))
            for pr in prop_list:
                pm_idx=id_to_index['prop_'+pr['prop']]
                px,py,pz=pr['pos']
                stream.write(struct.pack('<I8f',pm_idx,float(px),float(py),float(pz),
                                         float(np.deg2rad(pr['yaw_deg'])),float(pr['scale']),
                                         float(pr.get('sky_vis',0.65)),float(pr.get('warm_lamp',0.25)),float(pr.get('ao',0.85))))
        if materials:
            for material in materials['materials']:stream.write(struct.pack('<12f',*material['color'],*material['properties'],*material['texture']))
        else:
            for slot,(_,rgb,rough,metal) in enumerate(MATERIALS):
                stream.write(struct.pack('<12f',*rgb,1,rough,metal,2.5 if slot==6 else 0,float(slot),0,1,0,0))
        stream.write(vertices.tobytes());stream.write(indices.tobytes())
    packed_doors=[]
    for owner_idx,(model,dlist) in enumerate(zip(models,model_doors_raw)):
        for d in dlist:
            leaf_idx=id_to_index[f"door_{model['id']}_{d['id']}"]
            is_slide=d.get('kind','hinged')=='sliding'
            flags=(1 if is_slide else 0)|(2 if d.get('initial_open') else 0)|(4 if is_slide else 0)
            px,py,pz=d['pivot'];sx,sy,sz=d.get('slide',[0.0,0.0,0.0])
            (ax,ay),(bx,by)=d['barrier'];zmin,zmax=d['z_range']
            packed_doors.append(struct.pack('<3I18f',owner_idx,leaf_idx,flags,
                float(px),float(py),float(pz),
                float(np.deg2rad(d.get('closed_yaw_deg',0.0))),
                float(np.deg2rad(d.get('swing_deg',0.0))),
                float(sx),float(sy),float(sz),
                float(ax),float(ay),float(bx),float(by),
                float(zmin),float(zmax),
                float(d.get('interact_radius',2.5)),
                float(d.get('sky_vis',0.72)),float(d.get('warm_lamp',0.28)),float(d.get('ao',0.88))))
    doors_bin=args.out/'doors.bin'
    if packed_doors:
        with doors_bin.open('wb') as stream:
            stream.write(struct.pack('<8s2I',b'CITYDOR1',1,len(packed_doors)))
            for rec in packed_doors:stream.write(rec)
    elif doors_bin.exists():
        doors_bin.unlink()
    report={'schema':2,'recipe_sha256':sha(args.recipe),'cooker_sha256':sha(__file__),
            'library_sha256':sha(args.out/'library.bin'),'models':models,
            'doors_count':len(packed_doors),'doors_sha256':sha(doors_bin) if packed_doors else None,
            'vertices':len(vertices),'triangles_all_levels':len(indices)//3,
            'geometry_bytes':vertices.nbytes+indices.nbytes,'art_accepted':False,'performance_accepted':False,
            'vertex_stride_bytes':48,'ambient_visibility':'8 cosine rays; source BVH; 2.5 m; 0.1 m cache; indirect only',
            'geometric_seam_weld_m':1e-6,'closed_part_boundary_guard':True,
            'missing_reduced_corner_normal':'geometric face normal; source normals unchanged',
            'impostors':'pending','runtime_review':'pending'}
    report['material_slots']={m['name']:i for i,m in enumerate(materials['materials'])} if materials else {m[0]:i for i,m in enumerate(MATERIALS)}
    (args.out/'library.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
