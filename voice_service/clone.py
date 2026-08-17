from pathlib import Path
from uuid import uuid4
import torch

from TTS.api import TTS
from config import VOICE_PATH, LANGUAGE

print("Loading XTTS model...")

device = "cuda" if torch.cuda.is_available() else "cpu"

tts = TTS(
    model_name="tts_models/en/ljspeech/tacotron2-DDC"
)

tts.to(device)
# tts = TTS(
#     model_name="tts_models/multilingual/multi-dataset/xtts_v2",
#     gpu=True
# )

print("XTTS Model Loaded Successfully")

# -----------------------------------------
# Create output folder automatically
# -----------------------------------------
OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# -----------------------------------------
# Verify reference voice exists
# -----------------------------------------
VOICE_FILE = Path(VOICE_PATH)

if not VOICE_FILE.exists():
    raise FileNotFoundError(
        f"Reference voice not found: {VOICE_FILE}"
    )


def clone_voice(text: str):

    # Create unique output filename
    output_file = OUTPUT_DIR / f"{uuid4().hex}.wav"

    tts.tts_to_file(
        text=text,
        speaker_wav=str(VOICE_FILE),
        language=LANGUAGE,
        file_path=str(output_file),
    )

    return str(output_file)