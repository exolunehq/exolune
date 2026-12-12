"""Furnished city functional review. Same camera positions for DX12 and the interactive route."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import numpy as np
from PIL import Image
from house_site import Site
from review_native import geographical, ROOT, sha


def sun(site, vec, height):
    lat,lon=map(math.radians,site.anchor)
    up=np.array([math.cos(lat)*math.cos(lon),math.sin(lat),math.cos(lat)*math.sin(lon)])
    east=np.array([-math.sin(lon),0.,math.cos(lon)])
    north=np.cross(east,up)
    e,n=site.axes@np.array(vec)/np.linalg.norm(vec)
    a=math.radians(height)
    d=up*math.sin(a)+(east*e+north*n)*math.cos(a)
    return math.degrees(math.asin(d[1])),math.degrees(math.atan2(d[2],d[0]))


def poses(site,hill):
    # Height here is an eye position relative to the fitted entrance datum.
    # A test row gets absolute altitude. A capture gets ground-relative height.
    result=[]
    def add(name,label,pos,aim,h=34,walk=False,s=site,az=(-.62,-.80)):
        p=s.world(pos)
        x,y,z=s.world(aim)-p
        la,lo=geographical(*s.anchor,*p[:2])
        pitch=math.degrees(math.atan2(-z,math.hypot(x,y)))
        yaw=math.degrees(math.atan2(x,y))
        a,b=sun(s,az,h)
        above=float(pos[2]-s.ground(*pos[:2]))
        result.append((name,label,above,p[2],la,lo,pitch,yaw,a,b,walk))
    add('01_jardin','Jardin et façade',(-4.9,-14.5,3.28),(.18,-.78,3.28),29)
    add('02_soir','Façade au crépuscule',(-4.9,-14.5,3.28),(.18,-.78,3.28),.3)
    add('03_terrasse','À pied · terrasse et baie ouverte',(-2.33,-3.05,2.28),(-2.65,.53,1.55),walk=True)
    add('04_sejour','À pied · séjour et escalier',(-6.39,-.07,2.28),(-1.85,2.0,1.64),walk=True)
    add('05_chambre','À pied · chambre et brise-soleil',(.90,-1.45,5.615),(3.62,-.64,4.76),walk=True)
    add('06_bassin','Jardin · déversoir et bassin',(-8.68,-9.6,1.19),(-5.95,-5.47,.85))
    add('07_porche','Porche et vélo',(1.26,-7.55,1.69),(3.94,-1.82,1.68))
    add('08_salon','Salon · méridienne et table basse',(-.49,-.25,1.65),(-2.76,1.12,1.13))
    add('09_salon_soir','Séjour au crépuscule',(-6.39,-.07,2.00),(-1.85,2.0,1.62),2.)
    add('10_toiture','Toiture photovoltaïque',(-7.42,-16.42,12.76),(.4,-.14,3.62))
    add('11_coteau','Seconde maison sur le coteau',(10.1,-15.40,3.48),(.34,-.52,2.85),s=hill,az=(.65,-.87))
    add('12_quartier','Habitat collectif et jardins',(-51.,-64.,23.4),(0.,0.,3.2))
    add('13_arriere','Arrière',(-5.2,15.2,3.18),(-.52,.46,3.11),az=(-.47,.98))
    add('14_palier','Palier et lecture',(2.28,.15,5.16),(5.16,-2.62,4.88))
    add('15_escalier','Escalier',(-.40,.26,2.13),(.96,2.47,2.29))
    add('16_chambre_soir','Chambre au crépuscule',(.87,-1.59,5.18),(3.66,-.42,4.67),2.)
    add('17_table','Table et couverts',(-3.59,-.60,1.96),(-5.2,1.47,1.41))
    add('18_allee','Accès sous la voûte',(4.42,-10.,1.68),(2.21,-.55,1.32),7.)
    add('19_rive_basse','Rive du panneau bas',(-6.48,-4.13,5.85),(-4.89,-.64,4.09),26.)
    add('20_rive_haute','Bordure du dôme haut',(.96,-7.86,9.45),(3.71,-3.14,7.31),26.)
    add('21_brise_soleil','Cadre et brise-soleil',(4.88,-8.19,5.51),(4.44,-3.15,5.18),24.)
    add('22_jonction','Jonction des coques',(-3.56,-6.61,5.18),(-.49,-2.33,3.94),12.)
    add('23_baie','Baie de la cuisine',(-2.87,11.44,2.18),(-1.85,6.42,1.98),31.,az=(.56,.90))
    add('24_appui','Retour de menuiserie',(-5.43,9.17,1.34),(-2.98,6.46,1.79),16.,az=(-.89,.51))
    add('25_contrejour','Coque au crépuscule',(-2.87,11.44,2.18),(-1.85,6.42,1.98),.3,az=(.56,.90))
    add('26_voute','Courbe du porche',(2.73,-7.12,1.64),(5.15,-3.96,1.62),.8)
    add('27_pli','Creux sous la toiture',(-3.56,-6.61,5.18),(-.49,-2.33,3.94),.3)
    add('28_retour','Retour de la baie haute',(11.81,5.90,5.33),(5.52,-.96,4.90),27.,az=(.9,.43))
    add('29_amont','Façade arrière en lumière rasante',(6.28,14.65,5.12),(.45,2.96,3.3),12.,az=(.98,.25))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bank',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--only',default='')
    parser.add_argument('--size',default='1920 1080')
    parser.add_argument('--route',type=Path)
    parser.add_argument('--clear-sky',action='store_true')
    parser.add_argument('--details',action='store_true',help='Use the roof and joinery close-ups on F6–F10')
    parser.add_argument('--envelope',action='store_true',help='Inspect exterior shade and window returns on both elevations')
    parser.add_argument('--garden',type=int,default=10)
    parser.add_argument('--hill',type=int,default=4)
    args=parser.parse_args()
    bank=args.bank.resolve()
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    exe=ROOT/'x64/Release/MyPlanetEngine.exe'
    lines=[]
    route={}
    keys=[1,2,3,4,5,19,7,21,22,10,11,12] if args.details else range(1,13)
    if args.envelope:
        keys=[1,2,3,13,23,24,7,28,27,10,11,12]
    names=[]
    selected=poses(Site(bank,args.garden),Site(bank,args.hill))
    for k,(name,label,h,z,la,lo,pitch,yaw,sla,slo,walk) in enumerate(selected,1):
        if k>22 and not args.envelope:
            break
        p=f'{la:.10f} {lo:.10f} {pitch:.3f} {yaw:.3f}'
        light=f'{sla:.6f} {slo:.6f}'
        if k in keys:
            route[k]=f'{label} | {z:.4f} {p}'+(' marche' if walk else '')+f' | {light}'
        if args.only and str(k) not in args.only.split(','):
            continue
        if h<=.15:
            raise ValueError(f'Underground camera at {name}')
        names.append(name)
        lines.append(f'{out/name}.bmp natural {h:.5f} {p} 2 0 {light}')
    jobs=out/'views.txt'
    jobs.write_text('\n'.join(lines)+'\n',encoding='utf8')
    route_text='\n'.join(route[k] for k in keys)+'\n'
    (out/'route.txt').write_text(route_text,encoding='utf8')
    env={k:v for k,v in os.environ.items() if not k.startswith('MYPLANETENGINE_')}
    env.update(MYPLANETENGINE_BATCH=str(jobs),MYPLANETENGINE_CITY_ASSETS=str(bank),
        MYPLANETENGINE_RESOLUTION=args.size,MYPLANETENGINE_FULLSCREEN='0',MYPLANETENGINE_VSYNC='0',
        MYPLANETENGINE_SCANS=str(ROOT.parent/'scans'),MYPLANETENGINE_TIME='0 0',MYPLANETENGINE_TAA='1',
        MYPLANETENGINE_FOLIAGE_WARMUP='64',MYPLANETENGINE_FOLIAGE_SAMPLES='1')
    if args.clear_sky:
        env['MYPLANETENGINE_NO_CLOUDS']='1'
    def digest(path):
        with path.open('rb') as f:
            return hashlib.file_digest(f,'sha256').hexdigest()
    files={f.name:digest(f) for f in bank.glob('*.bin')}
    protocol=dict(executable=sha(exe),shaders={p.name:sha(p) for p in exe.parent.glob('*.cso')},
                  bank=str(bank),files=files,runner=sha(__file__),site=sha(Path(__file__).with_name('house_site.py')),
                  clouds=not args.clear_sky,route=sha(out/'route.txt'),jobs=sha(jobs))
    print('Functional views',names,flush=True)
    with (out/'engine.log').open('w') as log:
        subprocess.run([str(exe)],cwd=exe.parent,env=env,stdout=log,stderr=subprocess.STDOUT,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0,timeout=600,check=True)
    captures=[]
    for name in names:
        bmp=out/(name+'.bmp')
        png=bmp.with_suffix('.png')
        im=Image.open(bmp).convert('RGB')
        stats=json.loads(bmp.with_suffix('.bmp.city.json').read_text())
        if not stats['visible_representations'] or np.asarray(im).std()<1:
            raise ValueError(f'Missing view {name}')
        im.save(png)
        captures.append(dict(name=name,sha256=sha(png),city=stats))
        print('Saved',png,flush=True)
    if files!={f.name:digest(f) for f in bank.glob('*.bin')}:
        raise ValueError('Bank changed during capture')
    (out/'functional.json').write_text(json.dumps(dict(functional_only=True,art_accepted=False,
        performance_accepted=False,protocol=protocol,captures=captures),indent=2)+'\n')
    if args.route:
        args.route.write_text(route_text,encoding='utf8')


if __name__=='__main__':
    main()
