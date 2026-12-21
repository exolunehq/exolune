"""Run the programme tools offline. Add --hosted in the LiveKit test environment for an in-process RPC round trip."""

import argparse
import asyncio
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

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


async def invoke(cockpit, tool, text="", **params):
    cockpit.pilot_text = text
    args = json.dumps(params)
    ctx = ToolContext(context=cockpit, tool_name=tool.name, tool_call_id="test", tool_arguments=args)
    result = await tool.on_invoke_tool(ctx, args)
    return json.loads(result) if isinstance(result, str) else result


def offer(choice="accept", quote="J'accepte la mission"):
    return dict(offer_id="test-day", revision=7, choice=choice, quote=quote)


def board(wire):
    wire.instruments = {
        "at_helm": True, "mission_active": True,
        "mission": {"name": "Passage", "destination_name": "Aire B",
                    "body": 1, "lat": 3.25, "lon": -8.125, "ground_m": 180},
    }


async def local(book):
    wire = Deck()
    cockpit = pilot.Cockpit(wire, book, 32)
    day = await invoke(cockpit, pilot.read_programme)
    assert day == wire.programme and day["observer"]["mode"] == "walk"
    for text in ("", "Oui", "Je n'accepte pas", "Je refuse", "Je n'ai pas dit j'accepte la mission",
                 "Si je les emmène", "Je les emmène pas", "OK", "Je les emmène ou pas ?",
                 "J'accepte la mission ?", "J’accepte la mission, ou plutôt je refuse.", "Si j’accepte la mission"):
        for params in (offer(), offer(quote=text)):
            assert "error" in await invoke(cockpit, pilot.answer_programme, text, **params)
    yes = "J’accepte la mission."
    for changes in (dict(offer_id="old"), dict(offer_id="test-day 7 accept"), dict(revision=6)):
        assert "error" in await invoke(cockpit, pilot.answer_programme, yes, **(offer() | changes))
    assert "error" in await invoke(cockpit, pilot.answer_programme, "On continue", **offer("continue", "On continue"))
    wire.programme["active"] = False
    assert "error" in await invoke(cockpit, pilot.answer_programme, yes, **offer())
    wire.programme["active"] = True
    cockpit.epoch = 31
    assert (await invoke(cockpit, pilot.answer_programme, yes, **offer()))["code"].endswith("expired")
    cockpit.epoch = 32
    assert not wire.orders
    accepted = await invoke(cockpit, pilot.answer_programme, yes, **offer())
    assert accepted["revision"] == 8
    assert "error" in await invoke(cockpit, pilot.answer_programme, yes, **offer())
    assert wire.orders == ["decision 32 test-day 7 accept"]

    order = "Emmène-nous à destination de la mission et pose-toi."
    flight = {"destination": "@mission", "land_at_end": True}
    assert "error" in await invoke(cockpit, pilot.fly_to_place, order, **flight)
    board(wire)
    for text in (yes, "", "Ne lance pas le pilote automatique", "Quelle est la destination ?",
                 "Emmène-nous à destination de la mission mais ne te pose pas.",
                 "Emmène-nous à destination.", "Emmène-moi à la plage et pose-toi.",
                 "Ne nous enmène pas à destination de la mission et ne te pose pas.",
                 "Enmène-nous à destination de la mission sans atterrir."):
        assert "error" in await invoke(cockpit, pilot.fly_to_place, text, **flight)
    assert wire.orders == ["decision 32 test-day 7 accept"]
    result = await invoke(cockpit, pilot.fly_to_place, order, **flight)
    assert result["destination"] == "Aire B" and result["destination_body"] == 1
    assert wire.orders[-1] == "route 32 1 1 1 3.25 -8.125 180"
    await invoke(cockpit, pilot.fly_to_place, "Enmène-nous à destination de la mission et pose-toi,", **flight)
    assert wire.orders[-2:] == ["route 32 1 1 1 3.25 -8.125 180"] * 2
    await invoke(cockpit, pilot.fly_to_place, "Active l’autopilote vers Aire B.", destination="@mission")
    assert wire.orders[-1] == "route 32 0 1 1 3.25 -8.125 180"

    for choice, text in [("defer", "Plus tard"), ("decline", "Non merci"), ("defer", "Plus tard, merci"),
                         ("accept", "Oui, je les emmène."), ("accept", "Ouais, je veux bien les emmener."),
                         ("share", "Regardons la planète ensemble."),
                         ("share", "Prenons un moment"), ("continue", "On continue.")]:
        wire = Deck()
        wire.programme["choices"] = [choice]
        await invoke(pilot.Cockpit(wire, book, 32), pilot.answer_programme, text, **offer(choice, text))
        assert wire.orders == [f"decision 32 test-day 7 {choice}"]
    print("PASS: day, explicit answers, stale offer, station change, duplicate reply, separate flight to live pad.")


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

    # Deliver the call before the transcript reaches the player. The server
    # must forward the current words for tools that require explicit consent.
    async def perform_rpc(*, destination_identity, method, payload, response_timeout):
        assert destination_identity == "player" and method == TOOL and not client.heard
        return await client.use_tool(SimpleNamespace(caller_identity="agent", payload=payload))

    async def send_text(value, *, topic, attributes, destination_identities):
        assert topic == RESULT and destination_identities == ["agent"]
        agent.results[attributes["id"]].set_result(json.loads(value))

    agent.room = SimpleNamespace(local_participant=SimpleNamespace(perform_rpc=perform_rpc))
    client.room = SimpleNamespace(local_participant=SimpleNamespace(send_text=send_text))
    manifest = json.loads(json.dumps(pilot.tool_contract()))
    tools = {schema["name"]: agent.tool(schema) for schema in manifest}
    assert len(tools) == len(manifest) and tools.keys() == client.tools.keys()
    assert json.loads(await tools["read_programme"]({}, ctx)) == wire.programme
    agent.pilot_text = "J’accepte la mission"
    assert json.loads(await tools["answer_programme"](offer(), ctx))["revision"] == 8
    assert wire.orders == ["decision 32 test-day 7 accept"]
    board(wire)
    agent.pilot_text = "Engage le pilote automatique vers la destination de la mission"
    await tools["fly_to_place"]({"destination": "@mission", "land_at_end": False}, ctx)
    assert wire.orders[-1] == "route 32 0 1 1 3.25 -8.125 180"

    # A weather shortcut must not discard the daily briefing on a combined question.
    async def compose(*_):
        yield "combined"

    async def spoken(*messages):
        ctx = SimpleNamespace(items=messages)
        return [s async for s in hosted_agent.FlightAgent.llm_node(None, ctx, [], None)]

    llm = hosted_agent.llm
    briefing = llm.FunctionCallOutput(name="read_programme", call_id="a", output="{}", is_error=False)
    forecast = llm.FunctionCallOutput(name="read_weather_bulletin", call_id="b", output="Ciel clair", is_error=False)
    question = llm.ChatMessage(role="user", content=["Et la météo ?"])
    with patch.object(hosted_agent.Agent.default, "llm_node", compose):
        assert await spoken(briefing, question, forecast) == ["Ciel clair"]
        assert await spoken(question, briefing, forecast) == ["combined"]
        assert await spoken(question, forecast, briefing) == ["combined"]
    print("PASS: hosted contract, local RPC execution, early voice consent and mission destination.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hosted", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        book = Logbook(Path(work))
        asyncio.run(local(book))
        if args.hosted:
            asyncio.run(hosted(book))
