# Gameplay and scripted sequences

**This specification defines the foundational pattern for Exolune gameplay mechanics and scripted character sequences.** It separates pure gameplay state from rendering, skinning and review tools.

**Sessions**

- [The menu](../MyPlanetEngine/D3DAppMenu.cpp) resolves stable names in [starts.txt](../gameplay/starts.txt). A review route can change its order without moving a new game.
- The title freezes simulation and keeps the HUD and pilot prompts off. Free play starts outside the authored story.
- Continue loads the newest valid record by file time. Load lists the existing automatic checkpoint and three manual slots for the current planet seed.
- A mission slot stores the safe scene from the versioned story. The player starts at home with the V9 at the quay. Opening a manual slot leaves the automatic record intact until the next safe stage.
- Free play stores body-relative positions, the standing player or V9, flight settings, weather and time. The pilot takes manual control on load. A transfer, an active recall or an unsupported pose must finish before saving.
- [SaveGame.h](../gameplay/SaveGame.h) owns the format. [The runtime](../MyPlanetEngine/D3DAppSaves.cpp) checks the selected record again before loading or replacing it. Files live under the companion data directory. Use `EXOLUNE_COMPUTER_DATA` to isolate test runs.
- Run [check_save_game.ps1](../tools/tests/check_save_game.ps1) for format and compatibility tests. [The review route](../tools/tests/2026-12-21-accueil.txt) covers both starting sites, flight, the mission and a moon.

## La releve

**La relève** is the first authored [daily programme](../gameplay/stories/releve.story). Choose **Nouvelle mission** at the title. The keys below apply to [the dedicated review route](../tools/tests/2026-12-21-releve.txt) in [the launcher](lancement.md#launch-the-app). Use a V9 with the city, character and lunar banks installed.

| Key | Start | Check |
| --- | --- | --- |
| F1 | A new morning at home | Listen, ask about the day, then defer, decline or accept. The player stays on foot. This replaces the previous checkpoint. |
| F2 | Last safe checkpoint | Keep a deferred offer, an accepted job or the ending. A flight in progress resumes at home with the job accepted and the V9 at the quay. |
| F3 | Foot of the stairs | Walk up the ramp, open the cabin door and take the pilot seat with E. |
| F4 | Seat at pad 43 | Call the crew with 7. Follow [the cockpit checklist](spec-mission-transport.md#departure-checklist) or explicitly request automatic flight and landing. |
| F5 | Shuttle bound for the second moon | Hold the right mouse button and look left for the wing rock. Replay looking straight ahead. Both flights continue. |
| F6 | Lunar approach | Guide the ship to pad 1 and deploy the ramp with 5. Leaving the pad early cancels arrival. |
| F7 | Free flight | Confirm normal controls without a programme. |

- Insert opens the console. Type freely, click a response or press Ctrl+1 through Ctrl+3. Hold End for voice. Escape closes the console.
- Mission replies use the configured model, including suggested answers. The programme display and manual controls remain local.
- A request for a single departure step starts that step only. Check the passenger count and the live checklist before starting the next step.
- Entrusting the journey to the companion engages departure and the route to the live mission pad in one order. E lets the player get up while the crew boards. Ask for landing to include touchdown.
- F3 through F7 leave the checkpoint untouched. Use F1 for a continuous playthrough. F3 and F4 load an accepted offer and use the same live seat checks as F1.
- The eight passengers wait at the V9 while the offer is open or accepted. Their boarding clock starts with a checklist command. Tab opens the external view on the ramp. At the stand, E leaves the pilot seat facing the cabin.
- Above 100 km, [another V9](../MyPlanetEngine/ShuttleEncounter.h) overtakes on the left. With guidance active the mouse looks freely. In manual flight hold the right mouse button to look. R returns to the instruments.
- The other crew rocks the wings during the pass. The companion comments only after the camera has framed the moving shuttle for 1.4 seconds. The ships part after 29 seconds regardless of the view. Touchdown and delivery take priority.
- The [non-saving route](../tools/tests/2026-12-28.txt) puts the crew at F9, boarding at F10, the pass at F5 and lunar approach at F11. See [the earlier scene](log/spec-gameplay-historique.md).

**Authoring and memory**

- [Design notes](recherche-gameplay-agent.md) describe the engine and companion boundary.
- Edit the UTF-8 `.story` file. Reload the route to read changes without a build. Each scene supplies `notice`, `say` and `goal`. Add up to three `choice <id> <target> <label>` rows and any `on <fact> <target>` rows. Mark a final scene with `end`.
- Use `resume <safe scene>` when entering a scene requires a staged world. Use `migrate <old> <safe scene>` for an equivalent renamed or merged checkpoint. Bump `version` when saved stages change meaning. The checkpoint contains only the story ID, version and safe scene. Invalid saves return to the opening.
- [Story.h](../gameplay/Story.h) validates the graph and applies facts or versioned decisions. [D3DAppStory.cpp](../MyPlanetEngine/D3DAppStory.cpp) provides the supported vocabulary, actual observations, announcements and storage. New physical capabilities require a new adapter binding.
- `programme=<id>` starts a day. `reprendre=<id>` reads its checkpoint. `scene=<id>` selects a non-saving review scene. The test row provides world placement independently of the scenario.
- Run [check_mission.ps1](../tools/tests/check_mission.ps1) to exercise the transport and [shipped graph](../tools/tests/story_checks.cpp) under C++14. The cockpit runtime can run [check_day_livekit.py](../tools/tests/check_day_livekit.py) with `--offline --review` to verify the native route through touchdown.

### Continuous voice test

- Build Release x64. Close other game instances. Run [check_day_continuous.py](../tools/tests/check_day_continuous.py) with the cockpit Python runtime and `--url wss://<project>` on a configured machine. This consumes LiveKit inference. Keep the game in the foreground for mouse and keyboard input.
- The test starts a new day in a temporary profile. Windows speech synthesis supplies the French microphone track. The test checks the returned transcript, audio and game actions.
- Follow the house stairs and public paths to the V9 using normal controls. Open the cabin, sit down and request a flight and landing by voice. Watch the other shuttle through the port window during guidance.
- Require eight passengers, continuous automatic flight, contact on the surveyed deck and full ramp extension. Only the initial row loads. The review coordinates belong to this test fixture.

## State and rendering separation

- **Pure C++ state modules:** game rules, state machines and preconditions live in zero-D3D12 headers (`TransportEquipment.h`, `WalkController.h`, `Gameplay.h`, `Mission.h`).
- **Rendering isolation:** GPU skinning, shadows, ambient crowds and sequence playback remain in `Characters.cpp` and `CharacterSequences.cpp`.
- **No automatic demo loops:** in a generic launch, every scripted sequence starts `Dormant` with zero CPU animation work and zero hidden-actor draw cost.

## Scripted sequence lifecycle

- **Phases:** `Dormant -> Armed -> Running -> Completed` in `Gameplay::SequencePhase`.
- **Trigger path:** `D3DApp::TriggerSequence(Gameplay::SequenceId)` arms the sequence and resets its character actors without embedding game flow rules inside `Characters`.
- **Preconditions:** `Gameplay::Advance` holds `Armed` actors ready until runtime conditions match, then steps the sequence clock while conditions hold.
- **Completion:** `Gameplay::SyncProgress` transitions to `Completed` once all actors reach their end state, allowing one-shot HUD feedback via `TransportNotice`.

## Shuttle boarding (`shuttle_boarding`)

- **Manifest:** stored outside Git under `<character-bank>/sequences/shuttle_boarding.txt` (generated by [generate_boarding.py](../tools/characters/generate_boarding.py)), with fallback to `boarding.txt`.
- **Cast and path:** `pilot_explorer` and eight passengers stand on Pad 43, climb the deployed rear airstair when the shuttle hatch is open, take their cabin and cockpit seats in front-to-back order, and stay aboard in flight.
- **Triggers:** review routes activate it with the `sequence=shuttle_boarding` (or alias `embarquement`) token. Without a mission, the manual test key (`7`) triggers it while parked beside or inside the V9 shuttle.
- **Mission:** a [transport mission](spec-mission-transport.md) arms the cast at its start. Key `7` is then the pilot's call to board, in the departure checklist's order.

## Generic launch integration

- **Profile configuration:** `MyPlanetEngine.ini` accepts an optional `[Monde]` section (`Ville`, `Personnages`, `Vaisseau`, `Camera`) applied by [Settings.cpp](../MyPlanetEngine/Settings.cpp) without overriding explicit environment variables.
- **Automatic discovery.** [D3DApp.cpp](../MyPlanetEngine/D3DApp.cpp) searches `assets\banks\ville\scene.bin` and `assets\banks\personnages\characters.bin`, with shared `ville` and `personnages` fallbacks.
- **Priority:** explicit `-Ville` / `-Personnages` launcher arguments and `MYPLANETENGINE_CITY_ASSETS` / `MYPLANETENGINE_CHARACTER_ASSETS` always override automatic discovery.
