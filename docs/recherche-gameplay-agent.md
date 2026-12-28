# Gameplay and agent design

**Decision for La relève**

- Author the story in a UTF-8 [scenario](../gameplay/stories/releve.story). Run it in a deterministic [C++14 state machine](../gameplay/Story.h). Its only inputs during play are observations and validated choices.
- The [adapter](../MyPlanetEngine/D3DAppStory.cpp) translates the actual world into facts. The existing transport system owns the crew, controls, guidance, landing and ramp. A scenario has no access to the renderer or command interpreter.
- The model interprets every conversational choice. A flight request is independent of taking a job. The player retains manual controls.

**Runtime boundaries**

```mermaid
flowchart LR
    P[Text, speech, suggested reply] --> M[Companion model]
    S[Live scene and watch line] --> M
    H[Conversation history] --> M
    M -->|Reply or clarification| U[Player]
    M -->|Select a typed tool| T[Game tool catalogue]
    T --> A[Story decisions]
    T --> B[Vehicle controls]
    T --> C[Instruments and navigation]
    A --> G[Game engine]
    B --> G
    C --> G
    G -->|Tool result or error| M
    G -->|Current programme| S
    U -->|Manual controls| G
```

| Input | Owner and effect |
| --- | --- |
| Speech, text, suggested reply | The model interprets the conversation with the current scene and calls tools or replies. |
| Morning or deferred offer | `read_programme` and `answer_programme` expose the available choices. Acceptance leaves the player at the current position. |
| Passing shuttle | The engine measures the view during the wing rock. The model can discuss the nearby flight. The player can ignore it without affecting guidance. |
| Boarding, departure, arrival, unloading | The agent can start a checklist item with `start_departure_step`. The engine observes station, crew, flight and equipment state to confirm completion. |
| Vehicle orders | The model chooses a target and sends guidance or a short direct command. The controller applies physics and returns telemetry. |
| Direct player input | Manual controls override guidance and invalidate outstanding orders. |

- The [tool catalogue](../tools/ordinateur/cockpit.py) uses the [MCP tool schemas](https://modelcontextprotocol.io/specification/latest/server/tools) for discovery, arguments, structured results and execution errors. The transport is private [LiveKit RPC](https://docs.livekit.io/agents/logic/tools/) with a streamed return channel. No public server or network port is needed.
- The desktop SDK invokes the same functions locally. [LiveKit](../tools/ordinateur/hosted_agent.py) requests `tools/list` at connection and sends `tools/call` with the current turn. The [client](../tools/ordinateur/hosted_client.py) verifies the room participant and turn. The game checks the command epoch, scene revision, equipment and motion limits.
- Each [vehicle tool](../tools/ordinateur/vehicle_tools.py) acts on real simulation state. One ship model is loaded per game. Multiple lunar rovers can move concurrently. Only the local controller runs at frame rate.
- Review paths and controls live in [the gameplay specification](spec-gameplay.md).

**Game architecture review**

| Source | Application |
| --- | --- |
| [Epic StateTree](https://dev.epicgames.com/documentation/unreal-engine/overview-of-state-tree-in-unreal-engine?lang=en-US) and [Gameplay Tags](https://dev.epicgames.com/documentation/unreal-engine/using-gameplay-tags-in-unreal-engine) | Use explicit transitions and a checked vocabulary. The first story fits a flat graph. Keep flight phases in their existing state machine. |
| [Unity event channels](https://unity.com/how-to/scriptableobjects-event-channels-game-code) and [Godot scene organization](https://docs.godotengine.org/en/stable/tutorials/best_practices/scene_organization.html) | Put knowledge of scene objects in the host. An observer publishes facts to a portable consumer. |
| [Yarn Spinner commands](https://docs.yarnspinner.dev/write-yarn-scripts/scripting-fundamentals/commands) and [ink runtime](https://github.com/inkle/ink/blob/master/Documentation/RunningYourInk.md) | Keep text, choices and branches editable together. Bind a small set of world actions. Reconsider a full narrative runtime when localisation, nested conversations or variables require it. |
| [Valve dynamic dialogue](https://cdn.steamstatic.com/apps/valve/2012/GDC2012_Ruskin_Elan_DynamicDialog.pdf#page=49) | Context selects a line. The companion comments on a visible salute. Landing takes precedence in every branch. |

**Agent harness review**

- [LiveKit workflows](https://docs.livekit.io/agents/logic/workflows/) support a single conversational agent invoking tools. Each provider sees the same contract exported from [pilot.py](../tools/ordinateur/pilot.py). The deployment includes the shared instructions and a fallback manifest for older clients.
- The desktop path uses OpenAI Agents SDK 0.26.2. It creates an agent for a turn, serialises calls and limits the run to 12 steps. The hosted path uses a manual LiveKit session with a bounded tool loop. Both delegate physical actions to the authenticated game bridge.
- [OpenAI sessions](https://openai.github.io/openai-agents-python/sessions/) retain dialogue context. The desktop session reads up to eight recent turns from 96 items. The hosted session restores up to 16 messages. [Context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) supports fetching current facts only when needed.
- [OpenAI tool approvals](https://openai.github.io/openai-agents-python/human_in_the_loop/) and [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) illustrate explicit decisions and durable resumption. The model resolves intent. The game validates the resulting action against the scene, revision and command epoch. No cloud workflow remains open while the player walks away.
- [LiveKit testing](https://docs.livekit.io/testing/unit-tests/) motivates checking tool calls and side effects. The native replay checks accepted choices, unchanged travel mode and the absence of vehicle orders. Its voice variant feeds a French recording through push-to-talk and requires returned WebRTC audio.

**Memory ownership**

| Store | Lifetime and purpose |
| --- | --- |
| Native world | Current pose, contact, crew and controls. A fresh observation is mandatory for each physical action. |
| Programme checkpoint | One safe stage per seed and story in the computer profile. Save by atomic replacement. Scene version changes invalidate obsolete checkpoints. |
| `conversations.sqlite3` | Recent conversation for continuity. A previous answer cannot authorise a new action. |
| `navigation.sqlite3` | Named places, routes, confirmed landings and command journal. |
| Review shortcuts | Volatile stages. They never update the player's checkpoint. |
