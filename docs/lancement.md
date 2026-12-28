# Launch the app

**Start a game**

- Run `tools\lance.ps1` or open the Release executable without camera arguments. The title uses the V9 and a live orbital view.
- Choose **Nouvelle mission** for La relève or **Jeu libre** for home, the spaceport or orbit. Use the mouse or the arrow keys and Enter.
- **Échap** opens pause. Save to one of three manual slots. Load lists these and the mission checkpoint. Continue opens the newest valid record. [Session rules](spec-gameplay.md)
- [The review route](../tools/tests/2026-12-21-accueil.txt) keeps the title. Choose a start before using F1 through F5. Explicit `-DepartTest`, `-Position`, `-Camera` and other ship models bypass the title.

**La relève**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 -Parcours tools\tests\2026-12-21-releve.txt -DepartTest 1 -ModeleVaisseau navette -Camera cockpit
```

- Start with `-DepartTest 2` to resume. F1 starts a fresh morning and replaces the checkpoint.
- Open the watch with Insert. Type freely, click a response or press Ctrl+1 through Ctrl+3. Hold End to talk. The configured agent interprets these replies. Escape returns to movement.
- Use [the dialogue and vehicle route](../tools/tests/2026-12-28.txt) to revisit choices, the lunar rovers and direct flight without writing a checkpoint.
- [Home access](../tools/tests/2026-12-21-maison.txt) starts from **Jeu libre**. Use F1 for the loft and turn right at the spindle. F4 and F5 face the same door from opposite sides. Press E to open or close it. F10 checks the patio study. F12 plays the staged morning briefing.
- To hear the companion without writing a checkpoint, start with `-Parcours tools\tests\2026-12-21-voix.txt`. Select **Jeu libre**. Use F1 for the watch, F2 for the quay and F3 for the passing shuttle and F4 for the split. Hold End to interrupt and speak to the companion.
- Follow [the review route](spec-gameplay.md#la-releve) for the crew, nearby traffic and landing.

**Frame rate and V9 flight checks**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 -Parcours tools\tests\2026-12-20-performances.txt -DepartTest 1 -Camera cockpit -ModeleVaisseau navette
```

- The top-right counter averages half a second of frame intervals in both window modes. Shift+I toggles it. Alt+Enter switches window modes.
- Start at F1 on berth 43. Turn the head, check cockpit edges and watch the moving shadows. F2 looks at the parked ship from the quay. F3 starts on the square.
- F4 and F5 fly towards the terminal and over the city. Watch building transitions, glass, tree silhouettes and moving shadows. Use X to brake.
- F6 faces tropical forest. F7 follows the foothills. F8 faces along the beach. F9 looks out to sea.
- A synchronized display can cap the counter. The [automated comparison](optimisation.md#v9-route) measures uncapped presentation intervals.

**V9 recall and occupied cockpit**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 -Parcours tools\tests\2026-12-20-rappel-v9.txt -DepartTest 1 -Camera cockpit -ModeleVaisseau navette
```

- F1 starts at berth 43. Use Tab and orbit with the right mouse button to inspect the occupied pilot. F2 moves the observer to the neighbouring berth. Use Insert and request the shuttle. Close the console to watch the ferry.
- Wait for the stair. Repeat from F3 on Moon 1 and F4 farther north. F5 returns to open terrain on Exolune. F6 tests a moon without a port. The same shuttle stays in the simulation.
- F7 and F8 return to the tropical cockpit. The window title shows the [live rendering paths](optimisation.md). Alt+Enter makes the title visible.

**Lunar rover**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 -Parcours tools\tests\2026-12-20.txt -DepartTest 1 -Camera libre -ModeleVaisseau navette
```

- F1/F3 start at the LVR-04 scout and F2/F4 at the LVR-06 transport on Moon 1. Inspect the [two-seat and six-seat shells](../assets/rover/README.md) and check the ground below the instrument cluster. Reload a fixed walking stop to restore the fleet and clear tracks.
- Face the port step and press E. Follow the door, steps and grip sequence. Press E during the transfer to retrace it. The wheels remain locked until the latch closes.
- Steer with the arrow keys or walking bindings. Down reverses. Hold Space to brake. Allow 42 m from 90 km/h in the scout and 32 m from 72 km/h in the transport on level Moon 1 ground. Enable sound with Y.
- On a clear stretch, hold Up for a standing start. Check the first five speed segments at 50 km/h. Ease the steering back to centre for full acceleration. Allow extra braking room over crests.
- Move the mouse to look around. R centres the camera. Tab switches between the driver's seat and the chase camera.
- Check speed in km/h, the bearing to the bank anchor, steering and grade. Stop on clear ground and press E to step out.
- Look down during a stationary left and right turn. The elbows should hang below the shoulders while the fingers stay on both grips. In open terrain at 20–36 km/h, turn, counter-steer and release. Check the front and rear axles with Tab.
- At F1, tap Left for about half a second near 30 km/h. Straighten between the rocks and the terminal. Use Tab to watch the wheels, then brake before the next passage.
- At F2, veer slightly right at the start. Switch to chase view and cross the shallow depression. Brake and watch the front axle load and settle.
- At F3, approach the hangar obliquely to check the impact, the cabin sound and the recovery. Reverse away from the contact.
- F5–F8 show the exterior, biodome, parked V9 and skyline. F9 starts a pickup on foot. F10–F12 show near terrain on three moons.

**Companion.** Press Insert anywhere or click the AI control with a free cursor. Use the local position readout and vehicle actions without waiting for the dialogue service. Ctrl+K configures LiveKit or HTTP. Keep the game open until the first local installation finishes. Enter sends text. Hold End to speak. Delete restores manual control. [Setup and test flight](spec-ordinateur-bord.md)

**Two-seed tundra flight.** Close the first flight to start the second seed. F12 switches the treatment at the current camera. Each seed has nine stops. Clear skies make ground cover visible on both flanks. N restores the clouds.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/lance.ps1 -Parcours tools/tests/2026-12-04-toundra-versants-g0.txt -ParcoursSuivant tools/tests/2026-12-04-toundra-versants-g1.txt -DepartTest 1 -Camera libre -Resolution fenetre -SansNuages
```

**Woodland violets in June and December**

- F1/F2 compare a northern colony in December and June. F3/F4 compare a southern colony in June and December. Each pair keeps its camera and sun direction.
- F5–F8 repeat both approaches from eight metres. F9/F10 visit the dogwood understory and F11/F12 fly over the northern clearing at 125 m. [Seed 1 route](../tools/tests/2026-12-04-floraison-violettes.txt)

**Woodland spacing in flight**

- F1 opens the reported maquis at 2,000 m on seed 1. F2 and F3 descend to 650 and 90 m. F4 looks across the stand from 4 km.
- F5 visits a second maquis. F6 and F7 compare the same monsoon woodland from 1,550 and 100 m. F8 visits humid forest. F9 and F10 fly at 12 m over the maquis and the monsoon grove. [April flight](../tools/tests/2026-12-04-trouees-sans-trame.txt)

**Vegetation distance review**

- F1–F4 descend through the reported massif in April, from 1,950 m to 240 m above ground.
- F5–F8 compare a winter forest and a maquis. F9–F11 visit a summer clearing and dry savanna.
- F12 switches the former and bank-derived materials and coverage at the same camera and date. [Seed 1 route](../tools/tests/2026-12-04-raccord-vegetation.txt)
- A second flight climbs over a wet meadow and a steppe to 120 m. F7 and F8 inspect their footprints from above. [Seed 0 grassland route](../tools/tests/2026-12-04-raccord-prairies.txt)

**The executable alone runs the game:** `x64\Release\MyPlanetEngine.exe`, without any environment variables. For an in-flight review, `tools/lance.ps1` builds it if needed, then opens it with the “Tests” palette.

- A route can specify its planet with `# seed=<unsigned integer>` on the first line. Routes without a seed use planet 0. An explicit `MYPLANETENGINE_SEED` takes precedence in a direct engine run.
- An automatically discovered settlement loads on its authored seed. Explicit `-Ville` and `-VilleLune` banks must match the selected body.

**Tree foliage in June and December**

- F1/F2 return to a northern savanna combretum. F3/F4 visit a temperate birch and oak stand. F5/F6 show the opposite seasons on a southern savanna acacia. F7/F8 inspect evergreen olives. F9/F10 revisit the temperate stand from 210 m above ground. Each pair uses the same camera. [Seed 1 route](../tools/tests/2026-12-04-feuillage-juin-decembre.txt)
- F12 switches between annual tree foliage and seasonal foliage at the selected date. Both modes use that date's sun and grass. Shift+F5 and Shift+F6 step through the intervening months.

**Formation and season flight review** uses the [seed 1 route](../tools/tests/2026-12-04-formations-et-saisons.txt). F1–F2 compare open savanna and seasonal tropical forest. F3–F4 visit two regional forests. F5–F6 and F11 inspect maquis edges. F7–F8 return to one northern savanna in June and December. F9–F10 repeat the dates in the south.

- F12 switches A/B at the current camera and date. The formation stops compare plant structure. The seasonal stops compare grass pigment with the annual reference under the same sun.
- Shift+F5 moves back one month. Shift+F6 moves forward one month. A route row can pin the middle of a month with `mois=1` through `mois=12`. Add `soleil-orbital` to take the solar declination from that date and the solar longitude from the row.

## Game banks

**Moon 1 station.** The [district route](../tools/tests/2026-12-21-quartiers-lunaires.txt) opens on the three boarding gates. F2 shows the whole site. F11 approaches the first assigned berth. F12 starts Premier vol in the V9. Use Backspace to return to the independent camera before selecting another aerial view.

~~~powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 -Parcours tools\tests\2026-12-21-quartiers-lunaires.txt -DepartTest 1 -ModeleVaisseau navette -Camera libre
~~~

**Cooked banks are hosted on Cloudflare R2; Git holds only their manifest, `assets/banques.json`.** Each entry gives the file, its SHA-256 and its destination.

- **First launch.** `tools/lance.ps1` calls `tools/banques.ps1`. Run the latter directly to prepare a new checkout before launching the executable on its own.
- **Shared storage.** Each archive is verified and extracted once into `%LOCALAPPDATA%\Exolune\Banques\<sha256>`. Use `EXOLUNE_CACHE_BANQUES` for another local NTFS directory outside all worktrees. This directory is separate from the TAR depot (`EXOLUNE_BANQUES`).
- **Isolation.** Each worktree has its own directory junctions. A manifest update switches only the affected junction after the new version is ready. Concurrent installers share a lock per hash. The launcher checks file sizes on reuse. `-Force` also verifies each shared file by SHA-256. A damaged entry is kept under `.invalid-<id>` after a verified replacement is ready.
- **Local edits.** Use `tools/banques.ps1 -Nom ville -Prive` to create a writable copy of one bank. Existing local directories with a matching marker remain local. To return to the shared version, use `tools/banques.ps1 -Nom ville -Force`. The previous directory is preserved next to it with a `.local-<id>` suffix. Unmanaged junctions are never replaced.
- **Retiring a worktree.** Run `tools/banques.ps1 -Detacher` to remove managed junctions only. Shared versions stay available offline. The launcher's next run recreates the links.
- **Check.** Run `python tools/tests/check_shared_banks.py` for isolated NTFS checks. Use the [four-scene route](../tools/tests/2026-12-23-banques.txt) for an in-game review.
- The executable finds vegetation, the city, the lunar spaceport and characters under `assets/banks/<name>`. The vegetation catalogue includes 91 habitat roles and 43 distinct models. The launcher skips the corresponding installation when given an explicit `-Plantes`, `-Ville`, `-VilleLune` or `-Personnages` path.
- **Publish:** `tools/banques.ps1 -Publier -Nom <name> -Source <bank>` archives a bank in `G:\ExoluneAssets\banques` and updates the manifest. `-Envoyer` uploads staged archives in 256 MiB parts with wrangler, signed in to the Cloudflare account. Commit the manifest afterwards.
- **A local staged archive wins over the network.** The public bucket is `exolune-assets`.

**Assisted flight review** uses the [ten-stop pilot route](../tools/tests/2026-11-20-vol-assiste.txt). F1 and F2 start at 180 m/s in air and vacuum. F3 starts at rest above the sea for the wheel. F4 permits a high-speed reversal. F5 starts outside the atmosphere and crosses it. F6 begins in fast level flight. F8 tests the moon and F9 climbs out.

~~~powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 -Parcours tools\tests\2026-11-20-vol-assiste.txt -DepartTest 1 -Resolution fenetre
~~~

**Thrust and windscreen review** uses the [eleven-stop cockpit route](../tools/tests/2026-11-20-propulsion-verriere.txt). F1 and F2 compare a hot entry and a cold approach. At F3 or F4, hold Up for full thrust and add Shift for boost. Release Up to return to the wheel setting. At F5 and F6, hold the right mouse button to inspect the same dry pane with the sun on opposite sides. R recentres the pilot's head.

~~~powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 -Parcours tools\tests\2026-11-20-propulsion-verriere.txt -DepartTest 1 -Resolution fenetre
~~~

**Flight and immersion review** uses `tools/tests/2026-11-20-vol-immersion.txt`. Start at F1 for an unpowered orbit. F2 and F3 share an entry attitude at two different speeds. F4 starts above the sea. F8 and F11 visit the suit on land and on an airless moon. Select the same row to restart.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 -Parcours tools\tests\2026-11-20-vol-immersion.txt -DepartTest 1
```

- The launcher accepts `-ModeleVaisseau classique`, `chasseur`, `navigateur` or `navette` for the same route.
- In a route's pose field, optional `v=<m/s>` after the heading sets the initial forward speed in ship view. Ordinary rows start from rest.
- In vacuum, cut the throttle to coast. Hold X until the title shows `stationnaire`. Use the wheel or a thrust or translation command to resume flight. Enter calls the radio in the cockpit or suit.

**Shuttle and fighter review** uses the [six-stop flight route](../tools/tests/2026-11-20-aerofreins.txt). Turn over the coast at F1, stop over open sea at F2 and check the external surfaces with Tab at F4 and F5. F6 starts near the Moon.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/lance.ps1 -Parcours tools/tests/2026-11-20-aerofreins.txt -ModeleVaisseau navette -Camera cockpit -DepartTest 1 -Resolution fenetre
```

## Transport shuttle

- Run `tools/jouer_navette.cmd` to start parked on the coastal plain. P opens the V9 controls. Press P to resume or Escape for pause options.
- In atmosphere the wheel holds its setting. The main plumes stay lit at cruise speed and reach full output at notch 25 of 30. Tap Up to leave the lever at full power.
- In wing-borne flight the outer wing panels roll and pitch the shuttle. The split rudder yaws it. Space and Ctrl pitch up and down. The lateral keys steer into the turn. F1 starts a coastal flight and F5 a valley flight.
- Roll the wheel down to zero or tap Down or X to brake to a powered hover. The retro jets slow the shuttle, then the main grilles turn down and the ventral jets stabilize it. Space and Ctrl change height. Release to hold position. Advance the wheel to fly on.
- In vacuum, zero allows an inertial coast. Up gives full thrust while held. Hold X or Down to stop. With the gear down below 120 m, Space and Ctrl also control manual landing on the Moon.
- L initiates automatic landing below 5 km and 1,200 km/h ground speed. The shuttle levels, brakes, deploys the gear and descends. It searches nearby when the surface is wet or too steep. L returns control in flight.
- After touchdown the hull locks to the surface. With the stair fully open or during automatic flight, press E to release the controls. Use E to reverse the gesture, operate the cabin door or take a seat. The outer ramp stays locked in flight. J provides direct debug access.
- [Navigation review](../tools/tests/2026-12-20-navigation.txt) covers two slopes, a low pass, mountain shores, cabin flight, speed control and terrain pickup. [Cabin review](../tools/tests/2026-12-20-cabine-v9.txt) covers seven boarding and seat transitions.
- L from park closes the stair before liftoff and establishes a hover 8 m above the pads. L during closure cancels departure. F4 and F7 start parked. F10 and F11 start airborne over the plain and Moon 1.
- At F7 press L to see the two side grilles discharge straight down during takeoff. At F8 hold Up for aft exhaust, Space for downward exhaust, or both for diagonal exhaust. X brakes in orbit. F9 shows the attitude outlets during lunar roll and lateral translation. Use Tab for the exterior view.
- Automatic wings open at 150 km/h indicated and retract at 90 km/h indicated. Between these speeds they keep their previous state. Vacuum, 1,340 km/h indicated or 48% entry heat engages protection. In supporting air it releases below 1,140 km/h and 22% heat. The automatic landing and departure sequences also stow the wings.
- Hold X to brake. The dorsal panels follow the braking demand in the atmosphere.
- In manual flight, 2 overrides wings, 3 gear and 4 the airbrake. When parked, 5 operates the stair. Pressing 6 or starting an automatic manoeuvre restores automatic equipment control. The number pad also works with Num Lock.
- Tab cycles the cockpit, chase view and unobstructed view. In manual flight, hold the right mouse button to look around. During computer-guided flight, mouse motion turns the view directly. R centres it and Delete hands the ship back to the pilot.
- The right display shows actual travel, automatic or manual control, throttle and engine demand. The left display shows attitude, speed and altitude. The middle display shows heading and coordinates.

~~~powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/lance.ps1 -Parcours tools/tests/2026-11-25.txt -ModeleVaisseau navette -Camera cockpit -DepartTest 4 -Resolution fenetre
~~~

**The playable transport mission** uses the [ten-stop mission route](../tools/tests/2026-11-28-mission-premier-vol.txt). See [`spec-mission-transport.md`](spec-mission-transport.md).

- Run `tools\tests\check_mission.ps1` first. It checks the mission's state on the CPU, without the engine.
- A `mission=<id>` row parks the shuttle on its departure pad with the pilot at the ramp's foot. `cockpit` seats the pilot. `v=<m/s>` starts en route. `depart=` and `vers=` replace a pad with `latitude,longitude[,heading[,altitude]]`.
- Walk the stair. Use E at the door and again at the pilot station. J is the debug shortcut. Continue with 7 to call the passengers, 5 to close the ramp, 8 to prepare the cabin, 9 to start the engines, Enter to request clearance and L to take off.
- In flight, read the navigation glass. Bring the gold diamond to the centre. Brake with X while `FREIN` is lit. Press L once `AUTO L` is lit, then 5 to open the ramp.
- F1 and F2 depart from the regolith beside lunar Aire 1, on foot and seated. F3 departs from Aire 1 itself and needs a bank with a free pad. F4 to F6 start en route, on approach and on final. F7 and F8 fly the return. F9 and F10 check that nothing changes without a mission.
- Pass the Exolune bank, the lunar bank and the character bank. The route's header lists the last known paths.

~~~powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\tests\check_mission.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 -Parcours tools\tests\2026-11-28-mission-premier-vol.txt -DepartTest 1 -ModeleVaisseau navette -Camera cockpit -Ville <Exolune bank> -VilleLune <lunar bank> -Personnages <character bank>
~~~

**Camera review** uses `tools/tests/2026-11-10.txt` with `-Camera orbite -DepartTest 1`. At F1, hold forward to descend towards the coast in Horizon. Press Home, select F1 again and repeat in Fixed altitude. F5 points straight down at Moon 2.

**Three-moon review:** `tools/tests/2026-11-08-trois-lunes.txt`. Launch with `-DepartTest 1 -Resolution fenetre -Camera libre` to begin at moon 2. F1–F8 cover orbit, approach, contact and walking on the new surfaces; F9–F12 cover moon 1, distant moon 2, Exolune and polar terrain. `J` disembarks. `lune` / `lune1`, `lune2` and `lune3` select a body; lunar altitude means clearance above its own terrain. `marche` explicitly selects walking for a route row. Cook all atlases with `tools/prepare_airless.ps1` in a fresh worktree. See `spec-lune-terrain.md` for limits.

**Cloud continuity review:** `tools/tests/2026-11-08-transition-nuages.txt` holds geography and sunlight fixed from 40,000 km to 500 km. The distant terrain blend must preserve the same cloud layers.

For the **above-cloud flight review**, run `tools/lance.ps1 -Parcours tools/tests/2026-11-19.txt -DepartTest 1 -Camera altitude-fixe`. Use F1–F4 for the continental altitude sweep and F5–F12 for ocean, polar, orbital and layer checks. Compare cloud detail and cadence during straight flight, turning and stopping.

For the **cirrus passage review**, use `tools/tests/2026-11-19-cirrus.txt` with `-DepartTest 1 -Camera altitude-fixe`. F1 starts at 12 km over the continent. F2 and F3 bracket the layer. F4–F7 cover the Atlantic, tropics, antimeridian and polar region.

For the **fast Atlantic flight review**, use `tools/tests/2026-11-19-atlantique.txt` with `-DepartTest 1 -Camera altitude-fixe`. F1 starts over the Atlantic. F2–F5 cover the other 12 km views. F6–F8 cross the layers.

**Combined handoff:** `tools/tests/2026-11-08-lunes-et-nuages.txt`, with `-Camera libre -DepartTest 1 -Resolution fenetre`; F1–F6 visit the three moons and F7–F12 cross the cloud transition.

**Direct exposure review:** `tools/tests/2026-11-07-exposition-sans-lissage.txt`. F1 returns just before the reported orbital sunrise; F2 reveals the Sun. The remaining views cover orbit, atmospheric day/night and a lunar approach. The temporal filter was reverted; the previous orbital luminosity corrections remain active.

**Orbital exposure review:** `tools/tests/2026-11-07-exposition-orbite.txt` starts at the two reported overexposed views, then covers neighbouring phases, planetary shadow, atmosphere and celestial controls.

**Celestial review:** `tools/tests/2026-11-07-ciel.txt` covers orbital depth, moonless and moonlit nights, twilight, noon, clouds, lunar approaches and the Sun. F1--F12 select the first twelve views; the last two use the windowed palette. Optical glare is part of normal rendering. The three cooked airless atlases supply lunar surface detail without runtime downloads; `spec-ciel-celeste.md`.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 -Build -NoLaunch
powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 -Parcours tools\tests\<date>.txt
```

## Before the first launch in a worktree

**Plant binaries are not versioned:** `assets/foliage/.gitignore` excludes them. Without them, the app flies without plants and its title says “végétation absente” (vegetation missing).

- The launcher installs the game vegetation in `assets/banks/vegetation`. The following commands rebuild the 31-model fallback in `assets/foliage/game_biomes_v1`. [Vegetation sources](../assets/foliage/README.md)
- **Build once** from the root: `tools\plantes.ps1` downloads pinned sources, imports and cooks the baseline and prototype. Python with numpy/Pillow/numba/UnityPy is required during development.
- **Existing baseline:** `python tools/foliage/prepare_vegetation_jeu.py` builds only the rooted extension; `--base` selects a local baseline. No Blender dependency for this prototype.
- **Fallback:** the old fourteen-model catalogue remains in `assets/foliage/climate_shrubs_v2` or shared `plantes/climate_shrubs_v2` beside the repositories.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\plantes.ps1
```

- **Missing scans** are downloaded by `tools\lance.ps1` on first launch.

- **Impostors from 2026-10-29:** colors averaged in linear space (`vegetation-planetaire.md`, impostor lighting). A catalog built before `7f462fc` retains the older, darker impostors. Rebake only those, without changing meshes or volumes:

```powershell
python tools/foliage/bake.py --impostor-only --out assets/foliage/climate_shrubs_v2 game_broadleaf game_fir shrub_boreal_0 shrub_boreal_1 shrub_desert_0 shrub_desert_1 shrub_montane_0 shrub_montane_1 shrub_steppe_0 shrub_steppe_1 shrub_temperate_0 shrub_temperate_1 shrub_tropical_0 shrub_tropical_1
```

- **Ground photos** live in `..\scans` alongside the repository by default. Use `-Scans <dossier>` or `MYPLANETENGINE_SCANS` for another location. The launcher fills in missing Poly Haven maps for rock, sediment, litter, soil and snow.
- **Cloud data:** `assets/clouds`, found above the executable like the ship; provenance in its `manifest.json`.
- **Build:** `-Build` compiles the solution in Release x64, placing the executable and shaders in `x64\Release`. A worktree without `x64/` rebuilds everything, about 8 minutes. For Debug, MSBuild with `/p:Configuration=Debug` produces `x64\Debug\MyPlanetEngine.exe`.

## Launcher options

- **`-Build`,** **`-NoLaunch`:** build, then do not open.
- **`-Parcours <fichier>`:** enable the “Tests” palette in play with one button per line and F1 through F12. Direct launches default to `tools\tests\vues.txt`. Line format: `libellé | alt lat lon tangage cap [vue] | lat lon du soleil`, with an optional view name from `MYPLANETENGINE_VIEW`; without it, the game render. The fields are label, altitude, latitude, longitude, pitch, heading, optional view, and sun latitude and longitude.
- Add `sol-fixe` after the heading to keep a terrain landmark at its geographic coordinates while the weather moves.
- Use `assis` to request a seated walking start. The normal interaction must find a supported, free seat within reach. If it cannot, the walker stays at the approach. The authored pitch remains available for close review.
- Start the [V9 grip route](../tools/tests/2026-12-16-prise-v9.txt) with `-Parcours tools\tests\2026-12-16-prise-v9.txt -DepartTest 2 -ModeleVaisseau navette -Camera cockpit`.
  - F2 starts at the spaceport. Wait for the grip to close. Hold right mouse, look down to the right and turn further sideways. Check the thumb silhouette against the index and the top of the stick.
  - F1 shows the lever hand on the Moon. Check the web with the hand closed and the thumb during release with J. F3 starts in flight. Work the controls and check the same contacts.
- Start the [V9 transfer route](../tools/tests/2026-12-16-appuis-v9.txt) with `-Parcours tools\tests\2026-12-16-appuis-v9.txt -DepartTest 1 -ModeleVaisseau navette -Camera cockpit`.
  - F1 starts at the lunar controls. Press J. Watch the left foot step out before the hips rise. Turn towards the nose and press E. Follow the first steps. The right foot enters below the panel. Both boots stay planted during the descent. The left leg comes in after seat contact. Watch the hands reach the controls.
  - F2 starts at the Exolune controls. Look sideways and press E. Press E again beside the chair. Check that the view follows the same arc back to the controls. Try R to recentre.
  - F3 and F4 begin outside. Walk up the stair, use E at the door and approach the pilot seat off centre. Reverse with E halfway through the sidestep. Check an empty passenger chair on the way.
  - F5 checks that J stays locked in flight. F6 checks standing up from a city bench.
- Start the [walkable V9 route](../tools/tests/2026-12-16-cabine-v9.txt) with `-Parcours tools\tests\2026-12-16-cabine-v9.txt -DepartTest 1 -ModeleVaisseau navette -Camera cockpit`.
  - F1 starts on the Moon. Hold forward to climb. Stop at the closed door. Press E and watch the leaves separate. Continue along the centre.
  - F2 starts on the Exolune apron. Before calling passengers, look sideways from the aisle at a free chair. E sits down. Look at the boots, then stand with E. Approach the pilot seat looking forward. E takes the controls.
  - F3 and F4 start at the controls. Press E and let the hands release. Walk aft, open the door from the cabin and descend. Turn around and board again.
  - F5 checks the in-flight lock. F6 checks the city bench.
- Start the [V9 and seating route](../tools/tests/2026-12-16-pilote-v9.txt) with `-Parcours tools\tests\2026-12-16-pilote-v9.txt -DepartTest 1 -ModeleVaisseau navette -Camera cockpit -Resolution fenetre`. Use the V9 and crew banks.
  - F1 replays the seated reach. Let the pilot look down or move the mouse to take over. Press E to stand in the aisle. Turn back towards the pilot seat and press E to reboard. During release E reverses the movement.
  - F2 starts in flight. Hold right mouse to look down and fully right. Hold Up and Shift, release both, then brake with X. Repeat to the left. Check the collar edge and both grips. Release to work the stick with the mouse and the left lever with the wheel. R recentres. H toggles free look.
  - F3 starts at pad 43 in daylight. Look right during the reach, then left while releasing with J. F4 starts beside the lunar shuttle for J. F5 approaches the Moon.
  - F6–F9 start beside two benches, a sofa and a chair. Press E to sit. F10–F12 start seated. Check the head stops and use E or a movement key to stand.
- [First-person route](../tools/tests/2026-12-16-corps.txt) starts with `-Parcours tools\tests\2026-12-16-corps.txt -DepartTest 1 -Camera libre -Resolution fenetre`. Use F2 for manual seating with E and F3–F6 for seated starts.
- Add `averse` for a local rain test with clouds enabled. The minimum rain fraction is 0.85 within 180 m. The override fades by 250 m and ends on the next unmarked row. Sky lighting stays live.
- The [garden route](../tools/tests/2026-12-15.txt) and [boarding and seating route](../tools/tests/2026-12-16.txt) use the default city bank. Launch with `-Camera libre -DepartTest 1 -Resolution fenetre`. Use `-Ville` for a separate [review bank](../tools/city/README.md#pedestrian-review-bank).
- On the boarding route, walk forward at F1 to climb to the shuttle and at F2 to descend the other platform. F3 and F4 have occupied benches. At F5–F7 and F11, use E to sit or stand. Compare the rain outside at F8, the door at F9, the hard floor at F10 and timber upstairs at F12. Use 0 on foot to toggle the helmet.
- **`-Position '<alt> <lat> <lon> <tangage> <cap>'`:** explicit starting view for a direct launch.
- **`-Soleil '<lat> <lon>'`:** sun position, `10 -5` by default.
- **`-Resolution '1920 1080'`** by default, full screen; `fenetre` for a 1280x720 window, where the palette is visible.
- **`-ModeleVaisseau chasseur|classique|navigateur|navette`** selects the physical model. The title uses the V9 transport. Direct review launches default to the fighter. Direct executable launches use `MYPLANETENGINE_MODELE_VAISSEAU`. [Model profiles](spec-vaisseau.md)
- **`-Camera cockpit|poursuite|sans|libre|orbite|altitude-fixe|marche`** selects the initial view. `orbite` starts in Horizon. A direct launch defaults to the cockpit.
- **`-PassePleine`:** clouds in a single pass, without their temporal pass (`optimisation.md`); for comparison.
- **`-SansNuages`:** start with clouds hidden for terrain review; N toggles them during flight. Use this option for the current erosion review.
- **`-Scans <dossier>`:** ground photos.
- **`-Plantes <catalogue>`:** explicitly select an external asset catalogue for an authoring POC; the default game catalogue is unchanged.
- **`-Ville <bank>`:** load a generated settlement library and placement scene; see `spec-ville-procedurale.md` and the dated city review route.
- **`-Personnages <bank>`:** load a cooked character bank and any `sequences/*.txt` choreography (`spec-gameplay.md`); auto-discovered from `assets/characters` or sibling `personnages/` when omitted.
- **Generic profile (`[Monde]` in `MyPlanetEngine.ini`):** optional `Ville`, `Personnages`, `Vaisseau`, and `Camera` defaults beside the executable; `sequence=shuttle_boarding` arms scripted boarding on a test view.
- **`-VilleLune <bank>`:** load a second bank standing on moon 1, with `-Ville`: the [lunar spaceport](spec-ville-procedurale.md#lunar-spaceport).

**The launcher clears the session's `MYPLANETENGINE_*` variables during launch, then restores them.** It sets only `MYPLANETENGINE_TESTS`, `_SUN`, `_RESOLUTION` and `_FULLSCREEN`, `_SCANS`, `_MODELE_VAISSEAU`, `_VAISSEAU` with `-Camera`, and `_CLOUD_FULL` with `-PassePleine`, `_NO_CLOUDS` with `-SansNuages`, and `_FOLIAGE_ASSETS` with an explicit `-Plantes`, and `_CITY_ASSETS` with an explicit `-Ville`, `_CITY_MOON_ASSETS` with an explicit `-VilleLune`.

## Default game and benchmark variables

- **Clouds:** always present, using their temporal pass. Weather starts paused at time 0.
- **Temporal antialiasing:** enabled at startup; T toggles it. `MYPLANETENGINE_TAA=0` disables it explicitly.
- **Lens halo:** enabled; linear energy-conserving response before tone mapping.
- **Override variables** for benchmarks and comparisons:

| Variable | Effect |
|---|---|
| `MYPLANETENGINE_NO_CLOUDS` | No clouds, like the N key |
| `MYPLANETENGINE_CLOUD_FULL=1` | Clouds in a single pass |
| `MYPLANETENGINE_WEATHER_TIME` | Weather time, in seconds |
| `MYPLANETENGINE_TAA` | Temporal antialiasing; default enabled, explicit `0` disables it |
| `MYPLANETENGINE_GLARE` | `0` disables optical glare; enabled by default |
| `MYPLANETENGINE_VIEW` | Diagnostic view; terrain views are raw, without clouds or air, except `ground`, the cloud silhouette |
| `MYPLANETENGINE_SEED` | Another seed for tectonic map and climate, to compare planets; detail noise retains its seed |

- **Cloud views:** `clouds`, opacity; `weather`, the planet's weather map; `cloudshadow`, cloud shadow on any sun-facing surface. The latter two use a single pass.
- **Tectonic map views,** from orbit to 500 km: `plates`, `boundaries`, `boundarydist`, `crustage`, `rocktype`, `uplift`; and `relief`, shaded and colored terrain including the seabed (`spec-relief-tectonique.md`).
- **Climate views from orbit:** `precipitation`, annual rainfall; `wind`, prevailing wind and arrows; `temperature`, ground temperature in grayscale (`spec-climat.md`).
- **Execution profile:** `tools/lance_optimise.ps1` and `MyPlanetEngine.ini` (`execution-optimisee.md`) launch the same game, with the `tools\tests\vues.txt` palette.
- **Benchmarks** set their own overrides; run them only on request (`AGENTS.md`).

## Cinematic mode

### Live cockpit recording

- Start the shuttle and choose a single departure with the normal review settings. The six [flight positions](../tools/tests/2026-11-21-prise-de-vol.txt) cover orbit, incoming heat, mountains and the inlet.
- Use [the live take driver](../tools/cine/prise_jeu.py) for gameplay films. Its `record(executable, directory, pilot, environment)` callback receives the ship instruments. Return raw mouse counts, wheel detents and buttons in `CONTROLS` order. The last button ends the take after the preceding frame has been presented.
- Optional `translation(state)` returns signed strafe and lift from −1 to 1. Optional `radio_meter(state)` supplies a separate receiver level from 0 to 1 during transmission and −1 when idle.
- Flight dynamics, collisions, weather, sound state and seat response use the normal elapsed game time. The controller window runs in the background. Cinematic pose tracks remain available for authored camera studies.
- The capture directory holds lossless RGB frames, the telemetry and the presentation clock. Mux the clock before editing: `mkvmerge -o realtime.mkv --timestamps 0:frames.timecodes frames.mkv`. The stored frame indices alone have a nominal clock of 60 Hz.
- Set `MYPLANETENGINE_FLIGHT_AUDIO=<out.wav>` alongside `MYPLANETENGINE_FLIGHT_PIPE` / `MYPLANETENGINE_FLIGHT_VIDEO` to step simulation, wind, weather, ocean and walking audio at a locked `1/60 s` cadence and write a synchronized 48 kHz 16-bit stereo WAV directly from the device-free production mixer (footsteps, climate wind, foliage rustle, birds, surf).

### Authored camera tracks

**A precomputed route, one frame rendered per fixed time step, without audio or flight controls.** The window stays hidden, as for automated captures; computation time does not change film time.

| Variable | Effect |
|---|---|
| `MYPLANETENGINE_CINE` | Route path; mutually exclusive with `BATCH`, `CAPTURE` and `TREMBLE` |
| `MYPLANETENGINE_CINE_OUT` | Existing directory for frames and `cine.log` |
| `MYPLANETENGINE_CINE_RANGE="0 600 120"` | First frame, frame count, warm-up frame count |
| `MYPLANETENGINE_CINE_VIDEO=out.mp4` | Frames piped to ffmpeg (HEVC NVENC, cq 12, a keyframe a second, fragmented MP4) instead of BMP files; needs `ffmpeg` on the `PATH` and an NVIDIA GPU; a file cut short by a crash stays readable up to its last whole second; `cine.log` ends with the mean ms per frame and its GPU share |
| `MYPLANETENGINE_RESOLUTION="640 360"` | Render dimensions; same limits as other captures |

- **Without a range:** the whole route, with 120 warm-up frames.
- **Warm-up replays previous frames without writing them.** Before index 0, it repeats that frame's pose; clocks and temporal phases advance to the first frame.
- **The time step is `1/fps`:** sea, plants, glass state and histories; weather takes each line's exact time, like `MYPLANETENGINE_WEATHER_TIME`.
- **History is preserved** except when switching between exterior and cockpit; the cockpit uses the game's resting eye and head pose, without head inertia.
- **The GPU clamp reads current terrain below both poses.** Every intervention writes the index and `pince camera` or `pince vaisseau` to `cine.log`; hull clearance at least 2.5 m, camera at least 1 m.
- **Frames are named `frame_00000.bmp`,** then `frame_00001.bmp`; indices remain global within a range; the application closes after the last frame.
- **An error returns a nonzero code** and writes `<parcours>.error.txt`.

**Route file: UTF-8, whitespace separators, decimal point.** Comments start with `#`, the first meaningful line is `fps 60`, followed by exactly:

```text
index vue navLat navLon navAlt navCap navTangage navRoulis camLat camLon camAlt camCap camTangage camRoulis fov meteo [control]
```

- **Contiguous indices start at 0.** The views are `exterieur`, `cockpit`, `pilote`, `pleine` (ship hidden) and `cabine` (explicit cabin inspection pose).
- **Angles in degrees:** north latitude positive, east longitude positive, heading from north toward east, pitch positive upward, roll positive rightward.
- **Altitudes in meters above sea level 0;** vertical `fov`, between 5 and 150°; `meteo` in seconds, nonnegative.
- **In exterior mode**, the hull, shadows and plume follow the ship. Append `coast` to a pose to stop the drive during a glide or entry. Earlier routes retain their moving-ship plume.
- **Cockpit views** use the selected ship's seat for the eye position. `cockpit` uses the resting head direction. `pilote` uses the authored camera heading, pitch and roll with respect to the local frame at `camLat camLon`. Set those coordinates to the ship's for a seat-mounted look. Supply all six camera values for either view. Both use the game's interior, rain and frost.
- **Pilot thrust** accepts an optional control from 0 to 1 in `pilote`. The console and the exhaust follow that setting. All views accept `coast` for zero thrust.

**Generate from the root:** Python 3 and NumPy, without SciPy; `cp.py` reads `x64/Release/tectonique-0.bin`, produced by running the engine, or `EXOLUNE_TECTONIQUE` (`spec-relief-tectonique.md`).

```powershell
python tools/cine/parcours.py tools/cine/essai.json x64/cine/essai.parcours
powershell -NoProfile -ExecutionPolicy Bypass -File tools/cine/rendre.ps1 -Parcours x64/cine/essai.parcours -Sortie x64/cine/essai-640 -Resolution '640 360'
```

- **JSON scenario:** `fps` (60), `graine` (0 on this branch), `depart: [lat, lon, altitude]`, `meteo` (0), `vitesse_meteo` (1), then `segments`.
- **Each segment:** `type`, `duree` in seconds, `point: [lat, lon]` or `points: [[lat, lon], ...]`, `hauteur` above the ground, and `camera`.
- **`orbite`:** exponential descent from the preceding altitude, curving toward the point, to `hauteur` (150 m by default), or an explicit absolute `altitude`.
- **`ascension`:** the same exponential law, upward, to the requested `altitude`; a nearby point sets the climb angle.
- **`approche`, `atterrissage`, `decollage`:** transition to the point's height, defaults of 100, 4 and 100 m respectively.
- **`pause`:** hold pose; `rase-mottes`: waypoints at `hauteur` above terrain (150 m by default); `mer`: height above 0 (20 m by default).
- **Segments join continuously in position, velocity and acceleration.** Only the end of landing, the whole pause and the start of takeoff require a stop; waypoints are traversed with a quintic spline; heading tangent to the path, pitch from slope, roll from curvature.
- **Speed follows the length of the safe path,** with central cruise and two smooth transitions to neighboring speeds; distances between points do not control acceleration. Orbit retains exponential altitude decay and therefore variable speed.
- **Camera:** string `cockpit`, or object `{"type":"poursuite","distance":22,"hauteur":8,"fov":60}`; `libre` also accepts `cap_relatif` (90° by default), `regard:"paysage"`, `cap` and `tangage`; `pleine` places the eye at `hauteur` (1.1 m) above the pose, looking along the ship's heading and pitch, offset by `cap_relatif` and `tangage` (−4°).
- **`fondu`:** pose-transition duration in seconds, 1 by default; only cockpit transitions cut; between two full views, it turns the head; 0 cuts.
- **Generator safety:** `bande` on either side (40 m), longitudinal and transverse `pas_sol` (10 m), CPU terrain `cellule` (1 m), terrain `marge` (12 m; overridable per segment; landing at the requested height).
- **A smooth elevation correction keeps the band clear** after spline fitting; during low flight, the requested height becomes minimum clearance over this band, with 2 m extra if correction is needed; after arc-length reparameterization, only `marge` remains required; the camera checks its band too.
- **The `mer` segment must stay over water:** crossing emerged terrain is rejected; its height is measured from sea level 0, down to 3 m, without the terrain margin; no world geometry is modified.
- **The `<sortie>.resume.json` summary** gives duration, minimum, mean and maximum speeds, minimum clearance per segment and route hash; speed extrema include the final transition.

**Render the film:** `rendre.ps1` uses ranges of 600 frames and 120 warm-up frames; `-Plage` and `-Chauffe` allow shorter trials.

- **One engine at a time:** the script refuses to start if a MyPlanetEngine is already open; it does not stop any instance.
- **Encoding:** `C:\ProgramData\chocolatey\bin\ffmpeg.exe`, H.264, CRF 14, 60 fps, `yuv420p`; `ffprobe.exe` checks frame count before any deletion.
- **Disk:** a range's BMPs are deleted once its MP4 is verified; range MP4s remain, then are concatenated into `<Sortie>/film.mp4`.
- **Resume:** rerun the same command; `rendu.json` checks route, engine, shaders and settings; only complete ranges are reused.
- **The script isolates and restores engine variables;** it enables TAA and keeps explicit scan and plant paths.
- **Targeted CPU checks:** `python tools/cine/test_parcours.py`; they launch neither an engine nor a benchmark.

## In-flight keys

- **Backspace** detaches the camera or returns to the cockpit.
- **Home (Début)** cycles the detached camera through Free, Horizon and Fixed altitude.
- **Horizon** keeps the horizon level. Right-drag to look down and hold W/Z or Up to descend along the view. Look up and advance to climb.
- **Fixed altitude** carries the arrows or WASD/ZQSD around the body at constant radius. Page Up/Down changes altitude in both horizon-aligned modes.
- **Free flight** uses the same movement keys along the camera's own axes. Shift + Left/Right rolls.
- **The wheel** selects the detached camera's speed at any altitude. All three modes start from the same 100 m/s setting. The title shows the selected speed. [Flight review](../tools/tests/2026-11-22-vitesse-camera.txt)
- **J** is a debug shortcut for instant ground placement and return to the saved ship.
- **Walking** uses WASD/ZQSD or arrows. Shift runs, Ctrl crouches, Space jumps and H toggles bob. Y mutes audio.
- **Walking route:** `tools/tests/2026-11-02-marche-main.txt`; an optional `marche` pose token places a test on current terrain.
- **Audio:** default on; optional `MYPLANETENGINE_AUDIO="master footsteps ambience ship"`, gains in [0,1], or `[Audio] Volumes` in the local profile; `spec-marche-ambiances.md`.
- **I** toggles the diagnostic coordinate readout. It starts hidden. `MYPLANETENGINE_COORDINATES=1` explicitly includes it in a capture.

- **H:** tree impostor-to-mesh fade, enabled by default; disabled, each tree switches abruptly.
- **T:** temporal antialiasing.
- **O and P,** held: rotate the sun.
- **Space, V:** resume or pause weather; speed ×1 or ×5.
- **N:** clouds on or off. **C:** cloud quality, Eco or Reference. **B:** ground view under the cloud silhouette.
- **F:** wireframe. **R:** flat shading. **G:** terrain mesh stops following the camera.
- **K and L,** or **− and +:** finer or coarser terrain mesh, for testing.
- **F1 to F12** select review locations during play.
- **Escape** closes the current conversation or toggles pause. Choose **Commandes** for [controls](../MyPlanetEngine/GameControls.h). Click a page, scroll or use the left and right arrows. Tab selects Return or the FPS switch. Enter confirms. Escape returns to the previous menu.
- **HUD review** uses [this route](../tools/tests/2026-12-21-hud.txt) with the V9 in cockpit view. The opening announcement uses a temporary scenario with no checkpoint writes.
