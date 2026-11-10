import { useCallback, useEffect, useState } from "react";
import { Plus, Trash2, CheckCircle2 } from "lucide-react";
import {
    createTask,
    deleteTask,
    listTasks,
    updateTask,
} from "../services/assistant";

const STATUSES = ["pending", "in_progress", "done", "cancelled"];

export default function TaskList() {
    const [tasks, setTasks] = useState([]);
    const [draft, setDraft] = useState("");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const [filter, setFilter] = useState("all");

    const load = useCallback(async () => {
        setLoading(true);
        try {
            const data = await listTasks(filter === "all" ? undefined : filter);
            setTasks(data);
        } catch (err) {
            setError(err.message || "Failed to load tasks");
        } finally {
            setLoading(false);
        }
    }, [filter]);

    useEffect(() => {
        load();
    }, [load]);

    const handleCreate = useCallback(
        async (event) => {
            event.preventDefault();
            const title = draft.trim();
            if (!title || loading) return;
            setLoading(true);
            try {
                const task = await createTask({
                    title,
                    description: "",
                    status: "pending",
                });
                setTasks((prev) => [task, ...prev]);
                setDraft("");
            } catch (err) {
                setError(err.message || "Failed to create task");
            } finally {
                setLoading(false);
            }
        },
        [draft, loading]
    );

    const handleToggle = useCallback(async (task) => {
        const next = task.status === "done" ? "pending" : "done";
        try {
            const updated = await updateTask(task.id, { status: next });
            setTasks((prev) =>
                prev.map((t) => (t.id === task.id ? updated : t))
            );
        } catch (err) {
            setError(err.message || "Failed to update task");
        }
    }, []);

    const handleDelete = useCallback(async (id) => {
        try {
            await deleteTask(id);
            setTasks((prev) => prev.filter((t) => t.id !== id));
        } catch (err) {
            setError(err.message || "Failed to delete task");
        }
    }, []);

    const visible = tasks.filter(
        (t) => filter === "all" || t.status === filter
    );

    return (
        <section className="assistant-task-list">
            <div className="assistant-task-header">
                <h3 className="assistant-task-title">Tasks</h3>
                <div className="status-filter">
                    {STATUSES.map((s) => (
                        <button
                            key={s}
                            type="button"
                            className={`filter-btn ${
                                filter === s ? "filter-btn--active" : ""
                            }`}
                            onClick={() => setFilter(s)}
                        >
                            {s}
                        </button>
                    ))}
                </div>
            </div>

            {error && (
                <div className="notice notice--error" role="alert">{error}</div>
            )}

            {loading && <div className="assistant-loading">Loading…</div>}

            <form className="task-composer" onSubmit={handleCreate}>
                <input
                    type="text"
                    className="composer-input"
                    placeholder="New task…"
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    disabled={loading}
                />
                <button type="submit" className="composer-send" disabled={loading || !draft.trim()}>
                    <Plus size={16} aria-hidden="true" />
                </button>
            </form>

            <ul className="task-list">
                {visible.length === 0 && !loading && (
                    <li className="task-empty">No tasks yet.</li>
                )}
                {visible.map((task) => (
                    <li key={task.id} className="task-item">
                        <button
                            type="button"
                            className="task-checkbox"
                            aria-pressed={task.status === "done"}
                            onClick={() => handleToggle(task)}
                        >
                            {task.status === "done" && (
                                <CheckCircle2 size={18} aria-hidden="true" />
                            )}
                        </button>
                        <div className="task-content">
                            <div
                                className={`task-title ${
                                    task.status === "done"
                                        ? "task-title--done"
                                        : ""
                                }`}
                            >
                                {task.title}
                            </div>
                            {task.description && (
                                <div className="task-description">
                                    {task.description}
                                </div>
                            )}
                        </div>
                        <button
                            type="button"
                            className="task-delete"
                            onClick={() => handleDelete(task.id)}
                            title="Delete task"
                        >
                            <Trash2 size={16} aria-hidden="true" />
                        </button>
                    </li>
                ))}
            </ul>
        </section>
    );
}

