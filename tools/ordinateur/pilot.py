"""Model-visible flight deck tools. The SDK owns the model/tool loop and session history."""

import asyncio
import json
import math
import re
import unicodedata
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from agents import Agent, ModelSettings, RunConfig, RunContextWrapper, Runner, SQLiteSession, function_tool
from agents.models.openai_chatcompletions import OpenAIChatCompletionsModel
from agents.models.openai_responses import OpenAIResponsesModel
from cartography import Backdrop, KINDS, Landscape, distance, landscapes, matches, named_place
from logbook import Logbook, quoted_by_pilot
from pydantic import BaseModel

if TYPE_CHECKING:
    from bridge import Bridge


def flight_error(context, error):
    if isinstance(error, (ValueError, ConnectionError)):
        reason = str(error)
        readback = {
            "already airborne": "Le vaisseau est déjà en vol.",
            "already landed": "Le vaisseau est déjà posé.",
            "already parked": "Le vaisseau est déjà au sol.",
            "manoeuvre in progress": "Une manœuvre est déjà en cours.",
            "adjust course instead": "Le guidage est actif. Utilisez la consigne de vitesse plutôt que les gaz.",
            "no active course": "Aucun cap ni itinéraire en cours.",
            "arrival requires route": "Il faut une destination pour programmer le posé à l’arrivée.",
            "speed override required": "Cette consigne dépasse la limite de confort. Voulez-vous lever cette limite ?",
            "throttle interlock": "Le réglage des gaz est verrouillé dans cette phase de vol.",
            "equipment interlock": "Cet équipement est verrouillé dans cette phase de vol.",
            "pilot intervened; request expired": "Votre intervention a annulé cet ordre en attente.",
            "ship controls unavailable; take the pilot seat and close the flight handbook": "Les commandes sont indisponibles. Prenez le siège du pilote et fermez le manuel de vol.",
            "flight phase or extra data": "Le vaisseau a refusé la mise en route de cet itinéraire.",
        }.get(reason, reason)
        details = {"error": readback}
        if readback != reason:
            details["code"] = reason
        return json.dumps(details, ensure_ascii=False)
    return json.dumps({"error": "L’outil de bord est indisponible.", "type": type(error).__name__})


flight_tool = partial(function_tool, failure_error_function=flight_error)


@dataclass
class Cockpit:
    wire: "Bridge"
    book: Logbook
    epoch: int
    pilot_text: str = ""

    def instruments(self):
        return self.request("instruments")

    def request(self, text):
        status, _, value = self.wire.call(text).partition("\t")
        if status != "ok":
            raise ValueError(value or "Liaison de bord indisponible")
        return json.loads(value)

    def fly(self, command, *args):
        packet = " ".join(map(str, (command, self.epoch, *args)))
        try:
            result = self.request(packet)
        except (ValueError, ConnectionError) as error:
            self.book.log("flight", {"command": command, "arguments": args, "error": str(error)})
            raise
        self.book.log("flight", {"command": command, "arguments": args, "readback": result})
        return result

    def fly_route(self, points, land_at_end):
        return self.fly("route", int(land_at_end), len(points), *(v for point in points for v in point))

    def destination(self, state, name):
        try:
            return named_place(self.book, state, name)
        except ValueError:
            port = next((p for p in self.request("ports") if p["name"].casefold() == name.casefold()), None)
            if port is None:
                raise
            return port

    def map_centre(self, latitude, longitude, place):
        if (latitude is None) != (longitude is None) or (place.strip() and latitude is not None):
            raise ValueError("Choisissez un centre par son nom ou par une paire latitude-longitude.")
        if place.strip():
            target = self.destination(self.instruments(), place.strip())
            if target["body"] != -1:
                raise ValueError("Ce lieu est sur une lune. La carte géographique couvre Exolune.")
            latitude, longitude = target["lat"], target["lon"]
        if latitude is None:
            return "here"
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError("Coordonnées hors du domaine de la carte.")
        return f"point {latitude} {longitude}"


@flight_tool
def read_instruments(ctx: RunContextWrapper[Cockpit]) -> dict:
    """Read the current station and instruments. The observer is the player. A remote_ship is elsewhere. In shuttle_cabin with a running autopilot, guidance remains available away from the helm."""
    return ctx.context.instruments()


@flight_tool
def read_surroundings(ctx: RunContextWrapper[Cockpit]) -> dict:
    """Read the player's live position, mode of transport, ground height, altitude, season, calendar, local climate and weather, nearby settlement and rover guidance. Bodies 0..2 are airless moons 1..3. An annual mean is not the temperature now."""
    return ctx.context.request("observer")


@flight_tool
def read_programme(ctx: RunContextWrapper[Cockpit]) -> dict:
    """Read today's live briefing, observer, objective and available choices from any station. No decision or vehicle command. Use the returned id and revision for a reply."""
    return ctx.context.request("programme")


ProgrammeChoice = Literal["accept", "defer", "decline", "share", "continue"]


def _words(text):
    folded = unicodedata.normalize("NFKD", text.casefold())
    words = " ".join(re.findall(r"\w+", "".join(ch for ch in folded if not unicodedata.combining(ch))))
    # French speech recognition also returns « enmène-nous ». Normalize only
    # this verb, preserving the rest of the utterance for the consent checks.
    return re.sub(r"\benmene(r)?\b", r"emmene\1", words)


# A decision needs a complete, unambiguous reply. Matching only a quoted
# substring would authorise “j’accepte” inside “je n’ai pas dit j’accepte”.
# Keep consent separate from the scenario's own choices and transitions.
_REPLIES = {
    "accept": (r"(?:j accepte|je prends|je veux bien faire)(?: (?:la|cette) (?:mission|course))?"
               r"|je la prends|je les (?:emmene|transporte)|je veux bien les (?:emmener|transporter)"
               r"|je prends (?:le|ce) vol|i accept(?: the mission)?"),
    "defer": r"(?:on verra |on voit ca |a |maybe )?(?:plus tard|later)|pas maintenant|reporte(?: la mission)?|not now",
    "decline": r"je (?:refuse|decline|passe)(?: (?:la|cette) mission)?|non merci|sans moi|i decline(?: the mission)?|no thanks",
    "share": (r"(?:on prend|prenons) (?:un moment|le temps)|partageons ce moment|regardons ensemble"
              r"|(?:regardons|on regarde) (?:la planete|exolune)(?: ensemble)?|let s take a moment"),
    "continue": r"continu(?:e|ons)|on continue|poursuivons|on poursuit|let s continue|keep going",
}


def _decision_matches(choice, text, quote):
    reply = _words(text)
    if not reply or any(mark in text for mark in '?«»“”"') or reply != _words(quote):
        return False
    if choice in ("accept", "share", "continue"):
        reply = re.sub(r"^(?:oui |ouais |ok |d accord |yes )", "", reply)
    pattern = rf"(?:{_REPLIES[choice]})(?: s il te plait| s il vous plait| please| merci)?"
    return re.fullmatch(pattern, reply) is not None


@flight_tool
def answer_programme(
    ctx: RunContextWrapper[Cockpit], offer_id: str, revision: int, choice: ProgrammeChoice, quote: str
) -> dict:
    """Reply to a current offer or optional moment. Copy id and revision from read_programme and quote the entire current player utterance. This never flies, summons a vehicle or changes guidance."""
    cockpit = ctx.context
    if not _decision_matches(choice, cockpit.pilot_text, quote):
        raise ValueError("Je n’ai rien changé. Peux-tu préciser ton choix ?")
    current = cockpit.request("programme")
    if not (current.get("active") and current.get("id") == offer_id and current.get("revision") == revision
            and choice in current.get("choices", []) and re.fullmatch(r"[a-zA-Z0-9._-]+", offer_id)):
        raise ValueError("Ce choix n’est plus disponible. Demande-moi le programme actuel.")
    return cockpit.fly("decision", offer_id, revision, choice)


@flight_tool
def summon_vehicle(ctx: RunContextWrapper[Cockpit], vehicle: Literal["rover", "shuttle"],
                   landing: Literal["auto", "terrain", "pad"] = "auto") -> dict:
    """On explicit request while on foot, call a rover or the V9 to Exolune or a moon. Select terrain for off-pad V9 pickup or pad for a berth. An en_route vehicle is moving. Verify remote_ship.ramp_open in fresh instruments before announcing V9 boarding."""
    if vehicle == "rover" and landing != "auto":
        raise ValueError("Le choix du lieu de posé concerne la navette.")
    if landing != "auto":
        return ctx.context.fly("summon", vehicle, landing)
    return ctx.context.fly("summon", vehicle)


@flight_tool
def guide_rover(
    ctx: RunContextWrapper[Cockpit],
    action: Literal["home", "go", "stop"],
    destination: str = "",
    latitude: float | None = None,
    longitude: float | None = None,
    speed_kmh: float = 14.4,
) -> dict:
    """Engage local steering from the driver seat of either lunar rover (LVR-04 or LVR-06). Home goes to the starting parking spot. Stop brakes. Go needs a named lunar waypoint or coordinates in degrees on moon 1 and 3.6..21.6 km/h. The rover stops when blocked. Never use flight controls for the rover."""
    context = ctx.context
    named = destination.strip()
    if action in ("stop", "home"):
        if named or latitude is not None or longitude is not None:
            raise ValueError("Le retour et le freinage ne prennent pas de destination.")
        return context.fly("rover", action)
    if action != "go" or not 3.6 <= speed_kmh <= 21.6:
        raise ValueError("Le guidage accepte une vitesse de 3,6 à 21,6 km/h.")
    if named:
        if latitude is not None or longitude is not None:
            raise ValueError("Donnez un nom de lieu ou une paire de coordonnées.")
        point = context.destination(context.instruments(), named)
        if point["body"] != 0:
            raise ValueError("Cette destination se trouve sur un autre astre.")
        latitude, longitude = point["lat"], point["lon"]
    if latitude is None or longitude is None or not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("Indiquez le lieu ou les deux coordonnées de la destination sur la lune 1.")
    return context.fly("rover", "go", latitude, longitude, speed_kmh / 3.6)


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
def manoeuvre(ctx: RunContextWrapper[Cockpit], action: Literal["takeoff", "land", "hold", "cancel"]) -> dict:
    """Engage takeoff, landing here, powered hover or manual override. Readback is the current phase."""
    state = ctx.context.fly(action)
    confirmation = {
        "takeoff": "Procédure de décollage engagée.",
        "land": "Procédure d’atterrissage engagée.",
        "hold": "Maintien en vol stationnaire engagé.",
        "cancel": "Vous avez les commandes.",
    }[action]
    return {**state, "confirmation": confirmation}


@flight_tool
def set_throttle(ctx: RunContextWrapper[Cockpit], percent: float) -> dict:
    """Set explicit manual throttle from 0 to 100 percent. During guidance use adjust_guidance."""
    if not math.isfinite(percent) or not 0 <= percent <= 100:
        raise ValueError("Gaz attendus entre 0 et 100 %.")
    return ctx.context.fly("throttle", percent)


@flight_tool
def save_place(ctx: RunContextWrapper[Cockpit], name: str = "", use_pending: bool = False) -> dict:
    """Only on an explicit request to remember a location. Use the pilot's exact name or empty string to pin the current position and ask for a name. On the naming reply use_pending=true stores the original position."""
    state = ctx.context.instruments()
    return ctx.context.book.mark(state.get("observer", state), name, ctx.context.pilot_text, use_pending)


def lift_requested(cockpit, quote):
    # A speed or a heading by itself never authorises a change of policy.
    return bool(quote and any(c.isalpha() for c in quote)
                and quoted_by_pilot(quote, cockpit.pilot_text))


@flight_tool
def set_course(
    ctx: RunContextWrapper[Cockpit], heading_deg: float, clearance_m: float, speed_mps: float,
    lift_limit_quote: str | None = None,
) -> dict:
    """Start a new compass heading. This discards the destination. For normal flight pass null lift_limit_quote, including when given a speed. Only to remove a limit, quote the pilot's explicit waiver verbatim, e.g. 'sans limite'. Use adjust_guidance to change an active flight."""
    args = [heading_deg, clearance_m, speed_mps]
    if lift_requested(ctx.context, lift_limit_quote):
        args.append(1)
    return ctx.context.fly("heading", *args)


@flight_tool
def adjust_guidance(
    ctx: RunContextWrapper[Cockpit], clearance_m: float | None = None, speed_mps: float | None = None,
    land_at_end: bool | None = None, speed_override: bool | None = None, lift_limit_quote: str | None = None,
) -> dict:
    """Adjust a route or heading in place. Keep unspecified settings null. Clearance is metres above ground. Set land_at_end only for a route. To lift a comfort limit pass speed_override=true and the pilot's exact words waiving it in lift_limit_quote. A speed alone leaves both null. False restores normal limits."""
    if speed_override and not lift_requested(ctx.context, lift_limit_quote):
        raise ValueError("Voulez-vous lever la limite de confort ?")
    if all(value is None for value in (clearance_m, speed_mps, land_at_end, speed_override)):
        raise ValueError("Précisez la modification souhaitée.")
    if clearance_m is not None and not 15 <= clearance_m <= 1e6:
        raise ValueError("La garde au sol doit être comprise entre 15 et 1 000 000 m.")
    if speed_mps is not None and not (math.isfinite(speed_mps) and speed_mps >= 1):
        raise ValueError("Pour arrêter la navette, demandez un vol stationnaire.")
    return ctx.context.fly("adjust", -1 if clearance_m is None else clearance_m,
                           -1 if speed_mps is None else speed_mps,
                           -1 if land_at_end is None else int(land_at_end),
                           -1 if speed_override is None else int(speed_override))


@flight_tool
async def wait_for_phase(
    ctx: RunContextWrapper[Cockpit], phase: Literal["airborne", "parked", "holding", "arrived"]
) -> dict:
    """Wait up to 25 seconds for a native flight phase when a subsequent order depends on completion."""
    for attempt in range(26):
        state = ctx.context.instruments()
        if state.get("at_helm") is False:
            raise ValueError("Reprenez place aux commandes pour suivre cette manœuvre.")
        reached = {
            "airborne": state["phase"] == "flight" and state["autopilot"] != "departure",
            "parked": state["phase"] == "parked",
            "holding": state["autopilot"] == "hold" and state["speed_mps"] < 0.3,
            "arrived": state["outcome"] in ("arrived", "landed"),
        }[phase]
        if (
            reached
            or attempt == 25
            or state["outcome"] in ("no_landing_site", "landed_off_target", "manual_control")
        ):
            return {"reached": reached, "instruments": state}
        await asyncio.sleep(1)


@flight_tool
def set_equipment(
    ctx: RunContextWrapper[Cockpit], part: Literal["wings", "gear", "airbrake", "hatch"], deployed: bool
) -> dict:
    """Set a shuttle equipment target. The ship enforces its phase, wing protection and hatch interlocks."""
    parts = ("wings", "gear", "airbrake", "hatch")
    return ctx.context.fly("equipment", parts.index(part), int(deployed))


@flight_tool
def call_radio(ctx: RunContextWrapper[Cockpit]) -> dict:
    """Use the game radio or request mission departure clearance when available."""
    return ctx.context.fly("radio")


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


def _mission_flight_order(text, destination, land_at_end):
    # Never turn an answer to a programme question into an order to take off.
    # Require the pilot to ask for navigation in this turn, even on a retry.
    words = _words(text)
    if not words or re.search(r"\b(?:ne|n|non|pas|jamais|sans|annule|stop|no|not|don t|never|si|if)\b", words):
        return False
    target = _words(destination or "")
    if not re.search(r"\b(?:mission|destination)\b", words) and not (target and f" {target} " in f" {words} "):
        return False
    if land_at_end and not re.search(r"\b(?:pose|poser|atterris|atterrir|atterrissage|land|touch down)\b", words):
        return False
    return bool(re.match(
        r"^(?:vas y |peux tu |pourrais tu |please |can you )?"
        r"(?:emmene|amene|conduis|rejoins|vole|allons|partons|decolle|cap sur|"
        r"(?:active|engage|lance|mets) (?:(?:le|l) )?(?:guidage|pilote automatique|autopilote)|"
        r"fly|take (?:me|us)|engage autopilot)\b", words))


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
    """Fly to a saved place, port, explicit visit or exact search reference. For an explicit order to fly to the active mission target use destination="@mission". For discovery leave destination empty and combine landscape with backdrop (tropical_beach + mountainside for a tropical beach backed by mountains). Keep every requested constraint. Hover unless asked to land."""
    cockpit = ctx.context
    state = cockpit.instruments()
    destination = destination.strip()
    if destination:
        if destination == "@mission":
            # The live pad is authoritative. Looking up the mission title in
            # the pilot's log might select a user bookmark on a different body.
            mission = state.get("mission")
            if not mission or not state.get("mission_active"):
                raise ValueError("Aucune destination de mission active à ce poste.")
            if not _mission_flight_order(cockpit.pilot_text, mission.get("destination_name", ""), land_at_end):
                raise ValueError("Précise le trajet vers la destination de la mission et si tu veux qu’on se pose.")
            target = {**mission, "name": mission.get("destination_name") or "la destination de la mission"}
        else:
            target = cockpit.destination(state, destination)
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
    point = [target["body"], target["lat"], target["lon"], target["ground_m"]]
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


class CockpitSession(SQLiteSession):
    async def get_items(self, limit=None):
        # Keep whole turns. An orphaned function result is invalid input to the Responses API.
        history = await super().get_items(limit=limit if limit is not None else 96)
        starts = [i for i, item in enumerate(history) if item.get("role") == "user"]
        if not starts:
            return []
        return history[starts[max(0, len(starts) - 8)] :]


TOOLS = [
    read_instruments,
    read_surroundings,
    read_programme,
    answer_programme,
    summon_vehicle,
    guide_rover,
    read_planet_map,
    read_weather_bulletin,
    manoeuvre,
    set_throttle,
    set_course,
    adjust_guidance,
    wait_for_phase,
    set_equipment,
    call_radio,
    save_place,
    list_places,
    list_spaceports,
    search_landscapes,
    previous_survey,
    fly_to_place,
    create_route,
    list_routes,
    follow_route,
    recall_log,
]


def tool_contract():
    return [{"name": t.name, "description": t.description, "parameters": t.params_json_schema} for t in TOOLS]


def conversation_input(history, new_items):
    # Carry the pilot's words and spoken answers across providers. Tool IDs belong to one backend.
    # The complete tool records stay in SQLite and flight readbacks are searchable through recall_log.
    messages = []
    for item in history:
        role = item.get("role")
        if role in ("user", "assistant"):
            content = item.get("content", "")
            if isinstance(content, list):
                content = "\n".join(part["text"] for part in content if isinstance(part.get("text"), str))
            if content:
                item.clear()
                item.update(role=role, content=content)
                messages.append(item)
    return messages + new_items


async def respond(client, profile, context, session, text):
    skills = Path(__file__).with_name("skills")
    procedures = "\n\n".join(path.read_text(encoding="utf-8") for path in sorted(skills.glob("*.md")))
    responses = profile.protocol == "responses"
    adapter = OpenAIResponsesModel if responses else OpenAIChatCompletionsModel
    agent = Agent(
        name="Exolune",
        instructions=procedures,
        model=adapter(profile.model, client),
        tools=TOOLS,
        model_settings=ModelSettings(parallel_tool_calls=False, store=False if responses else None),
    )
    result = await Runner.run(
        agent,
        text,
        context=context,
        session=session,
        max_turns=12,
        run_config=RunConfig(tracing_disabled=True, session_input_callback=conversation_input),
    )
    return str(result.final_output)
