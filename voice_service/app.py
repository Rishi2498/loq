from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from clone import clone_voice, get_tts, is_model_ready


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the model once during startup so that serving traffic
    # implies the model is ready. A load failure fails startup
    # loudly instead of producing a half-alive service.
    get_tts()
    yield


app = FastAPI(lifespan=lifespan)


class TTSRequest(BaseModel):
    text: str


@app.get("/readyz")
def readiness():
    """Process alive vs model ready, without synthesizing anything."""
    ready = is_model_ready()
    return {
        "status": "ready" if ready else "starting",
        "model_loaded": ready,
    }


@app.post("/tts")
def tts(req: TTSRequest):

    audio_path = clone_voice(req.text)

    return FileResponse(
        path=audio_path,
        media_type="audio/wav",
        filename="speech.wav",
    )
