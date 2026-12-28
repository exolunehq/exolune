"""Vehicle observations, sustained guidance and short direct controls."""

import asyncio
import math
from typing import Literal

from agents import RunContextWrapper
from cockpit import Cockpit, flight_tool


@flight_tool
def read_instruments(ctx: RunContextWrapper[Cockpit]) -> dict:
    """Read the current station and instruments. The observer is the player. A remote_ship is elsewhere. In shuttle_cabin with a running autopilot, guidance remains available away from the helm."""
    return ctx.context.instruments()


@flight_tool
def list_vehicles(ctx: RunContextWrapper[Cockpit]) -> dict:
    """Read the loaded ship and each accessible lunar rover with its unique rover_id, position, speed, occupancy and active guidance. Use this to select vehicles, observe progress or verify a direct command."""
    return ctx.context.request("vehicles")


@flight_tool
def pilot_ship(ctx: RunContextWrapper[Cockpit], forward_mps: float, right_mps: float, up_mps: float, seconds: float) -> dict:
    """Directly command a velocity for 0.1 to 5 seconds at the helm in flight. Signed m/s along the initial horizontal heading, right and local up, total at most 50 m/s. Replaces guidance and then brakes to hover. Read instruments to observe motion."""
    if not (0.1 <= seconds <= 5 and math.hypot(forward_mps, right_mps, up_mps) <= 50):
        raise ValueError("Pilotage direct limité à 50 m/s et de 0,1 à 5 secondes.")
    return ctx.context.fly("velocity", forward_mps, right_mps, up_mps, seconds)


def rover_command(cockpit, rover_id, action, *args):
    if rover_id is None:
        return cockpit.fly("rover", action, *args)
    if rover_id < 1:
        raise ValueError("Identifiant de rover invalide.")
    return cockpit.fly("rover", "id", rover_id, action, *args)


@flight_tool
def drive_rover(ctx: RunContextWrapper[Cockpit], throttle: float, steering: float, seconds: float,
                rover_id: int | None = None) -> dict:
    """Drive a lunar rover directly for 0.1 to 5 seconds, then brake. Throttle -1 reverse to +1 forward. Steering -1 left to +1 right. Use the rover_id from list_vehicles or null at its wheel. Replaces only this rover's guidance."""
    if not (0.1 <= seconds <= 5 and -1 <= throttle <= 1 and -1 <= steering <= 1):
        raise ValueError("Commandes du rover entre −1 et 1 pendant 0,1 à 5 secondes.")
    return rover_command(ctx.context, rover_id, "drive", throttle, steering, seconds)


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
    rover_id: int | None = None,
) -> dict:
    """Guide one lunar rover. Use its rover_id from list_vehicles for remote driving or null at the wheel. Other rovers keep their orders. Home goes to the starting parking spot. Stop brakes. Go needs a named lunar waypoint or coordinates in degrees on moon 1 and 3.6..21.6 km/h. The rover stops when blocked. Never use flight controls for the rover."""
    context = ctx.context
    named = destination.strip()
    if action in ("stop", "home"):
        if named or latitude is not None or longitude is not None:
            raise ValueError("Le retour et le freinage ne prennent pas de destination.")
        return rover_command(context, rover_id, action)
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
    return rover_command(context, rover_id, "go", latitude, longitude, speed_kmh / 3.6)


@flight_tool
def manoeuvre(ctx: RunContextWrapper[Cockpit], action: Literal["takeoff", "land", "hold", "cancel"]) -> dict:
    """Takeoff alone ends in hover. Use fly_mission for a delegated mission flight. Other actions are landing here, powered hover or manual override."""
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
def set_course(
    ctx: RunContextWrapper[Cockpit], heading_deg: float, clearance_m: float, speed_mps: float,
    speed_override: bool = False,
) -> dict:
    """Start a new compass heading. This discards the destination. Use normal limits unless the pilot expressly waives the comfort limit. Use adjust_guidance to change an active flight."""
    args = [heading_deg, clearance_m, speed_mps]
    if speed_override:
        args.append(1)
    return ctx.context.fly("heading", *args)


@flight_tool
def adjust_guidance(
    ctx: RunContextWrapper[Cockpit], clearance_m: float | None = None, speed_mps: float | None = None,
    land_at_end: bool | None = None, speed_override: bool | None = None,
) -> dict:
    """Adjust a route or heading in place. Keep unspecified settings null. Clearance is metres above ground. Set land_at_end only for a route. Set speed_override true only for an express waiver of comfort limits, false to restore them. A speed alone leaves the policy unchanged."""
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
