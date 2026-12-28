# Exolune companion and flight computer

**Use the console**

- Press **Insert** in free view, on foot, in a cabin, in either rover or at the helm. Press **Enter** to send text. Escape closes the console.
- During play a small waveform in the lower right shows microphone capture in amber, processing in pale grey and audible speech in mint. The mark disappears at rest. The local worker reports playback after mixing and refreshes active states every 600 ms. The game drops stale states after two seconds.
- Hold **End** to speak with the panel open or closed. Press it during a reply to cut the audio. Release it to send the new turn. Releasing it during setup cancels the pending capture. Losing focus discards a recording. Sending text with **Enter** can also interrupt a reply.
- Entering the cabin or taking the wheel adds a local greeting to the conversation. This never starts a voice session or a paid request.
- **Escape** or **Insert** closes the panel while the ship continues flying.
- During automatic flight, move the mouse to look around the cockpit or orbit the chase camera. **R** centres the view. **Delete**, the throttle wheel and manual flight keys return control to the pilot.
- Interrupting a conversation expires pending flight commands from the previous turn. An accepted manoeuvre continues while the pilot speaks. LiveKit keeps the interrupted conversation in the same room and returns the spoken part for the local memory.
- The first opening installs the Python dependencies in the player's local profile. Install Python 3.10 or later with the Windows `py` launcher.
- Keep the game open while the console reports setup or recovery. The [bootstrap](../tools/ordinateur/bootstrap.py) shares the runtime between checkouts with identical requirements, including LF and CRLF copies. After an interrupted install it reinstalls the packages and checks the worker import before marking the environment ready.
- To prepare the runtime separately, run `py -3 -E tools/ordinateur/bootstrap.py --install`. Check `%LOCALAPPDATA%\Exolune\computer-runtime\installation.log` if setup fails. Run `py -3 -E tools/tests/check_computer_bootstrap.py` to exercise interruption and recovery offline.
- Press **Ctrl+K** to open **Services IA**. Select **LiveKit Cloud**, enter the cockpit's token endpoint and select **Enregistrer**. Enter and End now reach the same flight computer.
- A linked personal workstation can use its LiveKit project's `wss://<project>.livekit.cloud` address with the token field empty. The deployment and credentials are described below.
- **OpenRouter** accepts one key for the whole voice turn. Its preset uses Mistral Small for flight tools, Voxtral Mini for transcription and ElevenLabs Flash for speech. [Tool model](https://openrouter.ai/mistralai/mistral-small-3.2-24b-instruct) · [Audio API](https://openrouter.ai/blog/announcements/announcing-audio-apis/)
- **OpenAI** uses the existing direct API key and models. An existing OpenAI key selects this profile on first launch when no gateway or OpenRouter key is configured.
- **Passerelle personnalisée** accepts a cloud gateway such as a hosted LiteLLM Proxy. Enter its HTTPS base URL including the API prefix, the three model names or gateway aliases, and a voice. The same gateway key authenticates all three stages. [LiteLLM gateway clients](https://docs.litellm.ai/docs/proxy/user_keys)
- For the HTTP profiles, expand **Adresse, modèles et voix** to change models individually. In the LiveKit profile this panel configures the connection to the hosted agent. For a compatible HTTP gateway, select `chat` for tool-capable Chat Completions or `responses` for Responses. Voice requires multipart WAV transcription and speech output in WAV or signed 16-bit mono PCM. Raw PCM defaults to 24 kHz. A text order uses only the dialogue endpoint.
- Windows Credential Manager binds each key to its exact base address. A blank key field reuses that endpoint's credential. Public preferences live in `cloud.json` in the cockpit data directory. The settings window uses the Tcl/Tk component of the standard Windows Python distribution.

**Daily programme**

- [La relève](spec-gameplay.md#la-releve) plays the companion’s recorded lines through the watch with the installed cockpit runtime. [The bank](../assets/companion/fr/speech.json) maps exact UTF-8 lines to 24 kHz mono PCM files. Missing or edited lines stay readable and silent. End interrupts the announcement. No network request or microphone access is needed.
- Announcements share the current listener and master gain. Finish the current device write before aborting or closing a stream. Only one local announcement can hold the output at a time.
- The [companion](../tools/ordinateur/skills/programme.md) interprets all replies in context. Each turn includes the live watch line, objective, choices and revision, even in an existing room. The model decides whether to act, reply or clarify.
- The [programme tools](../tools/ordinateur/programme_tools.py) read the current scene and observer. `answer_programme` takes only the offer ID, revision and choice. The native game applies each available choice once. Physical facts come from the simulation. The programme includes the waiting or seated passenger count. During the pass it also reports the other V9’s destination, range in metres and signed bearing from the nose. Negative bearings are to port.
- Use `mission.checklist_action` and `mission.checklist_running` in the instruments to check departure progress. `start_departure_step` calls passengers, prepares the cabin or starts the engines separately. The hatch and radio have dedicated tools. The engine shares these actions with manual and automatic departure.
- Suggested answers and Ctrl+1 through Ctrl+3 submit the label as a conversation turn. They require a configured model and can incur inference charges. A leading digit in a text message stays in the input.
- [Review the answers](../tools/tests/2026-12-28.txt) at home, at the stairs, at the helm and after deferral. The passing shuttle and free flight have no offer to answer. These rows leave the saved day intact.
- The model distinguishes accepting the job, requesting a single action and delegating the journey. `fly_mission` reads the live target and commits one route. The ship completes the remaining checklist and flies to the pad. Standing in the aisle keeps guidance active. Landing requires an explicit request. The console's **Vol automatique** action includes landing.
- The live scene includes the current station, route status, speed, height, hatch position and target, manifest size, seated count and checklist progress when flight instruments are available. LiveKit places this fresh observation between the earlier dialogue and the player's next message.
- A repeated mission flight to the active pad returns the existing guidance. Preserve any requested landing, speed, clearance and terrain survey. A new landing request can still change the arrival.
- Store the last safe scene per seed and story in the computer profile. Recent dialogue, named visits and journal entries have no authority over progress.
- Run `tools/tests/check_day_companion.py --hosted` with the agent test environment for an offline RPC check. Run `tools/tests/check_day_livekit.py --offline` with the cockpit runtime for a private native replay. Replace `--offline` with `--url <project URL>` for an authorised metered voice test. Add `--text` for direct replies, a negated question, a correction and a question about nearby traffic in one room.
- Use `--offline --controls` to check suggested replies, the checklist, simultaneous rover control and direct flight. Use `--url <project URL> --boarding` for authorised metered speech, discovery and boarding without takeoff.
- Use `--offline --flight` for a departure ordered from the aisle. Use `--url <project URL> --flight` for a spoken handover followed by standing up, autonomous departure and a status check in the same room.

**Surface and vehicle controls**

- Try [Moon 1 pickups](../tools/tests/2026-12-20-appels.txt) on foot with the V9 loaded. Ask “Appelle un rover pour venir me chercher ici” and wait for it to stop. Then ask “Appelle la navette spatiale”. The ramp opens at the chosen site.
- Run `tools/tests/check_flight_computer_replay.py --url <endpoint> --pickup` with the cockpit Python environment. The test uses an isolated pilot, Windows French speech, the native game and a deployed room. It checks both transcripts, received audio, tool calls, closing range, parked state, ramp and unchanged walker position. Hosted inference is metered.

- **Position et conditions** runs in the game without a cloud connection. It reports the observer’s coordinates and altitude. Exolune adds calendar season and available annual climate data. Airless moons report local gravity.
- “Où suis-je et quel temps fait-il ?” reads the active observer. The hemisphere shifts the calendar seasons by half a year. Local weather and the annual climate use separate fields. A remote ship has its own position.
- Stand outdoors to use the vehicle buttons. A rover call selects the nearest available LVR-04 or LVR-06 in the 16 km moon 1 base area. The rover travels towards the original point of call. It brakes before contact with the walker.
- The [V9 ferry](../tools/tests/2026-12-20-rappel-v9.txt) departs from its current session pose. Close the stair and clear the departure dome before takeoff. Track each endpoint against its moving body. Transit uses time compression and body envelopes. Intermediate buildings and ridges are outside the route model.
- A repeated call returns the existing flight. Use `remote_ship.recall`, gear, hatch, range and bearing. The approach holds over an obstructed site. Only a parked craft with `ramp_open` is ready to board. A call survives loss of the companion connection.
- Auto prefers a berth within 90 m, then checks terrain near the player and falls back to a suitable berth. Request terrain or pad explicitly to restrict the search. Terrain pickup works on Exolune and all three moons. Check dry support, slope, nearby obstacles and the path down the ramp. Report off-pad parking. Active missions and ongoing manoeuvres lock pickup.
- At the wheel, “Emmène-moi au Belvédère à 15 km/h” requires a saved lunar waypoint in range. The rover also accepts coordinates, return to its starting bay and brake commands. Automatic speed settings span 3.6 to 21.6 km/h.
- The wheel controller steers directly towards one target with the manual driving physics. It stops on obstruction. Fine rock contacts depend on the nearby observer cache. It does not plan detours.
- Steering, acceleration or braking takes over from rover guidance. **Delete** interrupts a pickup or a manoeuvre. Boarding and leaving lock vehicle controls and expire pending orders. An automatic flight also accepts guidance from aboard the moving cabin.
- `list_vehicles` reports the loaded ship and each accessible lunar rover. Use the one-based `rover_id` for `guide_rover` or `drive_rover`. Omitting it selects the occupied rover. Each rover has its own controller.
- `pilot_ship` commands velocity along the initial horizontal heading, right and up, up to 50 m/s. `drive_rover` applies signed throttle and steering. Direct commands replace guidance for their target and last 0.1 to 5 simulation seconds. The ship then holds and the rover brakes. Read telemetry before correcting a manoeuvre.
- Restart the cockpit after changing its tools. LiveKit discovers the installed tools when joining a room. Redeploy when changing hosted code, instructions or the fallback manifest for older clients.

**Hosted LiveKit agent**

- The deployment defaults to Frankfurt (`eu-central`). The personal cockpit connects to `wss://<project>.livekit.cloud`. Keep the project and agent identifiers in the checkout's local `tools/ordinateur/livekit.toml`. Copy that file to another checkout before redeploying the same agent there.
- Deploy from the worktree root with the LiveKit CLI linked to the intended project. The project needs an available agent slot for the first deployment. The script exports the cockpit's tool schemas and packages the Python worker and its flight skills. Use `-UserProject <alias>` with an account session or `-Subdomain <project>` with a linked project key. The script saves the deployment's public identifier in `tools/ordinateur/livekit.toml` for subsequent releases. [LiveKit deployment](https://docs.livekit.io/deploy/agents/quickstart/)

```powershell
lk cloud auth --user-auth
powershell -NoProfile -ExecutionPolicy Bypass -File tools/ordinateur/deployer.ps1 -UserProject exolune
```

- The dispatch name is `exolune-cockpit`. One private room pairs a pilot with one LiveKit Agents session. Typed orders and microphone audio share its conversation context and tools. Speech replies return over WebRTC. The cockpit leaves the room after three idle minutes and restores recent dialogue on reconnect.
- Releasing End commits the current utterance to the session before the agent chooses a tool. The agent uses a two-second finalization timeout when the recognizer has already delivered a final phrase and allows six seconds for a pending transcript. An instrument question reads live telemetry. The agent speaks the cockpit's reason when a command fails.
- Recognition includes Exolune. Before a voice turn the cockpit supplies up to 40 pilot bookmark names for recognition. Ambiguous requests prompt the pilot for the destination.
- Select providers in the agent's server environment. A deployment can read a dotenv file outside the repository with `deployer.ps1 -SecretsFile <path>`. Use the [ElevenLabs plugin](https://docs.livekit.io/agents/models/tts/elevenlabs/) for direct speech synthesis. The other defaults use LiveKit Inference. Choose a tool-capable dialogue model and a voice supported by the selected synthesizer. [Inference model catalogue](https://docs.livekit.io/agents/models/inference/)

| Server variable | Default | Purpose |
| --- | --- | --- |
| `EXOLUNE_STT` | `deepgram/nova-3` | Streaming speech recognition |
| `EXOLUNE_LLM` | `deepseek-ai/deepseek-v4.1-flash-1017` | Dialogue and tool calls |
| `ELEVEN_API_KEY` | Server secret | ElevenLabs speech access. `ELEVENLABS_API_KEY` also works. |
| `EXOLUNE_TTS` | `eleven_v4_turbo` with a key, `inworld/inworld-tts-2-flash` without one | An explicit `eleven_v4` or `eleven_v4_turbo` requires a key. |
| `EXOLUNE_VOICE` | EXO-Voice 3 FR for ElevenLabs, Hélène for Inworld | Use the provider’s voice identifier. |
| `EXOLUNE_LANGUAGE` | `fr` | Recognition and synthesis language. LiveKit sends the base language to ElevenLabs unless set to `multi` or `auto`. |

- For example, set `EXOLUNE_LLM=google/gemma-4-31b-it` on the agent to use LiveKit's latency-optimized Gemma deployment for dialogue and tool calls. The same cockpit address, microphone and journal work with this configuration. [Hosted Gemma](https://docs.livekit.io/agents/models/llm/livekit/)
- [Eleven v4 Turbo](https://elevenlabs.io/docs/eleven-api/choosing-the-right-model) bills the connected ElevenLabs account. EXO-Voice 3 FR is a separate [voice remix](https://elevenlabs.io/docs/overview/capabilities/voice-remixing) for French as spoken in France. Live dialogue and the 13 recorded lines use the same preset with stability 0.42 and similarity 0.78. [LiveKit](https://livekit.com/pricing/inference) bills hosted recognition, dialogue, agent compute and transport.
- On Windows, [cle_elevenlabs.cmd](../tools/ordinateur/cle_elevenlabs.cmd) encrypts the copied key for the current user in `%LOCALAPPDATA%\Exolune\credentials\elevenlabs.dpapi`. It leaves the clipboard unchanged. Use `deployer.ps1 -UserProject <alias> -ElevenLabsKey` to update an existing agent with that key. The temporary secrets file stays outside the bundle. Subsequent deployments keep server secrets.
- Run `tools/tests/check_announcement.py` for line coverage, interruption and playback. Run `tools/tests/check_companion_voice.py` in the server environment for offline provider selection. Add `--expect-tts eleven_v4_turbo --expect-voice 'EXO-Voice 3 FR'` to the hosted speech test to verify the connected agent’s model and voice preset. Custom voice IDs stay on the worker.

- For distributed copies of the game, enter an authenticated **HTTPS token endpoint** in the cockpit. The client POSTs `room_name`, `participant_identity` and `room_config.agents` with the dispatch name. The issuer authenticates the pilot, grants that pilot access to a fresh private room, dispatches the named agent and returns `server_url` and `participant_token`. The optional credential in the cockpit is the issuer's bearer token. The project signing secret stays on the issuer. [LiveKit token endpoint contract](https://docs.livekit.io/frontends/build/authentication/endpoint/)
- On the personal workstation, the authenticated `lk` CLI obtains a ten-minute pilot token, creates the room and dispatches the agent. It can use either a linked project key or an account session for the selected subdomain. Renew an expired account session with `lk cloud auth --user-auth`. A supplied room JWT uses its own room and expiry. `EXOLUNE_LIVEKIT_URL` and an optional `EXOLUNE_LIVEKIT_TOKEN` configure an isolated test profile. [Explicit agent dispatch](https://docs.livekit.io/agents/server/agent-dispatch/)

**Flight**

- “Quelle est ma hauteur au-dessus du terrain et ma vitesse verticale ?” reads the body's live surface and velocity.
- “Suis le cap 090 à 500 mètres du terrain et 60 mètres par seconde” engages heading, clearance and ground-speed control.
- “Mémorise ce lieu sous le nom de Belvédère” records the pilot's position. On foot this uses the walker.
- “Décolle, puis reviens te poser au Belvédère” engages the native departure, route and approach.
- “Prépare un circuit par Belvédère puis visit-3” stores the ordered itinerary. “Suis ce circuit et pose-toi à la fin” flies it.
- The route accepts up to 32 body-relative waypoints, including visits on other moons. Body -1 is Exolune. Bodies 0 through 2 are the three moons.
- The computer can look up published spaceport pads directly from the mission catalogue before the pilot has visited them.
- Ask “Dans quelle direction est la côte la plus proche ?” for the distance and compass bearing to the regional sea-level contour. The contour follows the signed elevation on all six planet faces, including coastlines between named destinations.
- Ask about a point, a named place, the surrounding region or all of Exolune. The map estimates land and mountainous area in four compass sectors using equal-area samples. A whole-planet climate survey compares six geographic latitude bands on a fixed grid. Each band reports mean annual air temperature over land and the share of land at or above 25 °C. Point elevations and distances near a shore have the resolution of the regional terrain grid.
- “Quel temps fait-il ici ?” reads the moving low-cloud and cirrus fields at the simulation time, the prevailing surface wind and the latest nearby observer rain reading when available. Remote weather uses the cloud map. Annual precipitation and elevation-adjusted mean air temperature describe climate.
- For a French or English point weather bulletin, the agent reads the returned instrument report verbatim. It distinguishes observed rain, a dry reading and an unavailable observation. Regional weather comparisons can use the underlying cloud fields.
- “Quelles plages tropicales sont près de nous ?” searches the terrain chart. “Emmène-moi à la plus proche” engages guidance to that result. “Prépare un circuit par la plage et le volcan” can save both chart sites in an itinerary.
- [Read the terrain](../MyPlanetEngine/D3DAppAtlas.cpp) on request. Start with the regional elevation map and its sea-level contour. Sample sections near the centre and along the requested coastline. Re-centre at returned coordinates and shrink the radius to resolve smaller features. Local crossed cuts inspect the surface even between regional contours.
- Subdivide a land-water crossing and inspect the foreshore at 12 m, 24 m inland and 160 m offshore. Measure connected rise on five inland bearings out to 8 km. An underwater sample ends its ray. A mountainside requires rises of 100, 300 and 500 m within 1, 3 and 8 km. A nearby mountain requires 150 and 500 m within 3 and 8 km. An empty scan describes only the sampled window.
- A probable beach requires a gently sloping dry shore with seawater offshore and exposed ground inland. Tropical beaches also require a latitude within 23.5°, a coldest-month temperature of at least 18 °C and annual precipitation of at least 800 mm. A mountain site rises to at least 1,200 m with at least 500 m of regional relief.
- Discovery skips places within 5 km of the observer or a previous planetary landing. Local inspection can include them. Keep three suggestions and a bounded set of temporary references in memory. The [previous catalogue](log/spec-ordinateur-bord-historique.md) is unused.
- “Mémorise cet endroit” pins the observer for three minutes. Ask for the pilot's name for the point. The model supplies the name chosen by the pilot. Keep the original position through the naming turn. List visits only on request.
- “Monte à 1 500 mètres” preserves the current route or heading. Automatic regional cruise targets 650 m with a 65 m terminal hover. Distinguish the requested speed, current speed, active limit and commanded velocity. Only an express waiver lets the model set `speed_override` to true. A new heading starts with normal limits by default. Keep terrain, acceleration and braking constraints when overriding comfort.
- In automatic flight or on the ground with the ramp deployed, press E to leave the controls. Move inside the V9 and use E on a seat or the pilot station. Keep the outer exit closed in flight. J is a debug shortcut.
- Routes use the mission computer's spherical guidance around bodies, moving centres and measured terrain clearance on final approach.
- The native velocity controller applies bounded acceleration through the flight dynamics and swept hull. The V9 checks three dry feet up to 18° and sweeps the hull separately. Inspect landing_status, slope_deg and pad_gap_m. A blocked automatic approach can search for 35 seconds before holding.
- The other ships use their accepted hull support. A ship reports a landing after sustained low-speed contact.
- Throttle, equipment and radio commands return the instrument readings after the command. A route reports its active leg, outcome and distance. A failed map query preserves the current flight. A failed search for safe landing support ends in a hover.

**Cloud and memory**

- LiveKit Agents runs the hosted model and tool loop. The desktop process forwards typed tool requests to the running game and returns their results to the requesting turn. The game continues rendering during requests.
- The HTTP profiles use the OpenAI Agents SDK runner and one client for the selected base URL. The direct OpenAI preset uses `gpt-4o-mini-transcribe`, `gpt-4.1-mini` and `gpt-4o-mini-tts`.
- Audio capture and playback use the default Windows devices. Interactive turns use cloud transcription, dialogue and speech synthesis. Authored announcements play offline. Only a pressed voice turn opens the mic.
- The [local renderer](../tools/ordinateur/voice_audio.py) processes the received voice at playback. A helmet uses a close, centred signal. The watch uses a narrower band at the left wrist with room returns. The V9 console and rover dashboard follow head orientation and have different reflection times. The mixer interpolates across sources and respects the game master volume and mute.
- Transcription receives microphone audio. The model receives text and tool results. Speech synthesis receives the reply. The cockpit keeps audio in memory during the turn.
- A private Windows mapping and authenticated window messages connect one worker to one game. Only the game thread reads or changes ship state.
- [The flight skills](../tools/ordinateur/skills) guide the conversation. [The catalogue](../tools/ordinateur/pilot.py) combines [programme](../tools/ordinateur/programme_tools.py), [vehicle](../tools/ordinateur/vehicle_tools.py) and [navigation](../tools/ordinateur/navigation_tools.py) tools. The [cockpit](../tools/ordinateur/cockpit.py) dispatches typed actions and observations.
- Ask to fly to a numbered visit, bookmark or port for a direct flight. A sightseeing order selects an unvisited site from Exolune's terrain chart. The ship hovers on arrival unless the pilot requests a landing.
- The cockpit keeps completed dialogue in `conversations.sqlite3`. Each LiveKit turn starts with up to eight recent exchanges within 10,000 encoded bytes. Tool results stay in the current turn. The agent can look up detailed flight readbacks through the journal tool.
- A terminal inference failure logs a category in `navigation.sqlite3`. The game displays the failure, including a rate limit on HTTP 429. The next exchange reconnects. A failed reply never replays a command.
- `navigation.sqlite3` holds named places, itineraries, confirmed landings and a searchable command log. A stopped ship spawned on a pad creates no visit. Touchdowns are recorded with the computer closed and without credentials.
- Both databases live in `%LOCALAPPDATA%\Exolune\computer`. Each chart uses the terrain seed and body. `EXOLUNE_COMPUTER_DATA` selects an isolated profile for a test.
- STIMM also uses LiveKit. Exolune's agent uses the standard LiveKit Agents session directly to expose the ship's instruments and flight controls. [STIMM](https://github.com/stimm-ai/stimm)

**Flight review**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 -ModeleVaisseau navette -Camera cockpit -DepartTest 1 -Parcours tools\tests\2026-12-05-ordinateur-bord.txt
```

- F1 starts on the planetary apron. F2 starts in lunar approach. F3 starts above the hill city. F4 starts a seated mission with its departure checklist. F5 and F6 approach a surveyed tropical beach and a mountain range on seed 0.
- The interactive regression uses a scripted provider in a temporary profile. It runs the SDK, window, ship and landing journal through their normal interfaces. Run `py -3 tools/tests/check_flight_computer.py` after the Release build.
- Add `--ship chasseur` to check lunar hull contact and takeoff. The default shuttle test flies a round trip, interrupts a delayed throttle command and runs the mission departure checklist.
- Run `tools/tests/check_companion.py` with the cockpit Python environment for offline observer, weather, dispatch and steering tool checks. Compile and run `tools/tests/companion_guidance_checks.cpp` with C++14 for flat-ground steering, pickup clearance, impact and braking checks at 30, 60 and 120 Hz.
- Run `check_flight_computer_voice.py` in the cockpit Python environment to exercise the four profiles, key isolation, WAV and PCM playback, and conversation continuity across providers. The native `check_flight_frame.ps1` suite also checks antipodal guidance and both directions of a lunar transfer.
- Run `tools/tests/check_flight_computer_livekit.py --url <endpoint> --wav <path>` with the cockpit dependencies to check a deployed agent. Use a mono 16-bit French recording requesting 27 percent throttle. The test checks a typed instrument query, a spoken order, the returned audio and the shared conversation.
- Use `--native` in place of `--wav` to send a bookmark and takeoff order through the running game. Adding `--development-worker` registers a temporary worker with its own dispatch name. This mode requires the server dependencies and a linked project's WSS address. Both modes use Cloud rooms and cloud inference.
- Run `tools/tests/check_flight_computer_replay.py --url <endpoint>` in the cockpit Python environment for a multi-turn flight. It uses a temporary pilot profile and a Windows French voice as microphone input. It checks a lunar touchdown, spoken takeoff, manual takeover, return to that visit, measured motion, a rejected destination and a delegated trip through the game and deployed agent.
- Add `--controls` to interrupt audible replies by voice and text in lunar hover, then check mouse look and manual steering on a planetary departure. This test sends relative mouse motion to its own game window.
- Add `--navigation` for French terrain, naming, altitude, speed and off-pad voice tests. Run `tools/tests/check_navigation_flight.py` for local native regressions.
- Add `--discovery` to scan the terrain from the apron and fly to a tropical beach and a mountain range by voice and text.
- Add `--beach-flight` to ask by voice for an unvisited warm beach with clear skies and a landing. The replay checks the agent's weather lookup, the selected beach and the recorded touchdown. Use `--visits-from <navigation.sqlite3>` to copy prior touchdowns into the test profile.
- Add `--map` to read the nearest coastline, planetary temperature bands, local rain, regional relief and remote cloud cover through the deployed agent. [Five-position flight review](../tools/tests/2026-12-06-lecture-carte.txt)
- For unattended use, pair `EXOLUNE_COMPUTER_BASE_URL` with `EXOLUNE_COMPUTER_API_KEY`. The key applies to that exact URL. On first setup `EXOLUNE_COMPUTER_MODEL` can override the dialogue model. The official endpoints also accept `OPENROUTER_API_KEY` and `OPENAI_API_KEY` respectively.
