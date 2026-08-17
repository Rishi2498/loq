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

            <div className="avatar">

                {isUser ? "🧑" : "🤖"}

            </div>

            <div className="message-bubble">

                

<pre className="whitespace-pre-wrap break-words">{renderContent(message.content)}</pre>

            </div>

        </div>

    );

}