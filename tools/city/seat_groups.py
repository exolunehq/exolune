"""Furnishing pass on the shared CITYLIB1 v5 cooker output, before layout.

Reuse existing seats and their three levels. Only the variable-length prop lists
change. The parent stays immutable, including its source, door and geometry hashes.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import shutil
import struct
import sys

sys.path.append("E:/ExoluneTools/city-python")
import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union

RECORD = struct.Struct("<I8f")
SOFA = "prop_custom_curved_sofa"
CHAIR = "prop_modern_arm_chair_01"
LOUNGE = "prop_mid_century_lounge_chair"
TABLES = {"prop_coffee_table_round_01", "prop_modern_coffee_table_01"}
PUBLIC = {"terminal", "station", "cable_station", "hangar"}
HOME = {"courtyard_habitat", "ribbon_habitat", "house"}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def rectangle(p, models):
    lo, hi = models[p[0]]["bounds_z_up"]
    c, s = math.cos(p[4])*p[5], math.sin(p[4])*p[5]
    return Polygon([(p[1]+u*c-v*s, p[2]+u*s+v*c)
                    for u, v in [(lo[0],lo[1]),(lo[0],hi[1]),(hi[0],hi[1]),(hi[0],lo[1])]])


def clear_double_lounges(rows, models, walk, stats):
    """Move a shared table out of the doorway between two parallel sofas.

    The group is located and oriented by the furniture, independently of the
    building type, prop order, floor and placement. Keep the table setting together.
    """
    def name(p):
        return models[p[0]]["id"]

    for table in [p for p in rows if name(p) in TABLES]:
        sofas = [p for p in rows if name(p)==SOFA and math.dist(p[1:4],table[1:4])<2.6]
        if len(sofas)!=2 or math.cos(sofas[0][4]-sofas[1][4])<.9:
            continue
        a, b = sofas
        width = math.dist(a[1:3], b[1:3])
        if width<3.8 or abs(a[3]-b[3])>.04:
            continue
        # The single lounge chair identifies the side with an end table.
        chairs = [p for p in rows if name(p)==LOUNGE and math.dist(p[1:4],table[1:4])<4.2]
        if len(chairs)!=1:
            continue
        chair = chairs[0]
        if math.dist(chair[1:3],b[1:3])<math.dist(chair[1:3],a[1:3]):
            a,b=b,a
        u = (np.array(a[1:3])-b[1:3])/width
        v = (np.array(a[1:3])+b[1:3])*.5-table[1:3]
        if not .85<np.linalg.norm(v)<1.50 or abs(v@u)>.1:
            continue
        v /= np.linalg.norm(v)
        plants = [p for p in rows if name(p).startswith("prop_potted_plant")
                  and math.dist(p[1:4],chair[1:4])<2.5 and abs(p[3]-a[3])<.08
                  and abs((np.array(p[1:3])-chair[1:3])@v)<.75]
        if len(plants)!=1:
            continue
        pot = plants[0]
        setting = [p for p in rows if .3<p[3]-table[3]<.52 and math.dist(p[1:3],table[1:3])<.65]
        def move(p,delta):
            return (p[0],p[1]+delta[0],p[2]+delta[1],*p[3:])
        moved = {p:move(p,u*(width*.5+.83)+v*.17) for p in [table,*setting]}
        moved[pot] = move(pot,-u*.64+v*.47)
        floor = unary_union([Polygon(t[:,:2]) for t in walk if max(abs(t[:,2]-a[3]))<.055]).buffer(.015)
        obstacles = [rectangle(q,models) for q in rows if q not in moved and q!=chair and abs(q[3]-a[3])<.16]
        for p in [table,pot]:
            area = rectangle(moved[p],models)
            if not floor.covers(area) or any(area.intersects(other) for other in obstacles):
                raise ValueError("Double lounge needs a clear supporting floor")
            obstacles.append(area)
        rows = [moved.get(p,p) for p in rows if p!=chair]
        stats["cleared_double_lounges"]+=1
    return rows


def arrange(model, models, rows, walk, stats):
    """Treat the old seat's oriented box as a strict reservation, never expand it."""
    ids = {m["id"]:i for i,m in enumerate(models)}
    kind = model["kind"]
    def name(p):
        return models[p[0]]["id"]
    sofas = [p for p in rows if name(p)==SOFA]
    if not sofas or not {CHAIR, LOUNGE} <= ids.keys():
        return rows
    rows = clear_double_lounges(rows, models, walk, stats)
    base = min(p[3] for p in sofas)
    tables = [p for p in rows if name(p) in TABLES]
    # The upper lounge stays a private room. Departure seats start on the concourse.
    def transit(z):
        return kind in PUBLIC and (kind!="terminal" or z < base+2.0)

    def supports(z):
        # Exclude sloping stair proxies. Test all four corners, not only the centre.
        floors = walk[(np.abs(walk[:,:,2]-z)<.055).all(axis=1)]
        return unary_union([Polygon(t[:,:2]) for t in floors]).buffer(.015)

    floor_cache = {}
    assigned = []
    serial = 0
    for p in rows:
        prop = name(p)
        if transit(p[3]) and (prop=="prop_tea_set_01" or
                (prop=="prop_book_set_01" and any(math.dist(q[1:3],p[1:3])<.7
                and .22<p[3]-q[3]<.65 for q in tables))):
            stats["cleared_table_items"]+=1
            continue
        if prop!=SOFA:
            if prop=="prop_custom_dining_chair":
                nearby = [t for t in rows if name(t)=="prop_custom_dining_table"
                          and abs(t[3]-p[3])<.08 and math.dist(t[1:3],p[1:3])<1.17]
                if len(nearby)==1:
                    t=nearby[0]
                    if (t[1]-p[1])*math.sin(p[4])-(t[2]-p[2])*math.cos(p[4])<-.55:
                        p=(*p[:4],math.remainder(p[4]+math.pi,2*math.pi),*p[5:])
                        stats["dining_chairs_turned"]+=1
            assigned.append(p)
            continue
        serial+=1
        nearby = [t for t in tables if abs(t[3]-p[3])<.10 and 1.0<math.dist(t[1:3],p[1:3])<2.35]
        angle = p[4]
        if len(nearby)==1:
            t = nearby[0]
            bearing = math.atan2(t[1]-p[1],p[2]-t[2])
            if math.cos(angle-bearing)<math.cos(math.radians(160)):
                # Half turn preserves the footprint and the clearance to all routes.
                angle = math.remainder(angle+math.pi,2*math.pi)
                stats["turned"]+=1
        seed = int(hashlib.sha256(f"{model['id']}:{serial}".encode()).hexdigest()[:8],16)
        waiting = transit(p[3])
        # Do not replace a home's only sofa or the private terminal lounge.
        domestic = kind in HOME and serial>1 and (serial+seed%2)%3==0
        if waiting or domestic or (kind=="civic" and p[3]<base+1.5):
            if p[3] not in floor_cache:
                floor_cache[p[3]]=supports(p[3])
            floor=floor_cache[p[3]]
            reserve=rectangle(p,models).buffer(.003)
            obstacles=[rectangle(q,models) for q in rows if q!=p and
                       abs(q[3]-p[3])<.18 and math.dist(q[1:3],p[1:3])<4]
            groups=[]
            if waiting and kind!="hangar":
                # One clear end for luggage. Keep the centre line parallel to the gate.
                groups.append((CHAIR,[-1.16,-.16,.84],0.0))
            groups.extend([(LOUNGE if domestic and seed%2 else CHAIR,[-.76,.76],.11),
                           (CHAIR,[-.57,.57],.06)])
            for chair, offsets, turn in groups:
                group=[]
                for x in offsets:
                    dx=x*p[5]
                    row=(ids[chair],p[1]+dx*math.cos(angle),p[2]+dx*math.sin(angle),
                         p[3],angle-math.copysign(turn,x),*p[5:])
                    area=rectangle(row,models)
                    if not reserve.covers(area) or not floor.covers(area):
                        break
                    if any(area.intersects(other) for other in obstacles):
                        break
                    group.append(row)
                if len(group)==len(offsets):
                    assigned.extend(group)
                    stats["waiting_rows" if waiting else "conversation_pairs"]+=1
                    stats["new_seats"]+=len(group)
                    break
            else:
                stats["unmodified_groups"]+=1
                assigned.append((*p[:4],angle,*p[5:]))
            continue
        assigned.append((*p[:4],angle,*p[5:]))
    return assigned


def stage(source, dest):
    if source.resolve()==dest.resolve():
        raise ValueError("Keep the parent bank immutable")
    parent=source/"library.bin"
    library=json.loads((source/"library.json").read_text(encoding="utf-8"))
    models=library["models"]
    if digest(parent)!=library["library_sha256"] or "seating" in library:
        raise ValueError("Expected the unmodified common cooker output")
    dest.mkdir(parents=True,exist_ok=True)
    stats={}
    target=dest/"library.tmp"
    with parent.open("rb") as f, target.open("wb") as out:
        def copy(n):
            data=f.read(n)
            if len(data)!=n:
                raise ValueError("Truncated library")
            out.write(data)
            return data
        header=struct.unpack("<8s5I",copy(28))
        if header[:3]!=(b"CITYLIB1",5,len(models)):
            raise ValueError("Wrong cooker format")
        for model in models:
            if copy(64).split(b"\0")[0].decode()!=model["id"]:
                raise ValueError("Model dictionary mismatch")
            levels=struct.unpack("<6fI",copy(28))[-1]
            copy(16*levels)
            nw,nb=struct.unpack("<2I",copy(8))
            walk=np.frombuffer(copy(nw*36),dtype="<f4").reshape(-1,3,3)
            copy(nb*36)
            n=struct.unpack("<I",f.read(4))[0]
            rows=[RECORD.unpack(f.read(RECORD.size)) for _ in range(n)]
            data=Counter()
            new=arrange(model,models,rows,walk,data)
            if data:
                stats[model["id"]]=dict(data)
            model["prop_instances"]=len(new)
            out.write(struct.pack("<I",len(new)))
            for row in new:
                out.write(RECORD.pack(*row))
        # Unchanged materials, vertices and every index of every LOD.
        shutil.copyfileobj(f,out,4*1024*1024)
    library["seating"]={"parent_sha256":library["library_sha256"],
                        "pass_sha256":digest(Path(__file__)), "changes":stats}
    library["library_sha256"]=digest(target)
    target.replace(dest/"library.bin")
    (dest/"library.json").write_text(json.dumps(library,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(stats,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("dest",type=Path)
    args=parser.parse_args()
    stage(args.source,args.dest)
