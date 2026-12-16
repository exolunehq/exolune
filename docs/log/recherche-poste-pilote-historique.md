# Pilot station history

**2026-12-16 · Both boots outside the chair**

- The [first seated pivot](../../tools/tests/2026-12-16-pivot-v9.txt) kept the pelvis at 43° to port until contact. Both boots then swung into the footwell. The user saw a crouching hop at the start.
- During the approach both legs shared a lift of up to 44 mm. At 60 Hz the nearest sole was more than 10 mm off the deck for about a second. The earlier contact check covered only the last half-second of the descent.
- The [foot-first entry](../recherche-poste-pilote.md#aisle-and-pilot-chair) gives each boot its own swing. On the 60 Hz entry the peak gap to the nearer tread fell from 30.9 to 5.3 mm. The right boot settled at frame 106, the pelvis at 151 and the left boot began to come in at 156. Frame 0 is the standing marker.
- Shortening the outside step by 63 mm left just 66 mm between the ankles on the turning hip axis. Keep the longer step and lead the weight shift with the torso.

**2026-12-16 · Turning during the descent**

- In `1611e19` both knees began facing the instruments as the hips slid towards the seat. The left housing lowered from 55% to 92% load. The [first route](../../tools/tests/2026-12-16-geste-v9.txt) reproduced the movement in both directions.
- The [side entry](../recherche-poste-pilote.md#aisle-and-pilot-chair) separates taking weight from turning. The contact test follows the bottom of the weighted boots to catch heel compression missed by an ankle-only check.

**2026-12-16 · Fixed pilot armrest**

- The first walkable V9 packet was `3cca059117fd1491ac62a7518b6bf921d9c63c2d2f4df3dae9c18862f13be43c`.
- The 2.95 s crossing raised each boot above a fixed throttle. A knee pole in cabin coordinates opposed the turning hip. The lateral axes of the right shin and foot diverged by up to 94°.
- The hands rested on the thighs between the step and the 1.52 s reach. Release took 1.23 s. The guided gaze reached −78.8°. Fitting each palm to the trouser slope made this pause especially visible.
- An initial 47° hinge swing left too little room for the pelvis. A 2.5° change of axis allowed 63° travel and freed another 16 cm forward of the backrest.

**2026-12-16 · Before the walkable cabin**

The pilot release returned directly to the foot of the stair. The passenger cabin and bulkhead were scenery. The previous packet digest was `585a7e3f339c614bba1204353fb82e25a9d31c1452887ea29b309cf3f9552f97`.

**2026-12-16 · Before player takeover**

The survey at `8273d82` used the unoccupied eye and the scripted explorer. The [live station](../recherche-poste-pilote.md) now uses the player rig.

**Current risk.** [Mission boarding](../../MyPlanetEngine/D3DAppMission.cpp) seats the player via J or a cockpit start. The [boarding sequence](../../tools/characters/generate_boarding.py) also brings a pilot and eight passengers aboard. With the transport parked, the hatch at least 96% open and boarding called, [the frame update](../../MyPlanetEngine/D3DApp.cpp) advances the cast.

- In the inspected bank, `pilot_explorer` uses model 0 and seat clip 3. Its final waypoint `(0, -4.230, -1.335)` is the actor root. The rest eye is 1.149 m away. The [0.85 m cockpit hide test](../../MyPlanetEngine/CharacterSequences.cpp) misses this seated actor. The pilot also stays during passenger exit.
- The pilot's foot correction reads `m.ik.thighL` from `thigh_l`. The inspected `skel_0.ozz` has `mixamorig:LeftUpLeg` instead. [Characters.cpp](../../MyPlanetEngine/Characters.cpp) resolves that name in `seatedLegs`. Verify both chains before enabling foot placement.
- [Ship::VisibleInView](../../MyPlanetEngine/Ship.h) reserves material **role** 13 for a pilot seen from outside. All four sampled packs contain zero triangles with this role. V9 pedal material **index** 13 is unrelated.

**Before the animated grip**

- VSX4 `7a9255fe4325166e03e84602e6bf062986e58ece62bed48adce9abe1ae5503f2` had a decorative front tab between the first two fingers. The player appeared with both grips already closed.
- The first lift caught the stick cap with the right thumb. The palm now clears the cap and opposes the thumb independently.
- The original owner subset had 69,373 triangles. Long triangles crossed both knees. The current close skin subdivides the bend zones on load.

**First fits**

- Looking down from the profile eye put the lens behind the jacket collar. Moving the eye forward cleared the instruments.
- A wide knee pose hid the left boot. A narrow one brought the knees together. Check the toe sightlines and the tread after changing the knee direction.
- The unlit panel side left the hand and boot near black in vacuum. The local material now receives dimmable instrument light.

**2026-12-16 · Independent eye spring and crew hands**

The first V9 player kept the torso on the seated clip. During thrust the eye travelled independently of the chest. Looking right and down exposed the edge of the collar. The initial limits and reference offsets follow.

- The cockpit eye sits 197 mm forward of the profile at rest. Looking down advances it up to 118 mm and lowers it 29 mm. Turning adds a short lateral arc. Yaw stops at ±98.5°. Pitch runs from −81° to +64° ahead and narrows to −48° to +49° over the shoulder. Keep inertial sway independent of the pelvis. At downward pitch beyond 54°, soften rearward head travel to a maximum of 12 mm to clear the collar at full thrust.

The first grip reused the source hand surfaces. A test of minimum joint clearance could pass with a floating fingertip. On the throttle the little finger floated about 8 mm and the thumb touched at a joint. The [current check](../../tools/characters/check_v9_station.py) measures each pad on the final skin and tests the faces during motion.

Before the finger graft the private player draw had 68,402 vertices, 75,225 colour triangles and 125,852 shadow triangles. Its downward glance used −1.155 rad. The new forward lean put the approaching hands near the lower frame edge at that pitch.

**2026-12-16 · Separate walking and cockpit cameras**

The walkable cabin originally switched from behind the chair to the seated eye immediately. On exit J released the controls, queried the ground synchronously and placed the player behind the chair facing aft. The eye returned to level over the last 32% of the grip. The first continuous pass held both hands high and parallel in front of the panel. The fitted step now staggers the wrists and turns the head towards the armrest earlier.

The initial leg fit crossed the lever. Higher steps cleared it but swept the knees across the frame too quickly. A wider time window for each knee reduced their peak screen speed by more than half. Raise the right hand before the knee arrives. A camera-mode switch also briefly removed the inside of the pane. Use the actual occupied side of the glass throughout the step.
