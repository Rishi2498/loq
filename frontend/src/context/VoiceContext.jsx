import { createContext, useContext, useState } from "react";

const VoiceContext = createContext();

export const VoiceProvider = ({ children }) => {

    const [listening, setListening] = useState(false);

    const [speaking, setSpeaking] = useState(false);

    return (

        <VoiceContext.Provider

            value={{

                listening,

                setListening,

                speaking,

                setSpeaking

            }}

        >

            {children}

        </VoiceContext.Provider>

    );

};

export const useVoiceContext = () => useContext(VoiceContext);