"""Pack generated GLB PBR maps into shared, mipmapped architectural texture arrays."""
from pathlib import Path
import argparse
import hashlib
import io
import json
import math
import re
import struct
import sys
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/foliage'))
from poc_folimesh import load_glb
import surface_classes

# Shared city material of each class of a generated shell, in mask order.
# `baked` scales the draft's atlas normal map; glass and light stay smooth.
SHELL_KIT={'shell':{'role':0,'rough':.42,'metal':0,'detail':'shell_plaster','baked':.2},
           'timber':{'role':2,'rough':.82,'metal':0,'detail':'plank_timber','baked':.6},
           'glazing':{'role':15,'rough':.07,'metal':0,'baked':0},
           'light':{'role':6,'rough':.35,'metal':0,'baked':0},
           'solar':{'role':3,'rough':.22,'metal':.45,'baked':.3},
           'cladding':{'role':1,'rough':.92,'metal':0,'detail':'shell_plaster','baked':.1}}
DETAIL_TILE_M=2.0
# A baked interior is a record, not a vertex material: color = window origin and
# box depth, properties = width axis and this role, texture = layer and height axis.
INTERIOR_ROLE=25
# Displayed draft atlases, block compressed: 2048 colour and normal, 1024 metal-roughness.
ATLAS_SIZE,ATLAS_ORM_SIZE=2048,1024
DEFAULT_GROUND_SCANS_DIR=Path(r'G:\ExoluneAssets\arch-scans')
# Calibrated 2K Poly Haven CC0 ground PBR scans (Lot A: city grounds, paths, plazas, stairs, curbs & crops).
# Linear albedos stay physically grounded under SUN_ILLUMINANCE (mean ~0.12-0.40); falls back to generated_surface if absent.
GROUND_MATERIALS=(
    {'name':'permeable','role':12,'scan':'gravel_floor','tex_mix':0.95,'normal_scale':0.65,
     'tint':[0.68,0.78,0.88,1.0],'rough':1.00,'fallback_color':[.24,.215,.16,1],'fallback_rough':.96},
    {'name':'path_border','role':13,'scan':'stone_tile_wall','tex_mix':0.95,'normal_scale':0.85,
     'tint':[0.92,0.86,0.72,1.0],'rough':0.93,'fallback_color':[.42,.37,.28,1],'fallback_rough':.85},
    {'name':'common_paving','role':14,'scan':'sandstone_blocks_08','tex_mix':0.82,'normal_scale':0.90,
     'tint':[0.95,0.98,0.99,1.0],'rough':0.91,'fallback_color':[.48,.45,.36,1],'fallback_rough':.82},
    {'name':'masonry','role':26,'scan':'rustic_stone_wall_02','tex_mix':0.95,'normal_scale':0.85,
     'tint':[0.88,0.90,0.92,1.0],'rough':0.98,'fallback_color':[.35,.32,.27,1],'fallback_rough':.90},
    {'name':'crop','role':27,'scan':'farm_soil','tex_mix':0.86,'normal_scale':0.75,
     'tint':[0.76,0.62,0.46,1.0],'rough':1.00,'fallback_color':[.26,.20,.14,1],'fallback_rough':.95},
)


def interior_layer(item,size):
    """The room seen from its window (tools/city/interior_bake.py).

    Colour layer: RGB colour, A depth on eight bits. Normal layer: the same depth
    on sixteen bits, high byte in R and low byte in G. Depth is linear in both
    bytes, so hardware filtering and box mips of each byte stay exact.
    """
    path,depth_path=Path(item['bake']),Path(item['bake_depth'])
    for file,key in ((path,'bake_sha256'),(depth_path,'bake_depth_sha256')):
        if hashlib.sha256(file.read_bytes()).hexdigest()!=item[key]:raise ValueError('Interior bake hash mismatch: '+str(file))
    image=Image.open(path).convert('RGBA')
    if image.size!=(size,size):
        # Resample the depth apart: a joint RGBA resize would premultiply the colour by it.
        image=Image.merge('RGBA',[c.resize((size,size),Image.Resampling.LANCZOS) for c in image.split()])
    depth=np.flipud(np.load(depth_path)).astype('f4')   # The bake stores rows bottom-up, like Blender.
    if depth.shape!=(size,size):
        depth=np.asarray(Image.fromarray(depth,'F').resize((size,size),Image.Resampling.BILINEAR))
    code=np.rint(np.clip(depth,0,1)*65535).astype('u4')
    packed=np.zeros((size,size,4),dtype='u1');packed[:,:,0]=code>>8;packed[:,:,1]=code&255;packed[:,:,3]=255
    return [image,Image.fromarray(packed,'RGBA'),Image.new('RGBA',(size,size),(255,255,255,255))]


def spectral(rng,size,weight):
    """Periodic noise with a chosen spectrum; `weight(fx,fy)` takes cycles per tile."""
    fy=np.fft.fftfreq(size)[:,None]*size;fx=np.fft.rfftfreq(size)[None,:]*size
    field=np.fft.irfft2(np.fft.rfft2(rng.standard_normal((size,size)))*weight(fx,fy),(size,size))
    return (field/field.std()).astype('f4')


def band(f,low,high):return np.exp(-(f/high)**4)*(1-np.exp(-(f/low)**4))


def detail_maps(height,tone,rough):
    """Colour, normal and ORM images of one metric detail tile. `height` is in metres, `tone` linear."""
    size=height.shape[0];texel=DETAIL_TILE_M/size
    dx=(np.roll(height,-1,1)-np.roll(height,1,1))/(2*texel);dy=(np.roll(height,-1,0)-np.roll(height,1,0))/(2*texel)
    normal=np.stack([-dx,-dy,np.ones_like(dx)],-1);normal/=np.linalg.norm(normal,axis=-1,keepdims=True)
    tone=np.clip(tone if tone.ndim==3 else tone[:,:,None].repeat(3,2),0,1)
    encoded=np.where(tone<=.0031308,tone*12.92,1.055*tone**(1/2.4)-.055)
    rgba=np.full((size,size,4),255,dtype='u1');rgba[:,:,:3]=np.rint(encoded*255).astype('u1')
    nr=rgba.copy();nr[:,:,:3]=np.rint((normal*.5+.5)*255).astype('u1')
    orm=np.full((size,size,4),255,dtype='u1');orm[:,:,1]=np.rint(np.clip(rough,0,1)*255).astype('u1')
    return [Image.fromarray(rgba),Image.fromarray(nr),Image.fromarray(orm)],float(tone.mean())


def shell_plaster(size):
    """Seamless mineral shell: a hand-finished undulation under a fine grain. No joints: the shells are monolithic."""
    rng=np.random.default_rng(2611)
    radial=lambda low,high:(lambda fx,fy:band(np.hypot(fx,fy),low,high))
    wave=spectral(rng,size,radial(6,34));grain=spectral(rng,size,radial(90,360));cloud=spectral(rng,size,radial(1.5,7))
    return detail_maps(wave*.00022+grain*.00004,.955+.022*cloud+.010*grain,.90+.07*cloud-.04*grain)


def plank_timber(size):
    """Boards 125 mm wide along U with open joints, end joints, growth rings and fibre."""
    rng=np.random.default_rng(2612);rows=16;step=size//rows
    across=((np.arange(size)%step)+.5)[:,None]/step
    fibre=spectral(rng,size,lambda fx,fy:np.exp(-(fx/2.5)**2)*band(np.abs(fy),70,380))
    figure=spectral(rng,size,lambda fx,fy:np.exp(-(fx/1.8)**2)*np.exp(-(np.abs(fy)/22)**2))
    tone=np.empty((size,size),'f4');late=np.empty((size,size),'f4');joint=np.zeros((size,size),'f4')
    shifted=np.empty((size,size),'f4')
    along=np.arange(size)
    for r in range(rows):
        rows_here=slice(r*step,(r+1)*step)
        # Each board is a different cut: its own fibre, ring count, tone and end joints.
        shifted[rows_here]=np.roll(fibre[rows_here],int(rng.integers(size)),1)
        warp=np.roll(figure[rows_here],int(rng.integers(size)),1)
        rings=rng.uniform(2.2,5.5)
        phase=across[rows_here]*rings+.85*warp+rng.uniform(0,1)
        late[rows_here]=(.5+.5*np.sin(math.tau*phase))**3
        ends=np.sort(rng.choice(size,int(rng.integers(1,3)),replace=False))
        board=np.searchsorted(ends,along)%len(ends)
        tone[rows_here]=(.80+.16*rng.random(len(ends)))[board][None,:]
        distance=np.min(np.abs((along[None,:]-ends[:,None]+size//2)%size-size//2),0)*DETAIL_TILE_M/size
        joint[rows_here]=np.exp(-(distance/.0022)**2)[None,:]
    edge=np.minimum(across,1-across)*DETAIL_TILE_M/rows
    gap=np.maximum(np.exp(-(edge/.0030)**2),joint)
    ease=np.exp(-(edge/.008)**2)
    height=late*.00012+shifted*.00007-gap*.0035-ease*.0006
    shade=tone*(1-.20*late+.045*shifted)*(1-.62*gap)
    # Latewood is darker and redder than earlywood.
    colour=np.stack([shade,shade*(1-.07*late),shade*(1-.16*late)],-1)
    return detail_maps(height,colour,.84+.10*(1-late)-.05*shifted+.12*gap)


def generated_surface(name,size):
    """Periodic metric detail. All three maps share the same generated height."""
    rng=np.random.default_rng(810+sum(map(ord,name)))
    y,x=np.mgrid[0:size,0:size].astype('f4')/size
    height=np.zeros_like(x)
    for frequency,weight in [(4,.35),(13,.22),(37,.12),(93,.04)]:
        height+=weight*np.sin(math.tau*(x*frequency+y*(frequency//3))+rng.uniform(0,6))*np.cos(math.tau*y*frequency+rng.uniform(0,6))
    if name in ['timber','slatted_timber']:
        # Long fibres, broad growth rings and restrained pores share their
        # height/colour/roughness signals; no painted-in illumination.
        bend=.035*np.sin(y*math.tau)+.012*np.sin(y*math.tau*3)
        fibre=np.sin(math.tau*(x+bend)*47)
        rings=np.sin(math.tau*((x+bend)*7+.12*np.sin(y*math.tau)))
        height=.12*fibre+.22*rings+.025*height
        if name=='slatted_timber':
            groove=np.exp(-(np.minimum(np.mod(x*12,1),1-np.mod(x*12,1))/.045)**4)
            height-=groove*.70
    if name=='ceramic':height*=.18
    contrast={'ceramic':.025,'timber':.15,'slatted_timber':.15,'stone':.12,'permeable':.19,'path_border':.09,'common_paving':.10}[name]
    color=np.clip(.94+height*contrast,0,1)
    if name=='slatted_timber':color*=1-groove*.40
    strength=2.4 if name in ['timber','slatted_timber'] else 1.4 if name in ['stone','common_paving'] else .9
    dx=(np.roll(height,-1,1)-np.roll(height,1,1))*strength;dy=(np.roll(height,-1,0)-np.roll(height,1,0))*strength
    normal=np.stack([-dx,-dy,np.ones_like(x)],-1);normal/=np.linalg.norm(normal,axis=-1,keepdims=True)
    if name in ['timber','slatted_timber']:
        # A two-metre finished timber sheet has submillimetre grain relief.
        # Keep its normal amplitude independent of texture resolution.
        metres=height*.0003
        if name=='slatted_timber':metres-=groove*.0015
        dx=(np.roll(metres,-1,1)-np.roll(metres,1,1))*size/4
        dy=(np.roll(metres,-1,0)-np.roll(metres,1,0))*size/4
        normal=np.stack([-dx,-dy,np.ones_like(x)],-1);normal/=np.linalg.norm(normal,axis=-1,keepdims=True)
    panel=None
    if name=='ceramic':
        # Two-metre cladding sheet, 1.2 mm recessed joints with a rounded lip.
        # Height, colour and roughness share this mask. Pixel filtering of the
        # maps replaces a second, unrelated line grid in the fragment shader.
        edge=np.minimum(np.minimum(x,1-x),np.minimum(y,1-y))
        panel=np.exp(-(edge/.0025)**2)
        metres=height*.00008-panel*.0012
        dx=(np.roll(metres,-1,1)-np.roll(metres,1,1))*size/4
        dy=(np.roll(metres,-1,0)-np.roll(metres,1,0))*size/4
        normal=np.stack([-dx,-dy,np.ones_like(x)],-1);normal/=np.linalg.norm(normal,axis=-1,keepdims=True)
        color=np.clip(color-panel*.08,0,1)
    rgba=np.full((size,size,4),255,dtype='u1');rgba[:,:,:3]=np.rint(color[:,:,None]*255).astype('u1')
    nr=rgba.copy();nr[:,:,:3]=np.rint((normal*.5+.5)*255).astype('u1')
    orm=rgba.copy();orm[:,:,0]=255;orm[:,:,1]=np.rint(np.clip(.88+height*(.22 if name=='timber' else .10),0,1)*255).astype('u1');orm[:,:,2]=255
    if panel is not None:orm[:,:,1]=np.rint(np.clip(.88+height*.1+panel*.07,0,1)*255).astype('u1')
    return [Image.fromarray(rgba),Image.fromarray(nr),Image.fromarray(orm)]


def manufactured_sheet(name,size):
    """Reusable shallow features, with a shared height-derived normal and PBR.

    This is deterministic material authoring, not an image-to-mesh result or
    a claimed high-poly projection. Silhouettes and deep openings stay meshes.
    """
    y,x=np.mgrid[0:size,0:size].astype('f4')/(size-1)
    h=np.zeros_like(x);tone=np.ones_like(x)*.90;rough=np.ones_like(x)*.88
    distance=np.minimum.reduce([x-.035,.965-x,y-.035,.965-y])
    seam=np.exp(-(distance/.007)**4)
    h-=seam*.0015;tone-=seam*.30;rough+=seam*.10
    for xx in [.09,.91]:
        for yy in [.09,.91]:
            r=np.hypot(x-xx,y-yy)
            head=np.exp(-(r/.023)**8);socket=np.exp(-(r/.010)**4)
            h+=head*.0007-socket*.0017;tone+=head*.08-socket*.45
    if name=='service_panel':
        for yy in [.30,.40,.50,.60,.70]:
            slot=np.exp(-((y-yy)/.014)**4)*np.clip((x-.18)*80,0,1)*np.clip((.82-x)*80,0,1)
            h-=slot*.002;tone-=slot*.58;rough+=slot*.09
    else:
        screen=(x>.18)&(x<.82)&(y>.18)&(y<.57)
        h-=screen*.0008;tone[screen]=.27;rough[screen]=.43
        for row,length in [(.27,.47),(.34,.36),(.41,.43)]:
            line=(x>.26)&(x<length+.26)&(abs(y-row)<.006)
            tone[line]=1.0
        for xx in [.29,.50,.71]:
            button=np.exp(-((x-xx)**2+(y-.76)**2)/.028**2)
            h+=button*.001;tone+=button*.12
    # The single panel is UV-mapped once; mipmaps filter tiny slots and bolts.
    dx=(np.roll(h,-1,1)-np.roll(h,1,1))*size;dy=(np.roll(h,-1,0)-np.roll(h,1,0))*size
    normal=np.stack([-dx,-dy,np.ones_like(h)],-1);normal/=np.linalg.norm(normal,axis=-1,keepdims=True)
    rgba=np.full((size,size,4),255,dtype='u1');rgba[:,:,:3]=np.rint(np.clip(tone,0,1)[:,:,None]*255).astype('u1')
    nr=rgba.copy();nr[:,:,:3]=np.rint((normal*.5+.5)*255).astype('u1')
    orm=rgba.copy();orm[:,:,0]=255;orm[:,:,1]=np.rint(np.clip(rough,0,1)*255).astype('u1');orm[:,:,2]=255
    return [Image.fromarray(rgba),Image.fromarray(nr),Image.fromarray(orm)]


def mip(image,srgb):
    a=np.asarray(image,dtype=np.float32)/255
    if srgb:a[:,:,:3]=np.where(a[:,:,:3]<=.04045,a[:,:,:3]/12.92,((a[:,:,:3]+.055)/1.055)**2.4)
    h,w=a.shape[:2]
    a=a.reshape(h//2,2,w//2,2,4).mean((1,3))
    if srgb:a[:,:,:3]=np.where(a[:,:,:3]<=.0031308,a[:,:,:3]*12.92,1.055*np.maximum(a[:,:,:3],0)**(1/2.4)-.055)
    return Image.fromarray(np.rint(np.clip(a,0,1)*255).astype('u1'))


class AtlasCache:
    """Keep one uncompressed PBR set resident during a large or repeated cook."""
    def __init__(self, path):
        import bc
        self.path=path
        path.mkdir(parents=True,exist_ok=True)
        self.version=hashlib.sha256(Path(__file__).read_bytes()+Path(bc.__file__).read_bytes()).digest()
        self.layers=[]
        self._dedup={}

    def __len__(self):
        return len(self.layers)

    def append(self, images):
        import bc
        paths=[]
        for channel,image in enumerate(images):
            side=ATLAS_ORM_SIZE if channel==2 else ATLAS_SIZE
            assert image.mode=='RGBA' and image.size==(side,side)
            digest=hashlib.sha256(self.version+struct.pack('<2I',channel,side))
            digest.update(image.tobytes())
            dest=self.path/(digest.hexdigest()+'.bc')
            expected=sum(max(1,side>>i>>2)**2 for i in range(side.bit_length()))*(16 if channel==1 else 8)
            if not dest.is_file() or dest.stat().st_size!=expected+32 or not self.valid(dest):
                blocks=bytearray()
                for level in range(side.bit_length()):
                    pixels=np.asarray(image)
                    blocks.extend(bc.bc5(pixels[...,:2]) if channel==1 else bc.bc1(pixels[...,:3]))
                    if level+1<side.bit_length():image=mip(image,channel==0)
                assert len(blocks)==expected
                dest.write_bytes(hashlib.sha256(blocks).digest()+blocks)
            paths.append(dest)
        key=tuple(p.name for p in paths)
        if key in self._dedup:
            return self._dedup[key]
        idx=len(self.layers)
        self.layers.append(paths)
        self._dedup[key]=idx
        print('PBR',len(self.layers),flush=True)
        return idx

    @staticmethod
    def valid(path):
        with path.open('rb') as f:
            return f.read(32)==hashlib.sha256(f.read()).digest()


def write_atlases(out,atlases):
    """CITYATL1: block-compressed layer-major mip chains. Channel 0 BC1 sRGB colour, 1 BC5 normal, 2 BC1 linear metal-roughness."""
    import bc
    atlases=atlases or [[Image.new('RGBA',(ATLAS_SIZE,)*2,(255,255,255,255)),Image.new('RGBA',(ATLAS_SIZE,)*2,(128,128,255,255)),
                         Image.new('RGBA',(ATLAS_ORM_SIZE,)*2,(255,255,255,255))]]
    for channel in range(3):
        side=ATLAS_ORM_SIZE if channel==2 else ATLAS_SIZE
        levels=side.bit_length()
        with (out/f'atlas{channel}.bin').open('wb') as f:
            f.write(struct.pack('<8s4I',b'CITYATL1',side,len(atlases),levels,channel))
            if isinstance(atlases,AtlasCache):
                for layer in atlases.layers:
                    f.write(layer[channel].read_bytes()[32:])
                continue
            for layer in atlases:
                current=layer[channel]
                for level in range(levels):
                    pixels=np.asarray(current)
                    f.write(bc.bc5(pixels[...,:2]) if channel==1 else bc.bc1(pixels[...,:3]))
                    if level+1<levels:current=mip(current,channel==0)
    return {f'atlas{k}.bin':hashlib.sha256((out/f'atlas{k}.bin').read_bytes()).hexdigest() for k in range(3)}


def load_scan_atlas(scans_dir: Path, scan_prefix: str, tex_mix: float = 1.0):
    """Load a 2K Poly Haven CC0 PBR scan into [2048 sRGB colour, 2048 DX normal, 1024 linear ORM]."""
    folder = scans_dir / scan_prefix
    if not folder.is_dir():
        raise ValueError(f'Missing PBR scan folder: {folder}')

    def pick(*patterns):
        for pat in patterns:
            hits = sorted(folder.glob(pat))
            if hits:
                return hits[0]
        return None

    diff_p = pick('*diff_2k.*', '*col_2k.*')
    nor_dx_p = pick('*nor_dx_2k.*')
    nor_gl_p = pick('*nor_gl_2k.*')
    arm_p = pick('*arm_2k.*')
    rough_p = pick('*rough_2k.*')
    ao_p = pick('*ao_2k.*')

    # Colour: blend linear diffuse toward 1.0 by (1 - tex_mix) so m.color.rgb * tex matches Blender's Mix node.
    if diff_p:
        col_img = Image.open(diff_p).convert('RGBA').resize((ATLAS_SIZE, ATLAS_SIZE), Image.Resampling.LANCZOS)
        if tex_mix < 0.995:
            a = np.asarray(col_img, dtype=np.float32) / 255.0
            rgb = np.where(a[:, :, :3] <= 0.04045, a[:, :, :3] / 12.92, ((a[:, :, :3] + 0.055) / 1.055) ** 2.4)
            rgb = 1.0 * (1.0 - tex_mix) + rgb * tex_mix
            enc = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.maximum(rgb, 0.0) ** (1.0 / 2.4) - 0.055)
            out = np.full((ATLAS_SIZE, ATLAS_SIZE, 4), 255, dtype='u1')
            out[:, :, :3] = np.rint(np.clip(enc, 0.0, 1.0) * 255.0).astype('u1')
            col_img = Image.fromarray(out, 'RGBA')
    else:
        col_img = Image.new('RGBA', (ATLAS_SIZE, ATLAS_SIZE), (255, 255, 255, 255))

    # DirectX tangent normal (+Y down matches D3D +V tangent basis in CityPixel.hlsl).
    if nor_dx_p:
        nor_img = Image.open(nor_dx_p).convert('RGBA').resize((ATLAS_SIZE, ATLAS_SIZE), Image.Resampling.LANCZOS)
    elif nor_gl_p:
        nor_img = Image.open(nor_gl_p).convert('RGBA').resize((ATLAS_SIZE, ATLAS_SIZE), Image.Resampling.LANCZOS)
        arr = np.asarray(nor_img, dtype='u1').copy()
        arr[:, :, 1] = 255 - arr[:, :, 1]
        nor_img = Image.fromarray(arr, 'RGBA')
    else:
        nor_img = Image.new('RGBA', (ATLAS_SIZE, ATLAS_SIZE), (128, 128, 255, 255))

    # Linear ORM (R=micro-AO clamped gently, G=roughness variation centered near 0.90, B=255 so metallicFactor drives metal).
    orm_arr = np.full((ATLAS_ORM_SIZE, ATLAS_ORM_SIZE, 4), 255, dtype='u1')
    ao_f = None
    rough_f = None
    if arm_p:
        arm = np.asarray(Image.open(arm_p).convert('RGB').resize((ATLAS_ORM_SIZE, ATLAS_ORM_SIZE), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
        ao_f = arm[:, :, 0]
        rough_f = arm[:, :, 1]
    if ao_p and ao_f is None:
        ao_f = np.asarray(Image.open(ao_p).convert('L').resize((ATLAS_ORM_SIZE, ATLAS_ORM_SIZE), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    if rough_p and rough_f is None:
        rough_f = np.asarray(Image.open(rough_p).convert('L').resize((ATLAS_ORM_SIZE, ATLAS_ORM_SIZE), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    if ao_f is not None:
        orm_arr[:, :, 0] = np.rint(np.clip(0.55 + 0.45 * ao_f, 0.0, 1.0) * 255.0).astype('u1')
    if rough_f is not None:
        centered = np.clip(0.92 + (rough_f - float(rough_f.mean())) * 0.70, 0.35, 1.0)
        orm_arr[:, :, 1] = np.rint(centered * 255.0).astype('u1')
    orm_img = Image.fromarray(orm_arr, 'RGBA')
    return [col_img, nor_img, orm_img]


def prepare(recipe,sources,out,size=1024,overrides=None,atlas_cache=None,ground_scans_dir=DEFAULT_GROUND_SCANS_DIR):
    out.mkdir(parents=True,exist_ok=True);entries=[];mapping={};layers=[];known={};atlases=[];scan_cache={}
    if atlas_cache is not None:atlases=AtlasCache(atlas_cache)
    def add_atlas(images):
        if isinstance(atlases, AtlasCache):
            return atlases.append(images)
        idx = len(atlases)
        atlases.append(images)
        return idx
    # The shared white/flat layer makes procedural materials texture independent.
    layers.append([Image.new('RGBA',(size,size),(255,255,255,255)),Image.new('RGBA',(size,size),(128,128,255,255)),Image.new('RGBA',(size,size),(255,255,255,255))])
    base_names=['ceramic','teal','timber','solar','glazing','bronze','light','stone','leaf','soil','flower','water']
    roles={name:i for i,name in enumerate(base_names)}
    roles.update(room_glass=15,cabin_glass=16,door_glass=17,rubber=18,satin_metal=19,control_screen=20)
    roles.update(service_panel=21,control_panel=22,slatted_timber=23)
    roles.update(arch_glass=28,arch_water=29,linen=30,prop_pbr=31)
    shells=[];surfaces={};prop_assets=[];seen_props=set();door_assets=[];seen_doors=set()
    for asset in recipe['assets']:
        source=Path((overrides or {}).get(asset['id'],sources/asset['id']/'master.glb'))
        smeta_p=source.parent/'source.json'
        if smeta_p.exists():
            smeta=json.loads(smeta_p.read_text(encoding='utf8'))
            if smeta.get('props'):
                ppath=Path(smeta['props'])
                if smeta.get('props_sha256') and hashlib.sha256(ppath.read_bytes()).hexdigest()!=smeta['props_sha256']:
                    raise ValueError('Props hash mismatch: '+str(ppath))
                pdoc=json.loads(ppath.read_text(encoding='utf8'))
                pbank=Path(pdoc['prop_bank'])
                for item in pdoc.get('placements',[]):
                    pid=item['prop']
                    if pid not in seen_props:
                        seen_props.add(pid)
                        prop_assets.append({'id':'prop_'+pid,'kind':'interior_prop','_override_path':str(pbank/pid/'master.glb')})
            if smeta.get('doors'):
                dpath=Path(smeta['doors'])
                if smeta.get('doors_sha256') and hashlib.sha256(dpath.read_bytes()).hexdigest()!=smeta['doors_sha256']:
                    raise ValueError('Doors hash mismatch: '+str(dpath))
                ddoc=json.loads(dpath.read_text(encoding='utf8'))
                for d in ddoc.get('doors',[]):
                    did=f"door_{asset['id']}_{d['id']}"
                    dglb=Path(d['glb'])
                    if d.get('glb_sha256') and hashlib.sha256(dglb.read_bytes()).hexdigest()!=d['glb_sha256']:
                        raise ValueError('Door GLB hash mismatch: '+str(dglb))
                    if did not in seen_doors:
                        seen_doors.add(did)
                        door_assets.append({'id':did,'kind':'interior_prop','_is_door':True,'_override_path':str(dglb),'_owner_meta':smeta})
    all_assets=list(recipe['assets'])+prop_assets+door_assets
    for asset in all_assets:
        source=Path(asset['_override_path']) if '_override_path' in asset else Path((overrides or {}).get(asset['id'],sources/asset['id']/'master.glb'))
        doc,blob=load_glb(source);local={}
        is_door=bool(asset.get('_is_door'))
        if is_door:
            source_meta=asset.get('_owner_meta') or {}
        else:
            source_meta_path=source.parent/'source.json'
            source_meta=json.loads(source_meta_path.read_text(encoding='utf8')) if source_meta_path.exists() else {}
        # Optional Cycles UV1 lightmap (R=AO, G=SkyGI, B=sqrt(LampGI/2.5)) stored in linear CITYTEX1 channel 2 (cityOrm).
        lm_layer=0
        if not is_door and source_meta.get('lightmap'):
            lm_path=Path(source_meta['lightmap'])
            if source_meta.get('lightmap_sha256') and hashlib.sha256(lm_path.read_bytes()).hexdigest()!=source_meta['lightmap_sha256']:
                raise ValueError('Lightmap hash mismatch: '+str(lm_path))
            lm_img=Image.open(lm_path).convert('RGBA')
            if lm_img.size!=(size,size):
                lm_img=lm_img.resize((size,size),Image.Resampling.LANCZOS)
            lm_layer=len(layers)
            layers.append([Image.new('RGBA',(size,size),(255,255,255,255)),
                           Image.new('RGBA',(size,size),(128,128,255,255)),
                           lm_img])
        scans_dir=Path(source_meta['scans_dir']) if source_meta.get('scans_dir') else None
        mat_profiles=source_meta.get('material_profiles') or {}
        def image(info,fallback,side=size):
            if not info:return Image.new('RGBA',(side,side),fallback)
            item=doc['images'][doc['textures'][info['index']]['source']]
            if 'bufferView' not in item:raise ValueError('Production GLB must embed textures')
            view=doc['bufferViews'][item['bufferView']];start=view.get('byteOffset',0)
            return Image.open(io.BytesIO(blob[start:start+view['byteLength']])).convert('RGBA').resize((side,side),Image.Resampling.LANCZOS)
        for j,mat in enumerate(doc.get('materials',[])):
            name=mat.get('name',f'material_{j}');pbr=mat.get('pbrMetallicRoughness',{})
            # Blender adds .001 when a second master is authored in one
            # process. Stable source semantics must survive that display name.
            base_name=re.sub(r'\.\d{3}$','',name)
            profile=mat_profiles.get(name) or mat_profiles.get(base_name)
            canonical=(profile['city_material'] if profile else mat.get('extras',{}).get('city_material',base_name))
            semantic=roles.get(canonical,100)
            maps=any(k in pbr for k in ['baseColorTexture','metallicRoughnessTexture']) or 'normalTexture' in mat
            surface=asset.get('surface') if canonical=='generated_shell' else None
            if surface:
                # The atlas keeps the draft's colour and normal. Its third map and the colour alpha hold the class masks.
                _,labels,colours=surface_classes.read(source,surface)
                layer=len(layers);packed,extra=surface_classes.masks(labels,size)
                colour=image(pbr.get('baseColorTexture'),(255,255,255,255));colour.putalpha(extra)
                layers.append([colour,image(mat.get('normalTexture'),(128,128,255,255)),packed])
                local[name]=len(entries)
                entries.append({'name':canonical,'color':[surface['mullion_m'],surface['storey_m'],surface['floor_z'],0],
                                'properties':[1,1,0,24],'texture':[layer,mat.get('normalTexture',{}).get('scale',1),0,len(surface_classes.CLASSES)]})
                shells.append((asset['id'],entries[-1],colours,asset.get('interiors',[]),surface.get('kit',{})))
                covered=labels<surface_classes.UNKNOWN
                surfaces[asset['id']]={kind:round(float((labels==k).sum()/covered.sum()),4) for k,kind in enumerate(surface_classes.CLASSES)}
                continue
            if profile is not None:
                use_lm=0 if semantic in (28,29) else lm_layer
                scan_prefix=profile.get('scan','')
                tex_mix=float(profile.get('tex_mix',1.0))
                sig_obj={'profile':profile,'lm':use_lm,'scans':str(scans_dir) if scan_prefix else ''}
                signature=json.dumps(sig_obj,sort_keys=True)
                if signature not in known:
                    if scan_prefix and scans_dir:
                        # Share one full-contrast 2K PBR scan layer per physical scan; CityPixel.hlsl
                        # applies exact linear tex_mix via m.color.a (lerp(1, scan, m.color.a)).
                        skey=(str(scans_dir.resolve()).lower(),scan_prefix)
                        if skey not in scan_cache:
                            scan_cache[skey]=add_atlas(load_scan_atlas(scans_dir,scan_prefix,1.0))
                        layer=scan_cache[skey]
                        atlas_flag=-1
                        norm_scale=float(profile.get('normal_scale',0.35))
                        color_alpha=tex_mix
                    else:
                        layer=0
                        atlas_flag=0
                        norm_scale=1.0
                        color_alpha=1.0
                    emit_str=float(profile.get('emission_strength',0.0))
                    tint=list(profile.get('tint',[1.0,1.0,1.0]))
                    if emit_str>0 and any(c>0 for c in profile.get('emission',[0,0,0])):
                        tint=list(profile['emission'])
                    entry={'name':base_name,'color':[tint[0],tint[1],tint[2],color_alpha],
                           'properties':[float(profile.get('rough',0.5)),float(profile.get('metal',0.0)),emit_str,semantic],
                           'texture':[layer,norm_scale,use_lm,atlas_flag]}
                    known[signature]=len(entries);entries.append(entry)
                local[name]=known[signature]
                continue
            signature=json.dumps({**mat,'name':canonical,'lm':lm_layer},sort_keys=True) if not maps else hashlib.sha256(source.read_bytes()).hexdigest()+':'+str(j)+':'+str(lm_layer)
            if signature not in known:
                layer=0;is_prop=asset.get('kind')=='interior_prop' or canonical=='prop_pbr'
                # The habitat's small generated plant maps use the regular colour
                # array, preserving the same UVs as the baked foliage bank.
                atlas_maps=maps and (canonical=='generated_shell' or (is_prop and canonical not in ('leaf','flower')))
                if atlas_maps:
                    # Generated shells & shared AAA props go to block-compressed CITYATL1 arrays (BC1/BC5):
                    # 2048 colour & DX normal, 1024 linear ORM. texture.w = -1 names those arrays.
                    col_a=image(pbr.get('baseColorTexture'),(255,255,255,255),ATLAS_SIZE)
                    nor_a=image(mat.get('normalTexture'),(128,128,255,255),ATLAS_SIZE)
                    if is_prop and mat.get('normalTexture'):
                        # glTF normal maps use OpenGL +Y up; CityPixel DX tangent basis expects +Y down!
                        na=np.asarray(nor_a,dtype='u1').copy();na[:,:,1]=255-na[:,:,1];nor_a=Image.fromarray(na,'RGBA')
                    orm_a=image(pbr.get('metallicRoughnessTexture'),(255,255,255,255),ATLAS_ORM_SIZE)
                    if is_prop and mat.get('occlusionTexture'):
                        oa=np.asarray(image(mat.get('occlusionTexture'),(255,255,255,255),ATLAS_ORM_SIZE),dtype='u1')
                        ma=np.asarray(orm_a,dtype='u1').copy();ma[:,:,0]=oa[:,:,0];orm_a=Image.fromarray(ma,'RGBA')
                    layer=add_atlas([col_a,nor_a,orm_a])
                elif maps:
                    layer=len(layers)
                    color=image(pbr.get('baseColorTexture'),(255,255,255,255))
                    normal=image(mat.get('normalTexture'),(128,128,255,255))
                    orm=image(pbr.get('metallicRoughnessTexture'),(255,255,255,255))
                    layers.append([color,normal,orm])
                elif canonical in ['service_panel','control_panel']:
                    layer=len(layers);layers.append(manufactured_sheet(canonical,size))
                elif canonical in ['ceramic','timber','stone','slatted_timber']:
                    layer=len(layers);layers.append(generated_surface(canonical,size))
                emission=mat.get('emissiveFactor',[0,0,0]);emit=max(emission)*mat.get('extensions',{}).get('KHR_materials_emissive_strength',{}).get('emissiveStrength',1)
                use_lm=0 if (semantic in (28,29) or is_prop) else lm_layer
                use_atlas=-1 if atlas_maps else 0
                entry={'name':canonical,'color':pbr.get('baseColorFactor',[1,1,1,1]),
                       'properties':[pbr.get('roughnessFactor',1),pbr.get('metallicFactor',1),emit,semantic],
                       'texture':[layer,mat.get('normalTexture',{}).get('scale',1),use_lm,use_atlas]}
                known[signature]=len(entries);entries.append(entry)
            local[name]=known[signature]
        mapping[asset['id']]=local
    # City grounds (paths, curbs, plazas/treads, masonry risers/skirts, crops): load verified 2K Poly Haven PBR
    # scans into CITYATL1 when present (texture.w = -1), preserving exact slot order; fall back to generated_surface if absent.
    ground_root=Path(ground_scans_dir) if ground_scans_dir else None
    ground_manifest_path=ground_root/'ground-manifest.json' if ground_root else None
    ground_manifest=json.loads(ground_manifest_path.read_text(encoding='utf8')) if (ground_manifest_path and ground_manifest_path.is_file()) else {}
    ground_manifest_scans=ground_manifest.get('scans') or {}
    ground_scans_report={}
    for spec in GROUND_MATERIALS:
        name,semantic,scan_id=spec['name'],spec['role'],spec['scan']
        scan_folder=ground_root/scan_id if ground_root else None
        if scan_folder and scan_folder.is_dir():
            tex_mix=float(spec['tex_mix'])
            skey=(str(ground_root.resolve()).lower(),scan_id)
            if skey not in scan_cache:
                scan_cache[skey]=add_atlas(load_scan_atlas(ground_root,scan_id,1.0))
            layer=scan_cache[skey]
            entries.append({'name':name,'color':[spec['tint'][0],spec['tint'][1],spec['tint'][2],tex_mix],'properties':[float(spec['rough']),0,0,semantic],
                            'texture':[layer,float(spec['normal_scale']),0,-1]})
            manifest_entry=ground_manifest_scans.get(scan_id) or {}
            manifest_maps=manifest_entry.get('maps') or {}
            ground_scans_report[name]={
                'role':semantic,'mode':'pbr_2k_scan','scan':scan_id,'scans_dir':str(ground_root),
                'atlas_layer':layer,'tex_mix':tex_mix,'normal_scale':float(spec['normal_scale']),
                'tint':list(spec['tint']),'rough':float(spec['rough']),
                'source':manifest_entry.get('source',f'https://polyhaven.com/a/{scan_id}'),
                'maps_sha256':{k:v['sha256'] for k,v in manifest_maps.items() if 'sha256' in v},
            }
        else:
            layer=len(layers);layers.append(generated_surface({'masonry':'stone','crop':'permeable'}.get(name,name),size))
            entries.append({'name':name,'color':list(spec['fallback_color']),'properties':[float(spec['fallback_rough']),0,0,semantic],
                            'texture':[layer,1,0,0]})
            ground_scans_report[name]={
                'role':semantic,'mode':'procedural_fallback','scan':scan_id,'scans_dir':str(ground_root) if ground_root else None,
                'texture_layer':layer,
            }
    # Class materials and their detail tiles follow the kit: existing material slots keep their numbers.
    details={}
    for owner,shell,colours,interiors,kits in shells:
        shell['texture'][2]=len(entries)
        for kind,colour in zip(surface_classes.CLASSES,colours):
            # A rule may override the kit of a class: the lunar spaceport's steel is matte, its cladding regolith.
            kit={**SHELL_KIT[kind],**kits.get(kind,{})};tile,mean=0,1.0
            if kit.get('detail'):
                if kit['detail'] not in details:
                    maps,tone=(shell_plaster if kit['detail']=='shell_plaster' else plank_timber)(size)
                    details[kit['detail']]=(len(layers),tone);layers.append(maps)
                tile,mean=details[kit['detail']]
            # The class keeps the draft's measured colour, bounded as an albedo; the detail tile only modulates it.
            bound=min(1,.80/max(max(colour),1e-6))
            entries.append({'name':owner+':'+kind,'color':[*(c*bound/mean for c in colour),1],
                            'properties':[kit['rough'],kit['metal'],1 if kit.get('paint') else 0,kit['role']],
                            'texture':[tile,1,DETAIL_TILE_M,kit['baked']]})
        # Baked rooms follow the classes: the shell names its first record and their count.
        if interiors:
            shell['color'][3]=len(entries);shell['properties'][2]=len(interiors)
            for item in interiors:
                layer=len(layers);layers.append(interior_layer(item,size))
                entries.append({'name':owner+':interior:'+item['name'],'color':[*item['origin'],item['depth']],
                                'properties':[*item['u'],INTERIOR_ROLE],'texture':[layer,*item['v']]})
    levels=size.bit_length()
    for channel in range(3):
        file=out/f'texture{channel}.bin'
        with file.open('wb') as f:
            f.write(struct.pack('<8s4I',b'CITYTEX1',size,len(layers),levels,channel))
            for layer in layers:
                current=layer[channel]
                for level in range(levels):
                    f.write(current.tobytes())
                    if level+1<levels:current=mip(current,channel==0)
    atlas_hashes=write_atlases(out,atlases)
    report={'materials':entries,'mapping':mapping,'layers':len(layers),'texture_size':size,'mips':levels,
            'props':[{'id':p['id'],'glb':p['_override_path']} for p in prop_assets],
            'doors':[{'id':d['id'],'glb':d['_override_path']} for d in door_assets],
            'atlases':{'layers':len(atlases),'colour_and_normal':ATLAS_SIZE,'metal_roughness':ATLAS_ORM_SIZE,'files':atlas_hashes},
            'ground_scans':ground_scans_report,
            'generated_surfaces':surfaces,
            'textures':{f'texture{k}.bin':hashlib.sha256((out/f'texture{k}.bin').read_bytes()).hexdigest() for k in range(3)}}
    (out/'materials.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--recipe',type=Path,required=True)
    p.add_argument('--sources',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--atlas-cache',type=Path,help='External cache of compressed mip chains')
    p.add_argument('--ground-scans',type=Path,default=DEFAULT_GROUND_SCANS_DIR,help='Directory of 2K Poly Haven ground PBR scans')
    p.add_argument('--overrides',type=Path);a=p.parse_args()
    prepare(json.loads(a.recipe.read_text(encoding='utf8')),a.sources,a.out,
            overrides=json.loads(a.overrides.read_text()) if a.overrides else None,atlas_cache=a.atlas_cache,
            ground_scans_dir=a.ground_scans)


if __name__=='__main__':main()
