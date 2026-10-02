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

        // Stop any in-flight utterance so speech never overlaps.
        stop();

        try {

            const blob = await textToSpeech(text);

            const url = URL.createObjectURL(blob);

            const audio = new Audio(url);

            audioRef.current = audio;

            await audio.play();

            audio.onended = () => {

                URL.revokeObjectURL(url);

                if (audioRef.current === audio) {
                    audioRef.current = null;
                }

            };

        }

        catch (e) {

            console.error("TTS Error:", e);

        }

    }

    function stop() {

        if (audioRef.current) {

            try {
                audioRef.current.pause();
            } catch (e) {
                console.error("Audio stop error:", e);
            }

            audioRef.current = null;

        }

    }

    return {

        listening,

        transcribe,

        speak,

        stop

    };

}
