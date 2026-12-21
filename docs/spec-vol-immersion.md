# Flight, canopy and suit

**V9 cockpit**

- [Walk aboard](spec-marche-ambiances.md#v9-on-foot) during automatic flight or while parked with the stair deployed. E behind the pilot chair takes the player around its left edge and down onto the cushion. E releases the controls and turns the player towards the aisle.
- Keep the hip centre on the cushion during head motion, roll and orbital travel. Share the inertial response between eye and spine. Resolve the arms after bending the spine. Drive the palms from the displayed stick and throttle transforms. Both soles follow the fixed pedal planes.
- The [V9 station](recherche-poste-pilote.md) owns the view limits. Look with the mouse while parked. In manual flight hold the right button or toggle H. Release to steer with the view held. R restores the flight sightline.
- Keep the inner glass visible on foot inside the shuttle. Dome reflections and deposits stay on the pane while stepping around the chair.
- Start reaching as the hips lower. Lead with the right hand and clear the moving throttle with the left. Release both grips before rising. E reverses an unfinished exit. Moving the view takes over from the entry glance.
- Claim the sequence pilot once per boarding cycle. Preserve the eight passenger paths and the completion event. Render the local body continuously from the aisle into the cockpit.

**Pilot experience**

- In space, steering brings the flight path back towards the nose. A reversal keeps momentum through the turn. The pilot can brake deliberately.
- In air, yaw input adds a gentle bank and redirects lift. The pilot can roll directly. Lowering the wheel or holding X progressively reduces speed.
- At a commanded stop, stabilizers hold world position against the local gravity and wind. A new wheel or thrust command resumes flight.
- An unpowered airborne ship settles under gravity. Wing lift, vertical thrust or a powered hold can support it. Selecting zero on the atmospheric transport commands that powered hold.
- A fast descent from space produces a short burst of hot gas and sound. Flying fast along a coastline or leaving the atmosphere keeps the ordinary engine and wind cues.
- Walking brings the listener inside a helmet. Nearby vegetation, footsteps, breathing and radio should be distinguishable with the master at its default gain.

**Design basis**

| Reference | Decision for Exolune |
| --- | --- |
| Frontier separates inertial flight, powered manoeuvring and engine boost. Cloud Imperium's flight design describes the different control needs of docking and travel. [Elite Dangerous manual](https://hosting.zaonce.net/elite/website/assets/ELITE-DANGEROUS-GAME-MANUAL.pdf) [Cloud Imperium design notes](https://robertsspaceindustries.com/en/comm-link/engineering/15031-Design-Notes-Flight-Model-Changes-In-Star-Citizen-Alpha-20) | Put precision at the bottom of a continuous power range. Give the pilot full forward thrust and boost anywhere, with explicit braking. |
| Pioneer describes a cruise controller which follows the ship's heading and allows temporary thruster overrides. [Pioneer flight controls](https://github.com/pioneerspacesim/pioneer/blob/master/Quickstart.txt) | Let a wheel change or a reversal produce a visible change in the flight path. Keep full power directly accessible. |
| Lift acts across the relative flow, drag along it. Their magnitude scales with dynamic pressure. [NASA Glenn](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/lift-to-drag-ratio/) | A few vector operations per integration step give speed-dependent lift, a banking response and drag. Use the ship's motion through the local air. |
| Banking tilts the lift vector and gives it a horizontal component which turns the aircraft. [NASA Glenn on banking turns](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/aircraft-motion-turns/) | Couple bank to the curvature of the actual path. Use wind-relative velocity for sideslip, so a crosswind still carries the craft over the ground. |
| Stagnation-point convective heating rises steeply with speed and depends on density and nose geometry. [Sutton and Graves, NASA TR R-376](https://ntrs.nasa.gov/citations/19720003329) | For a fixed effective nose, use a normalized heating cue with thermal inertia. A fast lunar pass gives no entry light or atmospheric roar. |
| The bow shock compresses the atmosphere ahead of an entering craft. Hot gas flows around the windward face and expands on the leeward side. [NASA Ames](https://www.nasa.gov/ames/entry-systems-and-technology-division/thermophysics-facilities-faq/) | Give the emitting layer thickness and a stand-off distance ahead of the hull. Sweep it downstream relative to the air. Check the changing silhouette from several angles. |
| Orion EFT-1 shows an amber patch beside a clear view of Earth. STS-42 shows a pale glow through a dark flight deck. Artemis I also shed fragments of heat-shield material. [Orion photograph](https://www.nasa.gov/image-article/orion-re-entry/) [STS-42 photograph](https://images-assets.nasa.gov/image/S42-45-033/S42-45-033~medium.jpg) [NASA OIG, figure 3](https://oig.nasa.gov/wp-content/uploads/2024/05/ig-24-011.pdf) | Let the exterior gas light nearby cockpit material. Use occasional bright grains with independent trajectories and leave the instruments readable. |
| Windshield rain needs a continuous mapping on each exposed pane, consistent scale and separate cabin occlusion. [Laminar Research](https://developer.x-plane.com/article/windshield-rain-effects/) | Keep water attached to the selected cockpit surface. The opaque canopy frame and dashboard hide the effects. |
| Fine scratches scatter light in relation to their tangents. Their apparent strength changes with the source, the observer and the pixel footprint. [Werner et al.](https://rgl.epfl.ch/publications/Werner2017Scratch) [Velinov et al.](https://light.informatik.uni-bonn.de/papers/VelinovEtAl-RTWaveOpticalScratches-EG2018.pdf) | Use groups of gently curved grooves anchored to the dry pane. Filter perpendicular to each groove and light its local three-dimensional tangent. |
| ElevenLabs supports loopable effects with specified durations. [Sound effects guide](https://elevenlabs.io/docs/overview/capabilities/sound-effects) | Generate isolated sounds, retain their recipes and load the cooked recordings locally. Mix layers continuously from the flight state and sampled habitat. |

**Shared inputs**

| Signal | Units and owner | Consumers |
| --- | --- | --- |
| Position, velocity and local vertical | World metres, m/s and unit vector, from flight and the celestial body | Motion, existing swept contact, pilot instruments |
| Velocity relative to the air | World m/s, from flight | Drag, lift, surface flow direction |
| Density and equivalent airspeed | Sea-level density ratio and m/s, from flight | Wind loading, wet glass, sound transport |
| Dynamic pressure | Pa, from flight | Aerodynamic response and checks |
| Engine effort | Unit interval, from delivered thrust | Propulsion sound and instruments |
| Entry heat | Unit interval, from the ship's inward passage, atmospheric load and time within the event | Exterior gas and sparks, reflected light, systems display and entry sound |
| Liquid precipitation, cloud water and frost | Existing weather and climate samples at the exposed surface | Water collection and drying |
| Habitat and listener | Existing world sound probe, walking state and camera mode | Trees, outside ambience, cockpit and suit mix |

**Flight model and tuning**

- `FlightDynamics.h` integrates a point mass in double precision. Each frame advances up to 0.1 s in steps of at most 1/60 s. The interactive hull sweep validates the resulting travel.
- Exolune uses inverse-square gravity from its existing gravitational parameter. Each moon contributes the surface gravity and radius in its manifest. The local lunar field dominates inside four lunar radii and blends back to the primary by eight radii.
- The molecular atmosphere shares its 8 km scale height and 100 km top with rendering. A smooth taper over the last scale height closes the flight medium. The existing climate wind supplies the air velocity.
- Dynamic pressure is `0.5 × 1.225 × densityRatio × relativeSpeed²` in Pa. Axial drag uses an effective ballistic coefficient of 2,400 kg/m². A broadside hull presents four times that drag area. At very high speed the fractional drag rate approaches 1.2 per second, preserving a controllable coast.
- In vacuum, steering rotates the velocity vector along an arc towards the new heading. Its length carries through a turn. A settled, unpowered ship can follow an orbit under gravity. Air density and dynamic pressure blend this assistance into atmospheric flight.
- Atmospheric trim builds between 22 and 80 m/s equivalent airspeed. Docked transport wings also trim the weight according to their steering authority. Incidence changes the lift, bank turns the heading and reverse flow sheds lift. Acceleration from the wings is limited to 40 m/s². The fin reduces sideslip relative to the wind.
- The transport blends steering from reaction jets to elevons and split rudder between 90 and 150 km/h of forward indicated airspeed. The wings must be docked and the flow predominantly nose-first. Strong sideslip, high incidence and loss of forward airspeed return authority to the jets. In wing-borne flight the lateral keys steer and the vertical keys pitch. [Wing controls](spec-vaisseau.md)
- The first 24 wheel notches select cruise speeds. Notch 15 commands 100 m/s. The cruise response is 0.18 s on the manually piloted transport and 0.35 s on the other ships. In air, the controller reads forward speed relative to the wind. Notches 25–30 command a continuous burn at any altitude.
- Yaw adds up to 25 degrees of bank through a 0.34 s response. Equivalent airspeed builds authority from 28 to 85 m/s. Steep pitch and manual roll progressively release the assist.
- The wings extend with density and equivalent airspeed. At high dynamic pressure the target retains 52% travel. Hover, vacuum and the hot entry phase allow full retraction. Opening uses a 0.36 s response and closing uses 0.52 s.
- Brake panels follow requested deceleration and air pressure. The wing waits for brake clearance before folding into the nacelle. Normal flight or a fast departure reopens the wings even after repeated closing cycles.
- A lower cruise setting or a brake command builds deceleration over 0.14 s on the transport and 0.33 s on the other ships. During a transport stop the retro jets and aerodynamic drag shed ground speed together. Lift and lateral jets arrest sink and wind drift.
- Below 0.22 m/s the stabilizers capture the stop. An atmospheric transport retains the stop command after X, Down or the last downward wheel step. In hover the pilot can translate and release the control to stop again. The forward lever, Up or boost resumes flight.
- Atmospheric transport lever shortcuts engage at a local density ratio of 0.00022. Up selects full travel. The cruise regime blends out as the air thins. In vacuum Up gives a momentary burn and zero permits a coast. Shift engages boost.
- The drive reports total effort for the mix and axial output for the main nozzles. The pilot's seat responds to specific force, so free fall does not push the pilot back.
- An observed ship position at or above 100 km arms atmospheric entry. Crossing 92 km inwards qualifies the passage at an airspeed of at least 1,800 m/s and a radial descent of at least 100 m/s. The hot phase can start below 78 km when density and relative speed produce sufficient flux.
- During the event, brightness follows `sqrt(densityRatio) × (relativeSpeed / 2500 m/s)³`. The burst fades over its last three seconds and ends within twelve seconds, or earlier as the ship approaches 40 km. Levelling, ascent and sub-threshold airspeed extinguish it. Another visit above the atmospheric ceiling rearms the effect.
- Flight tuning belongs in [the integrator](../MyPlanetEngine/FlightDynamics.h). All ships use the shared integrator. The fighter and shuttle show the moving panels and separate retro and stabilizer exhausts. It represents assisted point-mass flight with a six-axis control interface. Rigid-body inertia tensors, measured airfoils, structural damage and predictive thermal protection are outside this first version.

**Controls and state changes**

- In vacuum, releasing Up restores the wheel setting. Yaw and pitch engage spaceflight assist. Hold X to capture station keeping. P shows the transport's atmospheric throttle and hover controls. Tab cycles the cockpit, chase and bare views.
- The detached camera keeps its exploration controls. The pilot's attitude survives a change of terrain reference frame.
- Swept hull and chase-camera contact remains authoritative over the proposed displacement. Walking uses its own controller and the parked ship.
- A route pose can seed physical velocity along the nose. Re-selecting a pose resets the flight and thermal history. The entry review starts above the atmosphere and crosses it during playback. An authored `depuis-espace` pose explicitly replays a preceding steady descent through the same conditions.
- Cinematic poses retain their authored timing. Air loads and wing motion read the path. A five-second actuator history makes wing motion consistent at a chunk boundary. The entry camera track sets `coast` so an unpowered pass has dark exhaust nozzles.

**Rendering and sound**

- Share the glass material and weather response across classic, fighter and Navigator cockpits. Each model supplies its optical surface. Preserve the Navigator's mirrored silhouette from outside.
- Render fine glass surface detail after temporal reconstruction. Occlude it against cockpit structure. Bare and detached cameras give a clean view of the world.
- The opaque ship writes a coverage bit into the solar attachment. The final resolve carries that bit in history alpha and rejects a history footprint crossing the ship silhouette. This applies to the early cockpit pass and the reflective exterior overlay.
- Give the bow a detached luminous front and the flanks a cooler, thinning flow. Use the opaque scene depth to decide how much gas a viewer can see in front of the hull. A cold stationary cockpit tests the dry coating.
- Keep the walking view transparent from corner to corner. The two surfaces of the clear visor transmit the scene and reflect incident light from the surrounding world.
- Layer propulsion, cabin, hull airflow and entry resonance in flight. In the suit, mix breathing with exertion, protected radio and the existing habitat and contact sounds.
- Retain the Navigator's quiet propulsion identity. The calm cockpit and ordinary climb must sound different from entry.
- Read files during audio initialization. Bound playback voices, keep generated media local and apply the existing mix controls.

**Assets and ownership**

- [Ship profiles](../MyPlanetEngine/ShipProfiles.h) supply the water-map dimensions and physical scale. Classic and fighter retain their original glazing. The Navigator uses its 2560 × 1536 panoramic mapping at 1.8 mm per texel.
- [Surface optics](../MyPlanetEngine/OpticalSurface.hlsli) supplies pane wear and Fresnel response. Micro-abrasion is mapped in metres on the classic and fighter panes and on the angular Navigator field. The helmet retains its separate, finer wear treatment.
- A [48 × 48 cubemap on six faces](../MyPlanetEngine/ShipShockHull.cpp) records a convex envelope of the selected VSX model once at load. The windward gap and layer thickness are measured in metres. The [volume shader](../MyPlanetEngine/ShipEntryVolumePixel.hlsl) integrates emission and transmission along the view ray up to the first opaque surface. The metal and glass receive separate, local highlights.
- The narrow incandescent core gets finer integration than the surrounding air. The shader takes at most 64 steps per ray inside the projected volume. The two shoulders can stretch 1.30 m downstream while the wake behind the engines fades.
- The visor reads the walker's exertion and local water. Condensation grows low on the glass. Rain beads refract the scene through the outer surface and dry after the shower.
- One GPU weather sample schedules the water passes. A dry, empty surface dispatches zero particle and atlas groups. Existing droplets keep their motion after rain stops. The film keeps drying to the 0.5 µm visibility threshold before a final clear. [Windshield rain in X-Plane](https://developer.x-plane.com/article/windshield-rain-effects/)
- The [particle shader](../MyPlanetEngine/ShipEntryParticleVertex.hlsl) sheds small grains from exposed shoulders and from the compressed gas. The hull, cockpit posts and wings occlude them. The volume and particles skip their draw calls when cold.
- [The audio manifest](../assets/audio/immersion/bank.ini) identifies the seven production takes, source hashes, prompts, channel layouts and nominal gains. The [PCM receipt](../assets/audio/immersion/cooked.json) identifies the exact cooked sounds. The local bank totals 7,761,498 bytes.
- [The runtime mixer](../MyPlanetEngine/WorldAudio.cpp) maps flight and habitat signals onto the layers. The procedural Navigator resonance, ground material contacts and wildlife keep their own identities. [Audio design and verification](recherche-son.md)
- Enter or the radio button plays the French relay response over the cockpit or helmet receiver. The mix briefly ducks under the voice. Airflow, foliage and entry noise need their respective physical source. The sealed receiver and breathing work on the moons.

## Weather, sightlines and perceived speed

- In a settlement, the local roof field clips precipitation below cover. The worn visor stops accumulating drops under cover and drains existing water. Head motion changes the flow on the visor.
- Exposed architectural glazing uses nearby roof samples, wind and wetness for small beads and moving trails. The field remains attached to the pane when the observer turns.
- The [walking controls](spec-marche-ambiances.md) include a helmet toggle. Removing it also removes the visor layer.

- A racing camera can blend its framing with vehicle speed. Driving-simulator research also relates perceived speed to geometric field of view and peripheral optic flow. Exolune opens the pilot's vertical field by up to 6° with equivalent airspeed and another 2.5° with nearby surface motion. In vacuum, main-engine effort can open the lens by up to 3.5° during a burn. The lens takes 0.55 s to cover 63% of a widening step and 0.85 s when recovering. [Unity racing camera sample](https://github.com/Unity-Technologies/com.unity.cinemachine/blob/main/com.unity.cinemachine/Documentation~/samples-tutorials.md) · [Mourant et al. on optic flow](https://www.sciencedirect.com/science/article/abs/pii/S0141938207000236)
- Rain streaks are the projected path of falling drops over a short exposure. Wind and observer velocity determine their direction. A local rain curtain reduces distant contrast. [NVIDIA rain rendering](https://developer.download.nvidia.com/SDK/10/direct3d/Source/rain/doc/RainSDKWhitePaper.pdf)
- Star Citizen uses nearby grains to give a pilot parallax. Motive describes the same need for an exterior reference in Squadrons. Redout 2 combines camera framing with motion cues. [Cloud Imperium VFX discussion, 55:03](https://www.youtube.com/watch?v=RpQ5ce-yVVU&t=3303s) · [Motive on cockpit motion](https://www.ea.com/ea-studios/motive/news/the-making-of-vr-part-1) · [34BigThings on Redout 2](https://www.unrealengine.com/blog/the-real-engine-driving-redout-2-s-liquid-fast-graphics?lang=en)
- Exolune projects grains from stable three-dimensional cells around the pilot. The path of each grain over a short exposure becomes a tapered streak. Translation determines its length and direction through a turn, a reverse manoeuvre or a coasting interval. Looking sideways shows lateral flow. A stationary turn produces no streaks.
- Each doubling of speed above 75 m/s blends into a larger cell spacing. This keeps individual grains trackable at orbital speed. The outer view carries the strongest motion while the forward sightline stays clear. Streaks pass behind terrain, opaque cockpit structure and instruments. Rain reduces their density as the falling drops take over.
- Leaves tumble within reach of local trees and shrubs. Detached leaves and branches share the climate wind and an eight-second gust over a slower 32-second variation. Local weather moves while the planet-wide cloud map is held for inspection.
- Thick convective columns can discharge near the cloud base. Each event fixes its channel and branches in the world. The sky, the wet glass and the rain receive the same pulse. Thunder reaches the moving listener when the wavefront travelling at 343 m/s catches up. [National Weather Service on thunder](https://www.weather.gov/safety/lightning-science-thunder)
- The clear walking visor spans the full image. Rays cross both faces of a 3.2 mm wall with a refractive index of 1.5. A 99 nm antireflection coating on the inner face and the bare outer face produce separate, angle-dependent reflections. [PBRT on dielectric interfaces](https://pbr-book.org/4ed/Reflection_Models/Dielectric_BSDF)
- Fine polish marks stay on the curved glass. They scatter light from the visible solar disc, nearby scenery and lightning. Terrain and cloud transmission determine when sunlight reaches them. A mark can brighten against a dark ridge and darken against bright sky. [Gu et al., Dirty Glass](https://www.cs.columbia.edu/cg/pdfs/1180027252-egsr07final.pdf)
- Up to 1,536 drops share the canopy's adhesion, merging and drainage rules. Glass, water and air bend the view at each wet exit point. A filtered copy of the resolved HDR image softens the scene seen through close water while the eye is focused on the landscape. Display response and HUD follow the glass.
- Exhalation after exertion mists the lower glass on the inside. Outside temperature, breathing rate and ventilation determine the amount and recovery. Light from the scene supplies the colour of the mist.
- In its April 2018 demonstration, Cloud Imperium showed smears catching a bright source and the inner edges fogging with exertion. Its monthly report records the rollout of the revised glass shader across existing Star Citizen helmets. These observations informed Exolune's light and breath response. [Developer demonstration, 0:35](https://www.youtube.com/watch?v=h2mbQoQ4lLQ&t=35s) · [April studio report](https://robertsspaceindustries.com/en/comm-link/transmission/16551-Monthly-Studio-Report-April-2018)
- A 96 × 48 directional map stores incident light and sky visibility in planet coordinates. On foot it observes the rendered surroundings and filters the image across each angular sample. Unseen directions return to local sky and ground illumination as time passes or the wearer moves. A change of site starts a fresh observation.
- Airborne particles use world positions, opaque depth and their own exposure interval. The glass overlays them after temporal reconstruction. The [flight route](../tools/tests/2026-12-05.txt) pairs a slow and fast coastal pass and includes forest, desert, rain and lunar suit views.

**Acceptance in the engine**

| Scenario | Observation |
| --- | --- |
| Turn through 90 degrees and reverse in space | The path follows the new heading promptly. The pilot carries speed through the turn and can choose when to brake. |
| Bank over the ocean, then repeat at low airspeed | Lift turns the flight path and weakens as the hull loses airspeed. |
| Stationary near the surface | Cut thrust to settle, hold X to arrest the descent, then release it to settle again. The ground supports the hull. |
| Cross into Exolune, cruise below the entry layer, then climb | The crossing lights the air ahead of the bow and along the flanks once. Gas, sparks and entry sound die away during flight. Fast level passes and departures stay clear. |
| Same cockpit at low speed, in rain and at night | Surface water follows the pane, markings stay subtle and instruments remain legible. Repeat on each model. |
| Airless moon, moving and on foot | Gravity and contact remain active. Entry glow, outdoor wind and habitat are silent or absent. Suit breathing and radio still work. |
| Forest floor, walking, sprinting and stopping | Breath follows exertion. Foliage follows local vegetation and wind. The radio can be triggered once per press. |
| Cockpit, chase, bare, detached camera, suit, then cockpit again | Each switch selects the correct optics and sound perspective. Old weather, heat and radio must respect their lifetime. |

**Implementation and review sequence**

1. Integrate the bounded flight step behind the existing control and contact paths. Exercise gravity, braking, coasting, heating and timestep variation.
2. Connect the optical surfaces and audio mixer to the same physical state. Exercise every cockpit and the walking view.
3. Build Release x64 and fly the [assisted flight route](../tools/tests/2026-11-20-vol-assiste.txt). Compare the marine pass and vacuum turn at the same indicated speed. The separate [immersion route](../tools/tests/2026-11-20-vol-immersion.txt) covers the suit, radio and cockpit weather.

**Functional evidence**

- The dry Navigator route compares 0, 22 and 295 m/s over the same coast and a 7.75 km/s unpowered orbit. Matched 1280 × 720 engine captures show streaks on sky and water at 295 m/s and against the stars in orbit. The stationary coastal pair is pixel-identical. [Dry flight review route](../tools/tests/2026-12-06-vitesse.txt)
- A native replay at a fixed 65° field of view accelerates from rest to 295 m/s and brakes to a stop. The exterior streaks appear and fade with speed. During a separate coasting orbit a 65° head turn changes the projected streaks from forward convergence to sideways flow.
- The Navigator's native coastal views measured 60.0° at 22 m/s and 68.5° at 295 m/s from the same altitude and heading. In the interactive orbital view the lens opened from 60.0° to 63.5° under full engine power and returned progressively to 60.0° after release.
- The wet coastal view tests bead refraction across the horizon. The dry forest and lunar views test transmission at the corners and the change in reflections as the wearer turns. [Weather review route](../tools/tests/2026-12-05.txt)
- The visor route opens on a sunlit desert ridge. F2 repeats the exact pose with the source behind the wearer. F3 and F4 face opposite ways in the same coastal shower. F5 tests running and recovery in the forest. F6, F7 and F8 cover lunar light, the Navigator's wet canopy and a dry night. [Visor review route](../tools/tests/2026-12-06.txt)
- In the forest replay the wearer reached 3.6 m/s. The inner condensation signal measured 0.64 just after stopping and 0.15 four seconds later. The exterior stayed dry throughout. Both coastal views sampled full rain, and a 61° head turn kept deposited water on the moving glass.
- The [production flight checks](../tools/tests/flight_dynamics_checks.cpp) exercise the three lunar gravities, an unpowered orbit, contact support, vertical thrust, powered braking, banked lift, heating and frame subdivision. At a 250 km circular orbit the radius drifts less than 2 m in two minutes.
- The [walking and audio checks](../tools/tests/check_walking.ps1) render 21 s through the game's mixer. The sequence covers entry, vacuum, walking through trees and a radio call at 15.5 s.
- In dense air a 45-degree bank at 100 m/s changes course by 28 degrees in five seconds. A 16 m/s crosswind carries the trimmed hull with the air. One second after a commanded reversal in space the velocity is within one degree of the nose.
- The [interactive cockpit check](../tools/tests/check_cockpit_wheel.py) sends wheel detents to the native window over the sea and in space. In space the first and third settings reached 4.8 and 14.9 m/s. On the steep descent from 102 km the light lasted about six seconds and extinguished near 39 km at 8.4 km/s. The 7,750 m/s level pass stayed cold. The [entry checks](../tools/tests/entry_heat_checks.cpp) also exercise shallow approaches, exits, reversals and a second passage.
- Thirteen [native still cases](../tools/tests/capture_flight_immersion.py) cover the three cockpits, matched entry and level poses, the playable chase camera, the forest visor and two lunar controls. Rain changes the exposed glass on all three ships. The lower opaque dashboard stays unchanged in the dry/wet comparison.
- The [exterior check](../tools/tests/check_entry_volume.py) locates the silhouette using a cold ship and the same empty view. On all three craft the hot front changes at least 99% of the patch clear of the nose. Flank coverage reaches about 54% on the fighter, 60% on the classic and 65% on the Navigator. The distant-sky control stays cold. Inside the fighter, the horizon retains 90% of its measured cold contrast.
- The [twelve-stop route](../tools/tests/2026-11-20-vol-immersion.txt) opens in orbit. F2 and F3 compare entry speed. F4 exercises powered support. F8 and F11 compare the suit in forest and vacuum. F12 starts below the clouds for a rain pass.
- The [motion capture](../tools/tests/capture_reentry_motion.py) follows an 18-second passage from the cold approach through the luminous layer and back to cold flight. The exterior camera travels around the moving ship from ahead of the bow to the rear quarter. The cockpit camera turns 32 degrees and leans 9 cm. A separate six-second shot inspects dry scratches in grazing sunlight.
- Under a sun 13 degrees above the sea, fine scratches on the classic pane brighten on one side and darken on the other. Disabling only the scratches changes the sampled side highlights by up to 21 levels out of 255. The forward sight changes by at most four levels in this pose.
- The [thrust and windscreen route](../tools/tests/2026-11-20-propulsion-verriere.txt) opens in entry. F1 and F2 compare the same cockpit hot and cold. F3 and F4 test full-power departures. F5 and F6 reverse the grazing light. [First iteration and pilot feedback](log/spec-vol-immersion-historique.md)


**Panoramic flight deck**

- The flight path, terrain and pilot controls set the duration of a continuous descent take. The music follows the recorded flight.
- In atmosphere, roll trim restores the last pilot-selected bank after combined pitch and yaw. Manual roll takes priority. Vertical flight and vacuum release the levelling torque.
- Both outboard console screens replace their central drawing area during reception. The amber lamp follows the carrier through pauses. The segmented meter follows speech energy. The three forward displays retain their primary flight instruments.
- Enter requests the ordinary cockpit transmission. During a recorded mission, a controller can supply the level of its own radio programme with each frame. The pilot uses the ordinary free-look control to glance at a console.
- The shuttle concentrates its incandescent sheath beside the pilot station. Detached particles stretch downstream with airspeed. This distribution uses hull coordinates so a head turn exposes the same physical gas.

**Panoramic shuttle during entry**

- Derive the lower rail at each azimuth from the zero crossing of the cooked canopy distance field. Project its light and shedding sites onto the fitted surface in ship coordinates.
- Keep compression fibres attached to a hull meridian. Advect the surrounding roll and curl using an integral of equivalent airspeed. Pilot head motion changes the viewing ray through this volume.
- Assess material cues on a player-controlled descent. Ship acceleration drives the seat spring and pressure drives the heating and aerodynamic surfaces. [Live capture](lancement.md#live-cockpit-recording)
