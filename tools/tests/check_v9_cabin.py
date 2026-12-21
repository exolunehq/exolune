"""Exercise the V9 seat from the navigation fixture, without global keyboard input."""


def action(game, key="E"):
    # The fixture normally has the text console open. Give the seat the key,
    # then reopen the instruments. The ship and the transfer must keep running.
    game.key(0x2D)
    game.key(ord(key))
    game.key(0x2D)


def cabin(game):
    game.change_site(6)
    points = [
        dict(place=None, body=-1, latitude=lat, longitude=lon, ground_m=0.0)
        for lat, lon in [(6.70, -117.68), (6.70, -117.40)]
    ]
    name = "Cabine V9"
    assert game.tool("create_route", name=name, waypoints=points)["waypoints"] == 2
    start = game.tool("follow_route", name=name, land_at_end=False)
    assert start["at_helm"] and start["autopilot"] == "route" and start["legs"] == 2, start

    def phase(expected):
        def match(state):
            assert state.get("autopilot") == "route" and state["legs"] == 2, state
            assert state["leg"] == 1 and state["target_lat"] == start["target_lat"], state
            assert state["target_lon"] == start["target_lon"] and state["hatch"] == 0, state
            return state["observer"]["mode"] == expected

        result = game.reach(match, 20)
        pilot = expected == "ship"
        assert result["at_helm"] == pilot and result["view"] == ("cockpit" if pilot else "walk"), result
        print("V9", expected, "m/s", round(result["speed_mps"]), "remaining", round(result["distance_m"]), flush=True)
        return result

    # E reverses the live animation. A full exit next must leave the pilot
    # standing inside the ship even with the navigation console open.
    action(game)
    phase("boarding")
    action(game)
    phase("ship")
    action(game)
    deck = phase("shuttle_cabin")
    assert deck["distance_m"] < start["distance_m"] and deck["speed_mps"] > 1, deck
    adjusted = game.tool("adjust_guidance", clearance_m=1500)
    assert adjusted["target_clearance_m"] == 1500 and adjusted["autopilot"] == "route", adjusted
    action(game, "J")
    final = phase("ship")
    assert final["distance_m"] < deck["distance_m"] and final["target_clearance_m"] == 1500, final
    assert game.tool("manoeuvre", action="hold")["autopilot"] == "hold"
