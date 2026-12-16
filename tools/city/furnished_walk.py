"""Revision of the V5 walk fixtures for physical furniture and open door leaves.

Run 'python tools/city/furnished_walk.py BANK --out walk-fitted.json', followed
by 'python tools/city/check_batch_walk.py BANK --manifest walk-fitted.json --check-scale'.
Keep all floor elevations, stair treads, destinations, door checks and barriers.
The old dotted lines through tables and chairs now follow the free aisles.
These are test witnesses in model space. They never affect the city planner.
"""
import argparse
import hashlib
import json
from pathlib import Path


# Reject stale waypoint numbers when a source route has been reauthored.
SOURCE = {
    "shell_tall": "385d56f7ef5beae32efaec5cd28f04b81344b676ef4ec3839a2383dd00ec94a8",
    "patio_house": "70d8f015807b45c60860329eef221c106d25bbb4cb3539b865466f4b2ee27a12",
    "ribbon_apartments": "0596b187a3c67e3ab37d6b86f5bce61df3eed68fba2bddb32e398ca1f7196d5c",
    "ribbon_low": "6552c57cd19d844855495a3bdefdf21c94b36ec8d877d2cb149313100aa711e4",
    "shell_courtyard": "b83bf18c15f276ba0fce383ff69dcc596581962c2635b2488451fe9eaaaa40c9",
    "shell_crescent": "999bec6512dccf346bccead020b04151295eadf9270d1b919e9d9dad2629638f",
    "shell_duplex": "cb7b748174b4c0ee768b6cfcc4709240038d47e1795bb70ae3c409867854956a",
    "interlaced_station": "9684c0df60dcc51725b46f2caf9274bd46b4d5d234a987b43bf4bed8db7754b2",
    "ribbon_garden_steps": "3c5204a199a50ebab51f4838e39112bc07567f0ccbefd702de82b0c952c675bd",
    "cable_station": "aa8332cd5d1b63ce1cb10a6fdd92b936516613aaa64582852041f1c2ae834f34",
}


def manifest(bank):
    overrides = json.loads((bank / "overrides.json").read_text(encoding="utf8"))
    specs = {}
    for model, digest in SOURCE.items():
        raw = (Path(overrides[model]).parent / "walk_spec.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"{model} walk fixture has changed, verify the aisles before updating")
        specs[model] = json.loads(raw)

    def adjust(model, name, changes, closed=()):
        route = next(r for r in specs[model]["routes"] if r["name"] == name)
        if closed:
            route["closed_doors"] = list(closed)
        # Index as in the actual native trace, including the street start when present.
        start = int(route.get("prepend_access", True))
        points = []
        for i, p in enumerate(route["points"], start=start):
            if i not in changes:
                points.append(p)
                continue
            xy = changes[i]
            if isinstance(xy[0], (float, int)):
                xy = [xy]
            points.extend([[x, y, p[2]] for x, y in xy])
        route["points"] = points

    # Enter the tower via the sliding bay with the adjacent hinged door shut.
    # The other route tests the main door in its fully open pose.
    adjust("shell_tall", "ground_to_tower_l3", {}, closed=[1])
    adjust("patio_house", "entry_patio_lounge_wings", {
        7: [[2.83, 3.54], [2.99, 4.16]],
        8: [[2.92, 4.78], [2.05, 5.02]],
        9: [0, 4.92],
        10: [-2.67, 4.6],
        11: [-5.22, 4.48],
        12: [-6.12, 4.11],
        13: [[-6.12, 2.4], [-6.38, 0.23]],
        19: [5.53, -2.62],
    })
    adjust("ribbon_apartments", "entry_to_1f_west_east_halls", {
        8: [[-0.73, -1.47], [0, -1.36]],
        10: [[-2.15, -1.1], [-2.58, -0.54], [-3.4, -0.49]],
        11: [[-4.82, -0.63], [-5.28, -1.12], [-5.55, -2.15]],
        18: [[-5.28, -1.12], [-4.82, -0.63], [-3.4, -0.49]],
        19: [[-2.58, -0.54], [-2.15, -1.1], [-1.75, -2.15]],
        20: [[-0.68, -1.44], [0, -1.36], [0.8, -1.43]],
        22: [[2.24, -3.04], [2.5, -3.32], [4.5, -3.49], [4.95, -3.16], [5.04, -2.77]],
    })
    adjust("ribbon_low", "lobby_to_l2_l3_terraces", {
        6: [[1.6, -3.64], [0.73, -3.02]],
        7: [[0.65, -2.25], [1.5, -1.6]],
        103: [[6.83, 2.75], [7.2, 2.35], [7.3, 1.37], [6.76, 0.49], [5.99, 0.48], [4.8, 1.13]],
        104: [[4.23, 0.5], [4.12, -0.4], [4.3, -0.74], [5.2, -1.6]],
    })
    adjust("ribbon_low", "lobby_to_apt1_show_unit", {
        6: [[1.6, -3.64], [0.73, -3.02]],
        7: [[0.65, -2.25], [1.75, -1.4]],
        8: [[1.8, 0.22], [2.1, 0.48], [2.8, 0.63]],
        9: [[3.48, 0.61], [3.62, 0.02]],
    })
    adjust("shell_courtyard", "l1_to_l2_and_terraces", {
        8: [-4.0, -4.2],
        58: [0, 4.67],
    })
    adjust("shell_crescent", "forecourt_to_right_suite", {
        3: [[3.62, -4.83], [4.65, -4.95], [4.95, -5.1]],
        7: [7.18, -3.7],
        8: [[7.03, -3.39], [6.95, -2.35]],
    })
    adjust("shell_duplex", "ground_to_3rd_terrace", {
        8: [[2.94, -0.85], [2.42, -0.22], [0.9, -0.08], [0.5, 0.5]],
        51: [[-0.9, 1.16], [0.24, 1.26], [0.55, 1.34]],
        52: [3.062, 0.812],
        56: [[3.57, 0.79], [3.23, 1.1], [3, 2.062]],
    })
    adjust("shell_duplex", "main_entry_door_to_foyer", {
        5: [[7.24, -4.99], [7.57, -4.63]],
        6: [[7.77, -4.37], [7.76, -4.0], [7.43, -3.7], [7.18, -3.69]],
    })
    adjust("interlaced_station", "ground_plaza_arch_underpass", {
        3: [8.95, -15.66],
    })
    adjust("ribbon_garden_steps", "grand_steps_to_2f_and_3f_apt", {
        7: [4.11, -8.8],
    })
    adjust("cable_station", "entry_lounge_and_boarding_loop", {
        9: [-4.32, -4.6],
        12: [[-4.48, 1.1], [-4.25, 2.6]],
    })
    return specs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(json.dumps(manifest(args.bank), indent=2) + "\n", encoding="utf8")
