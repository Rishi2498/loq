import { useEffect, useRef } from "react";
import ChatMessage from "./ChatMessage";
import TypingIndicator from "./TypingIndicator";
import "./Message.css";

export default function ChatWindow({
    messages,
    loading
}) {

    const bottomRef = useRef(null);

    useEffect(() => {

        bottomRef.current?.scrollIntoView({
            behavior: "smooth"
        });

    }, [messages, loading]);

    return (

        <div className="chat-window">

            {messages.length === 0 && (

                <div className="empty-chat">

                    <h1>🤖 LoqAI</h1>

                    <p>

                        Ask me anything...

                    </p>

                </div>

            )}

            {messages.map((message, index) => (

                <ChatMessage
                    key={index}
                    message={message}
                />

            ))}

            {loading && <TypingIndicator />}

            <div ref={bottomRef}></div>

        </div>

    );

}