"""
KiKKO Ramen & Poke — LiveKit voice ordering agent.
Gemini Realtime (native audio) + BackgroundAudioPlayer for ambience & thinking sounds.
"""

from __future__ import annotations

import logging
from dotenv import load_dotenv

from livekit import agents, rtc
from livekit.agents import (
    AgentServer,
    AgentSession,
    BackgroundAudioPlayer,
    AudioConfig,
    BuiltinAudioClip,
    room_io,
)
from livekit.plugins import google, noise_cancellation

load_dotenv(".env.local")

from kikko_agent import KiKKOAgent  # noqa: E402

logger = logging.getLogger("kikko-ramen")

server = AgentServer()


@server.rtc_session(agent_name="kikko-ramen")
async def kikko_ramen(ctx: agents.JobContext) -> None:
    await ctx.connect()
    await ctx.wait_for_participant()

    is_sip = any(
        p.kind == rtc.ParticipantKind.PARTICIPANT_KIND_SIP
        for p in ctx.room.remote_participants.values()
    )

    if is_sip:
        logger.info("SIP call detected")
        nc = noise_cancellation.BVCTelephony()
    else:
        logger.info("WebRTC call detected")
        nc = noise_cancellation.BVC()

    session = AgentSession(
        llm=google.realtime.RealtimeModel(
            model="gemini-2.5-flash-native-audio-latest",
            voice="Puck",
            temperature=0.8,
        ),
    )

    await session.start(
        room=ctx.room,
        agent=KiKKOAgent(),
        room_input_options=room_io.RoomInputOptions(
            noise_cancellation=nc,
        ),
    )

    # Background audio: restaurant ambience + thinking sounds (keyboard while processing)
    background_audio = BackgroundAudioPlayer(
        ambient_sound=AudioConfig(BuiltinAudioClip.OFFICE_AMBIENCE, volume=0.6),
        thinking_sound=[
            AudioConfig(BuiltinAudioClip.KEYBOARD_TYPING, volume=0.8),
            AudioConfig(BuiltinAudioClip.KEYBOARD_TYPING2, volume=0.7),
        ],
    )
    await background_audio.start(room=ctx.room, agent_session=session)

    await session.generate_reply(
        instructions=(
            "Greet the customer warmly. Say: Hi, thanks for calling KiKKO Ramen, how can I help you?"
        )
    )


if __name__ == "__main__":
    agents.cli.run_app(server)
