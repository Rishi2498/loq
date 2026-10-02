import { createContext, useCallback, useContext, useState } from "react";

const VoiceContext = createContext();

// Central Jarvis states shared by the text and voice flows:
//
// IDLE → LISTENING → TRANSCRIBING → THINKING → EXECUTING
//                                        → SPEAKING → IDLE
//                        ERROR (from any state)

export const JARVIS_IDLE = "IDLE";
export const JARVIS_LISTENING = "LISTENING";
export const JARVIS_TRANSCRIBING = "TRANSCRIBING";
export const JARVIS_THINKING = "THINKING";
export const JARVIS_EXECUTING = "EXECUTING";
export const JARVIS_SPEAKING = "SPEAKING";
export const JARVIS_ERROR = "ERROR";
export const JARVIS_COMPLETE = "COMPLETE";

export const VoiceProvider = ({ children }) => {

    const [listening, setListening] = useState(false);

    const [speaking, setSpeaking] = useState(false);

    const [status, setStatusState] = useState(JARVIS_IDLE);

    // Only known states pass through, so a stray caller can never
    // corrupt the orb.
    const setStatus = useCallback((next) => {
        setStatusState(prev => {
            switch (next) {
                case JARVIS_IDLE:
                case JARVIS_LISTENING:
                case JARVIS_TRANSCRIBING:
                case JARVIS_THINKING:
                case JARVIS_EXECUTING:
                case JARVIS_SPEAKING:
                case JARVIS_ERROR:
                case JARVIS_COMPLETE:
                    return next;
                default:
                    return prev;
            }
        });
    }, []);

    return (

        <VoiceContext.Provider

            value={{

                listening,

                setListening,

                speaking,

                setSpeaking,

                status,

                setStatus,

            }}

        >

            {children}

        </VoiceContext.Provider>

    );

};

export const useVoiceContext = () => useContext(VoiceContext);
