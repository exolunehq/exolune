"""Depth-tested views and an exact section of the same triangles used by the contact fixture."""

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def direction(v):
    return v/np.linalg.norm(v)


def project_view(triangles, eye, target, size=(480, 328), return_geometry=False):
    w, h = size
    forward = direction(target-eye)
    right = direction(np.cross(forward, [0., 0., 1.]))
    axes = np.stack((right, np.cross(right, forward), forward))
    camera = (triangles-eye) @ axes.T
    normals = np.cross(triangles[:, 1]-triangles[:, 0], triangles[:, 2]-triangles[:, 0])
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    light = direction(np.array([-.45, .25, .85]))
    tone = 0.43 + 0.12*(normals[:, 2]+1.) + 0.33*np.maximum(normals @ light, 0.)
    downward = np.clip(-normals[:, 2:3]/.28, 0., 1.)
    rock = np.array([193., 184., 159.]) + downward*np.array([27., -70., -92.])
    colour = np.uint8(np.clip(rock*tone[:, None], 0, 255))
    pixels = np.empty((h, w, 3), dtype=np.uint8)
    pixels[:] = [56, 70, 80]
    zbuffer = np.zeros((h, w))
    signs = np.zeros((h, w))
    focal = h/(2.*np.tan(np.radians(28.)))

    def triangle(v, rgb, up):
        z = v[:, 2]
        s = np.array([w/2., h/2.]) + v[:, :2]/z[:, None]*[focal, -focal]
        xmin, ymin = np.maximum(np.floor(s.min(axis=0)).astype(int), [0, 0])
        xmax, ymax = np.minimum(np.ceil(s.max(axis=0)).astype(int), [w-1, h-1])
        if xmin > xmax or ymin > ymax:
            return
        a, b, c = s
        u, v = b-a, c-a
        det = u[0]*v[1]-v[0]*u[1]
        if abs(det) < 1e-10:
            return
        y, x = np.ogrid[ymin:ymax+1, xmin:xmax+1]
        dx, dy = x+0.5-a[0], y+0.5-a[1]
        s1, s2 = (dx*v[1]-dy*v[0])/det, (u[0]*dy-u[1]*dx)/det
        s0 = 1.-s1-s2
        inv = s0/z[0] + s1/z[1] + s2/z[2]
        tile = zbuffer[ymin:ymax+1, xmin:xmax+1]
        keep = (s0 >= -1e-8) & (s1 >= -1e-8) & (s2 >= -1e-8) & (inv > tile)
        tile[keep] = inv[keep]
        pixels[ymin:ymax+1, xmin:xmax+1][keep] = rgb
        if return_geometry:
            signs[ymin:ymax+1, xmin:xmax+1][keep] = up

    near = 0.05
    for v, rgb, up in zip(camera, colour, normals[:, 2]):
        if np.all(v[:, 2] >= near):
            triangle(v, rgb, up)
        elif np.any(v[:, 2] >= near):
            clipped = []
            for a, b in zip(v, np.roll(v, -1, axis=0)):
                if a[2] >= near:
                    clipped.append(a)
                if (a[2] >= near) != (b[2] >= near):
                    clipped.append(a+(b-a)*((near-a[2])/(b[2]-a[2])))
            for i in range(1, len(clipped)-1):
                triangle(np.array([clipped[0], clipped[i], clipped[i+1]]), rgb, up)
    image = Image.fromarray(pixels)
    return (image, signs, zbuffer) if return_geometry else image


def shore_refinement(coarse, fine, eye, target, output):
    """Hold the camera and physical field fixed; measure the visible upper sign boundary."""
    panels = []
    for label, triangles in (("12,5 cm", coarse), ("6,25 cm", fine)):
        panel, normal_up, iz = project_view(triangles, eye, target, return_geometry=True)
        xs = np.arange(60, 420)
        zone = (normal_up[8:200, xs] < 0) & (iz[8:200, xs] > 0)
        assert np.all(zone.any(axis=0)), "The fixed crop must contain the upper edge of the underside."
        rim = 8+np.argmax(zone, axis=0)
        residual = rim[15:-15]-np.lib.stride_tricks.sliding_window_view(rim, 31).mean(axis=1)
        depth_jump = abs(1./iz[rim-1, xs]-1./iz[rim, xs])
        print(f"  {label} coastal rim: RMS about 31-pixel mean {np.mean(residual**2)**.5:.2f} px; "
              f"adjacent depth jump median {np.median(depth_jump):.3f} m, p95 {np.percentile(depth_jump,95):.3f} m", flush=True)
        panels.append(panel.crop((60, 8, 420, 220)))
    contact = Image.new("RGB", (736, 255), (28, 37, 44))
    d = ImageDraw.Draw(contact)
    d.text((6, 7), "Maille de 12,5 cm", fill="white", font=ImageFont.load_default(size=16))
    d.text((373, 7), "Maille de 6,25 cm", fill="white", font=ImageFont.load_default(size=16))
    for i, p in enumerate(panels):
        contact.paste(p, (6+i*366, 36))
    contact.save(output)


def open_sightline(triangles, base, point, outward, radial, crossings, low):
    side = np.cross(radial, outward)
    for distance in (4.2, 3.6, 2.4, 1.5, 0.9):
        for angle in ((.7, 1., .35, 0., -.7) if low else (-.7, -1., -.35, 0., .7)):
            for height in ((-.46, -.65, -.30) if low else (.28, .12, 0.)):
                eye = point + distance*(np.cos(angle)*outward + np.sin(angle)*side + height*radial)
                hits = crossings(triangles, eye, direction(point-eye))
                if not hits or abs(hits[0][0]-np.linalg.norm(point-eye)) >= 0.02:
                    continue
                # The same eye must remain above the uncut terrain for the native
                # review route. The small offset also excludes a sphere grazing the face.
                clearance = crossings(base, eye, -radial)
                if clearance and clearance[0][0]*abs(clearance[0][1]) >= .55:
                    return eye
    raise ValueError("No verified sight line with clearance from the uncut terrain.")


def section(image, frame, triangles, origin, outward, up, main):
    left, top, w, h, span, low = frame
    side = np.cross(up, outward)
    coordinates = triangles-origin
    y = coordinates @ side
    pieces = np.flatnonzero((y.min(axis=1) < 0.) & (y.max(axis=1) >= 0.))
    draw = ImageDraw.Draw(image)
    for i in pieces:
        pts = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            if (y[i, a] < 0.) != (y[i, b] < 0.):
                pts.append(coordinates[i, a] + y[i, a]/(y[i, a]-y[i, b])*(coordinates[i, b]-coordinates[i, a]))
        if len(pts) != 2:
            continue
        p = np.array(pts)
        xpix = left + w/2 + p@outward*(w/span)
        ypix = top + h - (p@up-low)*(w/span)
        normal = np.cross(triangles[i, 1]-triangles[i, 0], triangles[i, 2]-triangles[i, 0])
        colour = ((238, 137, 81) if normal@up < 0. else (227, 222, 207)) if main else (110, 143, 157)
        draw.line(list(zip(xpix, ypix)), fill=colour, width=3 if main else 1)


def make_sheet(name, data, out, crossings):
    basis, base, drawn, origin, up, hits, sweeps = data
    floor, ceiling, roof = [hit[0] for hit in hits]
    point = origin + ceiling*up
    face = drawn[hits[1][2]]
    normal = direction(np.cross(face[1]-face[0], face[2]-face[0]))
    outward = direction(normal - up*(normal@up))
    front_eye = open_sightline(drawn, base, point, outward, up, crossings, False)
    low_eye = open_sightline(drawn, base, point, outward, up, crossings, True)
    front = project_view(drawn, front_eye, point)
    below = project_view(drawn, low_eye, point)
    w, h = front.size
    sheet = Image.new("RGB", (3*w+32, h+122), (28, 37, 44))
    pen = ImageDraw.Draw(sheet)
    try:
        title, label, small = [ImageFont.truetype("segoeui.ttf", size) for size in (22, 17, 15)]
    except OSError:
        title, label, small = [ImageFont.load_default(size=size) for size in (22, 17, 15)]
    loc = up @ basis
    lat, lon = np.degrees(np.arcsin(loc[1])), np.degrees(np.arctan2(loc[2], loc[0]))
    title_name = "Roche intérieure" if name == "inland" else "Côte froide"
    pen.text((8, 8), f"{title_name}   {lat:.6f}, {lon:.6f}", fill="#f5f0e5", font=title)
    for x, heading in ((8, "Face"), (w+12, "Depuis le creux"), (2*w+20, "Coupe au droit du rayon")):
        pen.text((x, 48), heading, fill="#e3ded4", font=label)
    sheet.paste(front, (8, 70))
    sheet.paste(below, (w+12, 70))
    chart = Image.new("RGB", (w, h), "#364650")
    gap = roof-floor
    span = max(5., gap*1.85)
    low = (floor+roof)/2. - 0.5*h/(w/span)
    board = (0, 0, w, h, span, low)
    section(chart, board, base, origin, outward, up, False)
    section(chart, board, drawn, origin, outward, up, True)
    d = ImageDraw.Draw(chart)
    d.line((w/2, 0, w/2, h), fill="#8eb9d2")
    for alt, label_text in ((floor, "sol"), (ceiling, "dessous"), (roof, "dessus")):
        y = h - (alt-low)*(w/span)
        d.ellipse((w/2-4, y-4, w/2+4, y+4), fill="#ffffff")
        d.text((w/2+8, y-9), f"{label_text}  {alt:.2f} m", font=small, fill="#ffffff", stroke_width=2, stroke_fill="#26313b")
    lower, upper = sweeps[1][0], sweeps[0][0]
    d.line((w/2-7, h-(lower-low)*(w/span), w/2-7, h-(upper-low)*(w/span)), fill="#79dfc4", width=4)
    sheet.paste(chart, (2*w+20, 70))
    pen.text((8, 84+h), "Relief Exolune, graine 0. La sous-face est en orange, le terrain initial en gris et le passage libre du centre de la caméra en vert.",
             fill="#d3dce0", font=small)
    sheet.save(out)
    return front_eye, low_eye, point
