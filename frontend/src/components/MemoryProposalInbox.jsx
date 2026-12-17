import { useCallback, useEffect, useState } from "react";
import { Check, Pencil, RefreshCw, X } from "lucide-react";
import {
    acceptMemoryProposal,
    listMemoryProposals,
    rejectMemoryProposal,
} from "../services/assistant";

const REFRESH_INTERVAL_MS = 30000;

function errorMessage(err, fallback) {
    return err?.response?.data?.detail || err?.message || fallback;
}

/**
 * Inbox of memory suggestions extracted from conversations.
 *
 * Suggestions are only ever saved when the user presses Accept (or
 * "Save & accept" after editing). Nothing is accepted automatically.
 */
export default function MemoryProposalInbox({ onAccepted }) {
    const [proposals, setProposals] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);
    const [busyId, setBusyId] = useState(null);
    const [editingId, setEditingId] = useState(null);
    const [draft, setDraft] = useState("");

    const load = useCallback(async () => {
        try {
            const data = await listMemoryProposals("pending");
            setProposals(data || []);
            setError(null);
        } catch (err) {
            setError(errorMessage(err, "Failed to load memory suggestions"));
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        load();
        const timer = setInterval(load, REFRESH_INTERVAL_MS);
        return () => clearInterval(timer);
    }, [load]);

    const resolve = useCallback(
        async (proposal, action, edits) => {
            if (busyId) return;
            setBusyId(proposal.id);
            setError(null);
            try {
                const result =
                    action === "accept"
                        ? await acceptMemoryProposal(proposal.id, edits)
                        : await rejectMemoryProposal(proposal.id);
                setProposals((prev) => prev.filter((p) => p.id !== proposal.id));
                if (editingId === proposal.id) setEditingId(null);
                if (action === "accept" && onAccepted) onAccepted(result?.memory);
            } catch (err) {
                setError(
                    errorMessage(
                        err,
                        action === "accept"
                            ? "Failed to save memory"
                            : "Failed to reject suggestion"
                    )
                );
                // 404/409 mean our list is out of date (resolved elsewhere).
                const code = err?.response?.status;
                if (code === 404 || code === 409) await load();
            } finally {
                setBusyId(null);
            }
        },
        [busyId, editingId, load, onAccepted]
    );

    const startEdit = (proposal) => {
        setEditingId(proposal.id);
        setDraft(proposal.content);
    };

    return (
        <section
            className="assistant-memory-list proposal-inbox"
            aria-label="Memory suggestions"
        >
            <div className="assistant-memory-header">
                <h3 className="assistant-memory-title">
                    Memory suggestions
                    {proposals.length > 0 && (
                        <span className="notification-count-badge proposal-count">
                            {proposals.length}
                        </span>
                    )}
                </h3>
                <button
                    type="button"
                    className="filter-btn"
                    onClick={load}
                    aria-label="Refresh memory suggestions"
                >
                    <RefreshCw size={14} aria-hidden="true" />
                </button>
            </div>

            <p className="proposal-note">
                Suggested from your conversations. Nothing is saved until you
                accept it.
            </p>

            {error && (
                <div className="notice notice--error" role="alert">
                    {error}
                </div>
            )}

            {loading && <div className="assistant-loading">Loading…</div>}

            <ul className="memory-list">
                {!loading && proposals.length === 0 && !error && (
                    <li className="memory-empty">
                        No memory suggestions waiting for review.
                    </li>
                )}
                {proposals.map((proposal) => {
                    const busy = busyId === proposal.id;
                    const editing = editingId === proposal.id;
                    return (
                        <li key={proposal.id} className="memory-item proposal-item">
                            <div className="memory-content">
                                <span className="proposal-category">
                                    {proposal.category.replace("_", " ")}
                                </span>
                                {editing ? (
                                    <textarea
                                        className="composer-input proposal-edit"
                                        aria-label="Edit suggestion"
                                        value={draft}
                                        onChange={(e) => setDraft(e.target.value)}
                                        rows={3}
                                        maxLength={10000}
                                    />
                                ) : (
                                    <p className="proposal-text">{proposal.content}</p>
                                )}
                                {proposal.reason && !editing && (
                                    <p className="proposal-reason">{proposal.reason}</p>
                                )}
                            </div>
                            <div className="proposal-actions">
                                {editing ? (
                                    <>
                                        <button
                                            type="button"
                                            className="composer-send"
                                            disabled={busy || !draft.trim()}
                                            onClick={() =>
                                                resolve(proposal, "accept", {
                                                    content: draft.trim(),
                                                })
                                            }
                                        >
                                            Save &amp; accept
                                        </button>
                                        <button
                                            type="button"
                                            className="filter-btn"
                                            disabled={busy}
                                            onClick={() => setEditingId(null)}
                                        >
                                            Cancel
                                        </button>
                                    </>
                                ) : (
                                    <>
                                        <button
                                            type="button"
                                            className="composer-send"
                                            disabled={busy}
                                            aria-label={`Accept suggestion: ${proposal.content}`}
                                            onClick={() => resolve(proposal, "accept", {})}
                                        >
                                            <Check size={14} aria-hidden="true" /> Accept
                                        </button>
                                        <button
                                            type="button"
                                            className="filter-btn"
                                            disabled={busy}
                                            aria-label={`Edit suggestion: ${proposal.content}`}
                                            onClick={() => startEdit(proposal)}
                                        >
                                            <Pencil size={14} aria-hidden="true" /> Edit
                                        </button>
                                        <button
                                            type="button"
                                            className="filter-btn"
                                            disabled={busy}
                                            aria-label={`Reject suggestion: ${proposal.content}`}
                                            onClick={() => resolve(proposal, "reject")}
                                        >
                                            <X size={14} aria-hidden="true" /> Reject
                                        </button>
                                    </>
                                )}
                            </div>
                        </li>
                    );
                })}
            </ul>
        </section>
    );
}
