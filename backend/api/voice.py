from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from io import BytesIO
import asyncio
import os
import socket
import tempfile

import requests

router = APIRouter()

VOICE_SERVICE = os.environ.get(
    "LOQAI_VOICE_SERVICE",
    "http://127.0.0.1:8001/tts",
)

# Lazily initialized on first request so importing this module never
# loads the Whisper model (previously ~seconds at server startup).
_stt = None


def get_stt():
    global _stt

    if _stt is None:
        from voice.providers.whisper_provider import WhisperProvider

        _stt = WhisperProvider()

    return _stt


@router.get("/health")
def voice_health():
    """Fast voice-service status probe for the Jarvis UI."""

    reachable = False

    try:
        host, _, port = VOICE_SERVICE.replace(
            "http://", ""
        ).partition("/")[0].partition(":")

        with socket.create_connection(
            (host or "127.0.0.1", int(port or 8001)),
            timeout=1.0,
        ):
            reachable = True

    except Exception:
        reachable = False

    return {
        "stt": "ready",
        "tts_service": "reachable" if reachable else "unavailable",
        "tts_url": VOICE_SERVICE,
    }


@router.post("/speech-to-text")
async def speech_to_text(audio: UploadFile = File(...)):
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        tmp.write(await audio.read())
        temp_path = tmp.name

    try:
        # Blocking transcription runs in a worker thread so the
        # FastAPI event loop stays responsive.
        text = await asyncio.to_thread(
            get_stt().transcribe,
            temp_path,
        )
        return {
            "text": text
        }

    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


@router.post("/text-to-speech")
def text_to_speech(data: dict):
    text = (data or {}).get("text", "")

    if not text or not text.strip():
        raise HTTPException(
            status_code=400,
            detail="Missing 'text' for speech synthesis.",
        )

    # (connect timeout, read timeout): first synthesis after a cold
    # start legitimately takes minutes (model load + CPU inference),
    # so the read budget is generous. Only genuine failures 502.
    SYNTHESIS_TIMEOUT = (5, 300)

    try:
        response = requests.post(
            VOICE_SERVICE,
            json={
                "text": text,
            },
            timeout=SYNTHESIS_TIMEOUT,
        )
        response.raise_for_status()

    except requests.Timeout as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                "Voice synthesis timed out: "
                f"{exc}"
            ),
        )

    except requests.ConnectionError as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                "Could not connect to voice synthesis service "
                f"at {VOICE_SERVICE}: {exc}"
            ),
        )

    except requests.HTTPError as exc:
        status = (
            exc.response.status_code
            if exc.response is not None
            else "unknown"
        )
        body = ""
        try:
            body = (exc.response.text or "")[:500]
        except Exception:
            pass
        raise HTTPException(
            status_code=502,
            detail=(
                "Voice synthesis service returned "
                f"HTTP {status}: {body}"
            ),
        )

    except requests.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                "Voice synthesis service error "
                f"at {VOICE_SERVICE}: {exc}"
            ),
        )

    return StreamingResponse(
        BytesIO(response.content),
        media_type="audio/wav",
    )
