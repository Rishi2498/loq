from f5_tts.api import F5TTS
import soundfile as sf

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