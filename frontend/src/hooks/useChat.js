import { useState } from "react";
import useVoice from "./useVoice";

export default function useChat() {
    const [messages, setMessages] = useState([]);
    const [loading, setLoading] = useState(false);

    const { speak } = useVoice();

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
        setLoading(true);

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
                "http://127.0.0.1:8000/api/generate-stream",
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({
                        prompt,
                    }),
                }
            );

            if (!response.ok) {
                throw new Error(
                    `Backend returned ${response.status}`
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

            updateAssistant(
                finalContent.trim(),
                false
            );

            // -------------------------------------------------
            // Voice
            // -------------------------------------------------

            if (finalAnswer.trim()) {
                await speak(finalAnswer);
            }

            return {
                message:
                    finalAnswer ||
                    assistantText,
            };

        } catch (error) {
            console.error(
                "LoqAI stream error:",
                error
            );

            setMessages(prev => [
                ...prev,
                {
                    role: "assistant",
                    content:
                        "❌ Failed to connect to LoqAI backend.",
                    streaming: false,
                },
            ]);

            return null;

        } finally {
            setLoading(false);
        }
    }

    return {
        messages,
        loading,
        send,
    };
}