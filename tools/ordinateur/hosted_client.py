"""One authenticated RTC room for the pilot's text, microphone, replies and flight tools."""

import asyncio
import json
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

import sounddevice as sd
from cloud import RoomProfile
from livekit import rtc
from voice_audio import Listener, VoiceOutput
from cockpit import Cockpit
from pilot import CATALOG, conversation_input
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
    read_json,
    recent_dialogue,
)


async def project_ticket(endpoint, agent_name=AGENT_NAME):
    """Provision a private room using the personal workstation's linked LiveKit CLI."""
    host = urlsplit(endpoint).hostname
    cli = shutil.which("lk") or Path(os.environ["LOCALAPPDATA"]) / "Exolune/livekit-tools/lk/lk.exe"
    if not host.endswith(".livekit.cloud") or not Path(cli).is_file():
        raise ValueError("Indiquez un service de jetons HTTPS ou un jeton de salle LiveKit valide.")
    suffix = uuid4().hex
    room = "exolune-" + suffix
    auth = ()

    async def command(*args):
        process = await asyncio.create_subprocess_exec(
            str(cli),
            *args,
            *auth,
            "--subdomain",
            host.removesuffix(".livekit.cloud"),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            output, _ = await asyncio.wait_for(process.communicate(), 15)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            if process.returncode is None:
                process.kill()
            await process.wait()
            raise
        if process.returncode:
            raise ValueError(
                "La CLI LiveKit n’a pas pu ouvrir la salle. Vérifiez la connexion au projet avec lk cloud auth."
            )
        return output.decode().strip()

    token_args = (
        "token",
        "create",
        "--room",
        room,
        "--identity",
        "pilot-" + suffix,
        "--join",
        "--valid-for",
        "10m",
        "--token-only",
    )
    try:
        token = await command(*token_args)
    except ValueError:
        # A project created by a signed-in user can have no legacy API key on this machine.
        auth = ("--user-auth",)
        token = await command(*token_args)
    if not token.startswith("ey") or len(token.split(".")) != 3:
        raise ValueError("La CLI LiveKit n’a pas fourni de jeton de salle.")
    await command("room", "create", "--empty-timeout", "90", "--departure-timeout", "10", room)
    await command("dispatch", "create", "--room", room, "--agent-name", agent_name)
    return token


async def credentials(profile):
    endpoint = profile.checked().base_url
    key = profile.key()
    if endpoint.startswith(("wss://", "ws://")):
        return endpoint, key or await project_ticket(endpoint)
    suffix = uuid4().hex
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = Request(
        endpoint,
        headers=headers,
        data=encode(
            {
                "room_name": "exolune-" + suffix,
                "participant_identity": "pilot-" + suffix,
                "room_config": {"agents": [{"agent_name": AGENT_NAME}]},
            }
        ).encode(),
    )

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    def fetch():
        try:
            with build_opener(NoRedirect()).open(request, timeout=15) as response:
                return json.loads(response.read(65536))
        except HTTPError as error:
            raise ValueError(f"Le service de jetons LiveKit a répondu HTTP {error.code}.") from error
        except URLError as error:
            raise ValueError("Le service de jetons LiveKit est inaccessible.") from error

    data = await asyncio.to_thread(fetch)
    if not isinstance(data, dict):
        data = {}
    address = data.get("server_url") or data.get("serverUrl")
    token = data.get("participant_token") or data.get("participantToken")
    if (
        not isinstance(address, str)
        or not address.startswith(("wss://", "ws://"))
        or not isinstance(token, str)
        or not token
    ):
        raise ValueError("Le service doit retourner server_url et participant_token.")
    return RoomProfile(address).checked().base_url, token


class VoiceFrames:
    """Bounded by the cockpit's 60-second push-to-talk limit. The audio callback never waits for the network."""

    def __init__(self):
        self.rate = 0
        self.queue = asyncio.Queue()
        self.loop = asyncio.get_running_loop()
        self.discarded = False

    def capture(self, samples):
        self.loop.call_soon_threadsafe(self.queue.put_nowait, samples)

    def end(self, discard=False):
        self.discarded = discard
        self.loop.call_soon_threadsafe(self.queue.put_nowait, None)


class HostedClient:
    def __init__(self, link, book, memory, show, audio_sink=None, listener=Listener):
        self.link, self.book, self.memory, self.show = link, book, memory, show
        self.audio_sink = audio_sink
        self.listener = listener
        self.room = self.profile = self.source = self.idle_timer = None
        self.agent = self.turn = self.heard = ""
        self.epoch = 0
        self.voice = False
        self.output = None
        self.done = None
        self.tasks = set()
        self.tool_tasks = set()

    def spawn(self, coro):
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task

    def fail(self):
        if self.done and not self.done.done():
            self.done.set_result({"error": "La liaison avec l’agent LiveKit a été interrompue."})

    def interrupt(self):
        # Stop local playout and invalidate old RPCs at key-down, before any network round trip.
        self.turn, self.voice = "", False
        if self.output is not None:
            self.output.abort()
        if self.source:
            self.source.clear_queue()
        for task in tuple(self.tool_tasks):
            task.cancel()

    async def close(self):
        if self.idle_timer:
            self.idle_timer.cancel()
            self.idle_timer = None
        room, self.room = self.room, None
        self.agent = ""
        self.fail()
        if room:
            await room.disconnect()
        for task in tuple(self.tasks):
            task.cancel()
        if self.tasks:
            await asyncio.gather(*tuple(self.tasks), return_exceptions=True)
        if self.source:
            await self.source.aclose()
            self.source = None

    async def rpc(self, op, **fields):
        return await self.room.local_participant.perform_rpc(
            destination_identity=self.agent,
            method=CONTROL,
            payload=encode({"op": op, **fields}),
            response_timeout=12,
        )

    async def connect(self, profile):
        if self.idle_timer:
            self.idle_timer.cancel()
            self.idle_timer = None
        if (
            self.profile == profile
            and self.room
            and self.room.isconnected()
            and self.agent in self.room.remote_participants
        ):
            return
        await self.close()
        url, token = await credentials(profile)
        self.profile, self.room = profile, rtc.Room()
        room = self.room
        ready = asyncio.Event()

        def find_agent(*_):
            # Keep hello, microphone and commit on the same participant even
            # if another worker advertises its attributes during the turn.
            if self.agent:
                return
            for p in room.remote_participants.values():
                if (
                    p.kind == rtc.ParticipantKind.PARTICIPANT_KIND_AGENT
                    and p.attributes.get(AGENT_ATTRIBUTE) == VERSION
                ):
                    self.agent = p.identity
                    ready.set()
                    break

        def departed(participant):
            if participant.identity == self.agent:
                self.agent = ""
                self.fail()

        room.on("participant_connected", find_agent)
        room.on("participant_attributes_changed", find_agent)
        room.on("participant_disconnected", departed)
        room.on("disconnected", lambda *_: self.fail())
        room.on(
            "track_subscribed",
            lambda track, publication, participant: (
                self.spawn(self.listen(track, participant.identity))
                if track.kind == rtc.TrackKind.KIND_AUDIO
                else None
            ),
        )
        room.register_text_stream_handler(
            REPLY, lambda reader, sender: self.spawn(self.receive(reader, sender))
        )
        try:
            await asyncio.wait_for(room.connect(url, token), 20)
            room.local_participant.register_rpc_method(TOOL, self.use_tool)
            find_agent()
            try:
                await asyncio.wait_for(ready.wait(), 60)
            except asyncio.TimeoutError as error:
                raise ValueError(
                    "L’agent exolune-cockpit n’a pas rejoint la salle. Vérifiez son déploiement LiveKit."
                ) from error
            history = recent_dialogue(conversation_input(await self.memory.get_items(), []))
            if await self.rpc("hello", history=history, discover_tools=True) != VERSION:
                raise ValueError("Le serveur n’a pas reconnu le protocole du cockpit.")
        except BaseException:
            await self.close()
            raise

    async def receive(self, reader, sender):
        if not self.agent or sender != self.agent:
            return
        try:
            message = await read_json(reader)
            if not self.turn or message.get("turn") != self.turn or not self.done or self.done.done():
                return
            if message.get("heard") and not self.heard:
                self.heard = str(message["heard"])
                self.book.log("pilot", self.heard)
                self.show("heard", self.heard)
            if "answer" in message or "error" in message:
                self.done.set_result(message)
        except (ValueError, ConnectionError):
            self.fail()

    async def use_tool(self, invocation):
        if not self.agent or invocation.caller_identity != self.agent:
            return "refused"
        request = json.loads(invocation.payload)
        request_id = request["id"]
        method = request.get("method")
        if method == LIST_TOOLS:
            result = CATALOG.list_tools().model_dump(mode="json", by_alias=True, exclude_none=True)
        else:
            if not self.turn or request.get("turn") != self.turn:
                return "refused"
            # During a rollout an existing room can still use the previous envelope.
            if method == CALL_TOOL:
                params = request["params"]
            elif method is None:
                params = {"name": request["name"], "arguments": request["args"]}
            else:
                return "refused"
            if params.get("name") not in CATALOG.by_name:
                return "refused"
            cockpit = Cockpit(self.link, self.book, self.epoch)
            task = asyncio.create_task(CATALOG.call_tool(cockpit, request_id, params))
            self.tool_tasks.add(task)
            try:
                reply = await task
            except (asyncio.CancelledError, ValueError):
                return "refused"
            finally:
                self.tool_tasks.discard(task)
            if request["turn"] != self.turn:
                return "refused"
            result = (reply.model_dump(mode="json", by_alias=True, exclude_none=True)
                      if method == CALL_TOOL else reply.content[0].text)
        await self.room.local_participant.send_text(
            encode(result),
            topic=RESULT,
            attributes={"id": request_id},
            destination_identities=[invocation.caller_identity],
        )
        return "ok"

    async def listen(self, track, identity):
        output = None
        frames = rtc.AudioStream.from_track(track=track, sample_rate=48000, num_channels=1, frame_size_ms=20)
        try:
            async for event in frames:
                if not self.voice or identity != self.agent:
                    continue
                if self.audio_sink:
                    self.audio_sink(event.frame)
                    continue
                if output is None:
                    output = VoiceOutput(48000)
                    self.output = output
                try:
                    await output.write(event.frame.data, self.listener(), self.turn)
                except sd.PortAudioError:
                    if self.voice:
                        raise
        except sd.PortAudioError:
            self.show("status", "Sortie audio indisponible. La réponse s’affiche dans le cockpit.")
        finally:
            await frames.aclose()
            if output:
                if self.output is output:
                    self.output = None
                output.close()

    async def publish_microphone(self):
        if self.source:
            return
        self.source = rtc.AudioSource(48000, 1, queue_size_ms=150)
        track = rtc.LocalAudioTrack.create_audio_track("Micro cockpit", self.source)
        opts = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
        try:
            publication = await self.room.local_participant.publish_track(track, opts)
            await asyncio.wait_for(publication.wait_for_subscription(), 12)
        except BaseException:
            await self.close()
            raise

    async def transmit(self, voice):
        resampler = rtc.AudioResampler(voice.rate, 48000, num_channels=1) if voice.rate != 48000 else None
        while (data := await voice.queue.get()) is not None and not voice.discarded:
            frame = rtc.AudioFrame(data, voice.rate, 1, len(data) // 2)
            for converted in resampler.push(frame) if resampler else [frame]:
                await self.source.capture_frame(converted)
        if voice.discarded:
            self.source.clear_queue()
            return
        for frame in resampler.flush() if resampler else ():
            await self.source.capture_frame(frame)
        # Let the remote jitter buffer receive the last syllable before the reliable end-turn RPC.
        for _ in range(10):
            await self.source.capture_frame(rtc.AudioFrame.create(48000, 1, 960))
        await self.source.wait_for_playout()

    def chart_names(self):
        try:
            state = Cockpit(self.link, self.book, self.epoch).instruments()
            return [place["name"] for place in self.book.places(state["seed"])]
        except (ConnectionError, ValueError, KeyError, sqlite3.Error):
            return []

    async def run(self, profile, epoch, text="", voice=None):
        if voice is None or self.room is None:
            self.show(
                "status",
                "Micro ouvert · Connexion à LiveKit…" if voice else "Connexion à l’agent LiveKit Cloud…",
            )
        await self.connect(profile)
        turn = uuid4().hex
        self.turn, self.epoch, self.heard = turn, epoch, text
        self.voice = False
        self.done = asyncio.get_running_loop().create_future()
        accepted = acknowledged = interrupted = False
        try:
            programme = await asyncio.to_thread(Cockpit(self.link, self.book, epoch).programme_context)
            if voice:
                if voice.discarded:
                    return
                await self.publish_microphone()
                names = await asyncio.to_thread(self.chart_names)
                ack = await self.rpc("voice", turn=turn, places=names, programme=programme)
            else:
                ack = await self.rpc("text", turn=turn, text=text, programme=programme)
            if ack != "ok":
                raise ValueError("L’agent n’a pas accepté ce tour. Réessayez.")
            accepted = True
            if voice:
                await self.transmit(voice)
                if voice.discarded:
                    return
                self.voice = True
                ack = await self.rpc("commit", turn=turn)
                if ack != "ok":
                    self.book.log("voice_interrupted", {"stage": "commit", "ack": ack[:32]})
                    await self.close()
                    raise ValueError("La transmission vocale a été interrompue.")
            else:
                self.book.log("pilot", text)
            self.show("status", "LiveKit Cloud · Consultation du bord…")
            message = await asyncio.wait_for(self.done, 140)
            acknowledged = True
            if message.get("error"):
                code = message.get("code")
                self.book.log("dialogue_error", {"provider": "livekit",
                              "code": code if code in ("rate_limit", "inference") else "turn_failed"})
                if voice:
                    self.show("notice", message["error"])
                if message.get("reconnect"):
                    await self.close()
                raise ValueError(message["error"])
            answer = message["answer"]
            self.book.log("answer", answer)
            self.show("answer", answer)
            await self.memory.add_items(
                [{"role": "user", "content": self.heard}, {"role": "assistant", "content": answer}]
            )
        except asyncio.CancelledError:
            interrupted = True
            raise
        finally:
            self.turn = ""
            self.voice = False
            retained = {}
            if not acknowledged and self.room and self.room.isconnected() and self.agent:
                try:
                    result = await self.rpc("cancel", turn=turn, return_history=interrupted)
                    if result.startswith("{"):
                        retained = json.loads(result)
                except rtc.RpcError:
                    # A lost cancellation acknowledgement leaves the remote turn uncertain.
                    await self.close()
            if interrupted and not acknowledged and (accepted or retained.get("heard")):
                heard = retained.get("heard") or self.heard
                if heard:
                    if not self.heard or (text and not accepted):
                        self.book.log("pilot", heard)
                    items = [{"role": "user", "content": heard}]
                    spoken = retained.get("spoken") if voice else ""
                    if spoken:
                        items.append({"role": "assistant", "content": spoken})
                    self.book.log("interrupted", {"spoken": spoken or ""})
                    await self.memory.add_items(items)
            if self.room:
                self.idle_timer = asyncio.get_running_loop().call_later(
                    180, lambda: asyncio.create_task(self.close())
                )
