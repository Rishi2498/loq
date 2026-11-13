import { useCallback, useEffect, useMemo, useState } from "react";
import { Bell, CheckCircle2, Clock, Plus, XCircle } from "lucide-react";
import {
    cancelReminder,
    completeReminder,
    createReminder,
    listReminders,
    snoozeReminder,
} from "../services/assistant";

function toLocalInputValue(date = new Date()) {
    const pad = (n) => String(n).padStart(2, "0");
    const d = new Date(date);
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function isOverdue(reminder) {
    return (reminder.status === "scheduled" || reminder.status === "due") &&
        new Date(reminder.due_at) < new Date();
}

function formatDue(reminder) {
    const d = new Date(reminder.due_at);
    return `${d.toLocaleString()} (${reminder.timezone || "local"})`;
}

function groupReminders(reminders) {
    const upcoming = [];
    const overdue = [];
    const completed = [];
    const other = [];
    for (const r of reminders) {
        if (r.status === "completed") completed.push(r);
        else if (isOverdue(r)) overdue.push(r);
        else if (r.status === "scheduled" || r.status === "snoozed" || r.status === "due") upcoming.push(r);
        else other.push(r);
    }
    return { upcoming, overdue, completed, other };
}

export default function ReminderList() {
    const [reminders, setReminders] = useState([]);
    const [title, setTitle] = useState("");
    const [dueAt, setDueAt] = useState(() => toLocalInputValue(Date.now() + 60 * 60 * 1000));
    const [loading, setLoading] = useState(false);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState(null);

    const load = useCallback(async () => {
        setLoading(true);
        setError(null);
        try {
            setReminders(await listReminders());
        } catch (err) {
            setError(err.response?.data?.detail || err.message || "Failed to load reminders");
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { load(); }, [load]);

    const handleCreate = useCallback(async (event) => {
        event.preventDefault();
        if (!title.trim() || !dueAt || saving) return;
        setSaving(true);
        setError(null);
        try {
            const local = new Date(dueAt);
            if (Number.isNaN(local.getTime())) throw new Error("Invalid due time");
            const created = await createReminder({ title: title.trim(), due_at: local.toISOString() });
            setReminders((prev) => [...prev, created]);
            setTitle("");
            setDueAt(toLocalInputValue(Date.now() + 60 * 60 * 1000));
        } catch (err) {
            setError(err.response?.data?.detail || err.message || "Failed to create reminder");
        } finally {
            setSaving(false);
        }
    }, [title, dueAt, saving]);

    const mutate = useCallback(async (fn, id) => {
        setError(null);
        try {
            const updated = await fn(id);
            setReminders((prev) => prev.map((r) => (r.id === id ? updated : r)));
        } catch (err) {
            setError(err.response?.data?.detail || err.message || "Reminder action failed");
        }
    }, []);

    const handleSnooze = useCallback((id) => {
        const minutes = Number(window.prompt("Snooze for how many minutes?", "30"));
        if (!Number.isFinite(minutes) || minutes < 1) return;
        mutate((rid) => snoozeReminder(rid, Math.round(minutes)), id);
    }, [mutate]);

    const groups = useMemo(() => groupReminders(reminders), [reminders]);

    const renderItem = (r) => {
        const actionable = !["completed", "cancelled", "failed"].includes(r.status);
        return (
            <li key={r.id} className={`reminder-item reminder-item--${r.status}`}>
                <div className="reminder-content">
                    <div className="reminder-title">{r.title}</div>
                    <div className="reminder-meta">
                        <Clock size={12} aria-hidden="true" />
                        <span>{formatDue(r)}</span>
                        <span className={`reminder-status reminder-status--${r.status}`}>{r.status}</span>
                    </div>
                </div>
                {actionable && (
                    <div className="reminder-actions">
                        <button type="button" className="task-action-btn" title="Complete" onClick={() => mutate(completeReminder, r.id)}>
                            <CheckCircle2 size={15} aria-hidden="true" />
                        </button>
                        <button type="button" className="task-action-btn" title="Snooze" onClick={() => handleSnooze(r.id)}>
                            <Bell size={15} aria-hidden="true" />
                        </button>
                        <button type="button" className="task-action-btn task-action-btn--danger" title="Cancel" onClick={() => mutate(cancelReminder, r.id)}>
                            <XCircle size={15} aria-hidden="true" />
                        </button>
                    </div>
                )}
            </li>
        );
    };

    const Section = ({ title: label, items, empty }) => (
        <div className="reminder-section">
            <h4 className="reminder-section-title">{label} <span className="reminder-count">{items.length}</span></h4>
            {items.length === 0 ? <p className="task-empty">{empty}</p> : <ul className="task-list">{items.map(renderItem)}</ul>}
        </div>
    );

    return (
        <section className="assistant-reminder-list">
            <div className="assistant-task-header">
                <h3 className="assistant-task-title">Reminders</h3>
                <button type="button" className="btn btn--ghost btn--xs" onClick={load} disabled={loading}>Refresh</button>
            </div>

            {error && <div className="notice notice--error" role="alert">{error}</div>}
            {loading && reminders.length === 0 && <div className="assistant-loading">Loading…</div>}

            <form className="reminder-composer" onSubmit={handleCreate}>
                <input
                    type="text"
                    className="composer-input"
                    placeholder="Reminder title…"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    disabled={saving}
                />
                <div className="reminder-composer-row">
                    <input
                        type="datetime-local"
                        className="composer-input"
                        value={dueAt}
                        onChange={(e) => setDueAt(e.target.value)}
                        disabled={saving}
                        aria-label="Due time"
                    />
                    <button type="submit" className="composer-send" disabled={saving || !title.trim() || !dueAt} title="Create reminder">
                        <Plus size={16} aria-hidden="true" />
                    </button>
                </div>
            </form>

            <Section title="Overdue" items={groups.overdue} empty="No overdue reminders." />
            <Section title="Upcoming" items={groups.upcoming} empty="No upcoming reminders." />
            <Section title="Completed" items={groups.completed} empty="No completed reminders." />
            {groups.other.length > 0 && <Section title="Other" items={groups.other} empty="None." />}
        </section>
    );
}
