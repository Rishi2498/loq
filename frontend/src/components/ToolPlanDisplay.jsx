import { useCallback, useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import {
    planTools,
    executePlan,
    listPendingApprovals,
    approveToolExecution,
    rejectToolExecution,
} from "../services/assistant";

export default function ToolPlanDisplay({ sessionId }) {
    const [plan, setPlan] = useState(null);
    const [execution, setExecution] = useState(null);
    const [requiresApproval, setRequiresApproval] = useState(false);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const [inputText, setInputText] = useState("");

    const [approvals, setApprovals] = useState([]);

    const loadApprovals = useCallback(async () => {
        try {
            const data = await listPendingApprovals();
            setApprovals(data);
        } catch (err) {
            console.error("Failed to load approvals:", err);
        }
    }, []);

    useEffect(() => {
        loadApprovals();
    }, [loadApprovals]);

    const handlePlan = useCallback(async (event) => {
        event.preventDefault();
        const text = inputText.trim();
        if (!text || loading) return;
        setLoading(true);
        setError(null);
        setPlan(null);
        setExecution(null);
        setMessage("");
        try {
            const data = await planTools(text, sessionId);
            setPlan(data.plan);
            setMessage(data.message);
            setRequiresApproval(!!data.requires_approval);
            if (data.execution) {
                setExecution(data.execution);
            }
            setPendingApprovals(data.pending_approvals || []);
            await loadApprovals();
        } catch (err) {
            setError(err.message || "Planning failed");
        } finally {
            setLoading(false);
        }
    }, [inputText, sessionId, loading, loadApprovals]);

    const handleExecute = useCallback(async (event) => {
        event.preventDefault();
        const text = inputText.trim();
        if (!text || loading) return;
        setLoading(true);
        setError(null);
        setPlan(null);
        setExecution(null);
        setMessage("");
        try {
            const data = await executePlan(text, sessionId);
            setPlan(data.plan);
            setExecution(data.execution);
            setMessage(data.message);
            setRequiresApproval(!!data.requires_approval);
            setPendingApprovals(data.pending_approvals || []);
            await loadApprovals();
        } catch (err) {
            setError(err.message || "Execution failed");
        } finally {
            setLoading(false);
        }
    }, [inputText, sessionId, loading, loadApprovals]);

    const handleApprove = useCallback(async (id) => {
        try {
            await approveToolExecution(id);
            await loadApprovals();
        } catch (err) {
            setError(err.message || "Approval failed");
        }
    }, [loadApprovals]);

    const handleReject = useCallback(async (id) => {
        try {
            await rejectToolExecution(id);
            await loadApprovals();
        } catch (err) {
            setError(err.message || "Rejection failed");
        }
    }, [loadApprovals]);

    return (
        <section className="assistant-tool-plan">
            <div className="assistant-tool-plan-header">
                <h3 className="assistant-tool-plan-title">Tool Orchestration</h3>
            </div>

            {error && (
                <div className="notice notice--error" role="alert">{error}</div>
            )}

            {/* Pending approvals */}
            {approvals.length > 0 && (
                <div className="approval-section">
                    <h4 className="approval-title">Pending Approvals</h4>
                    {approvals.map((a) => (
                        <div
                            key={a.id}
                            className="approval-item"
                        >
                            <div className="approval-info">
                                <div className="approval-tool">{a.tool_name}</div>
                                <div className="approval-inputs">{a.inputs}</div>
                                {a.expired && (
                                    <span className="approval-expired">Expired</span>
                                )}
                            </div>
                            <div className="approval-actions">
                                {!a.expired && (
                                    <>
                                        <button
                                            type="button"
                                            className="approval-btn approval-btn--approve"
                                            onClick={() => handleApprove(a.id)}
                                        >
                                            Approve
                                        </button>
                                        <button
                                            type="button"
                                            className="approval-btn approval-btn--reject"
                                            onClick={() => handleReject(a.id)}
                                        >
                                            Reject
                                        </button>
                                    </>
                                )}
                            </div>
                        </div>
                    ))}
                </div>
            )}

            {/* Plan input */}
            <form className="plan-composer" onSubmit={handlePlan}>
                <input
                    type="text"
                    className="composer-input"
                    placeholder="Ask LOQ to do something with tools…"
                    value={inputText}
                    onChange={(e) => setInputText(e.target.value)}
                    disabled={loading}
                />
                <button
                    type="submit"
                    className="composer-send"
                    disabled={loading || !inputText.trim()}
                >
                    Plan
                </button>
            </form>

            {/* Plan display */}
            {plan && (
                <div className="plan-display">
                    <h4 className="plan-title">Plan</h4>
                    <div className="plan-intent">{plan.intent}</div>
                    <div className="plan-explanation">{plan.explanation}</div>
                    <ul className="plan-steps">
                        {plan.steps.map((step) => (
                            <li key={step.step} className="plan-step">
                                <span className="plan-step-number">{step.step}</span>
                                <div className="plan-step-content">
                                    <div className="plan-step-tool">{step.tool}</div>
                                    <div className="plan-step-desc">{step.description}</div>
                                    {step.requires_approval && (
                                        <span className="plan-step-approval">Requires approval</span>
                                    )}
                                </div>
                            </li>
                        ))}
                    </ul>
                </div>
            )}

            {/* Execution display */}
            {execution && (
                <div className="execution-display">
                    <h4 className="execution-title">Execution Results</h4>
                    <div className="execution-summary">{execution.summary}</div>
                    <ul className="execution-steps">
                        {execution.step_results.map((sr) => (
                            <li
                                key={sr.step}
                                className={`execution-step ${sr.ok ? "execution-step--ok" : "execution-step--failed"}`}
                            >
                                <div className="execution-step-info">
                                    <span className="execution-step-number">{sr.step}</span>
                                    <span className="execution-step-tool">{sr.tool}</span>
                                    <span className={sr.ok ? "execution-step-status--ok" : "execution-step-status--failed"}>
                                        {sr.ok ? "OK" : "FAILED"}
                                    </span>
                                </div>
                                {sr.error && (
                                    <div className="execution-step-error">{sr.error}</div>
                                )}
                                {sr.approval_required && sr.approval_status === "pending" && (
                                    <span className="execution-step-approval">Pending approval</span>
                                )}
                            </li>
                        ))}
                    </ul>
                    {execution.execution_ids && execution.execution_ids.length > 0 && (
                        <div className="execution-ids">
                            Execution IDs: {execution.execution_ids.join(", ")}
                        </div>
                    )}
                </div>
            )}

            {/* Quick execute button when plan is ready but not executed */}
            {plan && !execution && !plan.clarification_needed && (
                <div className="quick-execute">
                    <button
                        type="button"
                        className="composer-send"
                        onClick={handleExecute}
                        disabled={loading || requiresApproval}
                    >
                        {requiresApproval ? "Approve & Execute" : "Execute Read-Only Steps"}
                    </button>
                </div>
            )}
        </section>
    );
}
