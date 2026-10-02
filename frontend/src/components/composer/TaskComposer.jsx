import { Mic, SendHorizontal, Square } from "lucide-react";
import { useCallback, useEffect, useId, useRef, useState } from "react";

import Tooltip from "../ui/Tooltip";

/**
 * Quick-start prompts. Each chip writes a complete, buildable request
 * into the composer and immediately submits it, so it is a real
 * action against the backend rather than decoration.
 */
const QUICK_PROMPTS = [
    {
        id: "react-dashboard",
        label: "React dashboard",
        prompt:
            "Build a React dashboard with Vite that shows sales metrics in stat cards and a bar chart, responsive on mobile, with a production build script.",
    },
    {
        id: "fastapi-backend",
        label: "FastAPI backend",
        prompt:
            "Create a FastAPI backend with a SQLite database, a REST endpoint for items, Pydantic request validation, and a health check route.",
    },
    {
        id: "jarvis-ui",
        label: "Jarvis UI",
        prompt:
            "Build a professional Jarvis-inspired AI workspace UI in React: dark obsidian theme, cyan accents, a task composer, an agent timeline and an execution console.",
    },
    {
        id: "analyse-project",
        label: "Analyse a project",
        prompt:
            "Analyse this project and report its structure, framework, dependencies and the changes needed to make it production ready.",
    },
];

/**
 * Task composer.
 *
 * - Enter submits, Shift+Enter inserts a newline
 * - submission is blocked while a run is in flight (duplicate-submit
 *   protection also enforced in useAgentRun)
 * - empty prompts are validated rather than sent
 */
export default function TaskComposer({
    value,
    onChange,
    onSubmit,
    onCancel,
    running,
    disabled,
    disabledReason,
    voiceControls,
}) {
    const [validation, setValidation] = useState(null);
    const textareaRef = useRef(null);
    const inputId = useId();
    const hintId = useId();

    // Keep focus available and grow with content, capped so the
    // composer never eats the console.
    useEffect(() => {
        const node = textareaRef.current;

        if (!node) return;

        node.style.height = "auto";

        const next = Math.min(node.scrollHeight, 180);

        node.style.height = `${next}px`;
    }, [value]);

    useEffect(() => {
        if (!running) {
            textareaRef.current?.focus();
        }
    }, [running]);

    const handleSubmit = useCallback(() => {
        const text = value.trim();

        if (!text) {
            setValidation(
                "Describe what LoqAI should build before submitting."
            );

            textareaRef.current?.focus();

            return;
        }

        if (running) {
            setValidation(
                "A task is already running. Stop it before starting another."
            );

            return;
        }

        setValidation(null);

        onSubmit(text);
    }, [onSubmit, running, value]);

    const handleChange = useCallback(
        (event) => {
            if (validation) setValidation(null);

            onChange(event.target.value);
        },
        [onChange, validation]
    );

    const handleKeyDown = useCallback(
        (event) => {
            if (event.key !== "Enter") return;

            // Shift+Enter (and IME composition) must produce a newline.
            if (event.shiftKey || event.nativeEvent?.isComposing) {
                return;
            }

            event.preventDefault();

            handleSubmit();
        },
        [handleSubmit]
    );

    const blocked = Boolean(disabled);
    const canSubmit = !running && !blocked && value.trim().length > 0;

    return (
        <section className="composer" aria-label="Task composer">
            <div
                className={`composer-surface${validation ? " has-error" : ""}${
                    blocked ? " is-disabled" : ""
                }`}
            >
                <label className="sr-only" htmlFor={inputId}>
                    What should LoqAI build today?
                </label>

                <textarea
                    id={inputId}
                    ref={textareaRef}
                    className="composer-input"
                    value={value}
                    onChange={handleChange}
                    onKeyDown={handleKeyDown}
                    placeholder="What should LoqAI build today?"
                    rows={2}
                    spellCheck="false"
                    disabled={blocked}
                    aria-describedby={hintId}
                    aria-invalid={Boolean(validation)}
                />

                <div className="composer-actions">
                    <div className="composer-tools">
                        {voiceControls}
                    </div>

                    {running ? (
                        <Tooltip label="Stop this run" side="top">
                            <button
                                type="button"
                                className="submit-button submit-button-stop"
                                onClick={onCancel}
                                aria-label="Stop this run"
                            >
                                <Square size={15} />
                            </button>
                        </Tooltip>
                    ) : (
                        <Tooltip
                            label={
                                blocked
                                    ? disabledReason
                                    : value.trim()
                                        ? "Submit task (Enter)"
                                        : "Enter a task to submit"
                            }
                            side="top"
                        >
                            <button
                                type="button"
                                className="submit-button"
                                onClick={handleSubmit}
                                disabled={!canSubmit}
                                aria-label="Submit task to LoqAI"
                            >
                                <SendHorizontal size={16} />
                            </button>
                        </Tooltip>
                    )}
                </div>
            </div>

            <p className="composer-hint" id={hintId}>
                {validation ? (
                    <span className="composer-error" role="alert">
                        {validation}
                    </span>
                ) : blocked ? (
                    disabledReason
                ) : (
                    <>
                        <kbd>Enter</kbd> to submit ·{" "}
                        <kbd>Shift</kbd>+<kbd>Enter</kbd> for a new line
                        {" · "}
                        <Mic size={11} aria-hidden="true" /> voice input is
                        optional
                    </>
                )}
            </p>

            {!running && !blocked && (
                <div className="quick-prompts">
                    <p className="quick-prompts-label">Quick start</p>

                    <ul>
                        {QUICK_PROMPTS.map((item) => (
                            <li key={item.id}>
                                <button
                                    type="button"
                                    className="quick-chip"
                                    onClick={() =>
                                        onSubmit(item.prompt)
                                    }
                                >
                                    {item.label}
                                </button>
                            </li>
                        ))}
                    </ul>
                </div>
            )}
        </section>
    );
}

export { QUICK_PROMPTS };
