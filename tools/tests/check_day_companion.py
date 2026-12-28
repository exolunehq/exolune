"""Run the programme tools offline. Add --hosted in the LiveKit test environment for an in-process RPC round trip."""

import argparse
import asyncio
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from agents.tool_context import ToolContext

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ordinateur"))
import pilot
from logbook import Logbook


class Deck:
    def __init__(self):
        self.programme = {
            "active": True, "id": "test-day", "revision": 7, "title": "Passage",
            "choices": ["accept", "defer", "decline"], "stage": "offer",
            "briefing": "Un trajet est disponible.", "objective": "Répondre",
            "observer": {"mode": "walk", "body": -1},
        }
        self.instruments = {"at_helm": False, "observer": self.programme["observer"]}
        self.orders = []

    def call(self, message):
        if message == "programme":
            return "ok\t" + json.dumps(self.programme)
        if message == "instruments":
            return "ok\t" + json.dumps(self.instruments)
        op, epoch, *args = message.split()
        if epoch != "32":
            return "error\tpilot intervened; request expired"
        if op == "decision":
            assert args[:2] == [self.programme["id"], str(self.programme["revision"])]
            assert args[2] in self.programme["choices"] and len(args) == 3
            self.orders.append(message)
            self.programme["revision"] += 1
            self.programme["choices"] = []
            return "ok\t" + json.dumps(self.programme)
        assert op == "route"
        self.orders.append(message)
        return 'ok\t{"autopilot":"departure","phase":"parked","outcome":"accepted"}'


async def invoke(cockpit, tool, **params):
    args = json.dumps(params)
    ctx = ToolContext(context=cockpit, tool_name=tool.name, tool_call_id="test", tool_arguments=args)
    result = await tool.on_invoke_tool(ctx, args)
    return json.loads(result) if isinstance(result, str) else result


def offer(choice="accept"):
    return dict(offer_id="test-day", revision=7, choice=choice)


def board(wire):
    wire.instruments = {
        "at_helm": True, "mission_active": True,
        "mission": {"name": "Passage", "destination_name": "Aire B",
                    "body": 1, "lat": 3.25, "lon": -8.125, "ground_m": 180},
    }


async def local(book):
    wire = Deck()
    cockpit = pilot.Cockpit(wire, book, 32)
    assert set(pilot.answer_programme.params_json_schema["properties"]) == set(offer())
    assert set(vars(cockpit)) == {"wire", "book", "epoch"}
    day = await invoke(cockpit, pilot.read_programme)
    assert day == wire.programme and day["observer"]["mode"] == "walk"
    assert cockpit.programme_context() == {k: v for k, v in day.items() if k != "observer"}
    for changes in (dict(offer_id="old"), dict(offer_id="test-day 7 accept"), dict(revision=6),
                    dict(choice="continue")):
        assert "error" in await invoke(cockpit, pilot.answer_programme, **(offer() | changes))
    wire.programme["active"] = False
    assert "error" in await invoke(cockpit, pilot.answer_programme, **offer())
    wire.programme["active"] = True
    cockpit.epoch = 31
    assert (await invoke(cockpit, pilot.answer_programme, **offer()))["code"].endswith("expired")
    cockpit.epoch = 32
    assert not wire.orders
    accepted = await invoke(cockpit, pilot.answer_programme, **offer())
    assert accepted["revision"] == 8
    assert "error" in await invoke(cockpit, pilot.answer_programme, **offer())
    assert wire.orders == ["decision 32 test-day 7 accept"]
    flight = {"destination": "@mission", "land_at_end": True}
    assert "error" in await invoke(cockpit, pilot.fly_to_place, **flight)
    board(wire)
    result = await invoke(cockpit, pilot.fly_to_place, **flight)
    assert result["destination"] == "Aire B" and result["destination_body"] == 1
    assert wire.orders[-1] == "route 32 1 1 1 3.25 -8.125 180"
    await invoke(cockpit, pilot.fly_to_place, destination="@mission")
    assert wire.orders[-1] == "route 32 0 1 1 3.25 -8.125 180"
    for choice in ("accept", "defer", "decline", "share", "continue"):
        wire = Deck()
        wire.programme["choices"] = [choice]
        await invoke(pilot.Cockpit(wire, book, 32), pilot.answer_programme, **offer(choice))
        assert wire.orders == [f"decision 32 test-day 7 {choice}"]
    print("PASS: structured decisions, stale offer, station change, duplicate reply, separate flight to live pad.")


async def hosted(book):
    import hosted_agent
    from hosted_client import HostedClient
    from room_protocol import TOOL, RESULT

    wire = Deck()
    client = HostedClient(wire, book, None, None)
    client.agent, client.turn, client.epoch = "agent", "turn", 32
    agent = hosted_agent.DeckSession(None, "player", SimpleNamespace(on=lambda *_: None))
    agent.active, agent.handle = client.turn, object()
    ctx = SimpleNamespace(speech_handle=agent.handle)

    # The tool link has no transcript, including before the voice transcript is delivered.
    async def perform_rpc(*, destination_identity, method, payload, response_timeout):
        assert destination_identity == "player" and method == TOOL and not client.heard
        assert "heard" not in json.loads(payload)
        return await client.use_tool(SimpleNamespace(caller_identity="agent", payload=payload))

    async def send_text(value, *, topic, attributes, destination_identities):
        assert topic == RESULT and destination_identities == ["agent"]
        agent.results[attributes["id"]].set_result(json.loads(value))

    agent.room = SimpleNamespace(local_participant=SimpleNamespace(perform_rpc=perform_rpc))
    client.room = SimpleNamespace(local_participant=SimpleNamespace(send_text=send_text))
    agent.agent = SimpleNamespace(update_tools=AsyncMock(), update_chat_ctx=AsyncMock(), update_instructions=AsyncMock())
    agent.procedures = "Base"
    await agent.apply_control({"op": "hello", "discover_tools": True})
    tools = {t.info.name: t for t in agent.agent.update_tools.await_args.args[0]}
    assert agent.discovered and tools.keys() == pilot.CATALOG.by_name.keys()
    assert json.loads(await tools["read_programme"]({}, ctx)) == wire.programme
    assert json.loads(await tools["answer_programme"](offer(), ctx))["revision"] == 8
    try:
        await tools["answer_programme"](offer(), ctx)
        raise AssertionError("Stale choice accepted")
    except hosted_agent.llm.ToolError:
        pass
    assert wire.orders == ["decision 32 test-day 7 accept"]
    board(wire)
    await tools["fly_to_place"]({"destination": "@mission", "land_at_end": False}, ctx)
    assert wire.orders[-1] == "route 32 0 1 1 3.25 -8.125 180"
    assert await client.use_tool(SimpleNamespace(caller_identity="other", payload="{}")) == "refused"
    assert await client.use_tool(SimpleNamespace(caller_identity="agent", payload=json.dumps(
        {"id": "stale", "turn": "past", "method": "tools/call", "params": {"name": "read_programme"}}))) == "refused"
    agent.session = Mock()
    agent.finish = AsyncMock()
    for op, stage in (("text", "matin"), ("voice", "demande"), ("text", "libre")):
        agent.active = ""
        request = dict(op=op, turn=stage, text="Peut-être", programme={"stage": stage})
        assert await agent.apply_control(request) == "ok"
        instructions = agent.agent.update_instructions.await_args.args[0]
        assert instructions == "Base" + pilot.programme_instructions(request["programme"])
        if agent.processing:
            await agent.processing
    print("PASS: LiveKit discovery, typed calls, errors, fresh text and voice context in the same room.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hosted", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        book = Logbook(Path(work))
        asyncio.run(local(book))
        if args.hosted:
            asyncio.run(hosted(book))
