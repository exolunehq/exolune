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
    CONTROL,
    REPLY,
    RESULT,
    TOOL,
    VERSION,
    encode,
    read_json,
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
        self.transcript_is_final = False
        self.session.on("user_input_transcribed", self.on_transcript)
        self.prepared = False
        self.keyterms = None
        self.results = {}
        self.readers = set()

    def on_transcript(self, event):
        if self.active and event.transcript.strip():
            self.transcript_is_final = event.is_final

    def tool(self, schema):
        async def forward(raw_arguments: dict, ctx: RunContext):
            if not self.active or ctx.speech_handle is not self.handle:
                raise llm.ToolError("Cet ordre de vol a expiré.")
            request_id = uuid4().hex
            result = asyncio.get_running_loop().create_future()
            self.results[request_id] = result
            try:
                ack = await self.room.local_participant.perform_rpc(
                    destination_identity=self.pilot,
                    method=TOOL,
                    payload=encode(
                        {"id": request_id, "turn": self.active, "name": schema["name"], "args": raw_arguments,
                         **({"heard": self.pilot_text[:1600]}
                             if schema["name"] in ("save_place", "adjust_guidance", "set_course", "answer_programme")
                             or (schema["name"] == "fly_to_place" and raw_arguments.get("destination") == "@mission")
                             else {})}
                    ),
                    response_timeout=40,
                )
                if ack != "ok":
                    raise llm.ToolError("Le cockpit a refusé cet ordre.")
                value = await asyncio.wait_for(result, 10)
                # The cockpit SDK serializes a tool exception as a JSON string inside the stream.
                if isinstance(value, str):
                    try:
                        value = json.loads(value)
                    except ValueError:
                        return value
                if isinstance(value, dict) and "error" in value:
                    raise llm.ToolError(str(value["error"]))
                return encode(value)
            except (rtc.RpcError, TimeoutError) as error:
                raise llm.ToolError("Le cockpit n’a pas confirmé le résultat de cet ordre.") from error
            finally:
                self.results.pop(request_id, None)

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
            if not answer:
                raise ValueError("L’agent n’a pas produit de réponse.")
            reply["answer"] = answer
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - shield the room from an inference or provider failure
            logger.warning("Turn failed: %s", type(error).__name__)
            reply["error"] = (
                str(error)
                if type(error) is ValueError
                else "Le service d’inférence n’a pas terminé la demande."
            )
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
                history = llm.ChatContext.empty()
                for item in request.get("history", [])[-16:]:
                    if item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str):
                        history.add_message(role=item["role"], content=item["content"])
                await self.agent.update_chat_ctx(history)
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
            if request.get("return_history"):
                return encode(
                    {
                        "heard": self.pilot_text[:1600],
                        "spoken": self.answer_text(handle)[:1600] if handle else "",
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
        procedures = "\n\n".join(
            p.read_text(encoding="utf-8") for p in sorted((ROOT / "skills").glob("*.md"))
        )
        self.agent = FlightAgent(instructions=procedures, tools=[self.tool(s) for s in schemas])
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


class FlightAgent(Agent):
    async def llm_node(self, chat_ctx, tools, model_settings):
        # Rejections and standalone measured weather bulletins already supply their spoken readback.
        bulletin = None
        programme = False
        for item in reversed(chat_ctx.items):
            if isinstance(item, llm.ChatMessage) and item.role == "user":
                break
            if not isinstance(item, llm.FunctionCallOutput):
                continue
            if item.is_error:
                yield item.output
                return
            if item.name in ("read_programme", "answer_programme"):
                programme = True
            if item.name == "read_weather_bulletin" and bulletin is None:
                bulletin = item.output
        if bulletin and not programme:
            yield bulletin
            return
        async for chunk in Agent.default.llm_node(self, chat_ctx, tools, model_settings):
            yield chunk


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
