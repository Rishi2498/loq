import { useRef, useState } from "react";

import {
    speechToText,
    textToSpeech
} from "../services/voice";

export default function useVoice() {

    const [listening, setListening] = useState(false);

    const audioRef = useRef(null);

    async function transcribe(audioBlob) {

        setListening(true);

        try {

            return await speechToText(audioBlob);

        }

        finally {

            setListening(false);

        }

    }

    async function speak(text) {

        if (!text) return;

        try {

            const blob = await textToSpeech(text);

            if (audioRef.current) {

                audioRef.current.pause();

            }

            const url = URL.createObjectURL(blob);

            const audio = new Audio(url);

            audioRef.current = audio;

            await audio.play();

            audio.onended = () => {

                URL.revokeObjectURL(url);

            };

        }

        catch (e) {

            console.error("TTS Error:", e);

        }

    }

    return {

        listening,

        transcribe,

        speak

    };

}