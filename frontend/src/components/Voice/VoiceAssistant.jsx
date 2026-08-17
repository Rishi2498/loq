import { useState } from "react";
import VoiceWave from "./VoiceWave";
import AudioVisualizer from "./AudioVisualizer";
import "./Voice.css";

export default function VoiceAssistant() {

    const [listening, setListening] = useState(false);

    const toggleVoice = async () => {

        if (listening) {
            setListening(false);
            return;
        }

        setListening(true);

        try {

            const stream = await navigator.mediaDevices.getUserMedia({
                audio: true,
            });

            console.log("Microphone Ready");

        } catch (err) {

            console.error(err);

        }

    };

    return (

        <div className="voice-container">

            <button

                className={listening ? "voice-btn active" : "voice-btn"}

                onClick={toggleVoice}

            >

                🎤

            </button>

            <VoiceWave active={listening}/>

            <AudioVisualizer active={listening}/>

        </div>

    );

}