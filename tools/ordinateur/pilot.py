"""Compose the game tool catalogue and run local SDK conversations."""

import asyncio
from pathlib import Path

from agents import Agent, ModelSettings, RunConfig, Runner, SQLiteSession
from agents.models.openai_chatcompletions import OpenAIChatCompletionsModel
from agents.models.openai_responses import OpenAIResponsesModel
from cockpit import Cockpit, ToolCatalog
from navigation_tools import (
    create_route, fly_mission, fly_to_place, follow_route, list_places, list_routes, list_spaceports,
    previous_survey, read_planet_map, read_surroundings, read_weather_bulletin, recall_log,
    save_place, search_landscapes,
)
from programme_tools import answer_programme, read_programme, start_departure_step
from room_protocol import programme_instructions
from vehicle_tools import (
    adjust_guidance, call_radio, drive_rover, guide_rover, list_vehicles, manoeuvre, pilot_ship,
    read_instruments, set_course, set_equipment, set_throttle, summon_vehicle, wait_for_phase,
)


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
    fly_mission,
    start_departure_step,
    list_vehicles,
    summon_vehicle,
    guide_rover,
    drive_rover,
    pilot_ship,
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


CATALOG = ToolCatalog(TOOLS)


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


async def respond(client, profile, context: Cockpit, session, text):
    skills = Path(__file__).with_name("skills")
    procedures = "\n\n".join(path.read_text(encoding="utf-8") for path in sorted(skills.glob("*.md")))
    responses = profile.protocol == "responses"
    adapter = OpenAIResponsesModel if responses else OpenAIChatCompletionsModel
    agent = Agent(
        name="Exolune",
        instructions=procedures + programme_instructions(await asyncio.to_thread(context.programme_context)),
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
