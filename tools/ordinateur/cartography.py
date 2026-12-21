"""Spatial queries on the native terrain survey. Only the pilot assigns place names."""

import math
import secrets
from bisect import bisect_left, bisect_right
from typing import Literal

Landscape = Literal["scenic", "tropical_beach", "beach", "coast", "mountain", "volcano"]
Backdrop = Literal["any", "mountainside", "mountains", "flat"]
SHORES = ("tropical_beach", "beach", "coast")
KINDS = {
    "scenic": (*SHORES, "mountain", "volcano"),
    "tropical_beach": ("tropical_beach",),
    "beach": ("tropical_beach", "beach"),
    "coast": SHORES,
    "mountain": ("mountain",),
    "volcano": ("volcano",),
}
LABELS = {
    "tropical_beach": "une plage tropicale probable",
    "beach": "une plage probable",
    "coast": "un bord de mer",
    "mountain": "un massif montagneux",
    "volcano": "un volcan",
}
RADIUS_KM = 6378.0
SITE_RADIUS_KM = 5.0
SHORE_FIELDS = (
    "rise_1km_m", "rise_3km_m", "rise_8km_m", "inland_grade",
    "inland_height_m", "offshore_depth_m", "high_distance_m", "high_bearing_deg",
)


def distance(lat, lon, other_lat, other_lon):
    a, b = math.radians(lat), math.radians(other_lat)
    h = (
        math.sin((b - a) / 2) ** 2
        + math.cos(a) * math.cos(b) * math.sin(math.radians(other_lon - lon) / 2) ** 2
    )
    return 2 * RADIUS_KM * math.asin(math.sqrt(min(1.0, h)))


def bearing(lat, lon, other_lat, other_lon):
    """Initial great-circle bearing, clockwise from geographic north."""
    a, b = math.radians(lat), math.radians(other_lat)
    delta = math.radians(other_lon - lon)
    east = math.sin(delta) * math.cos(b)
    north = math.cos(a) * math.sin(b) - math.sin(a) * math.cos(b) * math.cos(delta)
    if math.hypot(north, east) < 1e-10:
        return None
    return round(math.degrees(math.atan2(east, north)), 1) % 360


def chart_id(state):
    if not state.get("chart"):
        raise ValueError("Le relevé cartographique de ce monde est indisponible.")
    return state["chart"]


def bounds(backdrop, min_rise_m=0, radius_km=3):
    """Minimum connected rise at 1, 3 and 8 km, then ceilings at 3 and 8 km."""
    if not 0 <= min_rise_m <= 100000 or radius_km not in (1, 3, 8):
        raise ValueError("Dénivelé demandé hors domaine.")
    limits = {
        "any": [0, 0, 0, 100000, 100000],
        "mountainside": [100, 300, 500, 100000, 100000],
        "mountains": [0, 150, 500, 100000, 100000],
        "flat": [0, 0, 0, 50, 150],
    }[backdrop]
    index = (1, 3, 8).index(radius_km)
    limits[index] = max(limits[index], min_rise_m)
    return limits


def matches(site, backdrop, min_rise_m=0, radius_km=3):
    if backdrop == "any" and not min_rise_m:
        return True
    rises = [site.get(f"rise_{r}km_m") for r in (1, 3, 8)]
    if site.get("kind") not in SHORES or None in rises:
        return False
    a, b, c, d, e = bounds(backdrop, min_rise_m, radius_km)
    return rises[0] >= a and b <= rises[1] <= d and c <= rises[2] <= e


def describe(row):
    site = dict(row)
    site["sea_level_air_temperature_c"] = site.pop("sea_temperature_c")
    label = LABELS[site["kind"]]
    if site["kind"] not in SHORES:
        for key in (*SHORE_FIELDS, "slope"):
            site.pop(key, None)
        if site["kind"] == "volcano":
            site["edifice_height_m"] = site.pop("relief_m")
    else:
        site.pop("relief_m")
        site["shore_slope_deg"] = round(math.degrees(math.atan(site.pop("slope"))), 2)
        if matches(site, "mountainside"):
            label += " au pied des montagnes"
        elif matches(site, "mountains"):
            label += " près des montagnes"
        if site.get("rise_3km_m") is not None:
            label += f" avec {site['rise_3km_m']:.0f} m de dénivelé dans les trois premiers kilomètres"
    # This is an opaque route argument. It is never a user-facing toponym.
    site.update(reference="pin-"+secrets.token_hex(4), description=label, body=-1, source="terrain_survey")
    return site


def named_place(book, state, name):
    for chart, pin in book.survey_pins:
        if pin["reference"] == name and chart == state.get("chart"):
            return dict(pin)
    return book.place(state["seed"], name)


def landscapes(cockpit, state, kind, only_unvisited=True, backdrop="any", min_rise_m=0, radius_km=3,
               max_distance_km=None, latitude=None, longitude=None):
    book = cockpit.book
    chart = chart_id(state)
    if (backdrop != "any" or min_rise_m) and kind not in SHORES:
        raise ValueError("Le profil de l’arrière-pays s’applique aux plages et au littoral.")
    observer = state.get("observer") or state
    if latitude is None and longitude is None:
        if observer["body"] == -1:
            latitude, longitude = observer["lat"], observer["lon"]
        elif max_distance_km is None:
            latitude, longitude = 0., 0.
        else:
            raise ValueError("Précisez le centre de la recherche sur Exolune.")
    if latitude is None or longitude is None or not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("Coordonnées de recherche invalides.")
    extent = 20040 if max_distance_km is None else max_distance_km
    if not 0 < extent <= 20040:
        raise ValueError("Rayon attendu entre 0 et 20 040 km.")
    limits = bounds(backdrop, min_rise_m, radius_km)
    sites = cockpit.request(" ".join(map(str, ("survey", kind, latitude, longitude, extent, *limits))))
    if not sites:
        return []
    with book.connect() as db:
        landings = db.execute(
            "SELECT lat,lon FROM landings WHERE seed=? AND body=-1 ORDER BY lat", (state["seed"],)
        ).fetchall()
    previous = [p for key, p in book.recent_courses if key == chart]
    latitudes = [r["lat"] for r in landings]
    latitude_margin = math.degrees(SITE_RADIUS_KM / RADIUS_KM)
    choices = []
    for row in sites:
        site = dict(row)
        if site.get("kind") not in KINDS[kind] or not matches(site, backdrop, min_rise_m, radius_km):
            continue
        lat, lon = site["lat"], site["lon"]
        km = distance(lat, lon, latitude, longitude)
        here = observer["body"] == -1 and distance(lat, lon, observer["lat"], observer["lon"]) <= SITE_RADIUS_KM
        if max_distance_km is not None and km > max_distance_km:
            continue
        first = bisect_left(latitudes, lat - latitude_margin)
        last = bisect_right(latitudes, lat + latitude_margin)
        visited = any(distance(lat, lon, p["lat"], p["lon"]) <= SITE_RADIUS_KM for p in landings[first:last])
        if only_unvisited and (visited or here):
            continue
        recent = any(distance(lat, lon, p["lat"], p["lon"]) <= SITE_RADIUS_KM for p in previous)
        # Rank a mountain backdrop by its apparent steepness at several distances.
        # A distant high summit alone never qualifies a flat shore.
        relief = 0.
        if backdrop in ("mountainside", "mountains"):
            relief = sum(site[f"rise_{r}km_m"] / (1000 * r) for r in (1, 3, 8))
        # Prefer the nearest area that satisfies the whole request. Use the
        # profile to distinguish nearby stretches of the same coastline.
        area = int(km / min(20., extent / 10)) if relief else 0
        choices.append(((recent and only_unvisited, area, -relief, km, lat, lon), site, visited, km))
    choices.sort(key=lambda hit: hit[0])
    results = []
    for _, row, visited, km in choices:
        if any(distance(row["lat"], row["lon"], p["lat"], p["lon"]) <= min(SITE_RADIUS_KM, extent / 10) for p in results):
            continue
        site = describe(row)
        # The bearing up the hillside is local to the shoreline. Expose one
        # unambiguous travel direction to the pilot, even on a remote zoom.
        site.pop("high_bearing_deg", None)
        site["bearing_deg"] = (bearing(observer["lat"], observer["lon"], row["lat"], row["lon"])
                               if observer["body"] == -1 else None)
        site.update(visited=visited, distance_from_center_km=round(km, 2),
                    distance_km=round(distance(row["lat"], row["lon"], observer["lat"], observer["lon"]), 2)
                    if observer["body"] == -1 else None)
        if site["bearing_deg"] is not None:
            site["description"] += f' à {site["distance_km"]:g} km, cap {round(site["bearing_deg"]) % 360}°'
            if observer.get("heading_deg") is not None:
                delta = (site["bearing_deg"] - observer["heading_deg"] + 180) % 360 - 180
                site["relative_to_heading"] = {
                    "direction": ("ahead" if abs(delta) < .5 else "behind" if abs(delta) > 179.5
                                  else "left" if delta < 0 else "right"),
                    "angle_deg": round(abs(delta), 1),
                }
        book.survey_pins.append((chart, dict(site)))
        results.append(site)
        if len(results) == 3:
            break
    return results
