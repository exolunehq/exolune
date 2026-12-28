# Transport mission

**A transport mission is played from the shuttle's cockpit.** The pilot boards, runs a departure checklist, flies to a pad on another body and opens the ramp there. The cockpit's navigation glass leads the whole flight. No overlay shows a destination.

**Review routes** include [direct transport](../tools/tests/2026-11-28-mission-premier-vol.txt) and [La relève](spec-gameplay.md#la-releve). See [previous rules](log/spec-mission-transport-historique.md).

## Parts

- **[`Mission.h`](../MyPlanetEngine/Mission.h):** pure C++14 state. Sites, checklist, phases, route guidance and the glass's content. No renderer, no GPU.
- **[`D3DAppMission.cpp`](../MyPlanetEngine/D3DAppMission.cpp):** resolves the pads on their bodies, feeds the state each frame and applies its events.
- **[`ShipShuttleGuide.hlsli`](../MyPlanetEngine/ShipShuttleGuide.hlsli):** draws the mission computer on the shuttle's NAV glass. It knows no mission, site or key.
- **[`mission_checks.cpp`](../tools/tests/mission_checks.cpp):** flies the state without the engine.

## Missions are data

- **Catalogue:** `Mission::Catalogue` lists an id, a title, a departure site and an arrival site.
- **`premier_vol` (alias `first_run`):** lunar Aire 1 to the hill city's Aire 43.
- **`retour_lune` (alias `moon_return`):** the same flight reversed.
- **Site.** Store the name, body, coordinates, fallback altitude, parked heading, city and air flags, and optional surveyed deck radius.
- **`cityPark`:** the city bank's parking anchor gives the exact apron pose when the bank is loaded.
- **`air`:** passengers can walk to the ramp. Without it the cabin fills on a nine-second clock.
- **Physical deck.** Resolve Aire 1 from deck index 1 in the active Moon 1 bank. Guidance, voice port queries, placement and the arrival check use the same point. Use catalogue coordinates only if the deck is unavailable.
- **Coordinates are data, never conditions.** Explicit departure or destination coordinates in a route row clear the deck binding for that end.

## Pads

- **Airless body.** The three landing feet find their plane on the graded surface. Above the shared 18° limit, the local vertical stands.
- **Exolune:** the bank's parking anchor gives the pose. Without the bank, the site's own altitude stands.
- **Moving bodies:** a pad is stored from its body's centre. Its world place is rebuilt every frame.

## Start

- **A live programme** arms transport once the pilot is settled at the controls, the ship is stationary on its departure pad, the ramp is open and the crew sequence is available. The scene keeps running while the pilot walks to the ship. Only the following direct review rows stage the world.

- **`mission=<id>` on a route row** starts the mission. Any row without it ends the mission in progress.
- **On the pad:** the shuttle is parked on the departure pad with the ramp down. The pilot stands at the ramp's foot. The row's own position is unused.
- **`cockpit`:** the pilot starts seated.
- **`v=<m/s>`:** the mission starts en route, where the row places the ship, with every checklist line done. When the departure site has an outdoor cast, restore the seated actors and read the count from that cast.
- **`depart=` and `vers=`:** `latitude,longitude[,heading[,altitude]]` replaces the departure or arrival pad on its own body.
- **A cinematic run never starts a mission.**

## Departure checklist

| Step | Key | Done when |
| --- | --- | --- |
| Board | E at the station | The pilot sits at the controls. |
| Passengers | 7 | The cast has taken its seats, or the stand-in clock has run. |
| Ramp | 5 | The ramp is closed. |
| Cabin | 8 | The cabin announcement has run for 4 s. |
| Engines | 9 | The engines have run for 5 s. |
| Clearance | Enter | The radio has answered after 4.5 s. |
| Take-off | L | The shuttle is clear of the pad: 30 m above it or 60 m away. |

- **Order** matters. An out-of-turn command is refused. The current line flashes on the cockpit display. The pause menu shows the next step.
- **Boarding on foot.** Follow the stair and use E at the cabin door and pilot station. The [step around the chair](recherche-poste-pilote.md#aisle-and-pilot-chair) completes before the checklist accepts the pilot. Turning back or choosing a passenger chair keeps the boarding step pending. J retains direct boarding from outside within 14 m.
- **Delegated flight** can start at the helm or from a supported standing position inside the cabin after the mission starts. E transfers the player to the moving deck even during boarding. The route and checklist continue. Suppr cancels guidance on the pad and requests hover in flight.
- **Cast** boarding begins with key 7, a passenger order or automatic departure. The ramp cannot close before everyone is aboard.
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
- **Arrived.** Require the correct body, ground lock, supporting feet and less than 0.14 m/s. Check horizontal distance against the surveyed deck (12.4 m for lunar pad 1 and 14 m for pad 43) and gear offset within 1 m of its plane. Unmarked destinations retain 45 m of horizontal tolerance.
- **Complete.** Key 5 opens the ramp. Check contact again until full deployment. Lifting early resumes guidance. The standalone mission retains its report. An authored programme can release the flight and keep its conclusion in the watch.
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

- **Stand-in boarding on airless pads:** no suited cast walks to the ramp yet.
- **No chaining:** a completed mission does not offer the return flight. Each mission starts from a route row.
- **One shuttle:** the mission needs the transport rig (`-ModeleVaisseau navette`).
