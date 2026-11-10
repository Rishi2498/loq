import { useCallback, useState, useEffect } from "react";
import { Send, MessageCircle, Loader2 } from "lucide-react";
import { chat } from "../services/assistant";

export default function AssistantChat({ sessionId }) {
    const [input, setInput] = useState("");
    const [messages, setMessages] = useState([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const scrollRef = useRef(null);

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

            <form className="assistant-composer" onSubmit={handleSubmit}>
                <input
                    type="text"
                    className="composer-input"
                    placeholder="Ask your assistant…"
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    disabled={loading}
                />
                <button
                    type="submit"
                    className="composer-send"
                    disabled={loading || !input.trim()}
                >
                    <Send size={16} aria-hidden="true" />
                </button>
            </form>
        </section>
    );
}

