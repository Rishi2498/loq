from pathlib import Path
from threading import Lock
from uuid import uuid4

from config import VOICE_PATH, LANGUAGE

# Voice-cloning model. XTTS v2 clones the reference voice in
# voices/Arjun.wav via speaker_wav. (The previous tacotron2-DDC model
# is single-speaker and can only ever produce its built-in voice.)
MODEL_NAME = "tts_models/multilingual/multi-dataset/xtts_v2"

# The TTS engine is expensive (model weights). It is initialized lazily
# on the first synthesis request and then reused, instead of loading
# at import time.
_tts = None
_tts_lock = Lock()

# Set exactly once, under _tts_lock, after a successful load. Read
# without the lock: a single boolean write is atomic and the flag
# only ever flips False -> True.
_model_ready = False


def is_model_ready():
    """True once the TTS model is loaded. Never synthesizes."""
    return _model_ready


def get_tts():
    global _tts, _model_ready

    if _tts is None:
        with _tts_lock:
            if _tts is None:
                import torch
                from TTS.api import TTS

                print("Loading XTTS model...")

                device = (
                    "cuda"
                    if torch.cuda.is_available()
                    else "cpu"
                )

                engine = TTS(
                    model_name=MODEL_NAME
                )

                engine.to(device)

                _tts = engine
                _model_ready = True

                print("XTTS Model Loaded Successfully")

    return _tts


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

    engine = get_tts()

    # Only multilingual models accept a language argument
    # (e.g. single-speaker tacotron2-DDC rejects it).
    extra = (
        {"language": LANGUAGE}
        if getattr(engine, "is_multi_lingual", False)
        else {}
    )

    engine.tts_to_file(
        text=text,
        speaker_wav=str(VOICE_FILE),
        file_path=str(output_file),
        **extra,
    )

    return str(output_file)
