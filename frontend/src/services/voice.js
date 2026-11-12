import api, { BACKEND_URL } from "./api.js";

// Build an absolute backend URL safely: absolute URLs never depend
// on axios baseURL merging, the page origin, or Vite env quirks.
export function backendUrl(path, base = BACKEND_URL) {
    const cleanBase = String(base || "").trim().replace(/\/+$/, "");

    if (!/^https?:\/\//i.test(cleanBase)) {
        throw new Error(
            "Backend URL misconfigured " +
            `(${JSON.stringify(base)}). Set VITE_BACKEND_URL ` +
            "to the LoqAI backend address, e.g. http://127.0.0.1:8000."
        );
    }

    const clean = `/${String(path || "").replace(/^\/+/, "")}`;

    return `${cleanBase}${clean}`;
}

export async function speechToText(audioBlob) {

    const form = new FormData();

    form.append("audio", audioBlob, "voice.webm");

    // No explicit Content-Type here: the browser sets
    // multipart/form-data with the correct boundary for FormData.
    const response = await api.post(
        backendUrl("/voice/speech-to-text"),
        form
    );

    return response.data;
}
export async function textToSpeech(text){

    const response = await api.post(

        backendUrl("/voice/text-to-speech"),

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
