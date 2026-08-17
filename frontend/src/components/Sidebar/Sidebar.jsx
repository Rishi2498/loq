import "./Sidebar.css";
import NewChatButton from "./NewChatButton";

export default function Sidebar() {
  const chats = [
    "AI Resume Builder",
    "Voice Assistant",
    "LoqAI Architecture",
    "Portfolio Website",
    "Chatbot Project"
  ];

  return (
    <div className="sidebar">

      <div className="sidebar-top">

        <h2 className="logo">
          🤖 LoqAI
        </h2>

        <NewChatButton />

      </div>

      <div className="sidebar-section">

        <p className="section-title">
          Recent Chats
        </p>

        {chats.map((chat, index) => (
          <div
            key={index}
            className="chat-item"
          >
            💬 {chat}
          </div>
        ))}

      </div>

      <div className="sidebar-section">

        <p className="section-title">
          Workspace
        </p>

        <div className="chat-item">
          📂 Current Project
        </div>

        <div className="chat-item">
          📑 Planner
        </div>

        <div className="chat-item">
          💻 Code
        </div>

        <div className="chat-item">
          🧪 Executor
        </div>

        <div className="chat-item">
          ✅ Reviewer
        </div>

      </div>

      <div className="sidebar-bottom">

        <div className="voice-status">

          🎤 Voice Ready

        </div>

        <div className="settings">

          ⚙ Settings

        </div>

      </div>

    </div>
  );
}