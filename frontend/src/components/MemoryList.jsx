import { useCallback, useEffect, useState } from "react";
import { Trash2, Edit3, RefreshCw } from "lucide-react";
import {
    createMemory,
    deleteMemory,
    listMemories,
    searchMemories,
    updateMemory,
} from "../services/assistant";

const CATEGORIES = [
    "profile",
    "preferences",
    "projects",
    "goals",
    "instructions",
    "important_fact",
];

export default function MemoryList({ refreshKey = 0 }) {
    const [memories, setMemories] = useState([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const [filterCategory, setFilterCategory] = useState("all");
    const [searchQuery, setSearchQuery] = useState("");
    const [editingId, setEditingId] = useState(null);
    const [editDraft, setEditDraft] = useState("");

    const load = useCallback(async () => {
        setLoading(true);
        try {
            let data;
            if (searchQuery.trim()) {
                data = await searchMemories(searchQuery, filterCategory === "all" ? undefined : filterCategory);
            } else {
                data = await listMemories(filterCategory === "all" ? undefined : filterCategory);
            }
            setMemories(data);
        } catch (err) {
            setError(err.message || "Failed to load memories");
        } finally {
            setLoading(false);
        }
    }, [searchQuery, filterCategory]);

    useEffect(() => {
        load();
    }, [load, refreshKey]);

    const handleCreate = useCallback(
        async (event) => {
            event.preventDefault();
            const title = editDraft.trim();
            if (!title || loading) return;
            setLoading(true);
            try {
                const memory = await createMemory({
                    category: filterCategory === "all" ? "important_fact" : filterCategory,
                    content: title,
                });
                setMemories((prev) => [memory, ...prev]);
                setEditDraft("");
            } catch (err) {
                setError(err.message || "Failed to create memory");
            } finally {
                setLoading(false);
            }
        },
        [editDraft, loading, filterCategory]
    );

    const handleUpdate = useCallback(async (id, content) => {
        try {
            const updated = await updateMemory(id, { content });
            setMemories((prev) =>
                prev.map((m) => (m.id === id ? updated : m))
            );
            setEditingId(null);
        } catch (err) {
            setError(err.message || "Failed to update memory");
        }
    }, []);

    const handleDelete = useCallback(async (id) => {
        if (!window.confirm("Delete this memory?")) return;
        try {
            await deleteMemory(id);
            setMemories((prev) => prev.filter((m) => m.id !== id));
            if (editingId === id) setEditingId(null);
        } catch (err) {
            setError(err.message || "Failed to delete memory");
        }
    }, [editingId]);

    const visible = memories.filter(
        (m) => filterCategory === "all" || m.category === filterCategory
    );

    return (
        <section className="assistant-memory-list">
            <div className="assistant-memory-header">
                <h3 className="assistant-memory-title">Memory</h3>
                <div className="memory-controls">
                    <button
                        type="button"
                        className="filter-btn"
                        onClick={() => setFilterCategory("all")}
                    >
                        All
                    </button>
                    {CATEGORIES.map((cat) => (
                        <button
                            key={cat}
                            type="button"
                            className={`filter-btn ${
                                filterCategory === cat ? "filter-btn--active" : ""
                            }`}
                            onClick={() => setFilterCategory(cat)}
                        >
                            {cat.replace("_", " ")}
                        </button>
                    ))}
                </div>
            </div>

            {error && (
                <div className="notice notice--error" role="alert">{error}</div>
            )}

            {loading && <div className="assistant-loading">Loading…</div>}

            <form className="memory-composer" onSubmit={handleCreate}>
                <input
                    type="text"
                    className="composer-input"
                    placeholder="Save a fact about yourself…"
                    value={editDraft}
                    onChange={(e) => setEditDraft(e.target.value)}
                    disabled={loading}
                />
                <button type="submit" className="composer-send" disabled={loading || !editDraft.trim()}>
                    Save
                </button>
            </form>

            <div className="memory-search">
                <input
                    type="text"
                    className="composer-input"
                    placeholder="Search memories…"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                />
                <button
                    type="button"
                    className="composer-send"
                    onClick={load}
                    disabled={loading}
                >
                    <RefreshCw size={14} aria-hidden="true" />
                </button>
            </div>

            <ul className="memory-list">
                {visible.length === 0 && !loading && (
                    <li className="memory-empty">No memories saved yet.</li>
                )}
                {visible.map((memory) => (
                    <li key={memory.id} className="memory-item">
                        {editingId === memory.id ? (
                            <div className="memory-edit">
                                <textarea
                                    className="composer-textarea"
                                    value={editDraft === "" ? memory.content : editDraft}
                                    onChange={(e) => setEditDraft(e.target.value)}
                                    defaultValue={memory.content}
                                />
                                <div className="memory-edit-actions">
                                    <button
                                        type="button"
                                        className="composer-send"
                                        onClick={() => {
                                            const content = editDraft.trim() || memory.content;
                                            setEditDraft("");
                                            handleUpdate(memory.id, content);
                                        }}
                                        disabled={loading}
                                    >
                                        Save
                                    </button>
                                    <button
                                        type="button"
                                        className="composer-send"
                                        onClick={() => {
                                            setEditingId(null);
                                            setEditDraft("");
                                        }}
                        disabled={loading}
                                    >
                                        Cancel
                                    </button>
                                </div>
                            </div>
                        ) : (
                            <div className="memory-content">
                                <span className="memory-badge">{memory.category.replace("_", " ")}</span>
                                <div className="memory-text">{memory.content}</div>
                                <div className="memory-meta">
                                    <span>imp {memory.importance_score}/10</span>
                                    <span>conf {memory.confidence_score}/10</span>
                                </div>
                                <div className="memory-actions">
                                    <button
                                        type="button"
                                        className="memory-edit-btn"
                                        onClick={() => {
                                            setEditingId(memory.id);
                                            setEditDraft(memory.content);
                                        }}
                                        title="Edit memory"
                                    >
                                        <Edit3 size={14} aria-hidden="true" />
                                    </button>
                                    <button
                                        type="button"
                                        className="memory-delete-btn"
                                        onClick={() => handleDelete(memory.id)}
                                        title="Delete memory"
                                    >
                                        <Trash2 size={14} aria-hidden="true" />
                                    </button>
                                </div>
                            </div>
                        )}
                    </li>
                ))}
            </ul>
        </section>
    );
}
