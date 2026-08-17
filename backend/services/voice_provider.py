import requests


def generate_voice(text):

    response = requests.post(

        "http://127.0.0.1:9000/tts",

        json={

            "text": text

        },

    )

    with open("temp.mp3", "wb") as f:

        f.write(response.content)

    return "temp.mp3"