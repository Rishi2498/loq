import { createContext, useContext, useState, useCallback } from "react";

import { DEV_USER_ID } from "../services/assistant";

export const AssistantContext = createContext(null);

export function AssistantProvider({ children }) {
    const [mode, setMode] = useState("developer"); // developer | personal
    const [userId] = useState(DEV_USER_ID);

    const setDeveloperMode = useCallback(() => setMode("developer"), []);
    const setPersonalMode = useCallback(() => setMode("personal"), []);

    const value = {
        mode,
        setMode,
        setDeveloperMode,
        setPersonalMode,
        userId,
        isPersonal: mode === "personal",
        isDeveloper: mode === "developer",
    };

    return (
        <AssistantContext.Provider value={value}>
            {children}
        </AssistantContext.Provider>
    );
}

export function useAssistant() {
    const context = useContext(AssistantContext);
    if (!context) {
        throw new Error("useAssistant must be used within an AssistantProvider");
    }
    return context;
}
