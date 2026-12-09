"""Messages shared by the personal cockpit and its explicitly dispatched LiveKit agent."""

import json

AGENT_NAME = "exolune-cockpit"
AGENT_ATTRIBUTE = "exolune.cockpit"
VERSION = "1"
CONTROL = "exolune.turn.v1"
TOOL = "exolune.tool.v1"
RESULT = "exolune.result.v1"
REPLY = "exolune.reply.v1"


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


async def read_json(reader, limit=256 * 1024):
    parts = []
    size = 0
    async for part in reader:
        size += len(part.encode("utf-8"))
        if size > limit:
            raise ValueError("Le message dépasse la capacité du bord.")
        parts.append(part)
    return json.loads("".join(parts))
