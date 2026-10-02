import pytest

sf = pytest.importorskip(
    "soundfile",
    reason="soundfile is not installed; skipping voice clone tests."
)

f5_tts = pytest.importorskip(
    "f5_tts",
    reason="F5-TTS is not installed; skipping voice clone tests."
)

F5TTS = f5_tts.F5TTS


def test_voice_clone_generates_output():
    tts = F5TTS()

    wav, sr, _ = tts.infer(

        ref_file="backend/voices/Arjun.wav",

        ref_text=open(
            "backend/voices/Arjun.txt",
            encoding="utf-8"
        ).read(),

        gen_text="Hello, I am LoqAI. Welcome to the future of autonomous software engineering."

    )

    sf.write(
        "backend/output.wav",
        wav,
        sr
    )

    print("Generated backend/output.wav")
