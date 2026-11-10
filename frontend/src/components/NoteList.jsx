import { useCallback, useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import {
    createNote,
    deleteNote,
    listNotes,
} from "../services/assistant";

export default function NoteList() {
    const [notes, setNotes] = useState([]);
    const [titleDraft, setTitleDraft] = useState("");
    const [contentDraft, setContentDraft] = useState("");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);

    const load = useCallback(async () => {
        setLoading(true);
        try {
            const data = await listNotes();
            setNotes(data);
        } catch (err) {
            setError(err.message || "Failed to load notes");
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        load();
    }, [load]);

    const handleCreate = useCallback(
        async (event) => {
            event.preventDefault();
            const title = titleDraft.trim();
            if (!title || loading) return;
            setLoading(true);
            try {
                const note = await createNote({
                    title,
                    content: contentDraft,
                });
                setNotes((prev) => [note, ...prev]);
                setTitleDraft("");
                setContentDraft("");
            } catch (err) {
                setError(err.message || "Failed to create note");
            } finally {
                setLoading(false);
            }
        },
        [titleDraft, contentDraft, loading]
    );

    const handleDelete = useCallback(async (id) => {
        try {
            await deleteNote(id);
            setNotes((prev) => prev.filter((n) => n.id !== id));
        } catch (err) {
            setError(err.message || "Failed to delete note");
        }
    }, []);

    return (
        <section className="assistant-note-list">
            <div className="assistant-note-header">
                <h3 className="assistant-note-title">Notes</h3>
            </div>

            {error && (
                <div className="notice notice--error" role="alert">{error}</div>
            )}

            {loading && <div className="assistant-loading">Loading…</div>}

            <form className="note-composer" onSubmit={handleCreate}>
                <input
                    type="text"
                    className="composer-input"
                    placeholder="Note title…"
                    value={titleDraft}
                    onChange={(e) => setTitleDraft(e.target.value)}
                    disabled={loading}
                />
                <textarea
                    className="composer-textarea"
                    placeholder="Content…"
                    value={contentDraft}
                    onChange={(e) => setContentDraft(e.target.value)}
                    disabled={loading}
                />
                <button
                    type="submit"
                    className="composer-send"
                    disabled={loading || !titleDraft.trim()}
                >
                    <Plus size={16} aria-hidden="true" />
                </button>
            </form>

            <ul className="note-list">
                {notes.length === 0 && !loading && (
                    <li className="note-empty">No notes yet.</li>
                )}
                {notes.map((note) => (
                    <li key={note.id} className="note-item">
                        <div className="note-content">
                            <div className="note-title">{note.title}</div>
                            <div className="note-body">
                                {note.content ||
                                    <span className="note-empty-body">
                                        (empty)
                                    </span>}
                            </div>
                        </div>
                        <button
                            type="button"
                            className="note-delete"
                            onClick={() => handleDelete(note.id)}
                            title="Delete note"
                        >
                            <Trash2 size={16} aria-hidden="true" />
                        </button>
                    </li>
                ))}
            </ul>
        </section>
    );
}

