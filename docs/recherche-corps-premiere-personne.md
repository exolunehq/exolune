# First-person body in Exolune

**Decision · 2026-12-16**

Share one skeleton, one physical location and one set of contacts. Give the player independent animation state, a local draw and a close-range material. Start with the existing high-detail boots. Generate a dedicated pair of hands for the local player. Retain the sleeve attachment. Keep the world silhouette complete in shadows.

There is no current third-person walking avatar to inherit. Chase view follows a ship. The available starting point is the [character bank](recherche-personnages-foules.md). The [pilot study](recherche-poste-pilote.md) covers four stations and the playable V9.

## Which representation?

| Approach | What it buys | Risk in this game |
| --- | --- | --- |
| A camera on the animated skull | A single continuous body and matching shadow | Motion capture can roll or bob the horizon. A seated head can turn through the collar. |
| Separate arms in a near-camera pass | Independent framing and animation for hand-held objects | A changed scale or field of view can move hands off cockpit controls. Legs need a consistent depth relationship to stairs and chairs. |
| Shared contacts and skeleton, independent owner view | One pose for occlusion, shadow and motion vectors. Local mesh sections can change without moving contact points. | Requires authored masks, test views at the edge of head travel and matching wrist seams. |

- [Epic, First Person Rendering](https://dev.epicgames.com/documentation/unreal-engine/first-person-rendering?lang=en-US) describes field-of-view correction, a separate world representation and vertex weighting back to world space at the feet. Preserve world projection for all fixed contacts. Consider a separate projection only for free objects after a clipping test.
- [Cloud Imperium, vision stabilization](https://robertsspaceindustries.com/en/comm-link/transmission/15444-Monthly-Studio-Report-July-2016) describes compensating for a shared rig's head motion. In Exolune the existing controller keeps authority over the horizon, optional bob, head input and clearance.
- [Froyok, True First Person Camera](https://www.froyok.fr/blog/2018-06-true-first-person-camera-in-unreal-engine-4/) details the cost of synchronising independent animations and the risk of a camera reading last frame's pose. Solve from the accepted controller frame before skinning. The view and the character use the same frame.

## What the camera actually resolves

**Source.** CHR1 SHA-256 `8ab9fb98da9ae270dad96022313506ae544c7005e33f917a17007888d923462b`. Eleven models share 54 named joints, including 30 finger joints. The bank provides idle, walk, talk, seated idle, seated talk and interact clips. Two 2048² candidates were sampled in 32 poses per locomotion clip.

| Measurement | Result | Consequence |
| --- | --- | --- |
| `pilot_explorer` | 1.68 m, long coat spanning the thighs in the seated pose | Needs a garment fit before use with bent knees. |
| `crew_lead` | 1.78 m, 120,000 triangles, 2048² maps | Short jacket leaves the knees clear. Use this profile for the first playable body. |
| Local colour draw | 105,307 triangles after local refinement and head masking | Keep all 155,934 triangles in the shadow. Both draws share the 83,076 skinned vertices. |
| Boot region | 11,582 triangles, about 1,054 texels/m | Enough source density to start at eye-to-boot distance. Check tread contact in motion. |
| Waist and hands | About 843 and 681 texels/m respectively | The local hand material uses rest-space detail independent of this UV budget. |

At 1080 pixels vertically and a 60° vertical field of view, frontal demand is `1080 / (2 × depth × tan(30°))`. That gives about 585 pixels/m at 1.6 m and 2,338 at 0.4 m. These are geometric estimates. Oblique viewing, UV distortion, compression, filtering and temporal reconstruction affect the result. Inspect the hands at 0.30–0.55 m during reach, hold and release.

**Reproduction.** Build Release x64 first. Run [check_player_source.py](../tools/characters/check_player_source.py) with `--model crew_lead --model pilot_explorer --out <external-folder>/source.json`. The probe loads the matching Ozz archives and records their hashes, pivots, skinned soles, UV density and contact phases. The selected skeleton SHA-256 is `5f032f2f931bf0cb1a4dc0b3f55bef3ec6b60af2b0e022582793ab074787da9c`.

**Close skin**

- [CharacterTailor](../MyPlanetEngine/CharacterTailor.inl) creates one private copy at bank upload. Split long edges around knees and elbows using shared point-normal midpoints. Taper skin weights through the joint. Preserve the boot contacts and the wrist seam.
- [CharacterHands](../MyPlanetEngine/CharacterHands.inl) follows connected skin from each tip back to a closed section of the proximal phalanx. Preserve the palm and web topology. Join each ring to a new surface through both hinges, the pad, nail plate and cuticle. Keep left and right cross sections independent. Smooth palm weights along the mesh with the wrist and the ten attachment rings fixed.
- The same geometry follows the player on foot, on furniture and in the V9. The crowd retains its original mesh. An incompatible graft retains the source fingers.
- Keep the base broad at the web and taper towards the thumb joint. Fit the plate in millimetres across the taper. The [station check](../tools/characters/check_v9_station.py) verifies its width, normal, free edge and shadow centre for both hands.
- Measure the full pad halfway along the closed tip. Compare the inner skin distance across the joint with the axial span in bind space. A collapsed fold can pass a contact check.
- Carry skin, nail, knuckle and tendon coverage through skinning. The distal nail uses the tendon channel for its pale edge. The [owner material](../MyPlanetEngine/CharacterPixel.hlsl) filters skin detail in bind space. Finger capsules follow the fitted section centres through the final joint transforms. Two control capsules shade nearby skin. These volumes affect lighting only. Use the actual skin triangles for [contact verification](recherche-poste-pilote.md#reproduce-and-review).

## Animation and contact

**Current playable path**

1. [Walker](../MyPlanetEngine/WalkController.h) resolves terrain and city displacement before committing distance. Two contacts form one cycle. Sound, optional bob and leg phase use this clock. The walk clip starts at the measured left stance near phase 0.19.
2. [PlayerBodyFrame and PlayerMotion](../MyPlanetEngine/PlayerBody.h) consume the accepted position in double precision. Small glances leave the feet in place. A larger turn, lateral travel and a reversal change the body heading progressively. The seated pelvis keeps the furniture heading through free look.
3. [CharacterPlayer](../MyPlanetEngine/CharacterPlayer.cpp) blends idle, walk and sit in local joint space. It shares the 8 × 16 sole grid with [pedestrians](recherche-personnages-foules.md). Each point retains the skin weights of a low source vertex. This matters because the right heel follows the shin strongly.
4. Query both feet on the current walking patch. Reject another storey or an absent probe. Keep a planted foot in the tangent frame during stance and release it as its reach expires. Limit standing pelvis correction before the two-bone knee solve. Keep the authored boot orientation.
5. [SeatMotion](../MyPlanetEngine/SeatMotion.h) checks a path to the front, with an optional turn past the armrest. Keep the standing capsule for exit. Turn before flexing the knees. Transfer weight over the boots, lower the eye to cushion height plus 0.785 m and settle. Lift the wrists over the armrests. Clamp the head relative to the furniture throughout the descent.
6. Skin once in the existing DX12 path. Use current and previous bone transforms for motion vectors. Keep depth, lighting, atmospheric effects and the shadow in scene space. The player has a private slot outside crowd routes, boarding sequences and settlement visibility tests. Recompute shading within the current and previous character shadow volume bounds. Distant static terrain remains eligible for temporal reuse.

**Limits and next steps**

- [Ozz foot IK](https://guillaumeblanc.github.io/ozz-animation/samples/foot_ik/) combines pelvis correction, two-bone reach and alignment with the ground normal. [The Wisconsin FootSkate Solver](https://research.cs.wisc.edu/graphics/Gallery/FootskateSolver/footskate.html) constrains heel and toe over contact intervals. Free walking now measures the shoe using dual quaternions. Vehicle transfers retain their calibrated weighted probes. Add independent heel and toe roll on steep slopes and validate sliding against skinned markers.
- [Epic, Pose Warping](https://dev.epicgames.com/documentation/en-us/unreal-engine/pose-warping-in-unreal-engine) distinguishes stride, orientation and slope adjustment. Add authored starts, stops, turns, lateral steps, sprint, crouch and landing clips. The current lower-body offsets and common walk cycle approximate those movements.
- [Epic, Motion Warping](https://dev.epicgames.com/documentation/en-us/unreal-engine/motion-warping-in-unreal-engine) adapts root motion over a contact window. [COUCH, ECCV 2022](https://arxiv.org/abs/2205.00541) studies controllable sitting with hand contacts. The current entry and exit combine a swept approach with procedural load transfer. They do not model cloth collision or palms taking weight on an armrest. Review those contacts before adding authored support gestures.
- [Ubisoft La Forge, Learned Motion Matching](https://www.ubisoft.com/en-us/studio/laforge/news/6xXL85Q3bF2vEj76xmnmIu/introducing-learned-motion-matching) explains trajectory queries and the data requirement. Six clips provide too little choice for that investment. Reconsider after collecting continuous locomotion with transitions.

## Close hands, tools and flight

**Asset boundary.** Use a suited player variant with the same bind pose, bone naming and metre scale. Author explicit head, torso, sleeve and hand sections. Share cuff topology and tangent space between close and exterior skins. Inspect seams under wrist rotation. Review the head mask at maximum pitch in both directions. Keep a complete exterior mesh available to shadow and reflection passes.

**Interaction boundary.** Attach a carried tool to a dominant-hand socket. Describe a second support grip in object coordinates. For a fixed control, invert ownership. The moving part supplies the palm frame each tick. Use authored finger curls, reach and release windows, and a pole for the elbow. [Valve's Skeleton Poser](https://valvesoftware.github.io/steamvr_unity_plugin/articles/Skeleton-Poser.html) is a useful reference for per-finger limits and pose blending. Validate first with a handheld light and a fixed lever.

**Pilot boundary.** Seat offsets measured across the four hulls range from 0.680 to 0.974 m. The existing furniture eye offset is 0.785 m. Reusing it could misplace the pelvis by almost 19 cm. The [Microsoft Flight Simulator 2024 aircraft specification](https://docs.flightsimulator.com/msfs2024/retail/content-configuration/cfg-files/aircraft.cfg/) uses nodes on cockpit controls as IK targets. The [V9 station](recherche-poste-pilote.md) has one occupant, a separate eye reference, two moving hand frames and two static inclined pedals. Keep the other cockpits on their own profiles until fitted.

## Review

- [Walking route](../tools/tests/2026-12-16-corps.txt) F1–F2 cover forward travel and manual entry. F3–F6 cover two benches, the curved sofa and a terminal chair. F7–F12 cover stairs, a gallery, garden, reverse travel and an occupied seat.
- Run `tools/tests/check_walking.ps1 -BodyOnly` for cadence across frame rates, blocking, sliding, support, yaw and reset. Run `python tools/city/check_city_furniture.py <city-bank> --actors <placements.bin> --body-route --route tools/tests/2026-12-16-corps.txt` for actual seat selection, support and shin clearance.
- Look down during a stop and a turn. Compare boot stance to each footfall. A blocked wall must leave the character idle. Turn sideways on every seat. Verify the hands track the knees. Stand using E and movement. Revisit after a teleport. Check the head silhouette in sunlight.
- On the [V9 transfer route](../tools/tests/2026-12-16-appuis-v9.txt), look down and right beside the lifting armrest. Press E to take the controls and J to rise. Reverse each movement halfway. Watch the alternating steps, the right boot entering first, the descent on two supports and the left leg following after seat contact.
