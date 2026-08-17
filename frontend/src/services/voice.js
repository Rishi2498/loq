import api from "./api";

export async function speechToText(audioBlob) {

    const form = new FormData();

    form.append("audio", audioBlob, "voice.webm");

    const response = await api.post(
        "/voice/speech-to-text",
        form,
        {
            headers: {
                "Content-Type": "multipart/form-data"
            }
        }
    );

    return response.data;
}
export async function textToSpeech(text){

    const response = await api.post(

        "/voice/text-to-speech",

        { text },

        {

            responseType:"blob"

        }

    );

    return response.data;

}

async function speak(text){

    const blob = await textToSpeech(text);

    const url = URL.createObjectURL(blob);

    const audio = new Audio(url);

    audio.onended = ()=>URL.revokeObjectURL(url);

    await audio.play();

}