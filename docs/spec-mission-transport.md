# Transport mission

**A transport mission is played from the shuttle's cockpit.** The pilot boards, runs a departure checklist, flies to a pad on another body and opens the ramp there. The cockpit's navigation glass leads the whole flight. No overlay shows a destination.

**Status, 2026-11-28:** written and checked outside the engine. The Windows build and the in-flight review remain to be done. Review route: [`2026-11-28-mission-premier-vol.txt`](../tools/tests/2026-11-28-mission-premier-vol.txt).

## Parts

- **[`Mission.h`](../MyPlanetEngine/Mission.h):** pure C++14 state. Sites, checklist, phases, route guidance and the glass's content. No renderer, no GPU.
- **[`D3DAppMission.cpp`](../MyPlanetEngine/D3DAppMission.cpp):** resolves the pads on their bodies, feeds the state each frame and applies its events.
- **[`ShipShuttleGuide.hlsli`](../MyPlanetEngine/ShipShuttleGuide.hlsli):** draws the mission computer on the shuttle's NAV glass. It knows no mission, site or key.
- **[`mission_checks.cpp`](../tools/tests/mission_checks.cpp):** flies the state without the engine.

## Missions are data

- **Catalogue:** `Mission::Catalogue` lists an id, a title, a departure site and an arrival site.
- **`premier_vol` (alias `first_run`):** lunar Aire 1 to the hill city's Aire 43.
- **`retour_lune` (alias `moon_return`):** the same flight reversed.
- **Site:** a name, a body, a latitude, a longitude, a stand-in altitude, a parked heading and two flags.
- **`cityPark`:** the city bank's parking anchor gives the exact apron pose when the bank is loaded.
- **`air`:** passengers can walk to the ramp. Without it the cabin fills on a nine-second clock.
- **Coordinates are data, never conditions.** A route row can replace either pad.

## Pads

- **Airless body:** the three landing feet find their plane on the graded surface, as a landing does. A plane tilted more than 12° is refused and the local vertical stands.
- **Exolune:** the bank's parking anchor gives the pose. Without the bank, the site's own altitude stands.
- **Moving bodies:** a pad is stored from its body's centre. Its world place is rebuilt every frame.

## Start

- **`mission=<id>` on a route row** starts the mission. Any row without it ends the mission in progress.
- **On the pad:** the shuttle is parked on the departure pad with the ramp down. The pilot stands at the ramp's foot. The row's own position is unused.
- **`cockpit`:** the pilot starts seated.
- **`v=<m/s>`:** the mission starts en route, where the row places the ship, with every checklist line done.
- **`depart=` and `vers=`:** `latitude,longitude[,heading[,altitude]]` replaces the departure or arrival pad on its own body.
- **A cinematic run never starts a mission.**

## Departure checklist

| Step | Key | Done when |
| --- | --- | --- |
| Board | E at the station or J outside | The pilot sits at the controls. |
| Passengers | 7 | The cast has taken its seats, or the stand-in clock has run. |
| Ramp | 5 | The ramp is closed. |
| Cabin | 8 | The cabin announcement has run for 4 s. |
| Engines | 9 | The engines have run for 5 s. |
| Clearance | Enter | The radio has answered after 4.5 s. |
| Take-off | L | The shuttle is clear of the pad: 30 m above it or 60 m away. |

- **Order:** a command out of turn is refused. The current line flashes and the transport strip names it.
- **Boarding on foot.** Follow the stair and use E at the cabin door and pilot station. The [step around the chair](recherche-poste-pilote.md#aisle-and-pilot-chair) completes before the checklist accepts the pilot. Turning back or choosing a passenger chair keeps the boarding step pending. J retains direct boarding from outside within 14 m.
- **Cast:** the boarding sequence is armed at the start and waits for key 7. The ramp cannot close before everyone is aboard.
- **Reopened ramp:** the cabin, engine and clearance steps start over.
- **Engines:** key 9 plays the ignition and holds an idle cue on the pad. The take-off does not play it twice.
- **Detection:** the phases `Departure`, `Enroute`, `Arrived` and `Complete` follow the ship's real state, never a timer alone.

## Navigation glass

**The mission computer replaces the compass on the NAV glass during a mission.** The screens wake in 2.5 s once the pilot sits.

- **Page:** eight dot-matrix lines. The checklist, then the flight report. A tall block marks the current line and a small square marks each done line.
- **Route scope:** every direction around the ship on one disc. The centre is the nose and the rim is dead astern.
  - The nearest body is drawn where it stands.
  - A gold diamond shows where to point. It is filled when ahead and hollow on a dashed leash when behind.
  - A winged ring shows the direction of travel.
  - The nose ring brightens within 3° of the aim.
- **Pad plan:** a top view with the nose up, within 5 km of the pad and under 4 km above it. The range rings step from 5,000 m down to 100 m. North rides the rim.
- **Margins:** the destination, the distance to go, then the time to go or the height above the pad.
- **`FREIN` lamp:** lit when the speed exceeds what the remaining room allows. It blinks when the excess is large.
- **`AUTO L` lamp:** lit on the plan once L would start the automatic landing over the pad.
- **Leg legend:** `CONTOUR` around a body, `DIRECT` towards the gate, `APPROCHE` on the plan.

## Route rule

**One rule serves every body and every pad.**

- **Gate:** the aim is a point 1,500 m above the pad when the ship stands in the cone over it or flies low nearby.
- **Around the body:** otherwise the route holds a shell above the air, or 2 % of the radius, then comes down the cone.
- **Other bodies:** the aim never passes through another body. It goes to that body's limb.
- **Brake cue:** the allowed speed follows the brake's own stopping distance. Around a body it is the speed that turns the course 0.05 rad/s.
- **Time to go:** the measured closing speed, because moons move.

## Arrival

- **Automatic approach:** within 400 m of the pad's centre, L slides the shuttle over the centre before it descends. The ship's own landing does the rest, inside its own envelope of 5 km and 1,200 km/h.
- **Arrived:** a touchdown within 45 m of the centre. The ramp stays closed.
- **Complete:** key 5 opens the ramp. The page reports the flight time and the distance from the centre.
- **Missed:** a touchdown elsewhere says so. L takes off again and the glass leads back.

## Without a mission

**Every key, screen and automatism is unchanged.** Key 7 stays the manual boarding trigger of [`spec-gameplay.md`](spec-gameplay.md). Rows F9 and F10 of the route check it.

## Checks

- **`tools\tests\check_mission.ps1`:** compiles `mission_checks.cpp` with MSVC at C++14 and runs it. No GPU, no engine, no benchmark.
- **Checklist:** order, refusals, the reopened ramp, the stand-in boarding, the cast's own pace, a missed touchdown and the report.
- **Flights:** both missions at several moon positions, and starts from the far side, the shell, overhead, below the gate and deep space.
- **Asserted:** the route never meets a surface, the brake lamp brings a speed the plan can stop, and the plan leads into the landing's envelope.
- **Shaders:** the three ship shaders pass a syntax check outside Windows.

## Limits

- **Not yet built or flown on Windows.** Run `tools\lance.ps1 -Build -NoLaunch` first.
- **Lunar Aire 1 is occupied in the current bank:** a static shuttle stands on its deck. Rows F1 and F2 depart from the regolith 68 m north. Row F3 needs a bank with a free pad.
- **Bank decks on moons are not landable:** contact uses the graded lunar surface only.
- **Stand-in boarding on airless pads:** no suited cast walks to the ramp yet.
- **No chaining:** a completed mission does not offer the return flight. Each mission starts from a route row.
- **One shuttle:** the mission needs the transport rig (`-ModeleVaisseau navette`).
