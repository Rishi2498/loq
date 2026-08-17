import AgentStatus from "./AgentStatus";
import "./Agent.css";

export default function AgentPanel({ agents = [] }) {

    return (

        <div className="agent-panel">

            <h2>AI Agents</h2>

            {agents.map(agent => (

                <AgentStatus
                    key={agent.name}
                    agent={agent}
                />

            ))}

        </div>

    );

}