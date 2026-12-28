"""Observation, cartography, saved places and navigation tools."""

import math
from typing import Literal

from agents import RunContextWrapper
from cartography import Backdrop, KINDS, Landscape, distance, landscapes, matches, named_place
from cockpit import Cockpit, flight_tool, following_mission
from pydantic import BaseModel


@flight_tool
def read_surroundings(ctx: RunContextWrapper[Cockpit]) -> dict:
    """Read the player's live position, mode of transport, ground height, altitude, season, calendar, local climate and weather, nearby settlement and rover guidance. Bodies 0..2 are airless moons 1..3. An annual mean is not the temperature now."""
    return ctx.context.request("observer")


@flight_tool
def read_planet_map(
    ctx: RunContextWrapper[Cockpit],
    layer: Literal["overview", "coasts", "mountains", "temperature", "weather"],
    radius_km: float = 350,
    latitude: float | None = None,
    longitude: float | None = None,
    place: str = "",
) -> dict:
    """Read Exolune's continuous terrain, climate or weather map. For 'here' pass null latitude and longitude and an empty place. For a different centre pass both coordinates or a known place. Radius 0 reads a point, 350 a region and 20040 the whole planet. Read bearings to the coast, regional relief, global temperature bands or current clouds. Only a measured local_observation confirms rain or dry weather."""
    if not math.isfinite(radius_km) or not 0 <= radius_km <= 20050:
        raise ValueError("Le rayon doit être compris entre 0 et 20 050 kilomètres.")
    centre = ctx.context.map_centre(latitude, longitude, place)
    reading = ctx.context.request(f"map {layer} {centre} {radius_km}")
    if summit := reading.get("highest_sample"):
        summit["at_map_centre"] = summit["distance_km"] < 0.001
    return reading


@flight_tool
def read_weather_bulletin(
    ctx: RunContextWrapper[Cockpit],
    language: Literal["fr", "en"],
    latitude: float | None = None,
    longitude: float | None = None,
    place: str = "",
) -> str:
    """Deliver a finished French or English point weather report for a standalone question about present rain, clouds or wind. For here use null coordinates and an empty place. For comparisons, calculations or a compound flight order use the weather layer of read_planet_map."""
    centre = ctx.context.map_centre(latitude, longitude, place)
    if centre == "here":
        observer = ctx.context.instruments().get("observer", {})
        if observer.get("airless"):
            return (
                "Ici, il n’y a pas d’atmosphère, donc pas de vent, de pluie ni de nuages."
                if language == "fr"
                else "There is no atmosphere here, so there is no wind, rain or cloud cover."
            )
    reading = ctx.context.request(f"map weather {centre} 0")
    observation = reading["local_observation"]
    sky = reading["synoptic_weather"]
    measured = reading["local_observation_status"] == "measured" and observation is not None
    raining = measured and observation["rain_intensity_0_1"] > 0
    fr = language == "fr"
    if measured:
        if fr:
            rain = (
                "Le capteur de bord détecte de la pluie."
                if raining
                else "Le capteur de bord ne détecte aucune pluie."
            )
        else:
            rain = "The onboard sensor detects rain." if raining else "The onboard sensor detects no rain."
    else:
        rain = (
            "Je n’ai pas de mesure de pluie à cet endroit."
            if fr
            else "I have no rain measurement at that location."
        )
    levels = ("faible", "modérée", "forte") if fr else ("light", "moderate", "heavy")

    def cover(index):
        return levels[0 if index < 0.3 else 1 if index < 0.65 else 2]

    low, high = cover(sky["low_cloud_index"]), cover(sky["high_cloud_index"])
    clouds = (
        f"La couverture nuageuse est {low} en basses couches et {high} en altitude."
        if fr
        else f"Low cloud cover is {low} and high cloud cover is {high}."
    )
    speed = round(3.6 * sky["prevailing_wind_speed_mps"])
    bearing = sky["prevailing_wind_from_deg"]
    if speed == 0 or bearing is None:
        wind = "Le vent dominant est calme." if fr else "The prevailing wind is calm."
    else:
        points = (
            (
                "du nord",
                "du nord-est",
                "de l’est",
                "du sud-est",
                "du sud",
                "du sud-ouest",
                "de l’ouest",
                "du nord-ouest",
            )
            if fr
            else ("north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")
        )
        direction = points[int(bearing / 45 + 0.5) % 8]
        wind = (
            f"Le vent dominant vient {direction} à environ {speed} kilomètres par heure."
            if fr
            else f"The prevailing wind is from the {direction} at about {speed} kilometres per hour."
        )
    return f"{rain} {clouds} {wind}"


@flight_tool
def save_place(ctx: RunContextWrapper[Cockpit], name: str = "", use_pending: bool = False) -> dict:
    """Only on an explicit request to remember a location. Use the pilot's exact name or empty string to pin the current position and ask for a name. On the naming reply use_pending=true stores the original position."""
    state = ctx.context.instruments()
    return ctx.context.book.mark(state.get("observer", state), name, use_pending)


@flight_tool
def list_spaceports(ctx: RunContextWrapper[Cockpit]) -> list:
    """Read published spaceport names and exact pad coordinates from the game's mission catalogue."""
    return ctx.context.request("ports")


@flight_tool
def list_places(ctx: RunContextWrapper[Cockpit], query: str = "", offset: int = 0, include_visits: bool = False) -> list:
    """List only the pilot's named places. Include the separate touchdown history only if explicitly requested."""
    return ctx.context.book.places(ctx.context.instruments()["seed"], query, offset, include_visits)


class Waypoint(BaseModel):
    place: str | None = None
    body: int | None = None
    latitude: float | None = None
    longitude: float | None = None
    ground_m: float | None = None

    def resolve(self, book, seed, chart=""):
        if self.place:
            p = named_place(book, {"seed": seed, "chart": chart}, self.place)
            point = [p["body"], p["lat"], p["lon"], p["ground_m"]]
            supplied = (self.body, self.latitude, self.longitude, self.ground_m)
            tolerances = (0, 0.00001, 0.00001, 0.5)
            if any(
                v is not None and not math.isclose(v, saved, rel_tol=0, abs_tol=margin)
                for v, saved, margin in zip(supplied, point, tolerances)
            ):
                raise ValueError("Les coordonnées ne correspondent pas au lieu enregistré.")
            return point
        if self.body not in (-1, 0, 1, 2) or self.latitude is None or self.longitude is None:
            raise ValueError("Une étape géographique demande un astre, une latitude et une longitude.")
        ground = 0 if self.ground_m is None else self.ground_m
        if not (-90 <= self.latitude <= 90 and -180 <= self.longitude <= 180 and abs(ground) <= 100000):
            raise ValueError("Coordonnées de l’étape hors domaine.")
        return [self.body, self.latitude, self.longitude, ground]


@flight_tool
def create_route(ctx: RunContextWrapper[Cockpit], name: str, waypoints: list[Waypoint]) -> dict:
    """Store 1..32 waypoints without engaging flight. Use a saved name, an exact internal reference from search_landscapes or explicit coordinates. Body -1 is Exolune, 0..2 are its moons."""
    if not 1 <= len(waypoints) <= 32:
        raise ValueError("Un itinéraire contient entre 1 et 32 étapes.")
    state = ctx.context.instruments()
    seed = state["seed"]
    points = [p.resolve(ctx.context.book, seed, state.get("chart", "")) for p in waypoints]
    return ctx.context.book.save_route(seed, name, points)


@flight_tool
def list_routes(ctx: RunContextWrapper[Cockpit]) -> list:
    """List stored itineraries for the current planet seed."""
    return ctx.context.book.routes(ctx.context.instruments()["seed"])


@flight_tool
def follow_route(ctx: RunContextWrapper[Cockpit], name: str, land_at_end: bool) -> dict:
    """Fly a stored route in order, taking off if parked. Choose a final landing or hover."""
    points = ctx.context.book.route(ctx.context.instruments()["seed"], name)
    return ctx.context.fly_route(points, land_at_end)


@flight_tool
def search_landscapes(
    ctx: RunContextWrapper[Cockpit], landscape: Landscape, only_unvisited: bool = True,
    backdrop: Backdrop = "any", min_rise_m: float = 0, radius_km: Literal[1, 3, 8] = 3,
    max_distance_km: float | None = None,
    latitude: float | None = None, longitude: float | None = None,
    suggestions: Literal[1, 2, 3] = 1,
) -> list:
    """Scan terrain without flying. Return ONE suggestion unless asked for several. Zoom by setting max_distance_km around the observer or an explicit latitude and longitude. Set only_unvisited=false to inspect here. Beaches are probable. Use mountainside for steep land directly behind a beach, mountains for nearby peaks. Optional rise within 1, 3 or 8 km inland. Never speak temporary references."""
    state = ctx.context.instruments()
    options = landscapes(ctx.context, state, landscape, only_unvisited,
                         backdrop, min_rise_m, radius_km, max_distance_km, latitude, longitude)[:suggestions]
    ctx.context.book.last_survey = (state.get("chart"), options)
    return options


@flight_tool
def previous_survey(ctx: RunContextWrapper[Cockpit]) -> list:
    """Retrieve the suggestions of the last search in this session in their original order, for a follow-up order. No new scan or flight."""
    chart, options = ctx.context.book.last_survey
    return options if chart == ctx.context.instruments().get("chart") else []


def mission_target(state):
    # A bookmark with the same name can be on a different body.
    mission = state.get("mission")
    if not mission or not state.get("mission_active"):
        raise ValueError("Aucune destination de mission active à ce poste.")
    return {**mission, "source": "mission", "name": mission.get("destination_name") or "la destination de la mission"}


@flight_tool
def fly_mission(ctx: RunContextWrapper[Cockpit], land_at_end: bool = False) -> dict:
    """Take charge of the mission flight in one call. Reads the live pad and instruments, engages the whole remaining departure checklist, takeoff and route, even while parked with passengers waiting. Guidance continues in the cabin. Hover at destination unless landing is requested."""
    cockpit = ctx.context
    state = cockpit.instruments()
    return fly_to_target(cockpit, state, mission_target(state), land_at_end)


@flight_tool
def fly_to_place(
    ctx: RunContextWrapper[Cockpit],
    destination: str = "",
    land_at_end: bool = False,
    landscape: Landscape = "scenic",
    backdrop: Backdrop = "any",
    min_rise_m: float = 0,
    radius_km: Literal[1, 3, 8] = 3,
    max_distance_km: float | None = None,
) -> dict:
    """Fly to a saved place, port, explicit visit or exact search reference. For a mission use fly_mission. For discovery leave destination empty and combine landscape with backdrop. Keep every requested constraint. Hover unless asked to land."""
    cockpit = ctx.context
    state = cockpit.instruments()
    destination = destination.strip()
    if destination:
        target = mission_target(state) if destination == "@mission" else cockpit.destination(state, destination)
        if max_distance_km is not None:
            if (state["body"] != -1 or target["body"] != -1 or not 0 < max_distance_km <= 20040 or
                    distance(state["lat"], state["lon"], target["lat"], target["lon"]) > max_distance_km):
                raise ValueError("La destination ne se situe pas dans le rayon demandé sur Exolune.")
    else:
        sites = landscapes(cockpit, state, landscape, True,
                           backdrop, min_rise_m, radius_km, max_distance_km)
        if not sites:
            raise ValueError("Aucun point du relevé ne satisfait tous ces critères. Voulez-vous élargir la recherche ?")
        target = sites[0]
    if ((landscape != "scenic" and target.get("kind") not in KINDS[landscape])
            or not matches(target, backdrop, min_rise_m, radius_km)):
        raise ValueError("La carte ne confirme pas ce paysage à la destination indiquée.")
    return fly_to_target(cockpit, state, target, land_at_end)


def fly_to_target(cockpit, state, target, land_at_end):
    point = [target["body"], target["lat"], target["lon"], target["ground_m"]]
    if target.get("source") == "mission" and following_mission(state) and (not land_at_end or state.get("land_at_end")):
        # A repeated request for the same flight must preserve the pilot's speed,
        # height, landing settings and terrain survey. Return the actual guidance.
        return {
            "already_engaged": True, "destination": target["name"], "destination_body": target["body"],
            **{k: state[k] for k in ("phase", "autopilot", "land_at_end", "outcome", "vertical_mps",
                                     "clearance_m", "speed_mps", "mission") if k in state},
        }
    result = cockpit.fly_route([point], land_at_end)
    if target.get("source") == "terrain_survey":
        cockpit.book.recent_courses.append((state["chart"], target))
    spoken_name = target.get("description") or target["name"]
    if target.get("source") == "touchdown":
        spoken_name = "la visite " + spoken_name.removeprefix("visit-")
    confirmation = (
        f"Procédure de décollage engagée vers {spoken_name}."
        if result["autopilot"] == "departure"
        else f"Cap sur {spoken_name}."
    )
    return {
        "confirmation": confirmation,
        "destination": spoken_name,
        "coordinates": {"latitude": target["lat"], "longitude": target["lon"]},
        "survey": target if target.get("source") == "terrain_survey" else None,
        "landscape": target.get("kind"),
        "destination_body": target["body"],
        "land_at_end": land_at_end,
        "autopilot": result["autopilot"],
        "phase": result["phase"],
        "outcome": result["outcome"],
    }


@flight_tool
def recall_log(ctx: RunContextWrapper[Cockpit], query: str = "") -> list:
    """Search previous pilot messages, replies, flight command results and flight events, newest first."""
    return ctx.context.book.recent(query)
