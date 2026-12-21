# Walking and environmental audio

**Status**
- Implemented on 2026-11-01; Release x64 and targeted controller/audio checks pass.
- Ground placement visually checked in tropical forest, desert, snow and a coastal plain.
- Ship return, keyboard/button mute and visible refusal above the sea checked.
- F10 reaches its route test without opening a modal Windows menu.
- Listening and the complete interactive route remain for user review.
- Footstep revision: six recorded material banks; textured coating selection and targeted PCM checks pass.
- Contact labels visually checked: grass in forest, sand in desert, snow on the plateau, bare soil on the coastal plain.
- Integration on current public main preserves its ship selection, cloud contrast and existing vegetation.
- Milestone: `jalon/2026-11-02-marche-ambiances`; vegetation authoring continues separately.

**Controls**
- Enter calls the radio through the suit. Breathing follows exertion. [Helmet, cockpit and audio](spec-vol-immersion.md)
- Press 0 or use the helmet button to remove or replace the helmet. This also controls the suit breath and personal radio.
- Only free, supported seats within reach accept the player. Keep the standing approach clear for the return.
- E operates a door or sits on the indicated seat. E, a movement key or Space returns the player to the grounded approach point. Mouse look remains available while sitting.
- Use E at the pilot station. Reserve J for the direct debug shortcut.
- Hold Alt or toggle M to release the cursor and click a button.
- WASD/ZQSD follows physical key positions; arrow keys also work.
- Shift runs; Ctrl crouches; Space jumps; H toggles the small walking bob.
- Mouse look is direct, without the flight stick or roll.
- Y, or the sound button, mutes and restores master volume.
- Tab and Backspace retain the ship views and free camera.
- Alt releases the cursor; Windows menu activation must not capture route keys or suspend the game loop.

**Disembarkation**
- Query the dry ground beside the ship. Under a folded bed, place the walker on the floor of the connected air interval if the crouched body fits.
- Refuse submerged ground and slopes above 45 degrees; show a message in the action overlay.
- Hold the ship at its saved pose, with throttle and jets stopped.
- The V9 requires parked gear and a fully deployed stair. Other models retain dry-ground placement and return to the saved flight view. [Transport landing](spec-vaisseau.md)

**V9 on foot**

- Mission departures on foot begin facing the stair. E releases the cockpit controls into the forward aisle. During automatic flight, retain the cabin frame until the hull locks and the stair opens. J is the direct debug shortcut. The pilot station accepts E when approached from behind. A passenger seat never advances the pilot checklist.
- Follow the [pilot chair](recherche-poste-pilote.md#aisle-and-pilot-chair) around the raised left armrest. Alternate the approach steps. Plant the right heel below the panel. Sit on both supports. Bring the left leg in after the hips settle. Keep the hands moving towards the controls. Both feet return to the deck before the hips rise. E reverses the sidestep, body motion and hand gesture. The mission takes the seat when the hips settle. Keep the original standing point available if the player turns back.
- Keep metal footfalls in step with the guided gait. Resume the ordinary walking solver at the supported aisle point. Refresh its floor patch during the rise.
- [Sample the parked hull](../MyPlanetEngine/D3DAppCabin.cpp) in its own frame after the underlying apron or terrain. Each walker substep resolves a tread, the landing or the deck. Check headroom against the lower of the terrain roof and liner. Reserve the full capsule radius at the hull, seat shells and jambs.
- E moves the two leaves from either side. Use the clear width at the current pose. Protect a crossing and keep the passage open for the boarding cast. A closed door blocks walking and chair selection across it.
- Face a free seat from the aisle and press E. Keep the standing point in the aisle for the return. The [seated body and eye](../MyPlanetEngine/V9Seats.h) follow the same approach and load clock as furniture. The final waypoint of each scripted passenger reserves a physical seat.
- Use exposed metal on the steps and sheltered metal on the deck. The liner removes weather exposure and contributes to the enclosed listener mix.
- Check the packet with `python assets/vaisseau/navette_aaa/check_cabin.py`. Run `tools/tests/check_walking.ps1 -BodyOnly` and `python tools/characters/check_pilot_cast.py`. Walk the [route](../tools/tests/2026-12-16-cabine-v9.txt) in both directions.

**Controller**
- Standing eye: 1.68 m; crouched eye: 1.05 m.
- Walking: 1.5 m/s; running: 3.6 m/s; crouching: 0.75 m/s.
- Normalize diagonals; smooth acceleration and braking.
- Gravity: 9.81 m/s²; jump: 4 m/s at launch, approximately 0.8 m high.
- Substeps: at most 1/120 s; frame integration capped at 0.1 s.
- Sample 9×9 walking columns over 4×4 m at 0.5 m spacing. In fold review mode their shared source triangles have a 0.125 m pitch and cover the possible 2.2 m overhang around the body.
- Carry position, look and tangent velocity around the sphere in double precision.
- Interpolate ordinary ground heights and test a 0.25 m footprint with a 0.30 m obstacle margin. At a fold, inflate the source triangles by the body radius and require the foot and head centres to fit within one connected air interval.
- Block steep ascent; retain motion along a blocked face.
- Keep ordinary descending slopes grounded; ledges start gravitational falls.
- Stop at unsampled or submerged ground.
- A ceiling arrests a jump and limits standing height until the walker leaves the low passage. If a recentered terrain sample cuts the body, restore the last nearby verified position and probe it again.
- Trees, placed rocks and the hull currently have no solid collision; swimming is not implemented.
- The terrain renderer, free-flight contacts and walking probe share the fold review switch. [Terrain geometry](geometrie.md)

**First-person body**

- Look down while walking or seated. The [local player](recherche-corps-premiere-personne.md) uses the existing camera, a bounded lean and independent head and body heading.
- Seat height follows the cushion. The legs face its fitted front. Look around without rotating the pelvis. A missing compatible character bank preserves walking and seat controls.
- Commit the gait after terrain and city collision. The accepted stride drives both the walking pose and the two alternating foot contacts. Obstruction and airborne motion stop that clock.
- E checks a supported standing path past the arms. Align in front of the seat before lowering the hips. Use E again or a movement key to stand and return along the checked path.
- The head turns up to 85° each side. Looking down narrows this to 65°. Resist outward input near the stop. Reverse immediately.
- The [walking route](../tools/tests/2026-12-16-corps.txt) covers the gait. The [mixed route](../tools/tests/2026-12-16-pilote-v9.txt) includes lateral approaches to the sofa and chair on F8 and F9.

**Foot contacts**

- Resolve the same support as the walker. Only faces on that placement within 8.5 cm of its current tread can supply the finish. Vote over the centre and four points 6 cm away. Give the centre priority on ties.
- Paving, timber, metal, tile and soft coverings have distinct damped responses. Generate them once at load from the six hard sole takes. Use the actual surface roughness for the final filter and pitch.
- Apply the same garden clearance, mowing, soil and gravel masks to natural contacts as to visible city ground. Preserve rock, sand and snow coverage.
- Send only the local steps to a short stereo return. Lateral enclosure controls the level. Clear the tail on mute and scene reset. The direct attack is unchanged.
- Trigger by actual grounded distance; no repeated steps while blocked or airborne.
- Stride: 0.78 m walking, 1.10 m running, 0.60 m crouching.
- Add a contact on sufficiently strong landings.
- Read `GroundMaterials` with material textures and height blending at a fixed 0.12 m contact footprint.
- Compose exposed areas in rendering order: soil/grass/sand, scree, rock, beach, snow.
- Normalize base soil shares; residual soil participates in selection.
- Select distinct soil, grass, loose gravel, hard rock, sand and snow recordings.
- Keep six takes per material; exclude the immediately preceding take in each bank.
- Mix at most two exposed materials; retain the second when it occupies at least 15% of their combined area.
- Use equal-power contact gains, ±1.5% pitch variation and subtle alternating left/right pan.
- Dampen wet contacts gently; rainfall alone never selects a puddle or mud sound.
- Invalid probes emit no fallback step.
- Show the dominant contact material below the walking buttons.

**Habitat and weather**

- Rain contact uses overhead cover. Acoustic attenuation uses lateral enclosure and the current opening of nearby doors. Roof patter remains audible. Footsteps, nearby door sounds and personal audio retain their own signal paths.
- Sample existing material and vegetation fields at a fixed physical footprint.
- Read climate winds through `Climate::At`.
- Read showers and cloud droplets through `WorldWeather.hlsli`, shared with canopy weather.
- Probe every walking frame and at up to 10 Hz in flight through the existing frame fence.
- Continuous layers: wind, leaves, liquid rain, nearby surf and warm-night insects.
- Recorded birds and procedural wetland calls use sparse voices. Thunder comes from the same world location as the visible discharge and reaches the listener at the speed of sound.
- Sun elevation drives day/night; cold, altitude, rain and habitat suppress inappropriate fauna.
- Ground layers fade over 120 m of clearance; outdoor sound follows atmospheric density.
- The cockpit attenuates and filters the exterior mix.
- Smooth habitat transitions; discard old-location calls after teleports.
- Animal calls retain world positions during playback.
- Stereo pan, distance attenuation and rear filtering follow listener motion.
- Calls are virtual ambience sources; they do not add visible or simulated animals.
- Surf uses sea/beach evidence and height as a proximity approximation.
- Wind shelter uses vegetation cover; acoustic terrain occlusion, diffraction, HRTF and geometric reverberation remain future work.

**Runtime**
- Keep XAudio2; add no middleware or runtime decoder.
- The original contact and bird bank holds 42 mono PCM16 recordings at 48 kHz, totalling 2,283,646 bytes on disk.
- The immersion bank supplies cabin, suit and atmospheric layers alongside those recordings. [Bank and provenance](../assets/audio/README.md)
- Precompute wetland and thunder samples at startup.
- Bound transient playback to 12 voices and a 32-slot single-producer queue.
- The callback performs no file access, dynamic allocation or locking.
- Skip ship synthesis after its fade reaches silence.
- Add no per-frame CPU/GPU wait; disembarkation performs one explicit ground query.
- Automated captures and films remain silent; ordinary automated views skip the probes.
- Missing recordings fail explicitly; no audio device leaves the game usable.
- No performance or quality benchmark was requested or run.

**Mix settings**
- Default gains: master, footsteps, ambience and ship all at 1.
- `MYPLANETENGINE_AUDIO="1 1 1 1"` sets these gains independently in [0,1].
- A local executable profile may use `[Audio]` and `Volumes=1 1 1 1`.
- No variable or profile is required for walking or sound.

**Review**
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 -Build -NoLaunch
powershell -NoProfile -ExecutionPolicy Bypass -File tools\tests\check_walking.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 -Parcours tools\tests\2026-11-02-marche-main.txt -Resolution fenetre
```
- F1–F12 cover forest, night, showers, desert, steppe, shore, snow, slopes, sea, poles and orbit.
- The optional sixth pose token `marche` starts a route view on exact ground.
- Check stopping, diagonals, jumps, crouching, steep contact, mute and ship return at several locations.
- Check birds move across stereo when turning; sea and orbit should have no dry-land fauna.
- Match the contact label and audible material at several sites; cross visible coating boundaries while walking.
- The focused checks write isolated six-step auditions to ignored `x64/WalkingChecks/pas-*.wav`.
- With the fold review build, `python tools/tests/contact_columns.py --exe x64/Release/MyPlanetEngine.exe --out G:/Exolune-Revues/contacts --run` reads the live walking columns and sweeps the free camera against the same coastal, inland and flat sites. Choose a new output directory for each run. The CSV files preserve the measured bounds and accepted camera positions.
- Replay the ordinary jump on those exact returned columns with `x64/WalkingChecks/walking_checks.exe --contact-columns G:/Exolune-Revues/contacts/columns.txt.walk.csv`. This exercises landing on the coastal floor, standing clearance under the inland bed and the flat ballistic control.
- Initial prototype choices are archived in `log/spec-marche-ambiances-historique.md`.

**Research and decision**
- [Microsoft XAudio2 callbacks](https://learn.microsoft.com/en-us/windows/win32/xaudio2/xaudio2-callbacks): bound real-time work; avoid storage, blocking and synchronization in callbacks.
- [NVIDIA character controllers](https://nvidia-omniverse.github.io/PhysX/physx/5.3.0/docs/CharacterControllers.html): kinematic control, slope limits and contact handling provide the FPS reference.
- [miniaudio resource management](https://miniaud.io/docs/manual/): asynchronous decode and streaming help large banks; this small resident PCM bank needs neither.
- [Microsoft audio accessibility](https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/105): independent category gains.
- Choice: continuous environmental layers plus sparse spatial recordings, driven by existing world data.
- CC0 and CC BY 3.0 recording credits and reproducible conversion: `assets/audio/README.md` and `sources.json`.
