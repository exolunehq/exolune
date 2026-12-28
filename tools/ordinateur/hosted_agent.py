"""LiveKit Cloud worker. The room's linked pilot owns the flight deck and the journal."""

import asyncio
import json
import logging
import os
import re
from pathlib import Path
from uuid import uuid4

from livekit import rtc
from livekit.agents import (
    NOT_GIVEN,
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    RunContext,
    cli,
    function_tool,
    inference,
    llm,
    room_io,
)
from num2words import num2words
from room_protocol import (
    AGENT_ATTRIBUTE,
    AGENT_NAME,
    CALL_TOOL,
    CONTROL,
    LIST_TOOLS,
    REPLY,
    RESULT,
    TOOL,
    VERSION,
    encode,
    programme_instructions,
    read_json,
    recent_dialogue,
)

ROOT = Path(__file__).resolve().parent
logger = logging.getLogger("exolune")
server = AgentServer()


def chart_keyterms(names, language):
    language = language.split("-")[0].lower()
    prefix = {"fr": "visite", "en": "visit"}.get(language)
    # Names used even on the first flight, before the pilot has saved a place.
    terms = ["Exolune"]
    if prefix:
        terms.append(prefix)
    length = sum(map(len, terms))
    if not isinstance(names, list):
        return terms
    for name in names[:40]:
        if not isinstance(name, str) or not 1 <= len(name) <= 80:
            continue
        visit = re.fullmatch(r"visit-([1-9][0-9]{0,18})", name)
        if prefix and visit:
            name = prefix + " " + num2words(int(visit[1]), lang=language)
        if name not in terms and length + len(name) <= 1200:
            terms.append(name)
            length += len(name)
    return terms


# The personal voice in the authored French lines and in real-time dialogue.
ELEVEN_VOICE = "02DaS408zmMep4JDZM4b"
ELEVEN_VOICE_NAME = "EXO-Voice 3 FR"
ELEVEN_MODEL = "eleven_v4_turbo"
INWORLD_MODEL = "inworld/inworld-tts-2-flash"


def eleven_voice_id():
    return os.getenv("EXOLUNE_VOICE") or ELEVEN_VOICE


def speech_attributes(tts):
    # Report the public preset name only. Custom provider IDs stay on the worker.
    attrs = {"exolune.tts": tts.model}
    if tts.model in ("eleven_v4", ELEVEN_MODEL) and eleven_voice_id() == ELEVEN_VOICE:
        attrs["exolune.voice"] = ELEVEN_VOICE_NAME
    return attrs


def speech_engine():
    """Choose one voice for the whole room. Never forward provider keys to the cockpit."""
    key = (os.getenv("ELEVEN_API_KEY") or os.getenv("ELEVENLABS_API_KEY") or "").strip()
    model = os.getenv("EXOLUNE_TTS") or (ELEVEN_MODEL if key else INWORLD_MODEL)
    if model in ("eleven_v4", ELEVEN_MODEL):
        if not key:
            raise ValueError("ElevenLabs synthesis requires ELEVEN_API_KEY on the agent")
        from livekit.plugins import elevenlabs

        language = (os.getenv("EXOLUNE_LANGUAGE") or "fr").strip()
        return elevenlabs.TTS(
            model=model,
            language=NOT_GIVEN if language.lower() in ("multi", "auto") else language,
            voice_id=eleven_voice_id(),
            api_key=key,
            voice_settings=elevenlabs.VoiceSettings(stability=0.42, similarity_boost=0.78),
        )
    return inference.TTS(
        model,
        voice=os.getenv("EXOLUNE_VOICE") or "Hélène",
        language=os.getenv("EXOLUNE_LANGUAGE", "fr"),
    )


def cloud_session():
    return AgentSession(
        stt=inference.STT(
            os.getenv("EXOLUNE_STT", "deepgram/nova-3"),
            language=os.getenv("EXOLUNE_LANGUAGE", "fr"),
        ),
        llm=inference.LLM(os.getenv("EXOLUNE_LLM", "deepseek-ai/deepseek-v4.1-flash-1017")),
        tts=speech_engine(),
        turn_handling={
            "turn_detection": "manual",
            "preemptive_generation": {"enabled": False},
            "interruption": {"enabled": False},  # The pilot interrupts explicitly with push-to-talk.
        },
        max_tool_steps=12,
        user_away_timeout=None,
    )


class DeckSession:
    def __init__(self, room, pilot, session):
        self.room, self.pilot, self.session = room, pilot, session
        self.active = ""
        self.handle = None
        self.processing = None
        self.control_lock = asyncio.Lock()
        self.pilot_text = ""
        self.dialogue = []
        self.failure = None
        self.llm_tokens = (0, 0)
        self.transcript_is_final = False
        self.session.on("user_input_transcribed", self.on_transcript)
        self.session.on("error", self.on_error)
        self.session.on("session_usage_updated", self.on_usage)
        self.prepared = False
        self.discovered = False
        self.keyterms = None
        self.results = {}
        self.readers = set()

    def on_transcript(self, event):
        if self.active and event.transcript.strip():
            self.transcript_is_final = event.is_final

    def on_usage(self, event):
        # Speech recognition and playback also emit cumulative session usage.
        models = [m for m in event.usage.model_usage if m.type == "llm_usage"]
        counts = sum(m.input_tokens for m in models), sum(m.output_tokens for m in models)
        if counts != self.llm_tokens:
            self.llm_tokens = counts
            logger.info("Dialogue tokens (session) in=%d out=%d", *counts)

    def on_error(self, event):
        error = event.error
        if not self.active or error.type != "llm_error" or error.recoverable:
            return
        limited = getattr(error.error, "status_code", None) == 429
        self.failure = {
            "code": "rate_limit" if limited else "inference",
            "error": ("Limite LiveKit atteinte (429). Attends une minute avant de me reparler."
                      if limited else "Le service de dialogue est interrompu. Reconnexion au prochain échange."),
            "reconnect": True,
        }

    def remember(self, spoken):
        if self.pilot_text:
            self.dialogue = recent_dialogue(self.dialogue + [
                {"role": "user", "content": self.pilot_text},
                {"role": "assistant", "content": spoken},
            ])

    async def request(self, **payload):
        request_id = uuid4().hex
        result = asyncio.get_running_loop().create_future()
        self.results[request_id] = result
        try:
            ack = await self.room.local_participant.perform_rpc(
                destination_identity=self.pilot,
                method=TOOL,
                payload=encode({"id": request_id, **payload}),
                response_timeout=40,
            )
            if ack != "ok":
                raise llm.ToolError("Le cockpit a refusé la demande.")
            return await asyncio.wait_for(result, 10)
        except (rtc.RpcError, TimeoutError) as error:
            raise llm.ToolError("Le cockpit n’a pas confirmé le résultat de la demande.") from error
        finally:
            self.results.pop(request_id, None)

    def tool(self, schema):
        async def forward(raw_arguments: dict, ctx: RunContext):
            if not self.active or ctx.speech_handle is not self.handle:
                raise llm.ToolError("Cet ordre de vol a expiré.")
            if self.discovered:
                reply = await self.request(
                    method=CALL_TOOL, turn=self.active, params={"name": schema["name"], "arguments": raw_arguments},
                )
                if reply.get("isError"):
                    raise llm.ToolError(reply["structuredContent"]["error"])
                return reply["content"][0]["text"]
            # Earlier clients rely on the bundled schema and the original RPC envelope.
            value = await self.request(turn=self.active, name=schema["name"], args=raw_arguments)
            if isinstance(value, str):
                try:
                    value = json.loads(value)
                except ValueError:
                    return value
            if isinstance(value, dict) and "error" in value:
                raise llm.ToolError(str(value["error"]))
            return encode(value)

        return function_tool(forward, raw_schema=schema)

    def tool_result(self, reader, identity):
        if identity != self.pilot:
            return
        future = self.results.get(reader.info.attributes.get("id"))
        if not future or future.done():
            return

        async def receive():
            try:
                value = await read_json(reader)
                if not future.done():
                    future.set_result(value)
            except (ValueError, ConnectionError) as error:
                if not future.done():
                    future.set_exception(llm.ToolError("Réponse du cockpit illisible."))
                logger.info("Cockpit result stream ended: %s", type(error).__name__)

        task = asyncio.create_task(receive())
        self.readers.add(task)
        task.add_done_callback(self.readers.discard)

    async def finish(self, turn, text=None):
        reply = {"turn": turn}
        try:
            if text is None:
                committed = await self.session.commit_user_turn(
                    skip_reply=True,
                    return_handle=True,
                    # Keep extra time for an unfinished destination or number. A finalized phrase
                    # only needs the SDK's normal grace period for any late trailing audio.
                    transcript_timeout=2 if self.transcript_is_final else 6,
                    stt_flush_duration=2,
                )
                # The transcription is available before the SDK has inserted the user message.
                # With return_handle, the commit also waits for that insertion.
                transcript = committed.transcript
                if not transcript.strip():
                    raise ValueError("Aucune parole reconnue.")
                self.pilot_text = transcript
                await self.send({"turn": turn, "heard": transcript})
                self.handle = self.session.generate_reply(input_modality="audio")
            else:
                self.handle = self.session.generate_reply(user_input=text)
            handle = self.handle
            await handle
            answer = self.answer_text(handle, completed=True)
            if self.failure:
                reply.update(self.failure)
            elif not answer:
                raise ValueError("L’agent n’a pas produit de réponse.")
            else:
                self.remember(answer)
                reply["answer"] = answer
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - shield the room from an inference or provider failure
            logger.warning("Turn failed: %s", type(error).__name__)
            reason = str(error) if type(error) is ValueError else "Le service d’inférence n’a pas terminé la demande."
            reply.update(self.failure or {"error": reason})
        finally:
            if self.active == turn:
                self.active, self.handle = "", None
        await self.send(reply)

    @staticmethod
    def answer_text(handle, *, completed=False):
        parts = []
        for item in handle.chat_items:
            if completed and isinstance(item, llm.FunctionCallOutput):
                # The finished readback starts after the last result. An interrupted turn retains all played speech.
                parts.clear()
            elif isinstance(item, llm.ChatMessage) and item.role == "assistant" and item.text_content:
                parts.append(item.text_content)
        return "\n".join(parts)

    async def send(self, value):
        await self.room.local_participant.send_text(
            encode(value), topic=REPLY, destination_identities=[self.pilot]
        )

    async def control(self, invocation):
        if invocation.caller_identity != self.pilot:
            return "refused"
        async with self.control_lock:
            return await self.apply_control(json.loads(invocation.payload))

    async def apply_control(self, request):
        op, turn = request.get("op"), request.get("turn")
        if op == "hello":
            if not self.prepared:
                if request.get("discover_tools"):
                    catalog = await self.request(method=LIST_TOOLS)
                    await self.agent.update_tools([
                        self.tool({"name": t["name"], "description": t["description"], "parameters": t["inputSchema"]})
                        for t in catalog["tools"]
                    ])
                    self.discovered = True
                self.dialogue = recent_dialogue(request.get("history", []))
                self.prepared = True
            return VERSION
        if not self.prepared or not isinstance(turn, str) or not 1 <= len(turn) <= 64:
            return "refused"
        if op == "cancel":
            if self.active != turn:
                return "ok"
            handle = self.handle
            self.active, self.handle = "", None
            self.session.input.set_audio_enabled(False)
            stopped = self.session.interrupt(force=True)
            if self.processing:
                self.processing.cancel()
                await asyncio.gather(self.processing, return_exceptions=True)
            await stopped  # LiveKit truncates the assistant message to the synchronized playout.
            self.session.clear_user_turn()
            spoken = self.answer_text(handle) if handle else ""
            self.remember(spoken)
            if request.get("return_history"):
                return encode(
                    {
                        "heard": self.pilot_text[:1600],
                        "spoken": spoken[:1600],
                    }
                )
            return "ok"
        if op == "commit" and self.active == turn and self.processing is None:
            self.session.input.set_audio_enabled(False)
            self.processing = asyncio.create_task(self.finish(turn))
            return "ok"
        if self.active or op not in ("text", "voice"):
            return "busy"
        text = request.get("text", "")
        if op == "text" and (not isinstance(text, str) or not text.strip() or len(text) > 1600):
            return "refused"
        # LiveKit retains calls, full instrument panels and reasoning in its chat
        # context. Only dialogue crosses turns. Keep in-turn tool results intact.
        history = llm.ChatContext.empty()
        for item in self.dialogue:
            history.add_message(role=item["role"], content=item["content"])
        # A previous spoken report can be obsolete within seconds. Put this
        # observation after it, immediately before the new pilot input.
        facts = programme_instructions(request.get("programme"))
        if facts:
            history.add_message(role="system", content=facts)
        await self.agent.update_chat_ctx(history)
        self.failure = None
        self.active, self.processing, self.pilot_text = turn, None, text if op == "text" else ""
        self.session.output.set_audio_enabled(op == "voice")
        if op == "voice":
            recognizer = self.session.stt
            if isinstance(recognizer, inference.STT) and recognizer.model == "deepgram/nova-3":
                terms = chart_keyterms(request.get("places", []), os.getenv("EXOLUNE_LANGUAGE", "fr"))
                if terms != self.keyterms:
                    recognizer.update_options(extra={"keyterm": terms, "numerals": True})
                    self.keyterms = terms
            self.session.clear_user_turn()
            self.transcript_is_final = False
            self.session.input.set_audio_enabled(True)
        else:
            self.processing = asyncio.create_task(self.finish(turn, text))
        return "ok"

    async def start(self, schemas):
        self.procedures = "\n\n".join(
            p.read_text(encoding="utf-8") for p in sorted((ROOT / "skills").glob("*.md"))
        )
        self.agent = Agent(instructions=self.procedures, tools=[self.tool(s) for s in schemas])
        self.room.register_text_stream_handler(RESULT, self.tool_result)
        self.room.local_participant.register_rpc_method(CONTROL, self.control)
        await self.session.start(
            agent=self.agent,
            room=self.room,
            room_options=room_io.RoomOptions(
                participant_identity=self.pilot,
                text_input=False,
                # The SDK uses synchronized playout to trim its chat history on interruption.
                text_output=room_io.TextOutputOptions(sync_transcription=True),
                video_input=False,
                audio_input=True,
                audio_output=True,
            ),
        )
        self.session.input.set_audio_enabled(False)
        await self.room.local_participant.set_attributes({
            AGENT_ATTRIBUTE: VERSION,
            **speech_attributes(self.session.tts),
        })


@server.rtc_session(agent_name=AGENT_NAME)
async def flight(ctx: JobContext):
    await ctx.connect()
    try:
        pilot = await asyncio.wait_for(ctx.wait_for_participant(), 75)
    except TimeoutError:
        ctx.shutdown(reason="Cockpit did not join the room")
        return
    deck = DeckSession(ctx.room, pilot.identity, cloud_session())
    manifest = ROOT / "tools.json"
    if manifest.exists():
        schemas = json.loads(manifest.read_text(encoding="utf-8"))
    else:
        from pilot import tool_contract  # source checkout used by the LiveKit dev runner

        schemas = tool_contract()
    await deck.start(schemas)


if __name__ == "__main__":
    cli.run_app(server)
