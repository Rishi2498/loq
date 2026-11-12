import { useCallback, useEffect, useRef, useState } from "react";
import { Send, MessageCircle, Loader2, Mic, Square, X } from "lucide-react";
import { chat } from "../services/assistant";
import useVoiceRecorder from "../hooks/useVoiceRecorder";

export default function AssistantChat({ sessionId }) {
    const [input, setInput] = useState("");
    const [messages, setMessages] = useState([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const scrollRef = useRef(null);

    const voice = useVoiceRecorder({ onTranscript: (text) => setInput(text) });

    useEffect(() => {
        if (scrollRef.current) {
            scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
        }
    }, [messages]);

    const handleSubmit = useCallback(
        async (event) => {
            event.preventDefault();
            const text = input.trim();
            if (!text || loading) return;

            const userMessage = { role: "user", content: text, id: Date.now() };
            setMessages((prev) => [...prev, userMessage]);
            setInput("");
            setLoading(true);
            setError(null);

            try {
                const reply = await chat(text, sessionId, "personal");
                const assistantMessage = {
                    role: "assistant",
                    content: reply.message,
                    id: Date.now() + 1,
                };
                setMessages((prev) => [...prev, assistantMessage]);
            } catch (err) {
                setError(
                    err.message ||
                        "Could not reach the assistant. Is the backend running?"
                );
                setLoading(false);
            }
        },
        [input, loading, sessionId]
    );

    const recording = voice.state === "recording";
    const micBusy = ["requesting", "processing"].includes(voice.state);
    const micLabel = micBusy
        ? voice.state === "requesting"
            ? "Waiting for microphone permission…"
            : "Transcribing your voice…"
        : recording
            ? "Stop recording"
            : "Start voice input — click, speak, then stop to edit the transcript";

    return (
        <section className="assistant-chat">
            <div className="assistant-chat-header">
                <MessageCircle size={18} aria-hidden="true" />
                <h3 className="assistant-chat-title">Personal Assistant</h3>
            </div>

            <div className="assistant-chat-messages" ref={scrollRef}>
                {error && (
                    <div className="notice notice--error" role="alert">
                        {error}
                    </div>
                )}
                {messages.length === 0 && (
                    <p className="assistant-chat-empty">
                        Hi! I'm your personal assistant. Ask me anything,
                        create tasks, or save notes.
                    </p>
                )}
                {messages.map((m) => (
                    <div
                        key={m.id}
                        className={`message ${m.role === "user" ? "message--user" : "message--assistant"}`}
                    >
                        <div className="message-bubble">{m.content}</div>
                    </div>
                ))}
                {loading && (
                    <div className="message message--assistant">
                        <div className="message-bubble">
                            <Loader2 size={18} aria-hidden="true" />
                            <span>Thinking…</span>
                        </div>
                    </div>
                )}
            </div>

            {voice.error && (
                <div className="notice notice--error assistant-voice-error" role="alert">
                    <span>{voice.error}</span>
                    <button
                        type="button"
                        className="assistant-voice-retry"
                        onClick={voice.clearError}
                    >
                        Dismiss
                    </button>
                </div>
            )}

            <form className="assistant-composer" onSubmit={handleSubmit}>
                {voice.state === "processing" ? (
                    <span className="assistant-voice-status" aria-live="polite">
                        <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                        Transcribing…
                    </span>
                ) : recording ? (
                    <span className="assistant-voice-status assistant-voice-status--recording" aria-live="polite">
                        <span className="assistant-voice-dot" aria-hidden="true" />
                        Recording {voice.elapsed}s
                    </span>
                ) : null}
                <input
                    type="text"
                    className="composer-input"
                    placeholder={
                        recording
                            ? "Recording… click the stop button when done"
                            : "Ask your assistant…"
                    }
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    disabled={loading}
                />
                {voice.supported && (
                    <>
                        {recording && (
                            <button
                                type="button"
                                className="composer-cancel"
                                onClick={voice.cancel}
                                aria-label="Cancel recording"
                                title="Cancel recording"
                            >
                                <X size={16} aria-hidden="true" />
                            </button>
                        )}
                        <button
                            type="button"
                            className="composer-mic"
                            disabled={micBusy || loading}
                            aria-label={micLabel}
                            title={micLabel}
                            onClick={() => (recording ? voice.stop() : voice.start())}
                        >
                            {micBusy ? (
                                <Loader2 size={16} className="animate-spin" aria-hidden="true" />
                            ) : recording ? (
                                <Square size={16} aria-hidden="true" />
                            ) : (
                                <Mic size={16} aria-hidden="true" />
                            )}
                        </button>
                    </>
                )}
                <button
                    type="submit"
                    className="composer-send"
                    aria-label="Send"
                    title="Send"
                    disabled={loading || !input.trim()}
                >
                    <Send size={16} aria-hidden="true" />
                </button>
            </form>
        </section>
    );
}
