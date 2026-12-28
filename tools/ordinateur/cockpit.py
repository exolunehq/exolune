"""Game-side tool context and transport adapters. This boundary receives no dialogue."""

import json
import math
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from agents import function_tool
from agents.tool_context import ToolContext
from cartography import named_place
from logbook import Logbook
from mcp import types as mcp
from room_protocol import encode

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
            "flight phase or extra data": "Le vaisseau a refusé la mise en route de cet itinéraire.",
        }.get(reason, reason)
        details = {"error": readback}
        if readback != reason:
            details["code"] = reason
        return json.dumps(details, ensure_ascii=False)
    return json.dumps({"error": "L’outil de bord est indisponible.", "type": type(error).__name__})


flight_tool = partial(function_tool, failure_error_function=flight_error)


def following_mission(state):
    """Compare the active fix with the live pad in the same body frame."""
    target = state.get("mission")
    return bool(target and state.get("autopilot") in ("departure", "route", "landing")
                and state.get("leg") == state.get("legs") == 1
                and state.get("target_body") == target["body"]
                and all(math.isclose(state["target_" + k], target[k], abs_tol=1e-8, rel_tol=0)
                        for k in ("lat", "lon")))


@dataclass
class Cockpit:
    wire: "Bridge"
    book: Logbook
    epoch: int

    def instruments(self):
        return self.request("instruments")

    def programme_context(self):
        """Scene facts for the model, including announcements made outside the chat."""
        try:
            day = self.request("programme")
        except (ConnectionError, ValueError):
            return None
        context = {key: day[key] for key in ("active", "id", "revision", "title", "stage",
                                            "briefing", "objective", "choices", "passengers_waiting",
                                            "passengers_total", "passengers_aboard", "traffic") if key in day}
        if day.get("active"):
            try:
                state = self.instruments()
            except (ConnectionError, ValueError):
                return context
            if state.get("mission_active"):
                flight = {key: state[key] for key in ("at_helm", "can_delegate_route", "phase", "autopilot",
                                                      "legs", "land_at_end", "target_body", "hatch", "speed_mps",
                                                      "clearance_m", "vertical_mps") if key in state}
                flight["station"] = state.get("observer", {}).get("mode")
                flight["following_mission_route"] = following_mission(state)
                flight["hatch_target"] = state.get("equipment_targets", {}).get("hatch")
                mission = state["mission"]
                flight.update({k: mission[k] for k in ("destination_name", "body", "checklist_action",
                                                       "checklist_running", "passengers_total",
                                                       "passengers_aboard") if k in mission})
                context["flight"] = flight
        return context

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


class ToolCatalog:
    """One set of executable tools for the desktop SDK and the private LiveKit link."""

    def __init__(self, tools):
        self.by_name = {tool.name: tool for tool in tools}
        if len(self.by_name) != len(tools):
            raise ValueError("Duplicate game tool name")

    def list_tools(self):
        return mcp.ListToolsResult(tools=[
            mcp.Tool(name=t.name, description=t.description, inputSchema=t.params_json_schema)
            for t in self.by_name.values()
        ])

    async def call_tool(self, cockpit, call_id, params):
        request = mcp.CallToolRequestParams.model_validate(params)
        tool = self.by_name[request.name]
        payload = encode(request.arguments or {})
        ctx = ToolContext(context=cockpit, tool_name=request.name, tool_call_id=call_id, tool_arguments=payload)
        result = await tool.on_invoke_tool(ctx, payload)
        # Agents SDK wraps tool errors in a JSON string.
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except ValueError:
                pass
        structured = result if isinstance(result, dict) else None
        return mcp.CallToolResult(
            content=[mcp.TextContent(type="text", text=result if isinstance(result, str) else encode(result))],
            structuredContent=structured,
            isError=bool(structured and "error" in structured),
        )
