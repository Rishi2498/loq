import { useCallback, useEffect, useRef, useState } from "react";
import {
    Send,
    MessageCircle,
    Loader2,
    Mic,
    Square,
    X,
    Volume2,
    VolumeX,
    Play,
    AlertCircle,
} from "lucide-react";
import { chat } from "../services/assistant";
import useVoiceRecorder from "../hooks/useVoiceRecorder";
import useVoiceResponses from "../hooks/useVoiceResponses";

function VoiceControl({ message, voice }) {
    const item = voice.items[message.id] || { status: "idle" };
    const text = message.content;

    if (item.status === "loading") {
        return (
            <button
                type="button"
                className="message-voice-control"
                disabled
                aria-label="Generating speech"
                title="Generating speech…"
            >
                <Loader2 size={14} className="animate-spin" aria-hidden="true" />
            </button>
        );
    }

    if (item.status === "playing") {
        return (
            <button
                type="button"
                className="message-voice-control message-voice-control--playing"
                onClick={voice.stop}
                aria-label="Stop playback"
                title="Stop playback"
            >
                <Square size={14} aria-hidden="true" />
            </button>
        );
    }

    return (
        <button
            type="button"
            className="message-voice-control"
            onClick={() =>
                item.status === "error"
                    ? voice.retry(message.id, text)
                    : voice.play(message.id, text)
            }
            aria-label={
                item.status === "error"
                    ? "Retry speech playback"
                    : "Play this response as speech"
            }
            title={item.error || "Play this response as speech"}
        >
            {item.status === "error" ? (
                <AlertCircle size={14} aria-hidden="true" />
            ) : (
                <Play size={14} aria-hidden="true" />
            )}
        </button>
    );
}

export default function AssistantChat({ sessionId }) {
    const [input, setInput] = useState("");
    const [messages, setMessages] = useState([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const scrollRef = useRef(null);

    const voiceRecorder = useVoiceRecorder({
        onTranscript: (text) => setInput(text),
    });
    const voice = useVoiceResponses();
    const voiceEnabledRef = useRef(voice.enabled);
    voiceEnabledRef.current = voice.enabled;

    useEffect(() => {
        if (scrollRef.current) {
            scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
        }
    }, [messages]);

    // New assistant replies: text first, spoken only when the user had
    // voice responses enabled at send time. Old messages are never
    // spoken, and enabling the toggle never speaks history.
    useEffect(() => {
        if (!voice.enabled || messages.length === 0) return;
        const last = messages[messages.length - 1];
        if (last.role !== "assistant" || !last.speakOnArrival) return;
        if (voice.items[last.id]) return; // already spoken or attempted
        voice.play(last.id, last.content);
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [messages, voice.enabled]);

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
                    // Only replies that arrive while spoken responses are
                    // enabled get synthesized automatically.
                    speakOnArrival: voiceEnabledRef.current,
                };
                setMessages((prev) => [...prev, assistantMessage]);
            } catch (err) {
                setError(
                    err.message ||
                        "Could not reach the assistant. Is the backend running?"
                );
            } finally {
                setLoading(false);
            }
        },
        [input, loading, sessionId]
    );

    const recording = voiceRecorder.state === "recording";
    const micBusy = ["requesting", "processing"].includes(voiceRecorder.state);
    const micLabel = micBusy
        ? voiceRecorder.state === "requesting"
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
                <button
                    type="button"
                    className={`assistant-voice-toggle ${voice.enabled ? "assistant-voice-toggle--on" : ""}`}
                    onClick={() => voice.setEnabled(!voice.enabled)}
                    aria-pressed={voice.enabled}
                    aria-label={
                        voice.enabled
                            ? "Disable spoken responses"
                            : "Enable spoken responses"
                    }
                    title={
                        voice.enabled
                            ? "Spoken responses are on — new replies will be spoken"
                            : "Spoken responses are off — click to hear new replies"
                    }
                >
                    {voice.enabled ? (
                        <Volume2 size={16} aria-hidden="true" />
                    ) : (
                        <VolumeX size={16} aria-hidden="true" />
                    )}
                </button>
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
                        {m.role === "assistant" && (
                            <VoiceControl message={m} voice={voice} />
                        )}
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

            {voiceRecorder.error && (
                <div className="notice notice--error assistant-voice-error" role="alert">
                    <span>{voiceRecorder.error}</span>
                    <button
                        type="button"
                        className="assistant-voice-retry"
                        onClick={voiceRecorder.clearError}
                    >
                        Dismiss
                    </button>
                </div>
            )}

            <form className="assistant-composer" onSubmit={handleSubmit}>
                {voiceRecorder.state === "processing" ? (
                    <span className="assistant-voice-status" aria-live="polite">
                        <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                        Transcribing…
                    </span>
                ) : recording ? (
                    <span className="assistant-voice-status assistant-voice-status--recording" aria-live="polite">
                        <span className="assistant-voice-dot" aria-hidden="true" />
                        Recording {voiceRecorder.elapsed}s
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
                {voiceRecorder.supported && (
                    <>
                        {recording && (
                            <button
                                type="button"
                                className="composer-cancel"
                                onClick={voiceRecorder.cancel}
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
                            onClick={() =>
                                recording
                                    ? voiceRecorder.stop()
                                    : voiceRecorder.start()
                            }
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
