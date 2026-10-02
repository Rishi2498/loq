import { memo, useMemo, useState } from "react";

const AGENTS = [
    "Planner",
    "Workspace",
    "Coder",
    "Validator",
    "Tester",
    "Executor",
    "Reviewer",
    "Fixer",
];

function deriveAgents(events) {
    const latest = {};

    for (const event of events || []) {
        if (!event || !event.agent) {
            continue;
        }

        latest[event.agent] = event.event || "";
    }

    return AGENTS.map(name => {
        const last = latest[name] || "";

        let status = "WAITING";

        if (last === "success") {
            status = "COMPLETE";
        } else if (last === "error") {
            status = "FAILED";
        } else if (last === "running") {
            status = "RUNNING";
        }

        return { name, status };
    });
}

function ExecutionPanel({ events = [] }) {
    const [open, setOpen] = useState(true);

    const agents = useMemo(
        () => deriveAgents(events),
        [events]
    );

    const done = useMemo(
        () => agents.filter(a => a.status === "COMPLETE").length,
        [agents]
    );

    const retries = useMemo(
        () => (events || []).filter(e => e && e.event === "error").length,
        [events]
    );

    const running = useMemo(
        () => agents.find(a => a.status === "RUNNING") || null,
        [agents]
    );

    return (

        <div className="card execution-panel">

            <button
                className="drawer-toggle"
                onClick={() => setOpen(prev => !prev)}
                aria-expanded={open}
            >

                {open ? "▾" : "▸"} Live Execution · {done}/{agents.length}

            </button>

            {open && (

                <>

                    {running && (
                        <p className="exec-running">
                            {running.name} running…
                        </p>
                    )}

                    <ul className="agent-compact-list">

                        {agents.map(agent => (

                            <li
                                key={agent.name}
                                className={`agent-compact agent-${agent.status.toLowerCase()}`}
                            >

                                <span
                                    className="agent-dot"
                                    aria-hidden="true"
                                />

                                <span className="agent-compact-name">
                                    {agent.name}
                                </span>

                                <span className="agent-compact-status">
                                    {agent.status}
                                </span>

                            </li>

                        ))}

                    </ul>

                    <p className="exec-meta">
                        Retries: {retries}
                    </p>

                </>

            )}

        </div>

    );
}

export default memo(ExecutionPanel);
