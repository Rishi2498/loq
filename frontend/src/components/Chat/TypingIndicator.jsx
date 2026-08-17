import "./Message.css";

export default function TypingIndicator() {

    return (

        <div className="message-row assistant">

            <div className="avatar">

                🤖

            </div>

            <div className="typing">

                <span></span>

                <span></span>

                <span></span>

            </div>

        </div>

    );

}