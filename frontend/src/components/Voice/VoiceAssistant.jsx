import { memo } from "react";
import AudioVisualizer from "./AudioVisualizer";
import {
    JARVIS_EXECUTING,
    JARVIS_LISTENING,
    JARVIS_SPEAKING,
    useVoiceContext,
} from "../../context/VoiceContext";
import "./Voice.css";

const STATE_META = {
    IDLE: { orb: "idle", label: "Idle" },
    LISTENING: { orb: "listening", label: "Listening" },
    TRANSCRIBING: { orb: "thinking", label: "Transcribing" },
    THINKING: { orb: "thinking", label: "Thinking" },
    EXECUTING: { orb: "executing", label: "Building" },
    SPEAKING: { orb: "speaking", label: "Speaking" },
    ERROR: { orb: "error", label: "Error" },
    COMPLETE: { orb: "complete", label: "Complete" },
};

function VoiceAssistant({ caption }) {

    const { status } = useVoiceContext();

    const meta = STATE_META[status] || STATE_META.IDLE;

    const live =
        status === JARVIS_LISTENING ||
        status === JARVIS_SPEAKING ||
        status === JARVIS_EXECUTING;

    return (

        <div className="jarvis-core">

            <div
                className={`orb orb-${meta.orb}`}
                role="status"
                aria-label={`LoqAI ${meta.label}`}
            >

                <div className="orb-ring" />

                <div className="orb-ring orb-ring-2" />

                <div className="orb-nucleus" />

            </div>

            <div className="orb-label">

                {caption || meta.label}

            </div>

            <AudioVisualizer active={live} />

        </div>

    );

}

export default memo(VoiceAssistant);
