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

# Speech uploads are short microphone clips. 10 MB comfortably covers
# minutes of compressed browser audio while bounding memory use.
MAX_AUDIO_BYTES = 10 * 1024 * 1024

# Assistant replies are spoken one at a time; 2000 chars (~2-3 minutes
# of audio) bounds synthesis time on the CPU XTTS service.
MAX_TTS_CHARS = 2000

# MediaRecorder emits audio/* blobs (webm/ogg/wav...); everything else
# is rejected before it reaches the transcriber.
AUDIO_MIME_PREFIX = "audio/"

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
    content_type = audio.content_type or ""

    if not content_type.startswith(AUDIO_MIME_PREFIX):
        raise HTTPException(
            status_code=415,
            detail=(
                "Unsupported file type: expected an audio upload "
                f"({AUDIO_MIME_PREFIX}*), got "
                f"'{content_type or 'unknown'}'."
            ),
        )

    # Stream to disk with a hard size cap so an oversized upload can
    # never exhaust memory. Raw audio bytes are never logged.
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            delete=False, suffix=".wav"
        ) as tmp:
            temp_path = tmp.name
            size = 0
            while True:
                chunk = await audio.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_AUDIO_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            "Audio upload too large "
                            f"(limit {MAX_AUDIO_BYTES // (1024 * 1024)} MB)."
                        ),
                    )
                tmp.write(chunk)

        if size == 0:
            raise HTTPException(
                status_code=400,
                detail="Empty audio upload: nothing to transcribe.",
            )

        try:
            # Blocking transcription runs in a worker thread so the
            # FastAPI event loop stays responsive.
            text = await asyncio.to_thread(
                get_stt().transcribe,
                temp_path,
            )
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            # Never leak audio bytes or provider internals; the message
            # describes the failure class only.
            raise HTTPException(
                status_code=502,
                detail="Speech transcription failed. Please try again.",
            ) from exc

        return {
            "text": text
        }

    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


@router.post("/text-to-speech")
def text_to_speech(data: dict):
    text = (data or {}).get("text", "")

    if not text or not text.strip():
        raise HTTPException(
            status_code=400,
            detail="Missing 'text' for speech synthesis.",
        )

    # Assistant replies are short; a hard cap bounds synthesis time on
    # the CPU XTTS service. Client-sent voice/model options are never
    # forwarded — only ``text`` reaches the voice service.
    if len(text) > MAX_TTS_CHARS:
        raise HTTPException(
            status_code=400,
            detail=(
                "Text too long for speech synthesis "
                f"(limit {MAX_TTS_CHARS} characters)."
            ),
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
        # The upstream body can contain internals (paths, model errors);
        # only the status code is surfaced to clients.
        raise HTTPException(
            status_code=502,
            detail=(
                "Voice synthesis service returned "
                f"HTTP {status}."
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
