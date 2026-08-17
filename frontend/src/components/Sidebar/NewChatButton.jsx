export default function NewChatButton() {

    const createChat = () => {

        alert("Create New Chat");

    };

    return (

        <button
            className="new-chat-btn"
            onClick={createChat}
        >

            + New Chat

        </button>

    );

}