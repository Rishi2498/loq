import { useCallback, useEffect, useState } from "react";
import { RefreshCw, CheckCircle2, X } from "lucide-react";
import {
    acceptProposal,
    listProposals,
    rejectProposal,
} from "../services/assistant";

export default function ProposalInbox() {
    const [proposals, setProposals] = useState([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const [deciding, setDeciding] = useState(new Set());

    const load = useCallback(async () => {
        setLoading(true);
        setError(null);
        try {
            const data = await listProposals("pending", 50);
            setProposals(data);
        } catch (err) {
            setError(err.message || "Failed to load proposals");
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        load();
    }, [load]);

    const handleAccept = useCallback(
        async (proposal) => {
            if (deciding.has(proposal.id)) return;
            setDeciding((prev) => new Set([...prev, proposal.id]));
            try {
                const memory = await acceptProposal(proposal.id);
                setProposals((prev) =>
                    prev.filter((p) => p.id !== proposal.id)
                );
                return memory;
            } catch (err) {
                setError(err.message || "Failed to accept proposal");
            } finally {
                setDeciding((prev) => {
                    const next = new Set(prev);
                    next.delete(proposal.id);
                    return next;
                });
            }
        },
        [deciding]
    );

    const handleReject = useCallback(
        async (proposal) => {
            if (deciding.has(proposal.id)) return;
            setDeciding((prev) => new Set([...prev, proposal.id]));
            try {
                await rejectProposal(proposal.id);
                setProposals((prev) =>
                    prev.filter((p) => p.id !== proposal.id)
                );
            } catch (err) {
                setError(err.message || "Failed to reject proposal");
            } finally {
                setDeciding((prev) => {
                    const next = new Set(prev);
                    next.delete(proposal.id);
                    return next;
                });
            }
        },
        [deciding]
    );

    return (
        <section className="assistant-proposal-inbox">
            <div className="assistant-memory-header">
                <h3 className="assistant-memory-title">Memory Proposals</h3>
                <button
                    type="button"
                    className="composer-send"
                    onClick={load}
                    disabled={loading}
                    title="Refresh"
                >
                    <RefreshCw size={14} aria-hidden="true" />
                </button>
            </div>

            {error && (
                <div className="notice notice--error" role="alert">{error}</div>
            )}

            {loading && <div className="assistant-loading">Loading…</div>}

            <ul className="proposal-list">
                {proposals.length === 0 && !loading && (
                    <li className="memory-empty">
                        No pending memory proposals.
                    </li>
                )}
                {proposals.map((proposal) => (
                    <li
                        key={proposal.id}
                        className="proposal-item"
                    >
                        <div className="proposal-content">
                            <span className="memory-badge">
                                {proposal.category.replace("_", " ")}
                            </span>
                            <div className="proposal-text">{proposal.content}</div>
                            {proposal.reason && (
                                <div className="proposal-reason">
                                    <span className="proposal-label">Why:</span>
                                    {proposal.reason}
                                </div>
                            )}
                            <div className="proposal-meta">
                                <span>imp {proposal.importance_score}/10</span>
                                <span>conf {proposal.confidence_score}/10</span>
                            </div>
                        </div>
                        <div className="proposal-actions">
                            <button
                                type="button"
                                className="proposal-accept-btn"
                                onClick={() => handleAccept(proposal)}
                                disabled={deciding.has(proposal.id) || loading}
                                title="Accept and save as memory"
                            >
                                {deciding.has(proposal.id) ? (
                                    <span className="btn-loading">Saving…</span>
                                ) : (
                                    <>
                                        <CheckCircle2 size={14} aria-hidden="true" />
                                        Accept
                                    </>
                                )}
                            </button>
                            <button
                                type="button"
                                className="proposal-reject-btn"
                                onClick={() => handleReject(proposal)}
                                disabled={deciding.has(proposal.id) || loading}
                                title="Reject proposal"
                            >
                                {deciding.has(proposal.id) ? (
                                    <span className="btn-loading">Rejecting…</span>
                                ) : (
                                    <>
                                        <X size={14} aria-hidden="true" />
                                        Reject
                                    </>
                                )}
                            </button>
                        </div>
                    </li>
                ))}
            </ul>
        </section>
    );
}
