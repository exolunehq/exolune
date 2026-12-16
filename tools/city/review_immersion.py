"""Write the city walking route from placed models and optionally inspect it in Exolune."""
import argparse
import math
from pathlib import Path

from review_batch_native import BankContext, DEFAULT_GPU_LOCK, ModelSite, resolve_exe
from review_native import geographical
from review_vague2_native import capture_dx12


def stops(ctx):
    """Use metre offsets in the placed asset frame. Place hints select regression witnesses only."""
    def site(model, hint=None):
        return ModelSite(ctx, model, ctx.match_index(model, hint, 0))

    patio = site("patio_house", [-305.54, -7.14])
    tower = site("ribbon_crown")
    market = site("community_market", [894, -440])
    bench = site("planted_bench_wild", [484, -978])
    home = site("shell_crescent")
    hall = site("space_terminal")
    places = []

    def add(model, label, camera, target, mode="", dusk=False):
        x, y, z = model.world(camera)
        a, b, h = model.world(target)
        pitch = math.degrees(math.atan2(z-h, math.hypot(a-x, b-y)))
        heading = math.degrees(math.atan2(a-x, b-y))
        sun = (-1.5, -78.) if dusk else (8., -24.)
        view = (f"F{len(places)+1:02d}", x, y, z-ctx.ground_world(x, y), pitch, heading, *sun, label)
        places.append((view, z, ("sol-fixe " + mode).strip()))

    add(patio, "Jardins et lisière", (-46, 72, 54), (0, 0, 1))
    add(patio, "Du gazon au massif", (7.4, 12.8, patio.ground(7.4,12.8)+1.68), (0, 11.6, .6), "marche")
    add(tower, "Bordure au pied des marches", (3.3, -21.7, 3.2), (0, -17.7, .23))
    add(tower, "Entrée depuis le chemin", (0, -20.1, 1.8), (0, -15, 1.8), "marche")
    add(market, "Place et cheminements", (20, -51, 14), (0, -38, 0))
    add(bench, "Banc du jardin · E", (-1.01, -1.58, 1.68), (-.70, -.13, .78), "marche")
    add(home, "Salon · E sur le canapé", (.12, 2.03, 2), (.22, 3.2, .95), "marche")
    add(hall, "Sous la pluie · casque 0", (0, 26.4, 1.84), (0, 13, 2.45), "marche averse")
    add(hall, "Sous l’auvent · porte E", (0, 14.6, 1.8), (0, 11, 1.8), "marche averse")
    add(hall, "Hall à l’abri", (1.4, 7.9, 1.92), (5.7, .6, 1.15), "marche averse")
    add(hall, "Sièges d’attente · E", (5.32, 1.52, 1.92), (6.42, 1.56, .9), "marche averse")
    add(patio, "Pluie sur la baie", (3.1, 7.42, 2.02), (4.2, 10.1, 1.89), "marche averse", True)
    return places


def write_route(ctx, places, path):
    lat, lon = ctx.anchor
    rows = []
    for (_, x, y, _, pitch, heading, dlat, dlon, label), z, mode in places:
        a, b = geographical(lat, lon, x, y)
        rows.append(f"{label} | {z:.3f} {a:.10f} {b:.10f} {pitch:.2f} {heading:.2f} {mode} | {lat+dlat:.4f} {lon+dlon:.4f}")
    path.write_text("\n".join(rows)+"\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    parser.add_argument("--route", type=Path)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--exe", type=Path)
    parser.add_argument("--only", type=int, nargs="+")
    args = parser.parse_args()
    context = BankContext(args.bank)
    places = stops(context)
    if args.route:
        write_route(context, places, args.route)
    if args.capture:
        selected = [view for n, (view, _, _) in enumerate(places,1) if not args.only or n in args.only]
        capture_dx12(context.bank, selected, args.capture.resolve(), resolve_exe(args.exe),
                     "1280 720", DEFAULT_GPU_LOCK, "immersion")
