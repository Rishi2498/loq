import { Bot, User } from "lucide-react";
import "./Message.css";

export default function ChatMessage({ message }) {

    const isUser = message.role === "user";
    function renderContent(content){

    if(typeof content==="string")
        return content;

    return JSON.stringify(content,null,2);

}
    return (

        <div
            className={
                isUser
                    ? "message-row user"
                    : "message-row assistant"
            }
        >

            <div
                className="avatar"
                aria-hidden="true"
            >

                {isUser
                    ? <User size={18} />
                    : <Bot size={18} />}

            </div>

            <div className="message-bubble">

<pre className="whitespace-pre-wrap break-words">{renderContent(message.content)}</pre>

            </div>

        </div>

    );

}
