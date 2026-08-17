# from f5_tts.api import F5TTS

# class F5Provider:

#     def __init__(self):

#         self.model = F5TTS()

#         self.ref_audio = "backend/voices/Arjun.wav"

#         with open(
#             "backend/voices/Arjun.txt",
#             "r",
#             encoding="utf-8"
#         ) as f:

#             self.ref_text = f.read()

#     def generate(self, text):

#         wav, sr, _ = self.model.infer(

#             ref_file=self.ref_audio,

#             ref_text=self.ref_text,

#             gen_text=text,

#             nfe_step=32

#         )

#         return wav, sr