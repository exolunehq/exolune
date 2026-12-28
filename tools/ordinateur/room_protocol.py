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


def programme_instructions(programme):
    """Keep live game data separate from the player's words and the saved dialogue."""
    if not isinstance(programme, dict):
        return ""
    return (
        "\n\nCurrent game state for this turn. The briefing is the watch's line in the live scene. "
        "It can have been delivered outside this chat. Older dialogue may belong to another scene. "
        "Use subsequent tool results for any changes.\n" + encode(programme)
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
