import { useCallback } from "react";
import { Bot, Code2 } from "lucide-react";
import { useAssistant } from "../context/AssistantContext";

export default function ModeToggle() {
    const { setDeveloperMode, setPersonalMode, isDeveloper, isPersonal } =
        useAssistant();

    const handleDeveloper = useCallback(() => setDeveloperMode(), [
        setDeveloperMode,
    ]);
    const handlePersonal = useCallback(() => setPersonalMode(), [
        setPersonalMode,
    ]);

    return (
        <div className="mode-toggle" role="group" aria-label="Operating mode">
            <button
                type="button"
                className={`mode-btn ${isDeveloper ? "mode-btn--active" : ""}`}
                aria-pressed={isDeveloper}
                onClick={handleDeveloper}
                title="Developer Mode"
            >
                <Code2 size={16} aria-hidden="true" />
                <span className="mode-label">Developer</span>
            </button>

            <button
                type="button"
                className={`mode-btn ${isPersonal ? "mode-btn--active" : ""}`}
                aria-pressed={isPersonal}
                onClick={handlePersonal}
                title="Personal Assistant"
            >
                <Bot size={16} aria-hidden="true" />
                <span className="mode-label">Assistant</span>
            </button>
        </div>
    );
}
