import ProgressBar from "./ProgressBar";

export default function AgentStatus({ agent }) {

    const color =
        agent.status === "Running"
            ? "#10a37f"
            : agent.status === "Completed"
            ? "#3b82f6"
            : agent.status === "Failed"
            ? "#ef4444"
            : "#888";

    return (

        <div className="agent-card">

            <div className="agent-header">

                <span>{agent.icon}</span>

                <strong>{agent.name}</strong>

            </div>

            <small
                style={{ color }}
            >

                {agent.status}

            </small>

            <ProgressBar progress={agent.progress}/>

        </div>

    );

}