"""Queries on the native, seed-specific terrain survey and the pilot's touchdown log."""

import math
import re
from bisect import bisect_left, bisect_right
from typing import Literal

Landscape = Literal["scenic", "tropical_beach", "beach", "coast", "mountain", "volcano"]
KINDS = {
    "scenic": ("tropical_beach", "beach", "mountain", "volcano", "coast"),
    "tropical_beach": ("tropical_beach",),
    "beach": ("tropical_beach", "beach"),
    "coast": ("tropical_beach", "beach", "coast"),
    "mountain": ("mountain",),
    "volcano": ("volcano",),
}
LABELS = {
    "tropical_beach": "une plage tropicale",
    "beach": "une plage",
    "coast": "un bord de mer",
    "mountain": "un massif montagneux",
    "volcano": "un volcan",
}
CATALOGUE_NAMES = {
    "tropical_beach": "Plage tropicale",
    "beach": "Plage",
    "coast": "Côte",
    "mountain": "Massif",
    "volcano": "Volcan",
}
# The current edition assigns a short, speakable number to each site within its landscape class.
CATALOGUE_QUERY = """
    WITH catalogue AS (
        SELECT *, row_number() OVER (PARTITION BY kind ORDER BY id) AS number
        FROM terrain_sites WHERE chart=?
    ) SELECT * FROM catalogue
"""
# The classified terrain covers Exolune. Neighbouring landings and bookmarks can bear different names.
RADIUS_KM = 6378.0
SITE_RADIUS_KM = 5.0
SITE_ID = re.compile(r"atlas--?\d+-(?:tropical_beach|beach|coast|mountain|volcano)-\d+")


def distance(lat, lon, other_lat, other_lon):
    a, b = math.radians(lat), math.radians(other_lat)
    h = (
        math.sin((b - a) / 2) ** 2
        + math.cos(a) * math.cos(b) * math.sin(math.radians(other_lon - lon) / 2) ** 2
    )
    return 2 * RADIUS_KM * math.asin(math.sqrt(min(1.0, h)))


def chart_id(state):
    if not state.get("chart"):
        raise ValueError("Le relevé cartographique de ce monde est indisponible.")
    return state["chart"]


def describe(row):
    site = dict(row)
    site.pop("chart")
    site["sea_level_air_temperature_c"] = site.pop("sea_temperature_c")
    if site["kind"] in ("mountain", "volcano"):
        site.pop("slope")
        if site["kind"] == "volcano":
            site["edifice_height_m"] = site.pop("relief_m")
    else:
        site.pop("relief_m")
    hemisphere = "nord" if site["lat"] >= 0 else "sud"
    site["name"] = f"{CATALOGUE_NAMES[site['kind']]} {site.pop('number')}"
    site["reference"] = "Carte " + site["name"]
    site["description"] = f"{LABELS[site['kind']]} de l’hémisphère {hemisphere}"
    site.update(body=-1, source="terrain_survey")
    return site


def site_by_id(book, state, site_id):
    with book.connect() as db:
        row = db.execute(CATALOGUE_QUERY + " WHERE id=?", (chart_id(state), site_id)).fetchone()
    if row is None:
        raise ValueError("Ce site ne figure pas sur la carte de ce monde.")
    return describe(row)


def named_place(book, state, name):
    if SITE_ID.fullmatch(name):
        return site_by_id(book, state, name)
    label, _, number = name.strip().rpartition(" ")
    explicit_chart = label.casefold().startswith("carte ")
    if explicit_chart:
        label = label[6:]
    kind = next((k for k, v in CATALOGUE_NAMES.items() if v.casefold() == label.casefold()), None)
    if kind is None or not re.fullmatch(r"[1-9][0-9]{0,6}", number):
        return book.place(state["seed"], name)
    if not explicit_chart:
        try:
            return book.place(state["seed"], name)
        except ValueError:
            pass
    with book.connect() as db:
        row = db.execute(
            CATALOGUE_QUERY + " WHERE kind=? AND number=?", (chart_id(state), kind, int(number))
        ).fetchone()
    if row is None:
        raise ValueError("Ce numéro de site est inconnu sur la carte de ce monde.")
    return describe(row)


def landscapes(book, state, kind, only_unvisited=True):
    chart = chart_id(state)
    kinds = KINDS[kind]
    with book.connect() as db:
        sites = db.execute(
            CATALOGUE_QUERY + " WHERE kind IN (" + ",".join("?" for _ in kinds) + ")",
            (chart, *kinds),
        ).fetchall()
        landings = db.execute(
            "SELECT lat,lon FROM landings WHERE seed=? AND body=-1 ORDER BY lat", (state["seed"],)
        ).fetchall()
        previous = db.execute(
            "SELECT lat,lon FROM charted_courses WHERE chart=? ORDER BY id DESC LIMIT 12", (chart,)
        ).fetchall()
    latitudes = [r["lat"] for r in landings]
    latitude_margin = math.degrees(SITE_RADIUS_KM / RADIUS_KM)
    choices = []
    for row in sites:
        lat, lon = row["lat"], row["lon"]
        first = bisect_left(latitudes, lat - latitude_margin)
        last = bisect_right(latitudes, lat + latitude_margin)
        visited = any(distance(lat, lon, p["lat"], p["lon"]) <= SITE_RADIUS_KM for p in landings[first:last])
        km = distance(lat, lon, state["lat"], state["lon"]) if state["body"] == -1 else None
        if only_unvisited and (visited or (km is not None and km <= SITE_RADIUS_KM)):
            continue
        recent = any(distance(lat, lon, p["lat"], p["lon"]) <= SITE_RADIUS_KM for p in previous)
        choices.append(((recent, km or 0.0, row["id"]), row, visited, km))
    choices.sort(key=lambda hit: hit[0])
    results = []
    for _, row, visited, km in choices:
        if any(distance(row["lat"], row["lon"], p["lat"], p["lon"]) <= SITE_RADIUS_KM for p in results):
            continue
        site = describe(row)
        site.update(visited=visited, distance_km=None if km is None else round(km, 1))
        results.append(site)
        if len(results) == 3:
            break
    return results
