"""Offline map windows, profile, guidance and naming tests with the real cockpit tools."""

import asyncio
import json
import sys
import tempfile
from pathlib import Path

from agents.tool_context import ToolContext

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ordinateur"))
import pilot
from cartography import SHORE_FIELDS, bearing
from logbook import Logbook


class Deck:
    def __init__(self):
        self.orders = []
        self.windows = []
        self.state = dict(seed=0, chart="edition", body=-1, lat=-1., lon=179.9, heading_deg=240., ground_m=1., altitude_m=9.)

    def call(self, message):
        if message == "instruments":
            return "ok\t" + json.dumps(self.state)
        if message == "ports":
            return "ok\t[]"
        if message.startswith("survey "):
            self.windows.append(message.split())
            rows = []
            for i, rises in enumerate([(10, 12, 14), (3, 10, 1800), (150, 500, 1400), (None, None, None)]):
                shore = dict(zip(SHORE_FIELDS, (*rises, .12, 1., 4., 4800., 60.)))
                rows.append(dict(kind="tropical_beach", lat=-1., lon=-179.95+i*.09,
                                 ground_m=.8, sea_temperature_c=28., rain_mm=1050., relief_m=0, slope=.03, **shore))
            return "ok\t" + json.dumps(rows)
        self.orders.append(message)
        return 'ok\t{"phase":"flight","autopilot":"route","outcome":"accepted"}'


async def check(book):
    wire = Deck()
    cockpit = pilot.Cockpit(wire, book, 32)
    with book.connect() as db:
        db.execute("INSERT INTO landings VALUES(1,0,-1,50,50,1,1,100)")

    async def invoke(tool, **params):
        args = json.dumps(params)
        ctx = ToolContext(context=cockpit, tool_name=tool.name, tool_call_id="check", tool_arguments=args)
        result = await tool.on_invoke_tool(ctx, args)
        return json.loads(result) if isinstance(result, str) else result

    geo = dict(landscape="tropical_beach", backdrop="mountainside")
    sites = await invoke(pilot.search_landscapes, **geo, max_distance_km=60)
    assert len(sites) == 1 and sites[0]["rise_3km_m"] == 500 and "name" not in sites[0]
    assert await invoke(pilot.previous_survey) == sites and len(wire.windows) == 1
    wire.state["chart"] = "other"
    assert not await invoke(pilot.previous_survey)
    assert "error" in await invoke(pilot.fly_to_place, destination=sites[0]["reference"])
    wire.state["chart"] = "edition"
    assert 35 < sites[0]["distance_km"] < 39 and sites[0]["shore_slope_deg"] < 2
    assert sites[0]["bearing_deg"] == 90 and "high_bearing_deg" not in sites[0]
    assert sites[0]["relative_to_heading"] == {"direction": "left", "angle_deg": 150.}
    assert bearing(8., -117., 8., -117.) is None
    assert bearing(7.9943213, -117.75155, 8.0347322, -117.6421526) == 69.5
    assert not await invoke(pilot.search_landscapes, **geo, min_rise_m=700, radius_km=3)
    assert "error" in await invoke(pilot.fly_to_place, **geo, max_distance_km=20)
    assert "error" in await invoke(pilot.fly_to_place, **geo, destination="atlas-0-tropical_beach-1")
    assert "error" in await invoke(pilot.fly_to_place, destination="Plage tropicale 1")
    assert not wire.orders
    target = await invoke(pilot.fly_to_place, **geo, destination=sites[0]["reference"])
    assert "montagnes" in target["confirmation"] and "atlas" not in target["confirmation"]
    assert wire.orders[-1] == f"route 32 0 1 -1 {sites[0]['lat']} {sites[0]['lon']} 0.8"
    assert not await invoke(pilot.list_places)
    assert len(await invoke(pilot.list_places, include_visits=True)) == 1
    cockpit.pilot_text = "Mémorise cet endroit."
    assert (await invoke(pilot.save_place, name="Plage tropicale 1"))["needs_name"]
    assert not book.places(0)
    wire.state["lat"] += 1
    cockpit.pilot_text = "La baie des Aiguilles"
    assert (await invoke(pilot.save_place, name="Baie des Aiguilles", use_pending=True))["created"]
    assert book.place(0, "Baie des Aiguilles")["lat"] == -1.
    assert not book.places(1)
    assert "error" in await invoke(pilot.save_place, name="Baie des Aiguilles", use_pending=True)
    await invoke(pilot.adjust_guidance, clearance_m=2000)
    cockpit.pilot_text = "Monte à 1500 mètres et passe à 800 mètres par seconde"
    assert "error" in await invoke(pilot.adjust_guidance, speed_mps=800, speed_override=True)
    assert "error" in await invoke(pilot.adjust_guidance, speed_override=True, lift_limit_quote="sans limite")
    cockpit.pilot_text = "Monte et lève la limite de vitesse"
    await invoke(pilot.adjust_guidance, speed_mps=800, speed_override=True, lift_limit_quote="lève la limite")
    await invoke(pilot.adjust_guidance, land_at_end=True, speed_override=False)
    assert wire.orders[1:] == ["adjust 32 2000.0 -1 -1 -1", "adjust 32 -1 800.0 -1 1", "adjust 32 -1 -1 1 0"]
    assert "error" in await invoke(pilot.adjust_guidance)
    await invoke(pilot.summon_vehicle, vehicle="shuttle", landing="terrain")
    assert wire.orders[-1] == "summon 32 shuttle terrain"
    cockpit.pilot_text = "Cap 90 à 200 mètres par seconde, 600 mètres sol."
    heading = dict(heading_deg=90, speed_mps=200, clearance_m=600)
    await invoke(pilot.set_course, **heading, lift_limit_quote="débride")
    assert wire.orders[-1] == "heading 32 90.0 600.0 200.0"
    cockpit.pilot_text += " Débride."
    await invoke(pilot.set_course, **heading, lift_limit_quote="débride")
    assert wire.orders[-1].endswith(" 1")
    await invoke(pilot.search_landscapes, **geo, max_distance_km=2., latitude=-1., longitude=-179.77)
    assert wire.windows[-1][2:8] == ["-1.0", "-179.77", "2.0", "100", "300", "500"]
    with book.connect() as db:
        assert not db.execute("SELECT name FROM sqlite_master WHERE name IN ('terrain_sites','charted_courses')").fetchall()
    assert not Logbook(book.path.parent).survey_pins
    assert len(book.survey_pins) <= 12
    print("PASS: terrain constraints, dateline, map zoom, unnamed discoveries, naming turn, guidance and pickup.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        asyncio.run(check(Logbook(Path(work))))
