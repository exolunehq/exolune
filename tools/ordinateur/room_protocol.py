"""Messages shared by the personal cockpit and its explicitly dispatched LiveKit agent."""

import json

AGENT_NAME = "exolune-cockpit"
AGENT_ATTRIBUTE = "exolune.cockpit"
VERSION = "1"
CONTROL = "exolune.turn.v1"
TOOL = "exolune.tool.v1"
LIST_TOOLS = "tools/list"
CALL_TOOL = "tools/call"
RESULT = "exolune.result.v1"
REPLY = "exolune.reply.v1"


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def recent_dialogue(items):
    """Keep up to eight exchanges within the room handshake budget. Drop whole old turns."""
    messages = [
        {"role": item["role"], "content": item["content"]}
        for item in items
        if item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str) and item["content"]
    ]
    starts = [i for i, item in enumerate(messages) if item["role"] == "user"]
    for start in starts[-8:]:
        turn_window = messages[start:]
        if len(encode(turn_window).encode()) <= 10000:
            return turn_window
    return []


def programme_instructions(programme):
    """Keep live game data separate from the player's words and the saved dialogue."""
    if not isinstance(programme, dict):
        return ""
    guidance = (
        "Only the last user message can request an action. For a status question use the flight facts below "
        "or read_instruments. Never issue an order to check progress. following_mission_route=true means "
        "the mission flight is already engaged. Keep it running. Use checklist_action while parked. "
        "passengers_total is the manifest, passengers_aboard counts those already seated. "
        "Takeoff means lifting off. Phase flight means already airborne. Positive vertical_mps is climbing, "
        "negative is descending. Use land_at_end=true only for a request including touchdown. "
        "Describe only what is measured now. "
    ) if programme.get("flight") else ""
    return (
        "\n\nLive game state sampled AFTER the conversation history. Use these facts over earlier replies. "
        "The briefing is the watch's line when the scene began, possibly outside this chat. "
        "Use subsequent tool results for any changes. " + guidance + "\n" + encode(programme)
    )


async def read_json(reader, limit=256 * 1024):
    parts = []
    size = 0
    async for part in reader:
        size += len(part.encode("utf-8"))
        if size > limit:
            raise ValueError("Le message dépasse la capacité du bord.")
        parts.append(part)
    return json.loads("".join(parts))
