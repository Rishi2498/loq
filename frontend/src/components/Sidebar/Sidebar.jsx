import {
    Activity,
    Bot,
    Brain,
    FolderKanban,
    Plus,
    Settings,
} from "lucide-react";

const UPCOMING = [
    { icon: FolderKanban, label: "Projects" },
    { icon: Activity, label: "Activity" },
    { icon: Brain, label: "Memory" },
    { icon: Settings, label: "Settings" },
];

export default function Sidebar({ onNewTask }) {

    return (

        <div className="sidebar jarvis-sidebar">

            <div className="sidebar-top">

                <h2 className="logo jarvis-logo">

                    <Bot size={22} /> Jarvis

                </h2>

                <button
                    className="new-chat-btn"
                    onClick={onNewTask}
                    aria-label="Start a new task"
                    title="Start a new task"
                >

                    <Plus size={16} /> New Task

                </button>

            </div>

            <div className="sidebar-section">

                <p className="section-title">
                    Navigate
                </p>

                {UPCOMING.map(item => {
                    const Icon = item.icon;

                    return (

                        <div
                            key={item.label}
                            className="chat-item nav-soon"
                            title={`${item.label} — coming soon`}
                            aria-disabled="true"
                        >

                            <Icon size={16} /> {item.label}

                            <span className="soon-tag">soon</span>

                        </div>

                    );
                })}

            </div>

        </div>

    );

}
