"""Shared assertions for native recall and the recorded voice replay."""

import math

ACTIVE = {"departure", "climb", "transit", "approach", "descent", "hover", "opening"}


def same_position(first, second):
    # Measurements are body-relative. The same landing site moves in inertial space.
    assert first["body"] == second["body"], (first, second)
    assert abs(first["lat"] - second["lat"]) < 1e-6, (first, second)
    assert abs(math.remainder(first["lon"] - second["lon"], 360)) < 1e-6, (first, second)
    assert abs(first["altitude_m"] - second["altitude_m"]) < 0.1, (first, second)


def local_displacement(observer, previous, current):
    travel = max(abs(current[k] - previous[k]) for k in ("distance_m", "altitude_m"))
    if max(current["distance_m"], previous["distance_m"]) > 2000:
        return travel
    # Also catch a jump between two points at equal distance on opposite
    # sides of the player. The ship reports its bearing in the observer frame.
    def relative(ship):
        elevation = ship["altitude_m"] - observer["altitude_m"]
        horizontal = math.sqrt(max(0., ship["distance_m"] ** 2 - elevation ** 2))
        angle = math.radians(ship["bearing_deg"])
        return horizontal * math.sin(angle), horizontal * math.cos(angle), elevation

    return max(travel, math.dist(relative(previous), relative(current)))


class RecallTrace:
    """Compare the real uncrewed ship with a stationary observer throughout one call."""

    def __init__(self, before, answer, landing="auto"):
        assert before["view"] == "walk" and before["mode"] == "walk", before
        assert answer.get("status") == "en_route" and not answer["ramp_open"], answer
        assert answer["target_body"] == before["body"] and answer["distance_m"] > 0, answer
        if landing != "auto":
            assert answer["off_pad"] == (landing == "terrain"), answer
        self.observer = before
        self.off_pad = answer["off_pad"]
        source = before.get("remote_ship", {})
        self.source = source if source.get("phase") == "parked" else None
        if self.source and source["body"] == before["body"]:
            assert abs(source["distance_m"] - answer["distance_m"]) < 0.5, (source, answer)
        self.phases = []
        self.samples = []
        self.final = None

    def observe(self, at, state):
        same_position(self.observer, state)
        assert state["view"] == "walk" and state["mode"] == "walk" and not state["at_helm"], state
        ship = state.get("remote_ship", {})
        stage = ship.get("recall")
        if not self.phases and stage not in ACTIVE:
            # The replay captures the spoken request before its tool call is dispatched.
            return
        assert stage in ACTIVE or stage == "parked", ship
        assert all(math.isfinite(ship[k]) for k in ("speed_mps", "distance_m", "altitude_m", "lat", "lon")), ship
        assert 0 <= ship["gear"] <= 1 and 0 <= ship["hatch"] <= 1, ship
        assert ship["distance_m"] > 0 and ship["speed_mps"] >= 0, ship
        if not self.phases or self.phases[-1] != stage:
            self.phases.append(stage)
            print("V9", stage, "body", ship["body"], "range", round(ship["distance_m"], 1),
                  "speed", round(ship["speed_mps"], 1), "gear", ship["gear"], "hatch", ship["hatch"], flush=True)
        if stage == "departure" and self.source and ship["phase"] in ("parked", "closing"):
            same_position(self.source, ship)
        if stage not in ("departure", "opening", "parked"):
            assert ship["hatch"] == 0, ship
        if stage != "parked":
            assert not ship["ramp_open"], ship
        if stage in ("opening", "parked"):
            assert ship["phase"] == "parked" and ship["gear"] == 1 and ship["speed_mps"] < .1, ship
            assert ship["body"] == self.observer["body"], ship
        if self.samples:
            previous_at, previous = self.samples[-1]
            if previous["body"] == ship["body"] == self.observer["body"]:
                # Bound local travel by measured speed. At a frame change the
                # reported altitude switches to a different spherical origin.
                dt = at - previous_at
                travel = local_displacement(self.observer, previous, ship)
                limit = 2 + (dt + .25) * 2 * max(previous["speed_mps"], ship["speed_mps"])
                assert travel <= limit, ("discontinuous local flight", dt, previous, ship)
        self.samples.append((at, ship))
        if stage == "parked":
            self.final = state

    def finish(self):
        assert self.final, ("no ramp after recall", self.phases, self.samples[-1:])
        ship = self.final["remote_ship"]
        assert ship["ramp_open"] and ship["hatch"] == 1 and ship["off_pad"] == self.off_pad, ship
        assert ship["stair_distance_m"] > 0, ship
        if self.off_pad:
            assert ship["stair_distance_m"] < ship["distance_m"] < 16, ship
        else:
            assert ship["distance_m"] < 5005, ship
        moving = [s for _, s in self.samples if s["speed_mps"] > .1]
        assert moving and any(s["phase"] != "parked" for s in moving), self.phases
        assert all(p in self.phases for p in ("approach", "descent", "opening")), self.phases
        if self.source and self.source["ramp_open"]:
            assert self.phases[0] == "departure", self.phases
            assert any(s["recall"] == "departure" and 0 < s["hatch"] < 1 for _, s in self.samples), self.phases
        peak = max(s["speed_mps"] for s in moving)
        descent = [s for _, s in self.samples if s["recall"] == "descent"]
        assert descent[0]["altitude_m"] > descent[-1]["altitude_m"] + 1, descent
        assert descent[-1]["speed_mps"] < peak, (peak, descent[-1])
        assert any(s["distance_m"] > ship["distance_m"] + 2 for s in moving), self.phases
        assert any(s["recall"] == "opening" and 0 < s["hatch"] < 1 for _, s in self.samples), self.phases
        return self.final
