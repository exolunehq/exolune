"""Offline agent contract check. No game, API key, audio hardware or network required."""
import asyncio
import json
from pathlib import Path
import sys
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ordinateur"))

from agents.tool_context import ToolContext
import pilot


class Wire:
    def __init__(self):
        self.commands = []

    def call(self, cmd):
        observer = {"airless": True, "body": 0, "station": "walk", "altitude_m": 354}
        if cmd == "observer":
            result = observer
        elif cmd == "instruments":
            result = {**observer, "observer": observer, "at_helm": False, "remote_ship": {"body": -1}}
        else:
            self.commands.append(cmd)
            if cmd.split()[1] != "42":
                return "error\tpilot intervened; request expired"
            result = {"status": "accepted"}
        return "ok\t" + json.dumps(result)


async def check():
    wire = Wire()
    book = Mock()
    deck = pilot.Cockpit(wire, book, 42)
    contract = {spec["name"]: spec["parameters"] for spec in pilot.tool_contract()}
    assert {"read_surroundings", "summon_vehicle", "guide_rover", "fly_to_place", "manoeuvre"} <= contract.keys()

    async def invoke(tool, **params):
        args = json.dumps(params)
        ctx = ToolContext(context=deck, tool_name=tool.name, tool_call_id="mock", tool_arguments=args)
        return await tool.on_invoke_tool(ctx, args)

    assert (await invoke(pilot.read_surroundings))["altitude_m"] == 354
    legacy = await invoke(pilot.read_instruments)
    assert legacy["body"] == 0 and legacy["remote_ship"]["body"] == -1
    assert legacy["observer"]["altitude_m"] == 354 and not legacy["at_helm"]
    assert "error" in json.loads(await invoke(pilot.wait_for_phase, phase="airborne"))
    report = await invoke(pilot.read_weather_bulletin, language="fr")
    assert "atmosphère" in report
    await invoke(pilot.summon_vehicle, vehicle="shuttle")
    await invoke(pilot.summon_vehicle, vehicle="rover")
    await invoke(pilot.guide_rover, action="home")
    await invoke(pilot.guide_rover, action="stop")
    await invoke(pilot.guide_rover, action="go", latitude=20.5, longitude=-40.1, speed_kmh=18.)
    deck.destination = lambda *args: {"body": 0, "lat": 12.5, "lon": -8.3}
    await invoke(pilot.guide_rover, action="go", destination="Site")
    assert wire.commands == [
        "summon 42 shuttle", "summon 42 rover", "rover 42 home", "rover 42 stop",
        "rover 42 go 20.5 -40.1 5.0", "rover 42 go 12.5 -8.3 4.0",
    ], wire.commands

    deck.destination = lambda *args: {"body": -1, "lat": 1., "lon": 2.}
    for params in (
        {"destination": "Site"},
        {"latitude": 1.},
        {"latitude": 0., "longitude": float("nan")},
        {"latitude": 1., "longitude": 2., "speed_kmh": 99.},
        {"latitude": 1., "longitude": 2., "destination": "Site"},
    ):
        result = await invoke(pilot.guide_rover, action="go", **params)
        assert "error" in json.loads(result), result
    assert len(wire.commands) == 6
    deck.epoch = 41
    expired = await invoke(pilot.summon_vehicle, vehicle="rover")
    assert json.loads(expired)["code"] == "pilot intervened; request expired"
    assert book.log.call_count == 7
    deck.epoch = 42
    await invoke(pilot.guide_rover, action="home", rover_id=2)
    await invoke(pilot.drive_rover, rover_id=1, throttle=.4, steering=-.2, seconds=3)
    await invoke(pilot.pilot_ship, forward_mps=12, right_mps=-2, up_mps=4, seconds=.5)
    assert wire.commands[-3:] == ["rover 42 id 2 home", "rover 42 id 1 drive 0.4 -0.2 3.0",
                                  "velocity 42 12.0 -2.0 4.0 0.5"]
    for tool, params in [
        (pilot.drive_rover, dict(rover_id=0, throttle=1, steering=0, seconds=1)),
        (pilot.drive_rover, dict(throttle=0, steering=-1.1, seconds=1)),
        (pilot.pilot_ship, dict(forward_mps=40, right_mps=40, up_mps=0, seconds=1)),
        (pilot.pilot_ship, dict(forward_mps=0, right_mps=0, up_mps=1, seconds=6)),
    ]:
        assert "error" in json.loads(await invoke(tool, **params))
    assert len(wire.commands) == 10


if __name__ == "__main__":
    asyncio.run(check())
    print("PASS: live observer, lunar weather, vehicle calls, rover guidance and rejected orders.")
