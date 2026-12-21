"""Pressurised districts of Site D. Plan the walk graph before placing the kit.

The north arc closes by solving the bearing of its two shoulders. No shell is
stretched. The boarding gates meet the same deck as the terminal.
"""
import math
from collections import defaultdict
from itertools import pairwise

from shapely import set_precision
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

TUBE = "lunar_tube"
HOME = "lunar_habitat"
TOWER = "lunar_hab_tower"
GARDEN = "lunar_biodome"
GLASS = "lunar_greenhouse"
HALF_PI = math.pi / 2


def campus(instances, size, place, terrace, zoning, collar, press, overlap):
    # The two middle pairs on the main concourse flank the arrival forecourt.
    street = [i for i, p in enumerate(instances) if p["id"] == TUBE]
    west, east = street[4], street[-5]
    floor = instances[west]["position"][2]
    reach = {name: float(size(name)[1][0]) - depth - press
             for name, (_, depth) in collar.items()}
    reach[TUBE] = float(size(TUBE)[1][0])
    pitch = 2 * reach[TUBE] - overlap
    joints = {}
    routes = []

    def node(i):
        return instances[i]["position"][:2]

    def distance(a, b):
        return reach[a] + reach[b] - (overlap if a == b == TUBE else 0)

    def span(blocks):
        return sum(distance(a, b) for a, b in pairwise([TUBE, *blocks, TUBE]))

    def join(index, kind, angle):
        if index in joints or instances[index]["id"] != TUBE:
            raise ValueError(f"Unusable gallery connection at {index}")
        joints[index] = dict(index=index, kind=kind, angle=angle)

    def leg(start, yaw, sequence, end=None):
        x, y = node(start)
        dx, dy = math.cos(yaw), math.sin(yaw)
        ids = []
        prev = TUBE
        for k, name in enumerate(sequence):
            step = distance(prev, name)
            x, y = x + step * dx, y + step * dy
            prev = name
            if end is not None and k == len(sequence) - 1:
                if math.dist((x, y), node(end)) > .001:
                    raise ValueError("Gallery did not close at its original socket")
                ids.append(end)
                continue
            # A biodome has only a +X collar. Its door must face back up the branch.
            heading = yaw + math.pi if name == GARDEN else yaw
            ids.append(len(instances))
            place(name, x, y, floor, heading, zoning.get(name, "transport"))
            instances[-1]["district"] = "campus"
            lo, hi = size(name)
            width = max(-lo[0], hi[0])
            depth = max(-lo[1], hi[1])
            # Allow the bend to leave the centre line before reaching its socket.
            if name == TUBE:
                depth = width
            terrace(x, y, heading, float(width), float(depth), name == TUBE)
        return ids

    stem = [TUBE, TOWER, TUBE]
    flare = [TUBE, HOME, TUBE]
    side = [TUBE, TUBE, TOWER, TUBE, TUBE, HOME, TUBE, TUBE]
    shoulder = [TUBE, GLASS, TUBE, TUBE, TOWER, TUBE]
    crown = [TUBE, GLASS, TUBE, TUBE, GLASS, TUBE]
    splay = math.radians(45)
    outer = math.dist(node(west), node(east)) + 2 * span(flare) * math.sin(splay)
    angle = math.acos((outer - span(crown)) / (2 * span(shoulder)))
    left = [(HALF_PI, stem), (HALF_PI + splay, flare), (HALF_PI, side), (angle, shoulder)]
    legs = left + [(0, crown)] + [(-a, seq[::-1]) for a, seq in reversed(left)]
    loop = [west]
    segments = []
    for k, (bearing, modules) in enumerate(legs):
        if k:
            join(loop[-1], "bend", bearing - legs[k-1][0])
        section = leg(loop[-1], bearing, [*modules, TUBE], east if k == len(legs)-1 else None)
        segments.append(section[:-1])
        loop.extend(section)
    for i in (west, east):
        join(i, "tee", HALF_PI)
    routes.append(dict(name="garden_loop", nodes=loop))

    # The inward gardens shelter the court. Outer neighbourhoods end at a
    # greenhouse dome. Leave the two crater bowls and terminal airlock clear.
    def spoke(label, section, offset, side_sign, modules):
        start = segments[section][offset]
        turn = side_sign * HALF_PI
        join(start, "tee", turn)
        ids = leg(start, instances[start]["yaw"] + turn, modules)
        routes.append(dict(name=label, nodes=[start, *ids]))

    garden = [TUBE, GLASS, TUBE, GARDEN]
    homes = [TUBE, HOME, TUBE, TOWER, TUBE, GARDEN]
    spoke("west_homes", 2, 1, 1, homes)
    spoke("west_nursery", 2, -2, 1, garden)
    spoke("west_court", 2, 3, -1, [TUBE, TOWER, TUBE, GARDEN])
    spoke("east_court", 6, 3, -1, garden)
    spoke("east_homes", 6, -2, 1, homes)
    spoke("east_nursery", 6, 1, 1, garden)
    spoke("northwest", 3, 2, 1, homes)
    spoke("northeast", 5, 3, 1, garden)
    spoke("winter_garden", 4, 2, -1, [TUBE, HOME, TUBE, GLASS, TUBE, GARDEN])
    # Differentiate the two outer neighbourhoods with short residential fingers.
    spoke("west_terrace", 1, 2, 1, garden)
    spoke("east_terrace", 7, -3, 1, [TUBE, TOWER, TUBE, GARDEN])

    graph = dict(routes=routes, joints=list(joints.values()), pitch_m=pitch)
    validate_graph(graph, instances, reach, overlap)
    return graph


def validate_graph(graph, instances, reach, overlap):
    edges = defaultdict(list)
    for path in graph["routes"]:
        for i, j in pairwise(path["nodes"]):
            a, b = instances[i], instances[j]
            expected = reach[a["id"]] + reach[b["id"]]
            if a["id"] == b["id"] == TUBE:
                expected -= overlap
            if abs(math.dist(a["position"], b["position"]) - expected) > .001:
                raise ValueError(f"Collar spacing on {path['name']}: {i} to {j}")
            for first, last in ((i, j), (j, i)):
                x, y, z = instances[first]["position"]
                u, v, w = instances[last]["position"]
                if abs(z - w) > .001:
                    raise ValueError("Unlevel gallery")
                edges[first].append(math.atan2(v-y, u-x))
    fittings = {j["index"]: j for j in graph["joints"]}
    for index, rays in edges.items():
        p = instances[index]
        ports = [0.] if p["id"] == GARDEN else [0., math.pi]
        if index in fittings:
            joint = fittings[index]
            ports = [math.pi, joint["angle"]] + ([0.] if joint["kind"] == "tee" else [])
        if "district" not in p:
            # The remaining sockets belong to the independently audited original street.
            ports = [fittings[index]["angle"]]
        for angle in rays:
            match = next((r for r in ports if math.cos(angle-p["yaw"]-r) > 1-1e-8), None)
            if match is None:
                raise ValueError(f"No matching port for {index} at {angle}")
            ports.remove(match)
        if ports:
            raise ValueError(f"Unused ports on {index}")


def solar_field(mid, north):
    """Three serviceable arrays on a common arc beyond the gardens."""
    for sector in (-1, 0, 1):
        for row in (0, 18):
            for column in (-2, -1, 0, 1, 2):
                u = sector * 96 + column * 15
                yield mid + u, north + 55 + row - u*u / 930



# Two service wings follow the outer edge of the departure hall. The gantry
# axle and apron share the heading of the hangar they serve.
HANGARS = [(x, y, math.radians(a)) for x, y, a in
           [(255., -133., -78), (289., -126., -70), (40., -133., -102), (6., -126., -110)]]
GANTRIES = [(x + 38*math.cos(a), y + 38*math.sin(a), a) for x, y, a in HANGARS]
SUPPLY = (343., -145., math.radians(-18))
PROCESSING = (376., -131., math.radians(-18))
SERVICE_ROVERS = [(229., -166., math.radians(26)), (356., -120., math.radians(-15))]


def departures(instances, graph, specs, place, terrace, level, dock):
    """Fold the side gates into two unused sockets along the pressure street."""
    pitch = graph["pitch_m"]
    street = [i for i, p in enumerate(instances) if p["id"] == TUBE and "district" not in p
              and abs(p["yaw"]) < .01]
    # Fan the outer pads in towards the concourse. Derive their frames from
    # the sockets so the windows, interlocks and deck do not require extensions.
    for index, socket, tilt in [(1, street[5], 26.), (2, street[-4], -21.)]:
        x, y, z = instances[socket]["position"]
        y -= pitch
        angle = math.radians(tilt)
        yaw = HALF_PI + angle
        dx, dy = -math.cos(yaw), -math.sin(yaw)
        elbow = len(instances)
        for k in range(2):
            u, v = x + k*pitch*dx, y + k*pitch*dy
            place(TUBE, u, v, z, yaw, "transport")
            instances[-1]["district"] = "campus"
            terrace(u, v, yaw, 7., 7., True)
        graph["joints"].extend([dict(index=socket, kind="tee", angle=-HALF_PI),
                                dict(index=elbow, kind="bend", angle=-angle)])
        path = [socket, elbow, elbow + 1]
        graph["routes"].append(dict(name=f"gate_{index}", nodes=path.copy()))
        length = pitch + dock
        specs[index].update(xy=(x + dx*length, y + dy*length), yaw=yaw,
                            fixed_h=level, approach=path)
    # The manifest and the boarding audit refer to the same pad order.
    graph["gates"] = [s["approach"] for s in specs]


def lights(specs):
    # Low markers on the flight side of each apron. No old outlying track.
    for p in specs:
        x, y = p["xy"]
        for deg in range(210, 331, 20):
            yield x + 31*math.cos(math.radians(deg)), y + 31*math.sin(math.radians(deg))
    for x, y, a in GANTRIES:
        yield x + 16*math.cos(a), y + 16*math.sin(a)


def check_clearance(instances, size, graph):
    """Keep surveyed ground footprints and all non-mating modules apart."""
    neighbours = {tuple(sorted(pair)) for path in graph["routes"] for pair in pairwise(path["nodes"])}
    neighbours.update(tuple(sorted(pair)) for path in graph["gates"] for pair in pairwise(path))
    footprints = []
    for p in instances:
        x, y, _ = p["position"]
        lo, hi = size(p["id"])
        c, s = math.cos(p["yaw"]), math.sin(p["yaw"])
        points = [(x+u*c-v*s, y+u*s+v*c) for u, v in
                  [(lo[0], lo[1]), (lo[0], hi[1]), (hi[0], hi[1]), (hi[0], lo[1])]]
        footprints.append(Polygon(points))
    for j, b in enumerate(footprints):
        for i, a in enumerate(footprints[:j]):
            pa, pb = instances[i], instances[j]
            if not (pa.get("district") or pb.get("district")):
                # The original street mates at the collar planes. A parked
                # shuttle shares its landing deck by design.
                if TUBE in (pa["id"], pb["id"]) or {pa["id"], pb["id"]} == {"lunar_landing_pad", "civil_shuttle"}:
                    continue
            if (i, j) not in neighbours and a.distance(b) < 0.2:
                raise ValueError(f"Overlapping footprints: {instances[i]}, {instances[j]}")


def service_decks(instances, graph, library, terrace):
    """EVA walks join the actual door landings. Keep the middle open to the sky."""
    slots = library["material_slots"]
    models = {m["id"]: m for m in library["models"]}
    surfaces = []

    def band(shape, name, yaw=0.):
        if not shape.is_empty:
            surfaces.append((shape, slots["lunar_" + name], .045, yaw))

    def outline(area, yaw, industrial):
        # Split the slab itself for flush safety strips, without stacked decals.
        slab = set_precision(area, .005)
        edge = slab.buffer(-.44)
        inner = slab.buffer(-.64)
        band(slab.difference(edge), "steel_dark", yaw)
        band(edge.difference(inner), "marking_yellow" if industrial else "amber_led", yaw)
        band(inner, "sas_grate" if industrial else "steel_deck", yaw)

    def xy(p, u, v):
        x, y, _ = p["position"]
        c, s = math.cos(p["yaw"]), math.sin(p["yaw"])
        return x + u*c - v*s, y + u*s + v*c

    def threshold(p, out):
        u, v, _ = models[p["id"]]["entrance_z_up"]
        return xy(p, u, v + math.copysign(out, v))

    def grade_link(a, b, half):
        cx, cy = [(u+v)/2 for u, v in zip(a, b)]
        terrace(cx, cy, math.atan2(b[1]-a[1], b[0]-a[0]),
                math.dist(a, b)/2 + half, half, False)

    ends = {r["name"]: instances[r["nodes"][-1]] for r in graph["routes"]}
    gardens = [ends[name] for name in ("west_court", "east_court", "winter_garden")]
    cx, cy = [sum(p["position"][k] for p in gardens) / 3 for k in (0, 1)]
    hub = Point(cx, cy)
    radius = 23.
    rim = hub.buffer(radius, quad_segs=8).exterior
    for a, b in pairwise(list(rim.coords)[::4]):
        grade_link(a, b, 5)
    walks = [rim.buffer(3.2)]
    terminal = next(p for p in instances if p["id"] == "lunar_terminal")
    lines = []
    for p in [terminal, *gardens]:
        start, landing = threshold(p, .06), threshold(p, 5.)
        points = [start, landing]
        if p is terminal:
            points.extend([threshold(p, 26.), (cx, cy - 98.)])
        points.append(rim.interpolate(rim.project(Point(points[-1]))).coords[0])
        lines.append(points)
        width = 3.2 if p is terminal else 2.25
        for a, b in pairwise(points):
            grade_link(a, b, width + 1.)
        walks.extend([LineString(points).buffer(width, cap_style="flat"),
                      Point(landing).buffer(4.8, quad_segs=4)])
    court = unary_union(walks).buffer(1.7, quad_segs=4).buffer(-1.7, quad_segs=4)
    outline(court, 0., False)
    aprons = []
    for p in instances:
        if p["id"] != "lunar_hangar":
            continue
        # The open launch portals face local +X. Keep the bay clear up to the lift.
        apron = Polygon([xy(p, u, v) for u, v in
                         [(13.3,-8), (17,-10), (26,-10), (29,-7), (29,7), (26,10), (17,10), (13.3,8)]])
        outline(apron, p["yaw"], True)
        aprons.append(apron)
    # A scalloped forecourt ties the three drums to the same building line.
    # The cut-outs leave the entire deck and both clamshells unobstructed.
    pads = [instances[path[-1]] for path in graph["gates"]]
    perimeters, wells = [], []
    for path, p in zip(graph["gates"], pads):
        x, y = p["position"][:2]
        terrace(x, y, 0., 24., 24., True)
        perimeters.append(Point(x, y).buffer(24., quad_segs=12))
        wells.append(Point(x, y).buffer(19.9, quad_segs=12))
        line = [instances[i]["position"][:2] for i in path]
        perimeters.append(LineString(line).buffer(7., cap_style="flat"))
        for a, b in pairwise(line):
            grade_link(a, b, 7.)
    by_x = sorted(pads, key=lambda p: p["position"][0])
    centres = [p["position"][:2] for p in by_x]
    wings = sorted((p for p in instances if p["id"] == "lunar_hangar"),
                   key=lambda p: p["position"][0])
    centres = [xy(wings[1], 0, 12), *centres, xy(wings[-2], 0, -12)]
    for a, b in pairwise(centres):
        grade_link(a, b, 7.)
    perimeters.append(LineString(centres).buffer(5., cap_style="flat"))
    plinth = unary_union(perimeters).buffer(4.).buffer(-4.).difference(unary_union(wells))
    outline(plinth, 0., True)
    return surfaces, lines, [court, plinth, *aprons]
