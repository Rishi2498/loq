import { useCallback, useEffect, useState } from "react";
import {
    approveAgentSubtask,
    cancelAgentPlan,
    createAgentPlan,
    executeAgentPlan,
    getAgentPlan,
    listAgentPlans,
} from "../../services/assistant";

function errorText(error, fallback) {
    return (
        error.response?.data?.detail ||
        error.message ||
        fallback
    );
}

export default function AgentPanel() {
    const [plans, setPlans] = useState([]);
    const [selected, setSelected] = useState(null);
    const [goal, setGoal] = useState("");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);

    const loadPlans = useCallback(async () => {
        try {
            setPlans(await listAgentPlans());
        } catch (err) {
            setError(errorText(err, "Failed to load agent plans"));
        }
    }, []);

    useEffect(() => {
        loadPlans();
    }, [loadPlans]);

    const run = useCallback(
        async (action) => {
            setLoading(true);
            setError(null);
            try {
                const plan = await action();
                if (plan?.id) {
                    setSelected(plan);
                } else {
                    setSelected(null);
                    setError(
                        plan?.status === "clarification_needed"
                            ? "The planner needs a more specific request."
                            : "No tools were needed for that request."
                    );
                }
                await loadPlans();
            } catch (err) {
                setError(errorText(err, "Agent request failed"));
            } finally {
                setLoading(false);
            }
        },
        [loadPlans]
    );

    const handleCreate = useCallback(
        (event) => {
            event.preventDefault();
            const text = goal.trim();
            if (!text || loading) return;
            setGoal("");
            run(() => createAgentPlan(text));
        },
        [goal, loading, run]
    );

    const terminal =
        selected?.status === "completed" ||
        selected?.status === "cancelled" ||
        selected?.status === "failed";

    return (
        <section className="assistant-tool-plan">
            <div className="assistant-tool-plan-header">
                <h3 className="assistant-tool-plan-title">Agent Plans</h3>
            </div>

            {error && (
                <div className="notice notice--error" role="alert">
                    {error}
                </div>
            )}

            <form className="plan-composer" onSubmit={handleCreate}>
                <input
                    type="text"
                    className="composer-input"
                    placeholder="Describe a multi-step task…"
                    value={goal}
                    onChange={(event) => setGoal(event.target.value)}
                    disabled={loading}
                />
                <button
                    type="submit"
                    className="composer-send"
                    disabled={loading || !goal.trim()}
                >
                    Plan
                </button>
            </form>

            {plans.length > 0 && (
                <ul className="plan-steps">
                    {plans.map((plan) => (
                        <li key={plan.id} className="plan-step">
                            <button
                                type="button"
                                className="agent-plan-link"
                                onClick={() =>
                                    run(() => getAgentPlan(plan.id))
                                }
                                disabled={loading}
                            >
                                <span className="plan-step-tool">
                                    {plan.goal}
                                </span>
                                <span className="plan-step-desc">
                                    {plan.status} · {plan.completed_subtasks}/
                                    {plan.subtask_count} steps
                                </span>
                            </button>
                        </li>
                    ))}
                </ul>
            )}

            {selected && (
                <div className="plan-display">
                    <h4 className="plan-title">{selected.goal}</h4>

                    <ul className="plan-steps">
                        {selected.subtasks.map((subtask) => (
                            <li key={subtask.id} className="plan-step">
                                <span className="plan-step-number">
                                    {subtask.step_order}
                                </span>
                                <div className="plan-step-content">
                                    <div className="plan-step-tool">
                                        {subtask.tool || "step"}
                                    </div>
                                    <div className="plan-step-desc">
                                        {subtask.description}
                                    </div>
                                    <span className="plan-step-approval">
                                        {subtask.status}
                                    </span>
                                    {subtask.error && (
                                        <div className="execution-step-error">
                                            {subtask.error}
                                        </div>
                                    )}
                                </div>
                                {subtask.status ===
                                    "waiting_for_approval" && (
                                    <button
                                        type="button"
                                        className="approval-btn approval-btn--approve"
                                        onClick={() =>
                                            run(() =>
                                                approveAgentSubtask(
                                                    selected.id,
                                                    subtask.id
                                                )
                                            )
                                        }
                                        disabled={loading}
                                    >
                                        Approve
                                    </button>
                                )}
                            </li>
                        ))}
                    </ul>

                    <div className="agent-plan-actions">
                        {!terminal && (
                            <button
                                type="button"
                                className="btn btn--primary"
                                onClick={() =>
                                    run(() =>
                                        executeAgentPlan(selected.id)
                                    )
                                }
                                disabled={loading}
                            >
                                Execute
                            </button>
                        )}
                        {!terminal && (
                            <button
                                type="button"
                                className="btn"
                                onClick={() =>
                                    run(() => cancelAgentPlan(selected.id))
                                }
                                disabled={loading}
                            >
                                Cancel
                            </button>
                        )}
                    </div>
                </div>
            )}
        </section>
    );
}
