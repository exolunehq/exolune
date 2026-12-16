# First-person pilot stations

**Playable station · 2026-12-16**

The V9 uses the [local player](recherche-corps-premiere-personne.md) in cockpit view. The other three hulls retain their original eye and controls. Each fit needs its own seat, view envelope and targets. [Initial survey and fitting history](log/recherche-poste-pilote-historique.md)

## Practice in flight simulators

- Microsoft Flight Simulator 2024 gives the pilot a named attachment and a default animation. Separate nodes on the controls drive hand and foot inverse kinematics. See [aircraft.cfg, PILOT and IKCHAINS](https://docs.flightsimulator.com/msfs2024/retail/content-configuration/cfg-files/aircraft.cfg/).
- The flight deck also has a seat node in the aircraft navigation graph and interactions for its occupant. Use station identity to manage boarding and release. See [Aircraft seats and seatbelts](https://docs.flightsimulator.com/msfs2024/retail/content-configuration/careers/general-career-information/aircraft-seats-and-seatbelts/).
- Cloud Imperium reported adjusting cockpit offsets and IK locators per hull in [Arena Commander development](https://robertsspaceindustries.com/en/comm-link/transmission/13863-Arena-Commander-Weekly-Report-May-5-9). A left hand detached from a throttle across several variants in [Patch 9](https://robertsspaceindustries.com/en/comm-link/engineering/13427-Star-Citizen-Patch-9). Check both hands through the full range of each variant.

## Rest geometry

**Frame.** Metres in ship space. +X points to the pilot's left, −Y to the nose and +Z up. For a character facing +Z with +Y up, the bow-facing conversion is `(x, -z, y)`. Convert to world space in double precision with `shipPos + cross(forward, up) * x - forward * y + up * z`.

**Camera.** [ShipProfiles.h](../MyPlanetEngine/ShipProfiles.h) sets the profile eye to `(0, -eyeAhead, eyeUp)`. [UpdateShipCamera](../MyPlanetEngine/D3DAppShip.cpp) adds `(-sway.x, -sway.z, sway.y)` in ship space on unoccupied profiles. The playable V9 uses the seat and the shared [upper-body response](#v9-fit).

| Model | VSX version | SHA-256 prefix | Profile eye Y, Z | Cushion Y, Z at X = 0.090 | Material index | Eye above cushion |
| --- | --- | --- | --- | --- | --- | --- |
| [Classique](../assets/vaisseau/design_v2.py) | 2 | `1d166ad4412756b27b35` | −0.9192, 1.070 | −1.030, 0.2200 | 20 | 0.8500 |
| [Chasseur](../assets/vaisseau/chasseur/cockpit_chasseur.py) | 3 | `2fa50e3f4d42b74a9824` | −0.9192, 1.030 | −0.965, 0.3499 | 21 | 0.6801 |
| [Navigateur](../assets/vaisseau/navigateur/cabine_maillage.py) | 3 | `33b76f6584075c7c697c` | −0.6500, 0.700 | −1.000, −0.2736 | 5 | 0.9736 |
| [Navette V9](../assets/vaisseau/navette_aaa/interior.py) | 4 | `14bc9b85b49d98f1cf39` | −4.0500, −0.200 | −4.250, −0.9240 | 33 | 0.7240 |

Eye-to-cushion distances span 29.4 cm. The [city furniture eye offset](../MyPlanetEngine/CityFurniture.inl) is 0.785 m at this revision. Fit a separate pelvis transform and backrest angle per station. Preserve limb lengths and the existing pilot sightline.

## Controls and contacts

**Measured witnesses.** The pivot triples are centres of rotation. The last column samples an upward-facing surface on the left side. The current packs have no moving pedal targets. Check both sole planes, the heel and knee clearance before assigning foot targets.

| Model | Pivot count | Right hand, pose[0] | Left throttle, pose[1] | Left pedal or floor sample |
| --- | --- | --- | --- | --- |
| Classique | 2 | Centre stick (0, −1.720, −0.034) | (0.4987, −1.2927, 0.4921) | (0.170, −2.470, −0.1468) |
| Chasseur | 6 | Centre stick (0, −1.370, 0.152) | (0.5168, −0.9587, 0.5381) | (0.150, −1.890, 0.2682) |
| Navigateur | 0 | Static [palm surfaces](../assets/vaisseau/navigateur/instruments.py) | No lever | Floor (0.170, −1.640, −1.1500) |
| Navette V9 | 2 | Side stick (−0.292, −4.440, −0.702) | (0.292, −4.440, −0.732) | (0.210, −4.902, −1.1227) |

## V9 fit

- [PilotStation.h](../MyPlanetEngine/PilotStation.h) stores the metric anchors. The runtime checks the transport rig, the two pivots and the profile eye within 1 mm. A missing player rig or an unmatched ship keeps the original view. The CPU check pins the exact VSX hash.
- [PilotFrame](../MyPlanetEngine/D3DAppShip.cpp) fixes the hip centre at `(0, −4.205, −0.819)`, 105 mm above the cushion. It reads the final [ship matrices](../MyPlanetEngine/Ship.h) after the pivot rotations and 85 ms lever response. Transpose once. Apply translation to the grip centre and rotation to its axes.
- The right palm follows slot 0 from `(−0.292, −4.4568, −0.592)`. The left follows slot 1 from `(0.292, −4.440, −0.620)`. Sample the rigid grip above the flexible boot. Transport equipment starts at slot 15.
- [CharacterPilot.cpp](../MyPlanetEngine/CharacterPilot.cpp) measures the wrist and knuckles in bind space. Each grip has its own finger flexion and opposing thumb. Solve two-bone reach and restore endpoint orientation after the seated clip. Use three poses per finger and interpolate each joint separately. Individual button presses remain future work.
- The static pedals centre on `(±0.210, −4.9025, −1.1212)` with a 42° slope. Register the tread to the ribs. Account for the shin weights on the left heel. Both boots stay fixed under roll and free look.
- [ResolvePosture](../MyPlanetEngine/PilotStation.h) gives the eye and the spine one response to gaze, roll and acceleration. The resting eye is 88 mm ahead of the hip and 626 mm above it. The torso turns up to 14° and bends across three spine joints. The eye follows the neck arc plus a limited residual sway. Solve arm reach and wrist orientation after the bend.
- Keep the hip on the cushion. Retain the yaw limit of ±98.5°. Pitch runs from −81° to +64° ahead and narrows to −48° to +49° over the shoulder. The interactive camera and gameplay takes use this frame. Authored CINE viewpoints retain their own framing.
- The local material receives diffuse and specular light from the display. [NightInstrumentGain](../MyPlanetEngine/SceneExposure.hlsli) dims it with the panel. Keep world depth and the complete character shadow.

## Finger contact

- The [private hand mesh](recherche-corps-premiere-personne.md#close-skin) shares the source bone chain. Fit the grip against its final pads. The stick and lever use different hinge angles, thumb opposition axes and little finger spread. Keep the controls live throughout the reach.
- On the lever, bring the thumb across before the index closes. On the stick, lift it over the cap and settle it last. Open the grip before lifting the palm. Occlusion follows the three phalanges and the moving control.
- The V9 uses fitted poses. A different physical grip or rig requires its own measurements. No solver for arbitrary objects is active.

## Taking and releasing the controls

- The [V9 cook](../assets/vaisseau/navette_aaa/flight_packet.py) omits the decorative front tab on the flight stick in the reviewed GLB. The rubber grip stays closed. Retain the amber hat, both pivots and the existing display bindings.
- Sweep the right hand around the moving thigh. Begin the final reach towards the stick during the last half second of the seated turn. Keep the left sleeve clear of the descending carrier. Bring the palm in from above. Complete wrist alignment before the last finger joints curl.
- The [clock](../MyPlanetEngine/PilotStation.h) crosses 20% at the seated handoff. Match position and speed there. The seated part takes 1 s to close and 0.864 s to release. J reverses from the current pose. Recover the grip if the hatch or landing interlock changes before the hands clear the controls.
- A parked cockpit start begins at the handoff. Guide the gaze down to −74.5° and recover over the final 51% of the gesture. Manual look or R takes priority. An airborne start already has both hands on the controls.

## Side entry evidence

- [Causse et al.](https://www.researchgate.net/publication/283123219_Effects_of_roof_height_on_car_ingressegress_movement) describe drivers entering from the left. The left foot supports the first step into the footwell. The right foot lands on the floor. Both feet support the descent. The left leg follows after seat contact.
- [Reed and Huang](https://mreed.umtri.umich.edu/mreed/pubs/Reed_2008-01-1896.pdf) model several entry strategies. They specify foot placement, hand and gaze targets, and a separate pelvic trajectory for sitting down.
- The V9 has a left opening and a raised carrier. Use the car studies for contact order only. Derive step lengths, the eye path and pedal reach from the V9 and player meshes.

## Aisle and pilot chair

- Approach from the [forward aisle](spec-marche-ambiances.md#v9-on-foot) and press E. Keep direct boarding with J from outside the ship. A cockpit start begins at the hand gesture.
- [Fit the approach](../MyPlanetEngine/V9Transfer.h) to the current standing point and gaze. Clear the first passenger row before moving left. Keep the hips high while ducking under the canopy. Alternate the boot swings in ship space.
- Pass the right shin behind the lifting carrier. Round the seat base before planting the right heel on the deck below the panel. Keep the left boot in the passage. Correct heel roll against the skinned tread. Lower the hips on both feet while the right knee faces forward and the left knee still points out.
- Raise the [port armrest](../MyPlanetEngine/V9Armrest.h) by 63°. Pivot the lever within its carrier before applying the common hinge. Lower once the knees clear the side. Turn the chest to lead the left hand over the descending lever. The unoccupied carrier and the traffic ship stay down.
- Hold the pelvis on the cushion from half load onwards. Roll the right boot onto its pedal and swing the left leg in. Settle the boots in sequence. On exit place the left boot in the passage and the right heel back on the deck before rising.
- The [controller](../MyPlanetEngine/D3DAppCabin.cpp) keeps the standing capsule in a supported position. Switch to cockpit input during the reach. Keep temporal history, field of view and the local breathing clock. Fabric at the back and under the seat can compress into the support during the weight shift.
- J releases both controls before rising. Start with the actual seated glance. Turn towards the aft door while clearing the same side of the seat. The regular walking queue refreshes the deck under the exit point.
- E or J during the step brakes the motion and retraces the current path. A small manual glance eases out at the endpoints. J can also reverse the hand gesture. The [gameplay recorder](../tools/cine/prise_jeu.py) accepts a one-frame `board(state)` pulse for J. A walking Look pulse activates E.

## One occupant per station

[Boarding](../MyPlanetEngine/CharacterSequences.cpp) transfers the pilot role to the player even mid-sequence. This counts once towards the manifest of nine. Skip the replaced actor in pose upload, skinning, colour and shadow draws. The claim lasts until the cast resets. The eight passengers keep their paths and exit timing.

A scripted demonstration without a player keeps its pilot. Chase and bare views hide the local body and preserve a claimed station. The current pack has no exterior pilot mesh under material role 13. The pedal material index 13 has a separate meaning.

## Reproduce and review

- Build Release x64. Run `python tools/characters/check_v9_station.py` against the installed V9 and CHR1. Sweep 81 combinations of pitch, horizontal stick, bank and lever. Measure grip position and orientation, limb length, joint-centre clearance and skinned boot tread. At 60 Hz check the seated reach and release, finger articulation, clearance above the thighs and tread support. Check every pad against its grip triangles. Exclude the shared webs from inter-finger tests.
- Run [check_v9_motion.py](../tools/characters/check_v9_motion.py) for entry and exit. Track both treads from the first step. Check swing clearance, pelvic height, wrist bend, hip drift, pedal order, knee direction, cloth separation and ankle twist. Test the sleeves against the jacket and thighs. Check the limbs against both controls and the moving carrier. Run [check_cabin.py](../assets/vaisseau/navette_aaa/check_cabin.py) for hinge clearance through the throttle range.
- Review a real-time cockpit recording both ways. Step through the shift from two planted boots to seated support. Check the gaze, the timing of the weight shift and the handoff to walking at normal speed again.
- Run [check_v9_posture.py](../tools/characters/check_v9_posture.py). Sweep 245 combinations of gaze, thrust, braking, roll and controls at 21:9 with a 68.5° vertical field. Check the collar cut, the 50 mm near plane, the seat, both wrists and both boots. Check that the chest accounts for most of the eye travel.
- Run `python tools/characters/check_pilot_cast.py` for scripted boarding, player ownership and takeover during boarding. Check the eight exits and the single completion event.
- Run `tools/tests/check_walking.ps1 -BodyOnly` for reversals, endpoint continuity and changes of frame. Run `python tools/characters/check_v9_transfer.py` against the installed VSX. Check the eye against the canopy, the projected backrest and moving throttle. Check the stance against low fixtures. Review the [transfer route](../tools/tests/2026-12-16-appuis-v9.txt) in both directions.
- The [posture check](../tools/characters/check_v9_posture.py) also replays the approach and rise at 60 Hz with six mouse paths each way. Check the final skinned collar and near plane at a 21∶9 aspect ratio.
- Run `python tools/city/check_city_furniture.py <city-bank> --actors <placements.bin> --seating-route --route tools/tests/2026-12-16-pilote-v9.txt` to check standing space, seat selection, the round trip and shin clearance at every furniture stop.
- Use the [pilot and seating route](../tools/tests/2026-12-16-pilote-v9.txt) as described in [launch](lancement.md). Check F1 parked and F2 in flight. Inspect both wrists and toes at full travel. Return to the instruments with R. Compare F3 boarding, F4 entry with J, F5 lunar approach and a view change with Tab.
- Before a new cook, repeat the rest survey. Intersect the listed XY with upward-facing triangles as loaded by [Ship::Load](../MyPlanetEngine/Ship.cpp). Select the cushion by material to exclude belts. Record new ship and character hashes.
