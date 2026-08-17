from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from io import BytesIO
import requests
import tempfile
import os

from voice.providers.whisper_provider import WhisperProvider

router = APIRouter()

stt = WhisperProvider()

VOICE_SERVICE = "http://127.0.0.1:8001/tts"


@router.post("/speech-to-text")
async def speech_to_text(audio: UploadFile = File(...)):

    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        tmp.write(await audio.read())
        temp_path = tmp.name

    try:
        text = stt.transcribe(temp_path)
        return {
            "text": text
        }

    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)





@router.post("/text-to-speech")

def text_to_speech(data: dict):

    response = requests.post(

        VOICE_SERVICE,

        json={

            "text": data["text"]

        }

    )

    return StreamingResponse(

        BytesIO(response.content),

        media_type="audio/wav"

    )