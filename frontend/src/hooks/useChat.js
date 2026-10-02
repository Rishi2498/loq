import { useEffect, useRef, useState } from "react";
import useVoice from "./useVoice";
import { BACKEND_URL } from "../services/api";
import {
    JARVIS_COMPLETE,
    JARVIS_ERROR,
    JARVIS_EXECUTING,
    JARVIS_IDLE,
    JARVIS_SPEAKING,
    JARVIS_THINKING,
    useVoiceContext,
} from "../context/VoiceContext";

// Cap stored workflow events so long autonomous runs cannot grow
// React state without bound.
const MAX_EVENTS = 100;

export default function useChat() {
    const [messages, setMessages] = useState([]);
    const [loading, setLoading] = useState(false);
    const [events, setEvents] = useState([]);
    const [requestError, setRequestError] = useState(null);

    const { speak, stop: stopAudio } = useVoice();
    const { setStatus } = useVoiceContext();

    const controllerRef = useRef(null);
    const cancelledRef = useRef(false);

    function pushEvent(entry) {
        setEvents(prev => [...prev.slice(-MAX_EVENTS + 1), entry]);
    }

    // ---------------------------------------------------------
    // Cancel a running command (AbortController + audio stop)
    // ---------------------------------------------------------

    function cancel() {
        cancelledRef.current = true;

        if (controllerRef.current) {
            controllerRef.current.abort();
            controllerRef.current = null;
        }

        stopAudio();
        setLoading(false);
        setStatus(JARVIS_IDLE);

        setMessages(prev => {
            const updated = [...prev];

            if (
                updated.length &&
                updated[updated.length - 1].streaming
            ) {
                updated[updated.length - 1] = {
                    ...updated[updated.length - 1],
                    content:
                        `${updated[updated.length - 1].content}\n\n⏹ Cancelled.`.trim(),
                    streaming: false,
                };
            }

            return updated;
        });
    }

    function clear() {
        cancel();
        cancelledRef.current = false;
        setMessages([]);
        setEvents([]);
        setRequestError(null);
        setStatus(JARVIS_IDLE);
    }

    // Stop audio if the chat unmounts mid-speech.
    useEffect(() => {
        return () => {
            stopAudio();
        };
    }, [stopAudio]);

    // ---------------------------------------------------------
    // Format workflow event
    // ---------------------------------------------------------

    function formatEvent(event) {
        const agent = event.agent;
        const message = event.message || "";

        switch (agent) {
            case "Planner":
                return `## 🧠 Planner\n${message}`;

            case "Coder":
                return `## 💻 Coder\n${message}`;

            case "Tester":
                return `## 🧪 Tester\n${message}`;

            case "Reviewer":
                return `## 🔍 Reviewer\n${message}`;

            case "Fixer":
                return `## 🛠 Fixer\n${message}`;

            case "Executor":
                return `## ▶ Executor\n${message}`;

            case "DockerRepair":
                return `## 🐳 Docker Repair\n${message}`;

            case "Validator":
                return `## ✅ Validator\n${message}`;

            default:
                return message;
        }
    }

    // ---------------------------------------------------------
    // Event identity
    // ---------------------------------------------------------

    function getEventKey(event) {
        if (event.id) {
            return String(event.id);
        }

        return [
            event.agent || "",
            event.event || "",
            event.status || "",
            event.message || "",
        ].join("|");
    }

    // ---------------------------------------------------------
    // Send prompt
    // ---------------------------------------------------------

    async function send(prompt) {
        // A new command always restarts from a clean slate.
        if (controllerRef.current) {
            controllerRef.current.abort();
        }

        controllerRef.current = new AbortController();
        cancelledRef.current = false;

        setLoading(true);
        setRequestError(null);
        setStatus(JARVIS_THINKING);

        setMessages(prev => [
            ...prev,
            {
                role: "user",
                content: prompt,
            },
            {
                role: "assistant",
                content: "",
                streaming: true,
            },
        ]);

        try {
            const response = await fetch(
                `${BACKEND_URL}/api/generate-stream`,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({
                        prompt,
                    }),
                    signal: controllerRef.current.signal,
                }
            );

            if (!response.ok) {
                throw Object.assign(
                    new Error(`Backend returned HTTP ${response.status}`),
                    { httpStatus: response.status }
                );
            }

            if (!response.body) {
                throw new Error(
                    "Backend returned an empty stream."
                );
            }

            const reader = response.body.getReader();
            const decoder = new TextDecoder();

            let buffer = "";

            // -------------------------------------------------
            // Workflow display state
            // -------------------------------------------------

            let assistantText = "";
            let finalAnswer = "";

            // Prevent the same backend event from being
            // displayed multiple times.
            const processedEvents = new Set();

            // -------------------------------------------------
            // Update assistant bubble
            // -------------------------------------------------

            function updateAssistant(content, streaming = true) {
                setMessages(prev => {
                    const updated = [...prev];

                    if (!updated.length) {
                        return updated;
                    }

                    const lastIndex = updated.length - 1;

                    updated[lastIndex] = {
                        ...updated[lastIndex],
                        content,
                        streaming,
                    };

                    return updated;
                });
            }

            // -------------------------------------------------
            // Process one event
            // -------------------------------------------------

            function processEvent(event) {
                if (!event) {
                    return;
                }

                // Track every workflow event for the live
                // execution panel (capped, plain text excluded).
                if (event.agent || event.event) {
                    pushEvent({
                        agent: event.agent || null,
                        event: event.event || null,
                        status: event.status || null,
                        message: event.message || "",
                        project: event.project || null,
                    });

                    if (event.agent) {
                        setStatus(JARVIS_EXECUTING);
                    }
                }

                // ---------------------------------------------
                // Completed response
                // ---------------------------------------------

                if (
                    event.event === "completed" &&
                    event.data &&
                    event.data.message
                ) {
                    finalAnswer = event.data.message;
                    return;
                }

                // ---------------------------------------------
                // Ignore events without useful information
                // ---------------------------------------------

                if (!event.agent && !event.message) {
                    return;
                }

                const key = getEventKey(event);

                // ---------------------------------------------
                // Deduplicate
                // ---------------------------------------------

                if (processedEvents.has(key)) {
                    return;
                }

                processedEvents.add(key);

                // ---------------------------------------------
                // Don't show empty messages
                // ---------------------------------------------

                if (!event.message) {
                    return;
                }

                const formatted = formatEvent(event);

                if (!formatted.trim()) {
                    return;
                }

                assistantText += formatted + "\n\n";

                updateAssistant(
                    assistantText,
                    true
                );
            }

            // -------------------------------------------------
            // Stream loop
            // -------------------------------------------------

            while (true) {
                const { done, value } =
                    await reader.read();

                if (done) {
                    break;
                }

                buffer += decoder.decode(
                    value,
                    { stream: true }
                );

                const lines = buffer.split("\n");

                buffer = lines.pop() || "";

                for (const rawLine of lines) {
                    let line = rawLine.trim();

                    if (!line) {
                        continue;
                    }

                    // -----------------------------------------
                    // SSE
                    // -----------------------------------------

                    if (line.startsWith("data:")) {
                        line = line
                            .substring(5)
                            .trim();
                    }

                    if (!line) {
                        continue;
                    }

                    // -----------------------------------------
                    // JSON event
                    // -----------------------------------------

                    if (line.startsWith("{")) {
                        try {
                            const event =
                                JSON.parse(line);

                            processEvent(event);

                        } catch (error) {
                            console.error(
                                "Invalid JSON event:",
                                line,
                                error
                            );
                        }

                        continue;
                    }

                    // -----------------------------------------
                    // Plain text
                    //
                    // Keep this separate from workflow events.
                    // -----------------------------------------

                    assistantText +=
                        line + "\n\n";

                    updateAssistant(
                        assistantText,
                        true
                    );
                }
            }

            // -------------------------------------------------
            // Process remaining buffer
            // -------------------------------------------------

            const remaining = buffer.trim();

            if (remaining) {
                let line = remaining;

                if (line.startsWith("data:")) {
                    line = line
                        .substring(5)
                        .trim();
                }

                if (line.startsWith("{")) {
                    try {
                        processEvent(
                            JSON.parse(line)
                        );
                    } catch (error) {
                        console.error(
                            "Invalid final JSON:",
                            line,
                            error
                        );
                    }
                } else {
                    assistantText +=
                        line + "\n\n";
                }
            }

            // -------------------------------------------------
            // Final response
            // -------------------------------------------------

            const finalContent =
                finalAnswer.trim()
                    ? `${assistantText}${finalAnswer}`
                    : assistantText;

            if (!finalContent.trim()) {
                throw Object.assign(
                    new Error("Stream ended with no response from Jarvis."),
                    { disconnected: true }
                );
            }

            updateAssistant(
                finalContent.trim(),
                false
            );

            // -------------------------------------------------
            // Voice
            // -------------------------------------------------

            if (
                !cancelledRef.current &&
                finalAnswer.trim()
            ) {
                setStatus(JARVIS_SPEAKING);
                await speak(finalAnswer);
            }

            if (!cancelledRef.current) {
                setStatus(JARVIS_COMPLETE);
            }

            return {
                message:
                    finalAnswer ||
                    assistantText,
            };

        } catch (error) {
            // Cancellation is user intent, not a backend failure.
            if (
                error &&
                error.name === "AbortError"
            ) {
                return null;
            }

            console.error(
                "LoqAI stream error:",
                error
            );

            // Preserve the technical cause for View Details while
            // keeping the chat bubble human-friendly.
            let technical;

            if (error && error.httpStatus) {
                technical =
                    `Backend returned HTTP ${error.httpStatus}. ` +
                    `Is the LoqAI backend running on ${BACKEND_URL}?`;
            } else if (error && error.disconnected) {
                technical = "SSE stream disconnected with no response.";
            } else {
                technical =
                    `Backend unreachable at ${BACKEND_URL}. ` +
                    "Start the backend, then try again.";
            }

            setRequestError(technical);
            setStatus(JARVIS_ERROR);

            setMessages(prev => [
                ...prev,
                {
                    role: "assistant",
                    content:
                        "Sorry — I couldn't reach the LoqAI backend.",
                    streaming: false,
                },
            ]);

            return null;

        } finally {
            controllerRef.current = null;
            setLoading(false);
        }
    }

    return {
        messages,
        events,
        loading,
        requestError,
        send,
        cancel,
        clear,
    };
}
