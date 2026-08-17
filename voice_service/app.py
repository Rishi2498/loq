from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from clone import clone_voice

app = FastAPI()


class TTSRequest(BaseModel):
    text: str


@app.post("/tts")
def tts(req: TTSRequest):

    audio_path = clone_voice(req.text)

    return FileResponse(
        path=audio_path,
        media_type="audio/wav",
        filename="speech.wav",
    )