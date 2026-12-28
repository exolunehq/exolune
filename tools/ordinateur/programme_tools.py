"""The model selects a story action. The game validates and applies it."""

from typing import Literal

from agents import RunContextWrapper
from cockpit import Cockpit, flight_tool


@flight_tool
def read_programme(ctx: RunContextWrapper[Cockpit]) -> dict:
    """Read today's live briefing, observer, objective and available choices from any station. No decision or vehicle command. Use the returned id and revision for a reply."""
    return ctx.context.request("programme")


ProgrammeChoice = Literal["accept", "defer", "decline", "share", "continue"]


@flight_tool
def answer_programme(
    ctx: RunContextWrapper[Cockpit], offer_id: str, revision: int, choice: ProgrammeChoice
) -> dict:
    """Record the player's decision about the current offer or shared moment. Use the live programme id, revision and an available choice. This changes only the story, never the vehicle or guidance."""
    cockpit = ctx.context
    current = cockpit.request("programme")
    if not (current.get("active") and current.get("id") == offer_id and current.get("revision") == revision
            and choice in current.get("choices", [])):
        raise ValueError("Ce choix n’est plus disponible dans le programme actuel.")
    return cockpit.fly("decision", offer_id, revision, choice)


@flight_tool
def start_departure_step(ctx: RunContextWrapper[Cockpit], action: Literal["passengers", "cabin", "engines"]) -> dict:
    """Start one requested departure checklist item without taking off. Read instruments first. Match mission.checklist_action. Passengers calls the crew to board, cabin prepares the cabin, engines starts the engines. Use set_equipment for the hatch or call_radio for clearance. Read progress before continuing."""
    return ctx.context.fly("checklist", action)
