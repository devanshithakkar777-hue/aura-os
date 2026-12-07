"""Voice endpoints. Push-to-talk audio and wake-word streams come from the desktop microphone.

POST /api/voice/converse  (body: 16-bit PCM WAV) -> transcribe -> SAME orchestrator as /api/chat
POST /api/voice/speak     {text, language}       -> audio/wav, or 204 = use the system voice
WS   /api/voice/wake                             -> stream PCM, receive {"event":"wake"}
"""
from __future__ import annotations

import asyncio
import secrets
import json

from fastapi import APIRouter, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from backend.orchestrator.state import TurnInput
from backend.voice.audio import AudioError
from backend.voice.wake import WakeWordUnavailable

router = APIRouter(prefix="/voice")
MAX_AUDIO = 25 * 1024 * 1024


def _voice(request):
    ct = request.app.state.container
    if not ct.settings.voice_enabled:
        raise HTTPException(503, "voice is disabled (AURA_VOICE_ENABLED=false)")
    return ct


@router.get("/status")
def status(request: Request):
    return request.app.state.container.voice.status()


async def _transcribe(request: Request, language: str | None) -> dict:
    ct = _voice(request)
    if not ct.voice.stt.installed():
        raise HTTPException(503, "speech recognition is not installed. Run scripts\\setup_voice.ps1")
    body = await request.body()
    if not body or len(body) > MAX_AUDIO:
        raise HTTPException(400, "send a 16-bit PCM WAV body under 25 MB")
    try:
        return await asyncio.to_thread(ct.voice.stt.transcribe, body, language)
    except AudioError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/transcribe")
async def transcribe(request: Request, language: str | None = None):
    return await _transcribe(request, language)


@router.post("/converse")
async def converse(request: Request, conversation_id: str | None = None, language: str | None = None):
    ct = request.app.state.container
    tr = await _transcribe(request, language)
    if not tr["text"]:
        return {"transcript": tr, "result": None}
    turn = TurnInput(message=tr["text"], conversation_id=conversation_id, source="voice", language=tr["language"])
    if turn.conversation_id and not ct.db.get_conversation(turn.conversation_id):
        turn.conversation_id = None
    result = await asyncio.to_thread(ct.supervisor.handle, turn)
    return {"transcript": tr, "result": result.model_dump(),
            "tts_available": ct.voice.tts.can_speak(result.language)}


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    language: str = "en"


@router.post("/speak")
async def speak(body: SpeakIn, request: Request):
    ct = _voice(request)
    audio = await asyncio.to_thread(ct.voice.tts.synthesize, body.text, body.language)
    if audio is None:
        return Response(status_code=204, headers={"X-AURA-Fallback": "system-voice"})
    return Response(content=audio, media_type="audio/wav")


@router.websocket("/wake")
async def wake(ws: WebSocket, token: str = ""):
    ct = ws.app.state.container
    if ct.settings.api_token and not secrets.compare_digest(token, ct.settings.api_token):
        await ws.close(code=4401)
        return
    await ws.accept()
    try:
        if not ct.settings.voice_enabled:
            raise WakeWordUnavailable("voice is disabled")
        detector = await asyncio.to_thread(ct.voice.wake.create_detector)
    except WakeWordUnavailable as exc:
        await ws.send_text(json.dumps({"event": "unavailable", "reason": str(exc)}))
        await ws.close()
        return
    await ws.send_text(json.dumps({"event": "listening", "phrase": "Hey AURA"}))
    try:
        while True:
            chunk = await ws.receive_bytes()
            score = await asyncio.to_thread(detector.feed, chunk)
            if score is not None:
                ct.db.log_activity("voice.wake", "Heard \"Hey AURA\"", detail={"score": round(score, 3)})
                await ws.send_text(json.dumps({"event": "wake", "score": score}))
    except WebSocketDisconnect:
        return
