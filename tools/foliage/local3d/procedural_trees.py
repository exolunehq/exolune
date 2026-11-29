"""Seeded, Y-up woody masters for the planetary rendering review.

Run with offline Python or Blender in background mode. Each fork grows from
an open face of its parent. The two primitive streams use the same attachment
contract as the locally reconstructed plants.
"""
import argparse
from dataclasses import dataclass
import hashlib
import io
import json
import math
from pathlib import Path
import site
import sys

import numpy as np

try:
    from PIL import Image, ImageDraw
except ImportError:  # Blender 5.2 shares its Python ABI with the offline cooker.
    sys.path.append(site.getusersitepackages())
    from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit import check
from variations import write_glb


@dataclass(frozen=True)
class Species:
    habit: str
    height: float
    radius: float
    bark: tuple
    foliage: tuple
    seed: int


SPECIES = {
    "boreal_spruce": Species("spruce", 15, .028, (87, 71, 62), (52, 91, 66), 34613),
    "boreal_scots_pine": Species("pine", 16, .029, (143, 95, 61), (75, 107, 78), 28933),
    "dead_conifer_snag": Species("snag", 9, .042, (153, 143, 123), (154, 153, 119), 82529),
    "temperate_birch": Species("birch", 12, .022, (196, 193, 175), (103, 147, 67), 41047),
    "savanna_acacia": Species("acacia", 8, .039, (92, 76, 63), (97, 117, 65), 7211),
    "tropical_palm": Species("palm", 12, .023, (133, 114, 87), (57, 114, 70), 60343),
    "tropical_tree_fern": Species("fern", 3.4, .036, (78, 65, 51), (72, 127, 65), 63907),
}
UP = np.array([0., 1., 0.])
TAU = 2 * math.pi


def unit(v):
    return v / max(np.linalg.norm(v), 1e-9)


class Wood:
    """A continuous surface with UV seams introduced only on export."""

    def __init__(self):
        self.points = []
        self.faces = []

    def vertex(self, position):
        self.points.append(position)
        return len(self.points) - 1

    def polygon(self, ids, uv):
        self.faces.append((ids, uv))
        return len(self.faces) - 1

    def join(self, a, b, bottom, top):
        sides = len(b)
        quads = []
        for i in range(sides):
            j = (i + 1) % sides
            u, u1 = i / sides, (i + 1) / sides
            quads.append(self.polygon([a[i], a[j], b[j], b[i]],
                                      [(u, bottom), (u1, bottom), (u1, top), (u, top)]))
        return quads

    def cap(self, ring, reverse=False):
        ids = list(reversed(ring)) if reverse else ring
        centre = self.vertex(np.mean([self.points[i] for i in ids], axis=0))
        uv = [(.5 + .45 * math.cos(i * TAU / len(ids)),
               .5 + .45 * math.sin(i * TAU / len(ids))) for i in range(len(ids))]
        for i in range(len(ids)):
            j = (i+1)%len(ids)
            self.polygon([centre, ids[i], ids[j]], [(.5,.5),uv[i],uv[j]])

    def trunk(self, species, rng):
        habit = species.habit
        height = {"spruce": .97, "pine": .94, "birch": .96, "acacia": .64,
                  "palm": .82, "fern": .75, "snag": 1.0}[habit]
        # The short fern has a fibrous column and a single crown. It needs
        # fewer stem sections than a forest tree carrying several tiers.
        levels = np.r_[0, .015, .043, .085, .13,
                       np.linspace(.17, height, 9 if habit == "fern" else 20)]
        heading = rng.uniform(0, TAU)
        radial = np.array([math.cos(heading), 0, math.sin(heading)])
        across = np.cross(UP, radial)
        lean = {"palm": .065, "acacia": .04, "pine": .024, "birch": .022}.get(habit, .012)
        sectors = 12 if habit == "fern" else 24
        rings, centers, quads = [], [], []
        for row, y in enumerate(levels):
            t = y / height
            centre = UP * y + radial * lean * t**1.4 + across * (.45 * lean * math.sin(4 * t) * t)
            centers.append(centre)
            ring = []
            for i in range(sectors):
                angle = TAU * i / sectors
                direction = np.array([math.cos(angle), 0., -math.sin(angle)])
                root = max(0, math.cos(6 * angle + .23 * math.sin(2 * angle)))**3
                lobe = 1.3 if habit == "spruce" else 2.1
                flare = math.exp(-y / .032) * (1 + lobe * root)
                taper = max(.08, 1 - .91 * t)
                if habit in ("palm", "fern"):
                    taper = .91 - .16 * t + .2 * t**6
                if habit == "snag":
                    taper = 1 - .63 * t
                radius = species.radius * (taper + flare) * (1 + .085 * math.cos(5 * angle + 3 * t))
                splinter = .035 * math.sin(i * 2.2) if habit == "snag" and row == len(levels)-1 else 0
                ring.append(self.vertex(centre + direction * radius + UP * splinter))
            if row:
                quads.append(self.join(rings[-1], ring, levels[row-1] * 4, y * 4))
            rings.append(ring)
        self.cap(rings[0], reverse=True)
        self.cap(rings[-1])
        return levels, quads

    def socket(self, face):
        ids, _ = self.faces[face]
        self.faces[face] = None
        return ids, np.mean([self.points[i] for i in ids], axis=0)

    def branch(self, face, path, radius, steps=(.13, .35, .59, .80, 1.0), sides=8):
        boundary, origin = self.socket(face)
        previous = boundary
        sections = []
        perimeter = np.array([self.points[i] for i in boundary])
        edge = unit(perimeter[1]-perimeter[0])
        vertical = unit(perimeter[3]-perimeter[0])
        side = unit(-edge-vertical)
        for k, t in enumerate(steps):
            axis = unit(path(min(t+.01, 1)) - path(max(t-.01, 0)))
            side = unit(side - axis * np.dot(axis, side))
            other = np.cross(axis, side)
            centre = origin + path(t)
            ring = [self.vertex(centre + radius * (1 - .91 * t) *
                                (math.cos(i*TAU/sides)*side + math.sin(i*TAU/sides)*other)) for i in range(sides)]
            if k == 0 and sides == len(boundary):
                sections.append(self.join(previous, ring, 0., t))
            elif k == 0:
                # Subdivide the first loop without splitting a trunk edge.
                for i in range(4):
                    j = (i + 1) % 4
                    u, m, u1 = i/4, (i+.5)/4, (i+1)/4
                    left, mid, right = ring[2*i], ring[(2*i+1)%8], ring[(2*i+2)%8]
                    self.polygon([boundary[i], boundary[j], mid], [(u,0),(u1,0),(m,t)])
                    self.polygon([boundary[i], mid, left], [(u,0),(m,t),(u,t)])
                    self.polygon([boundary[j], right, mid], [(u1,0),(u1,t),(m,t)])
            else:
                sections.append(self.join(previous, ring, (k-1)/(len(steps)-1), k/(len(steps)-1)))
            previous = ring
        self.cap(previous)
        return origin, sections

    def primitive(self):
        pos = np.array(self.points)
        normals = np.zeros_like(pos)
        triangles = []
        for face in self.faces:
            if face is None:
                continue
            ids, uv = face
            for i in range(1, len(ids)-1):
                corners = (0, i, i+1)
                ix = [ids[c] for c in corners]
                normal = np.cross(pos[ix[1]]-pos[ix[0]], pos[ix[2]]-pos[ix[0]])
                normals[ix] += normal
                triangles.append([(ids[c], *uv[c]) for c in corners])
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
        mapping = {}
        indices = []
        for tri in triangles:
            for key in tri:
                indices.append(mapping.setdefault(key, len(mapping)))
        ids = [key[0] for key in mapping]
        return {"POSITION": pos[ids], "NORMAL": normals[ids],
                "TEXCOORD_0": np.array([key[1:] for key in mapping])}, indices


class Leaves:
    def __init__(self):
        self.rows = []
        self.indices = []

    def ribbon(self, pivot, tip, mid, side, width, shoot, phase, shade):
        # Full-width root and tip UV rows preserve the padded silhouette in
        # coarse LODs. The atlas shapes each lamina from stalk to apex.
        side = unit(side)
        tangent = unit(tip-pivot)
        normal = unit(np.cross(side, tangent))
        if normal[1] < 0:
            side, normal = -side, -normal
        first = len(self.rows)
        for t, p, w in [(0., pivot, .50), (.5, mid, 1.), (1., tip, .58)]:
            for sign in (-1, 1):
                point = p + sign * w * width * side
                n = unit(normal + .17 * sign * side - .24 * (t-.5) * tangent)
                self.rows.append([*point, *n, (sign+1)*.5, 1-t, *shoot, .35+.58*t,
                                  *pivot, t, phase, .86*shade, shade, .86*shade, 1.])
        self.indices.extend(first+i for i in (0,1,3,0,3,2,2,3,5,2,5,4))

    def primitive(self):
        a = np.array(self.rows)
        return {"POSITION": a[:, :3], "NORMAL": a[:, 3:6], "TEXCOORD_0": a[:, 6:8],
                "_WIND_PIVOT": a[:, 8:11], "_WIND_WEIGHT": a[:, 11],
                "_LEAF_PIVOT": a[:, 12:15], "_LEAF_WEIGHT": a[:, 15],
                "_WIND_PHASE": a[:, 16], "COLOR_0": a[:, 17:21]}, self.indices


def boughs(habit, rng):
    if habit == "spruce":
        for tier in range(8):
            n = 6 if tier < 5 else 5
            for j in range(n):
                crown = tier/7
                y = .34 + .584*crown + rng.uniform(-.032,.032)*(1-.65*crown)
                reach = (.31*(1-crown)**.83 + .022)*rng.uniform(.83,1.12)
                rise = -.095*(1-crown)**.8 + .034*crown + rng.uniform(-.018,.022)
                yield (y, TAU*j/n + tier*2.39 + rng.uniform(-.17,.17), reach,
                       rise, rng.uniform(.024,.049)*(1-.65*crown), .010*(1-.6*crown))
    elif habit in ("palm", "fern"):
        n = 17 if habit == "palm" else 11
        for j in range(n):
            outer = (j+.5)/n
            yield ((.777 if habit=="palm" else .704) + .035*(1-outer), j*2.40,
                   (.17 + .28*outer) * (1 if habit=="palm" else 1.43),
                   .115-.27*outer, .14, .011)
    else:
        count = {"pine": 18, "birch": 19, "acacia": 8, "snag": 14}[habit]
        for j in range(count):
            t = (j+.5)/count
            if habit == "birch":
                y, reach, rise, bow, radius = .35+.52*t, .29*(1-.62*t), .19*(1-.5*t), .052, .010
            elif habit == "acacia":
                y, reach, rise, bow, radius = .32+.28*t, .46-.11*t, .52-.21*t, .068, .028
            elif habit == "pine":
                y, reach, rise, bow, radius = .47+.36*t, .30*(1-.38*t), .12-.015*t, -.030, .018
            else:
                y, reach, rise, bow, radius = .28+.64*t, rng.uniform(.10,.25), rng.uniform(-.10,.042), .015, .017
            yield y, j*2.40+.19*rng.uniform(-1.,1.), reach*rng.uniform(.88,1.13), rise, bow, radius


def populate(leaves, habit, rng, shoot, path, forward, phase):
    lateral = unit(np.cross(UP, forward))
    pinnae = habit in ("palm", "fern")
    count = 54 if pinnae else 48 if habit in ("spruce", "pine", "snag") else 54
    for j in range(count):
        t = (j // 2 + .55) / (count/2)
        t = .12 + .86*t if pinnae else .29 + .68*t
        sign = -1 if j % 2 else 1
        pivot = shoot + path(t)
        spread = math.sin(math.pi*t)**.64
        size = {"palm": .12, "fern": .15, "spruce": .105, "pine": .095,
                "birch": .085, "acacia": .102, "snag": .016}[habit]
        if habit == "spruce":
            # Hanging secondary sprays overlap the next year's boughs low in
            # the crown and shorten around the young leader.
            size = .020 + .235*max(0,1-pivot[1])**.85
        reach = size * (.40 + .77*spread) * rng.uniform(.85, 1.13)
        sweep = lateral * sign + forward * rng.uniform(.32, .75)
        drop = {"birch": -.98, "spruce": -.42, "pine": .35, "snag": -.74,
                "palm": -.65, "fern": -.20, "acacia": .1}[habit]
        if habit == "spruce":
            drop = -1.44 + .80*pivot[1] + rng.uniform(-.35,.16)
        direction = unit(sweep + UP * (drop + rng.uniform(-.24,.24)))
        tip = pivot + reach*direction
        arch = .16 if pinnae or habit == "spruce" else .07
        mid = (pivot + tip)*.5 + UP*reach*arch
        halfwidth = {"palm": .05, "fern": .19, "spruce": .31, "pine": .37,
                     "birch": .37, "acacia": .36, "snag": .26}[habit]
        side = unit(np.cross(UP, direction) + UP*rng.uniform(-.50,.50))
        # Three fan sections have distinct wind origins and supply the native
        # cooker with spatially compact groups for coverage-preserving LODs.
        group = min(2, int(3*j/count))
        wind_origin = shoot + path(group*.26)
        leaves.ribbon(pivot, tip, mid, side, reach*halfwidth, wind_origin,
                      phase+group/1024, rng.uniform(.80, 1))


def plant(species):
    rng = np.random.default_rng(species.seed)
    wood, leaves = Wood(), Leaves()
    levels, trunk = wood.trunk(species, rng)
    for number, (y, angle, reach, rise, bow, radius) in enumerate(boughs(species.habit, rng)):
        row = min(len(trunk)-1, int(np.searchsorted(levels, y)-1))
        sectors = len(trunk[row])
        sector = int(round(-angle * sectors/TAU-.5))%sectors
        while wood.faces[trunk[row][sector]] is None:
            sector = (sector+1)%sectors
        angle = -(sector+.5) * TAU/sectors
        forward = np.array([math.cos(angle), 0., math.sin(angle)])
        lateral = np.cross(UP,forward)
        turn = rng.uniform(-.19, .19)*reach
        def path(t):
            lift = rise*t*t*(3-2*t) + bow*math.sin(math.pi*t)**2
            return forward*(reach*t) + UP*lift + lateral*(turn*t*t)
        steps = (.14,.51,.80,1.) if species.habit == "fern" else (.13,.35,.59,.80,1.)
        shoot, sections = wood.branch(trunk[row][sector], path, radius, steps,
                                      sides=4 if species.habit == "fern" else 8)
        phase = (number+1)/127
        populate(leaves, species.habit, rng, shoot, path, forward, phase)
        if species.habit in ("birch", "acacia", "pine"):
            for j, sign in enumerate((-1,1)):
                start = (.47, .70)[j]
                fork_dir = unit(forward*.52 + sign*lateral*.83)
                section = sections[(1, 2)[j]]
                target = shoot + path(start) + fork_dir
                def facing(face):
                    return np.linalg.norm(np.mean([wood.points[v] for v in wood.faces[face][0]], axis=0)-target)
                face = min(section, key=facing)
                def fork(t):
                    return (fork_dir * reach*.47*t + UP * (.040*t + (.025 if species.habit!="birch" else -.031)*t*t))
                root, _ = wood.branch(face, fork, radius*.43)
                populate(leaves, species.habit, rng, root, fork, fork_dir, (60+2*number+j)/127)
    parts = [wood.primitive(), leaves.primitive()]
    points = np.vstack([attrs["POSITION"] for attrs,_ in parts])
    scale = species.height / np.ptp(points[:,1])
    floor = points[:,1].min()
    for attrs,_ in parts:
        for name in ("POSITION","_WIND_PIVOT","_LEAF_PIVOT"):
            if name in attrs:
                attrs[name] = (attrs[name] - floor * UP) * scale
    for attrs, indices in parts:
        triangles = np.asarray(indices).reshape(-1,3)
        points = attrs["POSITION"][triangles]
        uv = attrs["TEXCOORD_0"][triangles]
        u, v = uv[:,1]-uv[:,0], uv[:,2]-uv[:,0]
        a, b = points[:,1]-points[:,0], points[:,2]-points[:,0]
        det = u[:,0]*v[:,1] - v[:,0]*u[:,1]
        inv = np.divide(1., det, out=np.zeros_like(det), where=np.abs(det)>1e-12)
        tangent = (a*v[:,1:2]-b*u[:,1:2])*inv[:,None]
        bitangent = (b*u[:,:1]-a*v[:,:1])*inv[:,None]
        normals = attrs["NORMAL"]
        t_acc, b_acc = np.zeros_like(normals), np.zeros_like(normals)
        for col in triangles.T:
            np.add.at(t_acc, col, tangent)
            np.add.at(b_acc, col, bitangent)
        t_acc -= normals*np.sum(normals*t_acc, axis=1, keepdims=True)
        weak = np.linalg.norm(t_acc, axis=1)<1e-9
        axis = np.tile([1.,0,0], (weak.sum(),1))
        axis[np.abs(normals[weak,0])>.85] = [0,0,1]
        t_acc[weak] = np.cross(axis,normals[weak])
        t_acc /= np.maximum(np.linalg.norm(t_acc, axis=1, keepdims=True),1e-9)
        hand = np.where(np.sum(np.cross(normals,t_acc)*b_acc, axis=1)<0,-1,1)
        attrs["TANGENT"] = np.column_stack((t_acc, hand))
    return parts


def bark_maps(species):
    size = 512
    y,x = np.mgrid[:size,:size]*(TAU/size)
    phase = species.seed % 31
    rng = np.random.default_rng(species.seed)
    # Periodic coordinates keep the bark continuous across cylindrical charts.
    ridge = .5+.5*np.sin(13*x + 1.3*np.sin(2*y + .8*np.sin(3*x)+phase))
    crack = ridge**5
    fleck = np.sin(41*x+3*np.sin(5*y))*np.cos(9*y-.5*np.sin(2*x))
    bands = .5+.5*np.cos(15*y+1.5*np.sin(2*x)+.5*np.cos(5*x))
    if species.habit == "birch":
        relief = -.28*bands**14 * (.5+.5*np.sin(6*x+.4*np.sin(y)))**2 + .03*fleck
    elif species.habit in ("palm","fern"):
        relief = -.22*bands**6 + .065*fleck - .08*crack
    else:
        relief = .20*(ridge-.5) - .23*crack + .075*fleck + .06*np.sin(23*x+5*y)*np.cos(11*y)
    grain = rng.normal(0,.022,(size,size))
    albedo = np.array(species.bark)[None,None,:]*(1+relief+grain)[:,:,None]
    if species.habit == "pine":
        albedo[:,:,0] += 10 * bands
    dx = (np.roll(relief,-1,1)-np.roll(relief,1,1))*1.8
    dy = (np.roll(relief,-1,0)-np.roll(relief,1,0))*1.8
    n = np.stack((-dx,-dy,np.ones_like(dx)),axis=2)
    n /= np.linalg.norm(n,axis=2,keepdims=True)
    rough = np.stack((np.full_like(relief,255),np.clip(206-65*relief,125,248),
                      np.zeros_like(relief)),axis=2)
    return [Image.fromarray(np.uint8(np.clip(layer,0,255))) for layer in (albedo,(n*.5+.5)*255,rough)]


def leaf_map(species):
    size = 512
    habit = species.habit
    colour = np.array(species.foliage)
    image = Image.new("RGBA",(size,size), (*species.foliage,0))
    draw = ImageDraw.Draw(image)
    rng = np.random.default_rng(species.seed+7)
    def px(p):
        return tuple(round(float(v)*size) for v in p)
    def tint(gain):
        return (*np.uint8(np.clip(colour*gain,0,255)).tolist(),255)
    def blade(a,b,width,shade):
        a,b = np.array(a),np.array(b)
        d = b-a
        side = unit(np.array([-d[1],d[0]]))*width
        polygon = [a, a+d*.25-side*.75, a+d*.58-side, b, a+d*.54+side*.9, a+d*.20+side*.68]
        draw.polygon([px(p) for p in polygon], fill=tint(shade))
        draw.line([px(a),px(a+d*.68)],fill=tint(shade*1.12),width=1)
    def stalk(t):
        return np.array([.5+.045*math.sin(t*3.2),.956-.911*t])
    points = [px(stalk(t)) for t in np.linspace(0,1,32)]
    draw.line(points, fill=tint(.78), width=5, joint="curve")
    if habit == "palm":
        # This card is a single folded pinna on the much larger arching rachis.
        blade(stalk(0),stalk(1),.32,1.00)
        draw.line(points,fill=tint(1.13),width=3)
    else:
        n = {"spruce": 37, "pine": 23, "birch": 6, "acacia": 19, "snag": 10, "fern": 26}[habit]
        for j in range(n):
            frac = (j+.5)/n
            for sign in (-1,1):
                t = frac + sign*.13/n
                a = stalk(t)
                span = (.10+.28*math.sin(math.pi*t)**.7)*rng.uniform(.88,1.10)
                tip = a + [sign*span, -min(a[1]-.015, (.03+.07*(1-t)))]
                width = {"spruce": .011, "pine": .013, "birch": .060, "acacia": .018,
                         "snag": .024, "fern": .020}[habit]
                blade(a, tip, width, rng.uniform(.83,1.18))
                if habit in ("fern","snag"):
                    # Side lobes give the fern a divided pinna and the lichen a branched thallus.
                    for u in (.35,.54,.70):
                        c = a+(tip-a)*u
                        for sway in (-1,1):
                            blade(c,c+np.array([sign*.048,sway*.029]), .008, rng.uniform(.86,1.1))
        blade(stalk(.86),stalk(1),.022,1.13)
    return image


def save_plant(out, name, species):
    doc = {"asset":{"version":"2.0","generator":"Exolune seeded woody plants"},
           "scene":0, "scenes":[{"nodes":[0,1]}], "nodes":[], "meshes":[], "materials":[],
           "accessors":[], "bufferViews":[], "textures":[], "images":[]}
    binary = bytearray()
    def view(data, target=None):
        binary.extend(b'\0'*((-len(binary))%4))
        entry = {"buffer":0,"byteOffset":len(binary),"byteLength":len(data)}
        if target:
            entry["target"] = target
        doc["bufferViews"].append(entry)
        binary.extend(data)
        return len(doc["bufferViews"])-1
    def attribute(values, index=False):
        values = np.asarray(values,dtype="<u4" if index else "<f4")
        width = values.shape[1] if values.ndim==2 else 1
        entry = {"bufferView":view(values.tobytes(),34963 if index else 34962),
                 "componentType":5125 if index else 5126,"count":len(values),
                 "type":("SCALAR","VEC2","VEC3","VEC4")[width-1],
                 "min":np.atleast_1d(values.min(0)).tolist(),"max":np.atleast_1d(values.max(0)).tolist()}
        doc["accessors"].append(entry)
        return len(doc["accessors"])-1
    for i,(attrs,indices) in enumerate(plant(species)):
        label = ("wood","foliage")[i]
        doc["meshes"].append({"name":label,"primitives":[{
            "attributes":{k:attribute(v) for k,v in attrs.items()},
            "indices":attribute(indices,True),"material":i}]})
        doc["nodes"].append({"name":label,"mesh":i})
    for bitmap in [*bark_maps(species), leaf_map(species)]:
        encoded = io.BytesIO()
        bitmap.save(encoded,format="PNG",compress_level=6)
        doc["images"].append({"bufferView":view(encoded.getvalue()),"mimeType":"image/png"})
        doc["textures"].append({"source":len(doc["images"])-1})
    doc["materials"] = [
        {"name":"Bark","pbrMetallicRoughness":{"baseColorTexture":{"index":0},
          "metallicRoughnessTexture":{"index":2},"metallicFactor":0},"normalTexture":{"index":1}},
        {"name":"Foliage","doubleSided":True,"alphaMode":"MASK","alphaCutoff":.5,
         "pbrMetallicRoughness":{"baseColorTexture":{"index":3},"roughnessFactor":.82,"metallicFactor":0}}]
    doc["buffers"] = [{"byteLength":len(binary)}]
    folder = out/name
    folder.mkdir(parents=True,exist_ok=False)
    asset = folder/"plant.glb"
    write_glb(asset,doc,binary)
    audit = check(asset,height=species.height)
    evidence = {"species":name,"seed":species.seed,"height_m":species.height,
                "method":"Seeded branching surface with attached botanical ribbons and locally drawn PBR maps",
                "source_rights":"Original procedural geometry and textures",
                "generator_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "source_sha256":hashlib.sha256(asset.read_bytes()).hexdigest(), "audit":audit}
    (folder/"source-report.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf8")
    print(name,evidence["source_sha256"],audit["triangles"],flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--species",nargs="+",choices=SPECIES,default=list(SPECIES))
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else None)
    for name in args.species:
        save_plant(args.out,name,SPECIES[name])
