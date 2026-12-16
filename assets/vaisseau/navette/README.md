# Playable transport shuttle

**Runtime asset**

- The `navette` profile loads `vaisseau.vsx`, the self-contained VSX4 packet of the approved V9 shuttle.
- Source GLB SHA-256 is `0cf43af7664acc6534002f6c66a991fa10ab32a8f441e99ad4394143ca2c1b31`.
- The first-person fit omits the decorative dark tab on the flight stick. It retains the rubber grip and amber hat.
- The [cabin door](../navette_aaa/flight_door.py) opens through both faces of the aft partition.
- The packet with the lifting pilot armrest has SHA-256 `14bc9b85b49d98f1cf392ebd20d8fe740da4238a6e8ef8e530c9fcdb567f34fd`.
- Both main grilles share a directional aperture atlas fitted to their five slots.
- The packet includes 48 draw batches, seven mirrored auxiliary outlet pairs, the canopy weather chart, seat controls and four independent rigid clips.
- The cooker cuts an elevon into each outer wing. The AER1 section binds both hinges to their folding panels and identifies the two fin leaves and their cylinders.
- The flight, navigation and equipment displays read the live flight state.
- Launch the [transport route](../../../tools/jouer_navette.cmd) from a local checkout.

**Cabin passage**

- The cooker retains the reviewed door frame and the amber light above it. It fits the original portholes, pulls and kick plates to two sliding leaves.
- The wall faces lie at ship Y −0.300 and −0.260 m. The 0.800 m opening rises from the deck at Z −1.240 m to Z +0.590 m. Its upper corners have a 0.140 m radius. The sill stands 1 mm above the deck.
- VSX slots 93 and 94 slide along ship X by −0.412 and +0.412 m respectively. The runtime writes the two translations after applying the transport clips. The four original clips and the stair hinge remain independent.
- The [CPU passage test](../navette_aaa/check_cabin.py) reads the actual packet. It checks both swept pockets and five door positions. It deploys the stair from the final hatch key and checks headroom across the central 52 cm.

**Pilot access**

- The cooker traces four connected parts of `Siege_Pilote` across material and UV seams. The port beam, pad, throttle pod and slot liner share VSX pose 95. The spindle and outer cap stay on the seat.
- Only the pose labels of 847 vertices change. The 1,344 moving triangles keep their original indices and rest coordinates. The packet adds a support hull for pose 95.
- [V9Armrest.h](../../../MyPlanetEngine/V9Armrest.h) lifts the assembly by 63° around the existing hinge centre at (+0.292, −3.974, −0.970) m. A 2.5° cant from +X towards the nose clears the backrest.
- The throttle keeps pose 2. Its input rotation precedes the armrest transform. At full lift the front edge moves aft from Y −4.542 m to −4.047 m.
- The passage test checks the swing against the packed seat over the full throttle travel. It pads the 253 sampled hinge positions to cover the movement between samples.

**Rebuild**

- Use Blender 5.2 and a system `python` with Pillow on PATH.
- Pass the exact reviewed GLB and the destination packet to the [cooker](../navette_aaa/flight_packet.py).
- The source Blender file, GLB and review images live under `E:/ExoluneAssets/navette-exolune-aaa-2026-11-22`.

~~~powershell
& 'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe' -b --factory-startup --python-exit-code 1 -P assets/vaisseau/navette_aaa/flight_packet.py -- 'E:/ExoluneAssets/navette-exolune-aaa-2026-11-22/Navette_Exolune_AAA_v9.glb' 'assets/vaisseau/navette/vaisseau.vsx'
python assets/vaisseau/navette_aaa/check_cabin.py
~~~

- [Source geometry and animations](../navette_aaa/README.md)
- [Flight controls](../../../docs/lancement.md#transport-shuttle)
