import { useCallback, useEffect, useMemo, useState } from "react";
import {
    Activity,
    ArrowRight,
    Bot,
    CalendarDays,
    CheckSquare,
    CircleAlert,
    Clock,
    FolderKanban,
    Mail,
    MessageCircle,
    Moon,
    RefreshCw,
    Search,
    Sparkles,
    Sun,
    Trash2,
    Workflow,
} from "lucide-react";

import AssistantChat from "../AssistantChat";
import AgentPanel from "../Agents/AgentPanel";
import MemoryList from "../MemoryList";
import NoteList from "../NoteList";
import NotificationCenter from "../NotificationCenter";
import ProposalInbox from "../ProposalInbox";
import ReminderList from "../ReminderList";
import TaskList from "../TaskList";
import {
    cancelResearchSchedule,
    createGmailDraft,
    createResearchBrief,
    createResearchSchedule,
    deleteResearchBrief,
    deleteSession,
    disconnectGmail,
    exportResearchBrief,
    getEmailStatus,
    listEmailMessages,
    listMessages,
    listResearchBriefs,
    listResearchSchedules,
    listSessions,
    sendGmail,
    startGmailConnect,
    updateResearchSchedule,
} from "../../services/assistant";
import { VIEW } from "../../lib/navigation";
import useMicrophoneLevel from "../../hooks/useMicrophoneLevel";
import useVoiceRecorder from "../../hooks/useVoiceRecorder";
import useVoiceResponses from "../../hooks/useVoiceResponses";
import useVoiceSettings from "../../hooks/useVoiceSettings";
import { getVoiceCapabilities, getWakeWordStatus } from "../../services/voice";

function asArray(value) {
    if (Array.isArray(value)) return value;
    if (Array.isArray(value?.messages)) return value.messages;
    if (Array.isArray(value?.sessions)) return value.sessions;
    return [];
}

function sessionKey(session) {
    return session?.id || session?.session_id;
}

function labelFor(record) {
    return (
        record?.title ||
        record?.goal ||
        record?.name ||
        record?.project_name ||
        record?.tool ||
        record?.type ||
        "Untitled"
    );
}

function statusFor(record) {
    return record?.status || record?.state || record?.phase || "unknown";
}

function formatWhen(value) {
    if (!value) return "Not scheduled";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return date.toLocaleString([], {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
    });
}

function defaultScheduleTime() {
    const date = new Date(Date.now() + 60 * 60 * 1000);
    date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
    return date.toISOString().slice(0, 16);
}

function errorText(err, fallback) {
    return err?.response?.data?.detail || err?.message || fallback;
}

const TTS_TEST_ID = "settings-tts-test";
const TTS_TEST_TEXT = "Hello from LoqAI voice settings.";

function PageHeader({ icon: Icon, eyebrow, title, description, action, onAction }) {
    return (
        <header className="pa-page-header">
            <div>
                <span className="pa-eyebrow">{eyebrow}</span>
                <h1>{title}</h1>
                {description && <p>{description}</p>}
            </div>
            {action && onAction && (
                <button type="button" className="pa-page-action" onClick={onAction}>
                    {action}
                    <ArrowRight size={14} aria-hidden="true" />
                </button>
            )}
            {Icon && (
                <span className="pa-page-icon" aria-hidden="true">
                    <Icon size={24} />
                </span>
            )}
        </header>
    );
}

function Notice({ tone = "info", icon: Icon = CircleAlert, title, children }) {
    return (
        <div className={`pa-notice pa-notice--${tone}`}>
            <Icon size={18} aria-hidden="true" />
            <div>
                <strong>{title}</strong>
                <p>{children}</p>
            </div>
        </div>
    );
}

function RecordList({ items, empty }) {
    if (!items.length) return <p className="pa-empty">{empty}</p>;
    return (
        <ul className="pa-record-list">
            {items.map((item, index) => (
                <li key={item?.id ?? sessionKey(item) ?? index}>
                    <span className="pa-record-title">{labelFor(item)}</span>
                    <span className="pa-record-meta">{statusFor(item)}</span>
                    {item?.due_at && (
                        <span className="pa-record-time">{formatWhen(item.due_at)}</span>
                    )}
                </li>
            ))}
        </ul>
    );
}

function ConversationHistory({ selected, onSelect }) {
    const [sessions, setSessions] = useState([]);
    const [messages, setMessages] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    const load = useCallback(async () => {
        setLoading(true);
        setError(null);
        try {
            const data = await listSessions();
            setSessions(asArray(data));
        } catch (err) {
            setError(err?.message || "Could not load conversations.");
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        load();
    }, [load]);

    useEffect(() => {
        let cancelled = false;
        if (!selected) {
            setMessages([]);
            return () => {
                cancelled = true;
            };
        }

        listMessages(selected)
            .then((data) => {
                if (!cancelled) setMessages(asArray(data));
            })
            .catch((err) => {
                if (!cancelled) setError(err?.message || "Could not load messages.");
            });

        return () => {
            cancelled = true;
        };
    }, [selected]);

    const remove = useCallback(
        async (id) => {
            try {
                await deleteSession(id);
                if (selected === id) onSelect(null);
                await load();
            } catch (err) {
                setError(err?.message || "Could not delete conversation.");
            }
        },
        [load, onSelect, selected]
    );

    return (
        <section className="pa-panel pa-conversations">
            <div className="pa-panel-head">
                <h2>Conversation history</h2>
                <button type="button" className="pa-icon-button" onClick={load} disabled={loading}>
                    <RefreshCw size={14} aria-hidden="true" />
                    <span className="sr-only">Refresh conversations</span>
                </button>
            </div>

            {error && <p className="pa-inline-error" role="alert">{error}</p>}
            {loading && <p className="pa-empty">Loading conversations…</p>}
            {!loading && sessions.length === 0 && (
                <p className="pa-empty">No saved sessions yet.</p>
            )}

            <ul className="pa-session-list">
                <li>
                    <button
                        type="button"
                        className={!selected ? "is-active" : ""}
                        onClick={() => onSelect(null)}
                    >
                        <MessageCircle size={14} aria-hidden="true" />
                        New conversation
                    </button>
                </li>
                {sessions.map((session, index) => {
                    const id = sessionKey(session) ?? index;
                    return (
                        <li key={id}>
                            <button
                                type="button"
                                className={selected === id ? "is-active" : ""}
                                onClick={() => onSelect(id)}
                            >
                                <span>{session.title || labelFor(session)}</span>
                            </button>
                            <button
                                type="button"
                                className="pa-delete"
                                onClick={() => remove(id)}
                                aria-label={`Delete ${session.title || "conversation"}`}
                            >
                                <Trash2 size={13} aria-hidden="true" />
                            </button>
                        </li>
                    );
                })}
            </ul>

            {selected && (
                <div className="pa-transcript">
                    <h3>Saved transcript</h3>
                    {messages.length === 0 ? (
                        <p className="pa-empty">No messages in this session.</p>
                    ) : (
                        <ul>
                            {messages.map((message, index) => (
                                <li key={message?.id ?? index}>
                                    <span className="pa-transcript-role">
                                        {message.role || "unknown"}
                                    </span>
                                    <span>{message.content || message.message || ""}</span>
                                </li>
                            ))}
                        </ul>
                    )}
                </div>
            )}
        </section>
    );
}

export function ChatPage() {
    const [selected, setSelected] = useState(null);

    return (
        <div className="pa-page">
            <PageHeader
                icon={MessageCircle}
                eyebrow="Assistant"
                title="Chat"
                description="Ask questions, create tasks and save notes. Saved sessions and their transcripts are read from the assistant API."
            />
            <div className="pa-chat-layout">
                <ConversationHistory selected={selected} onSelect={setSelected} />
                <AssistantChat key={selected || "new"} sessionId={selected} />
                <div className="pa-stack">
                    <NoteList />
                    <MemoryList />
                    <ProposalInbox />
                </div>
            </div>
        </div>
    );
}

export function EmailPage() {
    const [status, setStatus] = useState(null);
    const [messages, setMessages] = useState([]);
    const [authorizationUrl, setAuthorizationUrl] = useState("");
    const [form, setForm] = useState({ to: "", subject: "", body: "" });
    const [approved, setApproved] = useState(false);
    const [error, setError] = useState("");
    const [notice, setNotice] = useState("");
    const [busy, setBusy] = useState(false);

    const load = useCallback(async () => {
        setBusy(true);
        setError("");
        try {
            const current = await getEmailStatus();
            setStatus(current);
            setMessages(current.connected ? await listEmailMessages(20) : []);
        } catch (err) {
            setError(errorText(err, "Could not load email status."));
        } finally {
            setBusy(false);
        }
    }, []);

    useEffect(() => {
        load();
    }, [load]);

    const connect = async () => {
        setBusy(true);
        setError("");
        try {
            const result = await startGmailConnect();
            setAuthorizationUrl(result.authorization_url);
            setNotice("Open the Google consent link, finish sign-in, then refresh status.");
        } catch (err) {
            setError(errorText(err, "Could not start Gmail OAuth."));
        } finally {
            setBusy(false);
        }
    };

    const disconnect = async () => {
        setBusy(true);
        setError("");
        try {
            await disconnectGmail();
            setAuthorizationUrl("");
            setNotice("Gmail account disconnected.");
            await load();
        } catch (err) {
            setError(errorText(err, "Could not disconnect Gmail."));
        } finally {
            setBusy(false);
        }
    };

    const submit = async (send) => {
        if (send && !approved) {
            setError("Approve this exact message before sending.");
            return;
        }
        setBusy(true);
        setError("");
        setNotice("");
        try {
            const payload = send ? { ...form, confirm: true } : form;
            const result = send ? await sendGmail(payload) : await createGmailDraft(payload);
            setNotice(send ? `Message sent (${result.id}).` : `Draft saved (${result.id}).`);
            setForm({ to: "", subject: "", body: "" });
            setApproved(false);
            if (!send) await load();
        } catch (err) {
            setError(errorText(err, "Could not save the message."));
        } finally {
            setBusy(false);
        }
    };

    const connected = Boolean(status?.connected);
    return (
        <div className="pa-page">
            <PageHeader
                icon={Mail}
                eyebrow="Communication"
                title="Email"
                description="Connect Gmail to read inbox metadata, save drafts and send only with explicit approval."
                action="Refresh"
                onAction={load}
            />
            {error && <Notice tone="unavailable" icon={CircleAlert} title="Email error">{error}</Notice>}
            {notice && <Notice icon={Mail} title="Email">{notice}</Notice>}
            <Notice tone={connected ? "info" : "unavailable"} icon={Mail} title={connected ? `Connected: ${status.email_address}` : "Not connected"}>
                {connected
                    ? status.message || "Gmail account connected."
                    : status?.message || "Connect a Google account to use email."}
            </Notice>
            {!connected && (
                <section className="pa-panel">
                    <h2>Connect Gmail</h2>
                    <p>Configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET, then start the loopback OAuth flow.</p>
                    <div className="pa-inline-actions">
                        <button type="button" className="pa-page-action" onClick={connect} disabled={busy}>
                            Start Gmail OAuth
                        </button>
                        {authorizationUrl && (
                            <a className="pa-page-action" href={authorizationUrl} target="_blank" rel="noopener noreferrer">
                                Open Google consent
                            </a>
                        )}
                    </div>
                </section>
            )}
            {connected && (
                <div className="pa-two-column">
                    <section className="pa-panel">
                        <h2>Compose</h2>
                        <form
                            className="pa-form"
                            aria-label="Gmail composer"
                            onSubmit={(event) => { event.preventDefault(); submit(false); }}
                        >
                            <input
                                type="email"
                                placeholder="recipient@example.com"
                                value={form.to}
                                onChange={(event) => setForm({ ...form, to: event.target.value })}
                                required
                            />
                            <input
                                type="text"
                                placeholder="Subject"
                                value={form.subject}
                                onChange={(event) => setForm({ ...form, subject: event.target.value })}
                            />
                            <textarea
                                placeholder="Message"
                                rows={5}
                                value={form.body}
                                onChange={(event) => setForm({ ...form, body: event.target.value })}
                                required
                            />
                            <label className="pa-checkbox">
                                <input
                                    type="checkbox"
                                    checked={approved}
                                    onChange={(event) => setApproved(event.target.checked)}
                                />
                                I approve sending this exact message
                            </label>
                            <div className="pa-inline-actions">
                                <button type="submit" className="pa-page-action" disabled={busy || !form.to || !form.body}>
                                    Save draft
                                </button>
                                <button
                                    type="button"
                                    className="pa-page-action"
                                    onClick={() => submit(true)}
                                    disabled={busy || !approved || !form.to || !form.body}
                                >
                                    Send with approval
                                </button>
                                <button type="button" className="pa-page-action" onClick={disconnect} disabled={busy}>
                                    Disconnect
                                </button>
                            </div>
                        </form>
                    </section>
                    <section className="pa-panel">
                        <h2>Inbox metadata</h2>
                        <RecordList
                            items={messages.map((message) => ({
                                id: message.id,
                                title: message.subject || "(no subject)",
                                status: message.unread ? "unread" : "read",
                                from_address: message.from_address,
                            }))}
                            empty="No inbox messages returned."
                        />
                    </section>
                </div>
            )}
        </div>
    );
}

export function CalendarPage() {
    return (
        <div className="pa-page">
            <PageHeader
                icon={CalendarDays}
                eyebrow="Schedule"
                title="Calendar"
                description="Reminders are read from the assistant API. No external calendar account is connected."
            />
            <Notice tone="info" icon={Clock} title="Reminder-backed schedule">
                Dates below come from saved reminders. A calendar provider is
                not connected, so external events are intentionally absent.
            </Notice>
            <div className="pa-two-column">
                <ReminderList />
                <section className="pa-panel">
                    <h2>Planning with LOQ</h2>
                    <p>
                        Ask the assistant to add reminders or review what is
                        due. New reminders appear here and on the dashboard.
                    </p>
                </section>
            </div>
        </div>
    );
}

export function TasksPage() {
    return (
        <div className="pa-page">
            <PageHeader
                icon={CheckSquare}
                eyebrow="Personal assistant"
                title="Tasks & reminders"
                description="Create and update tasks, reminders and notes through the assistant API."
            />
            <div className="pa-two-column">
                <TaskList />
                <ReminderList />
            </div>
            <NoteList />
        </div>
    );
}

export function ResearchPage({ onNavigate }) {
    const [briefs, setBriefs] = useState([]);
    const [schedules, setSchedules] = useState([]);
    const [selected, setSelected] = useState(null);
    const [selectedSchedule, setSelectedSchedule] = useState(null);
    const [topic, setTopic] = useState("");
    const [sources, setSources] = useState("");
    const [scheduleTopic, setScheduleTopic] = useState("");
    const [scheduleSources, setScheduleSources] = useState("");
    const [runAt, setRunAt] = useState(defaultScheduleTime);
    const [intervalMinutes, setIntervalMinutes] = useState("");
    const [error, setError] = useState("");
    const [notice, setNotice] = useState("");
    const [busy, setBusy] = useState(false);

    const load = useCallback(async () => {
        setBusy(true);
        setError("");
        try {
            const [briefList, scheduleList] = await Promise.all([
                listResearchBriefs(),
                listResearchSchedules(),
            ]);
            setBriefs(briefList);
            setSchedules(scheduleList);
        } catch (err) {
            setError(errorText(err, "Could not load research data."));
        } finally {
            setBusy(false);
        }
    }, []);

    useEffect(() => {
        load();
    }, [load]);

    const create = async (event) => {
        event.preventDefault();
        const urls = sources.split("\n").map((url) => url.trim()).filter(Boolean);
        if (!topic.trim() || !urls.length) {
            setError("Enter a topic and at least one source URL.");
            return;
        }
        setBusy(true);
        setError("");
        setNotice("");
        try {
            const brief = await createResearchBrief({ topic: topic.trim(), sources: urls });
            setBriefs((current) => [brief, ...current]);
            setSelected(brief);
            setTopic("");
            setSources("");
            setNotice(
                brief.status === "no_sources"
                    ? "Brief saved, but no source text was readable."
                    : `Brief saved from ${brief.source_count} source${brief.source_count === 1 ? "" : "s"}.`
            );
        } catch (err) {
            setError(errorText(err, "Could not create research brief."));
        } finally {
            setBusy(false);
        }
    };

    const remove = async (briefId) => {
        setBusy(true);
        setError("");
        try {
            await deleteResearchBrief(briefId);
            setBriefs((current) => current.filter((brief) => brief.id !== briefId));
            if (selected?.id === briefId) setSelected(null);
            setNotice("Research brief deleted.");
        } catch (err) {
            setError(errorText(err, "Could not delete research brief."));
        } finally {
            setBusy(false);
        }
    };

    const scheduleCreate = async (event) => {
        event.preventDefault();
        const urls = scheduleSources.split("\n").map((url) => url.trim()).filter(Boolean);
        const due = new Date(runAt);
        if (!scheduleTopic.trim() || !urls.length || Number.isNaN(due.getTime())) {
            setError("Enter a topic, at least one source URL, and a valid run time.");
            return;
        }
        setBusy(true);
        setError("");
        setNotice("");
        try {
            const schedule = await createResearchSchedule({
                topic: scheduleTopic.trim(),
                sources: urls,
                due_at: due.toISOString(),
                interval_minutes: intervalMinutes ? Number(intervalMinutes) : null,
            });
            setSchedules((current) => [schedule, ...current]);
            setSelectedSchedule(schedule);
            setScheduleTopic("");
            setScheduleSources("");
            setIntervalMinutes("");
            setNotice(intervalMinutes ? "Recurring research schedule saved." : "One-time research schedule saved.");
        } catch (err) {
            setError(errorText(err, "Could not create research schedule."));
        } finally {
            setBusy(false);
        }
    };

    const changeSchedule = async (scheduleId, changes) => {
        setBusy(true);
        setError("");
        try {
            const updated = await updateResearchSchedule(scheduleId, changes);
            setSchedules((current) => current.map((item) => item.id === scheduleId ? updated : item));
            setSelectedSchedule((current) => current?.id === scheduleId ? updated : current);
        } catch (err) {
            setError(errorText(err, "Could not update research schedule."));
        } finally {
            setBusy(false);
        }
    };

    const cancelSchedule = async (scheduleId) => {
        setBusy(true);
        setError("");
        try {
            const updated = await cancelResearchSchedule(scheduleId);
            setSchedules((current) => current.map((item) => item.id === scheduleId ? updated : item));
            setSelectedSchedule((current) => current?.id === scheduleId ? updated : current);
            setNotice("Research schedule cancelled. History is still available.");
        } catch (err) {
            setError(errorText(err, "Could not cancel research schedule."));
        } finally {
            setBusy(false);
        }
    };

    const download = async () => {
        if (!selected) return;
        setBusy(true);
        setError("");
        try {
            const blob = await exportResearchBrief(selected.id);
            const url = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = url;
            link.download = `${selected.topic.replace(/[^a-z0-9_-]+/gi, "-").slice(0, 60) || "research"}.md`;
            document.body.appendChild(link);
            link.click();
            link.remove();
            URL.revokeObjectURL(url);
        } catch (err) {
            setError(errorText(err, "Could not export research brief."));
        } finally {
            setBusy(false);
        }
    };

    return (
        <div className="pa-page">
            <PageHeader
                icon={Search}
                eyebrow="Knowledge"
                title="Research"
                description="Save cited briefs built only from public HTTPS source text you provide."
                action="Refresh"
                onAction={load}
            />
            {error && <Notice tone="unavailable" icon={CircleAlert} title="Research error">{error}</Notice>}
            {notice && <Notice icon={Search} title="Research">{notice}</Notice>}
            <div className="pa-two-column">
                <section className="pa-panel">
                    <h2>New brief</h2>
                    <form className="pa-form" onSubmit={create}>
                        <input
                            type="text"
                            placeholder="Research topic"
                            value={topic}
                            onChange={(event) => setTopic(event.target.value)}
                            required
                        />
                        <textarea
                            placeholder={"One public HTTPS source URL per line"}
                            rows={5}
                            value={sources}
                            onChange={(event) => setSources(event.target.value)}
                            required
                        />
                        <button type="submit" className="pa-page-action" disabled={busy}>
                            Create cited brief
                        </button>
                    </form>
                    <p className="pa-hint">No claims are generated. Summaries reuse only text retrieved from the listed sources.</p>
                </section>
                <section className="pa-panel">
                    <h2>Saved briefs</h2>
                    {briefs.length === 0 ? (
                        <p className="pa-empty">No research briefs saved yet.</p>
                    ) : (
                        <ul className="pa-record-list">
                            {briefs.map((brief) => (
                                <li key={brief.id}>
                                    <button
                                        type="button"
                                        className="pa-record-button"
                                        onClick={() => setSelected(brief)}
                                    >
                                        <span className="pa-record-title">{brief.topic}</span>
                                        <span className="pa-record-meta">{brief.status}</span>
                                    </button>
                                </li>
                            ))}
                        </ul>
                    )}
                </section>
                <section className="pa-panel">
                    <h2>Scheduled research</h2>
                    <form className="pa-form" onSubmit={scheduleCreate}>
                        <input
                            type="text"
                            placeholder="Schedule topic"
                            value={scheduleTopic}
                            onChange={(event) => setScheduleTopic(event.target.value)}
                            required
                        />
                        <textarea
                            placeholder={"One public HTTPS source URL per line (schedule)"}
                            rows={3}
                            value={scheduleSources}
                            onChange={(event) => setScheduleSources(event.target.value)}
                            required
                        />
                        <div className="pa-inline-actions">
                            <input
                                type="datetime-local"
                                aria-label="Run at"
                                value={runAt}
                                onChange={(event) => setRunAt(event.target.value)}
                                required
                            />
                            <input
                                type="number"
                                min="1"
                                max="10080"
                                placeholder="Repeat every N minutes"
                                value={intervalMinutes}
                                onChange={(event) => setIntervalMinutes(event.target.value)}
                            />
                        </div>
                        <button type="submit" className="pa-page-action" disabled={busy}>
                            Schedule cited brief
                        </button>
                    </form>
                    <p className="pa-hint">
                        Leave repeat empty for a one-time run. Recurring missed runs collapse into one run; history is kept.
                    </p>
                    {schedules.length === 0 ? (
                        <p className="pa-empty">No research schedules saved yet.</p>
                    ) : (
                        <ul className="pa-record-list">
                            {schedules.map((schedule) => (
                                <li key={schedule.id}>
                                    <button
                                        type="button"
                                        className="pa-record-button"
                                        onClick={() => setSelectedSchedule(schedule)}
                                    >
                                        <span className="pa-record-title">{schedule.topic}</span>
                                        <span className="pa-record-meta">
                                            {schedule.status} · {formatWhen(schedule.due_at)} · {schedule.runs.length} run{schedule.runs.length === 1 ? "" : "s"}
                                        </span>
                                    </button>
                                    <div className="pa-inline-actions">
                                        {schedule.status === "paused" ? (
                                            <button type="button" className="pa-page-action" onClick={() => changeSchedule(schedule.id, { action: "resume" })} disabled={busy}>
                                                Resume
                                            </button>
                                        ) : (
                                            <button type="button" className="pa-page-action" onClick={() => changeSchedule(schedule.id, { action: "pause" })} disabled={busy}>
                                                Pause
                                            </button>
                                        )}
                                        {schedule.status !== "cancelled" && (
                                            <button type="button" className="pa-page-action" onClick={() => cancelSchedule(schedule.id)} disabled={busy}>
                                                Cancel
                                            </button>
                                        )}
                                    </div>
                                </li>
                            ))}
                        </ul>
                    )}
                    {selectedSchedule && (
                        <div>
                            <h3>{selectedSchedule.topic} history</h3>
                            {selectedSchedule.last_error && <p className="pa-hint">{selectedSchedule.last_error}</p>}
                            {selectedSchedule.runs.length === 0 ? (
                                <p className="pa-empty">No runs recorded yet.</p>
                            ) : (
                                <pre className="pa-brief-summary">
                                    {selectedSchedule.runs.map((run) => `${formatWhen(run.due_at)} — ${run.status}${run.brief_id ? ` — ${run.brief_id}` : ""}${run.error ? ` — ${run.error}` : ""}`).join("\n")}
                                </pre>
                            )}
                        </div>
                    )}
                </section>
            </div>
            {selected && (
                <section className="pa-panel">
                    <h2>{selected.topic}</h2>
                    <pre className="pa-brief-summary">{selected.summary}</pre>
                    <div className="pa-inline-actions">
                        <button type="button" className="pa-page-action" onClick={download} disabled={busy}>
                            Export Markdown
                        </button>
                        <button type="button" className="pa-page-action" onClick={() => remove(selected.id)} disabled={busy}>
                            Delete brief
                        </button>
                        <button type="button" className="pa-page-action" onClick={() => onNavigate(VIEW.CHAT)}>
                            Continue in Chat
                            <ArrowRight size={14} aria-hidden="true" />
                        </button>
                    </div>
                </section>
            )}
        </div>
    );
}

export function AutomationsPage({ overview }) {
    return (
        <div className="pa-page">
            <PageHeader
                icon={Workflow}
                eyebrow="Agent activity"
                title="Automations"
                description="Plan multi-step work and review real executions and plans from the assistant API."
            />
            <div className="pa-two-column">
                <AgentPanel />
                <div className="pa-stack">
                    <section className="pa-panel">
                        <h2>Recent executions</h2>
                        <RecordList
                            items={overview.executions.slice(0, 8)}
                            empty="No tool executions recorded."
                        />
                    </section>
                    <section className="pa-panel">
                        <h2>Plans</h2>
                        <RecordList
                            items={overview.plans.slice(0, 8)}
                            empty="No agent plans recorded."
                        />
                    </section>
                </div>
            </div>
        </div>
    );
}

export function ProjectsPage({ backend, projects, overview, onOpenDeveloper }) {
    return (
        <div className="pa-page">
            <PageHeader
                icon={FolderKanban}
                eyebrow="Developer agent"
                title="Projects"
                description="Persisted project status from GET /api/projects. The command center remains available for builds and console output."
                action="Open command center"
                onAction={onOpenDeveloper}
            />
            <div className="pa-project-stats">
                <span><strong>{projects.projects.length}</strong> indexed projects</span>
                <span><strong>{overview.plans.length}</strong> agent plans</span>
                <span><strong>{backend.connection}</strong> backend</span>
            </div>
            {projects.loading ? (
                <p className="pa-empty">Reading project index…</p>
            ) : projects.available === false ? (
                <Notice tone="unavailable" icon={FolderKanban} title="Project index unavailable">
                    The backend did not answer GET /api/projects.
                </Notice>
            ) : projects.projects.length === 0 ? (
                <Notice tone="info" icon={FolderKanban} title="No persisted projects">
                    Developer-agent runs create projects in the workspace.
                </Notice>
            ) : (
                <div className="pa-project-grid">
                    {projects.projects.map((project, index) => (
                        <section className="pa-panel" key={project.id ?? index}>
                            <h2>{project.project_name || project.name || "Untitled project"}</h2>
                            <p className="pa-record-meta">{project.status || project.state || "unknown"}</p>
                            <p>{project.workspace || project.location || "Workspace not reported"}</p>
                            {(project.technologies || []).length > 0 && (
                                <div className="pa-tags">
                                    {project.technologies.map((tech) => (
                                        <span key={tech}>{tech}</span>
                                    ))}
                                </div>
                            )}
                        </section>
                    ))}
                </div>
            )}
        </div>
    );
}

export function ActivityPage({ overview }) {
    return (
        <div className="pa-page">
            <PageHeader
                icon={Activity}
                eyebrow="Updates"
                title="Activity"
                description={`${overview.unreadCount} unread notifications from the assistant API.`}
            />
            <NotificationCenter />
        </div>
    );
}

export function AnalyticsPage({ backend, projects, overview }) {
    const live = overview.available > 0 || projects.available === true;

    const metrics = useMemo(
        () => [
            { label: "Tasks", value: overview.tasks.length },
            { label: "Reminders", value: overview.reminders.length },
            { label: "Notifications", value: overview.notifications.length },
            { label: "Agent plans", value: overview.plans.length },
            { label: "Executions", value: overview.executions.length },
            { label: "Projects", value: projects.projects.length },
        ],
        [overview, projects.projects.length]
    );

    return (
        <div className="pa-page">
            <PageHeader
                icon={Bot}
                eyebrow="Derived metrics"
                title="Analytics"
                description="Counts calculated from live API responses. No demo numbers are used."
            />
            {!live && (
                <Notice tone="unavailable" icon={CircleAlert} title="Live data unavailable">
                    The backend did not answer the analytics sources, so the
                    zeros below are not presented as a healthy result.
                </Notice>
            )}
            <div className="pa-metric-grid">
                {metrics.map((metric) => (
                    <section className="pa-panel" key={metric.label}>
                        <span className="pa-metric-label">{metric.label}</span>
                        <strong>{metric.value}</strong>
                    </section>
                ))}
            </div>
            <p className="pa-footnote">
                Backend {backend.connection}. Last overview check{" "}
                {overview.checkedAt ? formatWhen(overview.checkedAt) : "pending"}.
            </p>
        </div>
    );
}

export function SettingsPage({ backend, projects, theme, onToggleTheme }) {
    const [settings, updateSettings] = useVoiceSettings();
    const [wakeInfo, setWakeInfo] = useState(null);
    const [voiceInfo, setVoiceInfo] = useState(null);
    const [microphones, setMicrophones] = useState([]);
    const [sttTranscript, setSttTranscript] = useState(null);
    const [ttsStarted, setTtsStarted] = useState(false);

    useEffect(() => {
        let active = true;
        getWakeWordStatus()
            .then((info) => {
                if (active) setWakeInfo(info);
            })
            .catch(() => {
                if (active) setWakeInfo(null);
            });
        return () => {
            active = false;
        };
    }, [backend.connection, backend.voice]);

    useEffect(() => {
        let active = true;
        getVoiceCapabilities()
            .then((info) => {
                if (active) setVoiceInfo(info);
            })
            .catch(() => {
                if (active) setVoiceInfo(null);
            });
        return () => {
            active = false;
        };
    }, [backend.connection, backend.voice]);

    const refreshDevices = useCallback(async () => {
        if (!navigator.mediaDevices?.enumerateDevices) {
            setMicrophones([]);
            return;
        }
        const devices = await navigator.mediaDevices.enumerateDevices();
        setMicrophones(
            devices
                .filter((device) => device.kind === "audioinput")
                .map((device, index) => ({
                    deviceId: device.deviceId,
                    label: device.label || `Microphone ${index + 1}`,
                }))
        );
    }, []);

    useEffect(() => {
        refreshDevices().catch(() => setMicrophones([]));
        navigator.mediaDevices?.addEventListener?.("devicechange", refreshDevices);
        return () => {
            navigator.mediaDevices?.removeEventListener?.("devicechange", refreshDevices);
        };
    }, [refreshDevices]);

    const meter = useMicrophoneLevel({ deviceId: settings.microphoneId });
    const recorder = useVoiceRecorder({
        deviceId: settings.microphoneId,
        onTranscript: (text) => setSttTranscript(text),
    });
    const ttsTester = useVoiceResponses();
    const ttsMessageId = settings.voice ? `${TTS_TEST_ID}:${settings.voice}` : TTS_TEST_ID;
    const ttsItem = ttsTester.items[ttsMessageId];
    const ttsUrl = ttsTester.urlFor(ttsMessageId);

    const testSpeechToText = useCallback(async () => {
        if (meter.running || !["idle", "error"].includes(recorder.state)) return;
        setSttTranscript(null);
        await recorder.start();
    }, [meter.running, recorder]);

    const testTextToSpeech = useCallback(() => {
        setTtsStarted(true);
        ttsTester.play(ttsMessageId, TTS_TEST_TEXT);
    }, [ttsMessageId, ttsTester]);

    const voices = Array.isArray(voiceInfo?.voices) ? voiceInfo.voices : [];

    return (
        <div className="pa-page">
            <PageHeader
                icon={Sparkles}
                eyebrow="Preferences"
                title="Settings"
                description="Browser preferences and truthful service status. Model, agent and workspace settings stay in backend configuration."
            />

            <div className="pa-settings-grid">
                <section className="pa-panel">
                    <h2>Appearance</h2>
                    <div className="pa-setting-row">
                        <div>
                            <strong>Theme</strong>
                            <p>Switch between dark and light surfaces.</p>
                        </div>
                        <button type="button" className="pa-setting-button" onClick={onToggleTheme}>
                            {theme === "dark" ? <Moon size={15} aria-hidden="true" /> : <Sun size={15} aria-hidden="true" />}
                            {theme === "dark" ? "Dark" : "Light"}
                        </button>
                    </div>
                </section>

                <section className="pa-panel">
                    <h2>Services</h2>
                    <dl className="pa-settings-list">
                        <div><dt>Backend</dt><dd>{backend.service || "LoqAI API"}</dd></div>
                        <div><dt>Connection</dt><dd>{backend.connection}</dd></div>
                        {backend.version && <div><dt>Version</dt><dd>{backend.version}</dd></div>}
                        <div><dt>Voice services</dt><dd>{backend.voice}</dd></div>
                        <div>
                            <dt>Recent projects</dt>
                            <dd>
                                {projects.available === false
                                    ? "Unavailable"
                                    : `${projects.projects.length} indexed`}
                            </dd>
                        </div>
                    </dl>
                </section>

                <section className="pa-panel">
                    <h2>Voice</h2>
                    <div className="pa-setting-row">
                        <div>
                            <strong>Spoken responses</strong>
                            <p>Play assistant replies through the local voice service.</p>
                        </div>
                        <button
                            type="button"
                            className="pa-setting-button"
                            onClick={() => updateSettings({ spokenReplies: !settings.spokenReplies })}
                            aria-pressed={settings.spokenReplies}
                            aria-label="Toggle spoken replies"
                        >
                            {settings.spokenReplies ? "On" : "Off"}
                        </button>
                    </div>
                    <div className="pa-setting-row">
                        <div>
                            <strong>Playback volume</strong>
                            <p>Applies to spoken replies in this browser.</p>
                        </div>
                        <input
                            type="range"
                            min="0"
                            max="1"
                            step="0.05"
                            value={settings.volume}
                            onChange={(event) => updateSettings({ volume: Number(event.target.value) })}
                            aria-label="Playback volume"
                        />
                    </div>
                    <div className="pa-setting-row">
                        <div>
                            <strong>Playback speed</strong>
                            <p>Changes browser playback rate, not synthesized audio.</p>
                        </div>
                        <input
                            type="range"
                            min="0.5"
                            max="1.5"
                            step="0.05"
                            value={settings.rate}
                            onChange={(event) => updateSettings({ rate: Number(event.target.value) })}
                            aria-label="Playback speed"
                        />
                    </div>
                    <div className="pa-setting-row">
                        <div>
                            <strong>Microphone</strong>
                            <p>Used by push-to-talk, wake listening and the input tests.</p>
                        </div>
                        <select
                            className="pa-setting-select"
                            value={settings.microphoneId}
                            onChange={(event) => updateSettings({ microphoneId: event.target.value })}
                            aria-label="Microphone"
                        >
                            <option value="">Default microphone</option>
                            {microphones.map((mic, index) => (
                                <option key={mic.deviceId || `mic-${index}`} value={mic.deviceId}>
                                    {mic.label}
                                </option>
                            ))}
                            {settings.microphoneId &&
                                !microphones.some((mic) => mic.deviceId === settings.microphoneId) && (
                                    <option value={settings.microphoneId}>
                                        Saved microphone (not found)
                                    </option>
                                )}
                        </select>
                    </div>
                    <div className="pa-setting-row">
                        <div>
                            <strong>Live input level</strong>
                            <p>Opens the selected microphone briefly and shows real input energy.</p>
                            <div
                                className="pa-meter"
                                role="meter"
                                aria-label="Microphone input level"
                                aria-valuemin="0"
                                aria-valuemax="100"
                                aria-valuenow={Math.round(meter.level * 100)}
                            >
                                <span style={{ width: `${Math.round(meter.level * 100)}%` }} />
                            </div>
                            <p>
                                Level {Math.round(meter.level * 100)}% · Peak {Math.round(meter.peak * 100)}%
                            </p>
                        </div>
                        <button
                            type="button"
                            className="pa-setting-button"
                            onClick={meter.running ? meter.stop : meter.start}
                            disabled={!meter.supported || recorder.state !== "idle"}
                            aria-label={meter.running ? "Stop microphone level test" : "Start microphone level test"}
                        >
                            {meter.running ? "Stop level test" : "Test input level"}
                        </button>
                    </div>
                    {meter.error && (
                        <div className="pa-inline-error" role="alert">
                            <span>{meter.error}</span>
                            <button type="button" className="pa-setting-button" onClick={meter.clearError}>
                                Clear
                            </button>
                        </div>
                    )}
                    <div className="pa-setting-row">
                        <div>
                            <strong>Speech-to-text test</strong>
                            <p>
                                {recorder.state === "recording"
                                    ? "Recording. Speak a short sentence, then stop."
                                    : "Records a short clip and displays the exact transcript."}
                            </p>
                        </div>
                        <button
                            type="button"
                            className="pa-setting-button"
                            onClick={
                                recorder.state === "recording"
                                    ? recorder.stop
                                    : testSpeechToText
                            }
                            disabled={
                                !recorder.supported ||
                                meter.running ||
                                !["idle", "error", "recording"].includes(recorder.state)
                            }
                            aria-label={
                                recorder.state === "recording"
                                    ? "Stop and transcribe"
                                    : "Test speech-to-text"
                            }
                        >
                            {recorder.state === "recording" ? "Stop and transcribe" : "Test speech-to-text"}
                        </button>
                    </div>
                    {recorder.state !== "idle" && recorder.state !== "error" && (
                        <p className="pa-hint">Microphone state: {recorder.state}.</p>
                    )}
                    {sttTranscript && (
                        <p className="pa-hint">Transcript: “{sttTranscript}”</p>
                    )}
                    {recorder.error && (
                        <div className="pa-inline-error" role="alert">
                            <span>{recorder.error}</span>
                            <button
                                type="button"
                                className="pa-setting-button"
                                onClick={recorder.clearError}
                                aria-label="Clear transcription error"
                            >
                                Clear
                            </button>
                        </div>
                    )}
                    <div className="pa-setting-row">
                        <div>
                            <strong>Speech provider</strong>
                            <p>
                                {voiceInfo?.available
                                    ? voiceInfo.provider || "local-xtts"
                                    : voiceInfo?.reason || "Checking local speech services."}
                            </p>
                        </div>
                        <select
                            className="pa-setting-select"
                            value={settings.voice}
                            onChange={(event) => updateSettings({ voice: event.target.value })}
                            disabled={!voiceInfo?.available || voices.length === 0}
                            aria-label="Speech voice"
                        >
                            <option value="">Default voice</option>
                            {voices.map((voice) => (
                                <option key={voice} value={voice}>{voice}</option>
                            ))}
                            {settings.voice && !voices.includes(settings.voice) && (
                                <option value={settings.voice}>Saved voice: {settings.voice} (unavailable)</option>
                            )}
                        </select>
                    </div>
                    <div className="pa-setting-row">
                        <div>
                            <strong>Text-to-speech test</strong>
                            <p>Generates a short local WAV file and plays it in this browser.</p>
                            {ttsStarted && ttsItem && (
                                <p>Playback state: {ttsItem.status}.</p>
                            )}
                        </div>
                        <div>
                            <button
                                type="button"
                                className="pa-setting-button"
                                onClick={testTextToSpeech}
                                disabled={backend.connection === "offline" || ttsItem?.status === "loading"}
                                aria-label="Test text-to-speech"
                            >
                                Test text-to-speech
                            </button>
                            {ttsItem?.status === "playing" && (
                                <button
                                    type="button"
                                    className="pa-setting-button"
                                    onClick={ttsTester.stop}
                                    aria-label="Stop text-to-speech test"
                                >
                                    Stop
                                </button>
                            )}
                        </div>
                    </div>
                    {ttsUrl && (
                        <audio controls src={ttsUrl} aria-label="Generated speech preview" />
                    )}
                    {ttsItem?.error && (
                        <div className="pa-inline-error" role="alert">
                            <span>{ttsItem.error}</span>
                            <button
                                type="button"
                                className="pa-setting-button"
                                onClick={() => ttsTester.clearError(ttsMessageId)}
                                aria-label="Clear playback error"
                            >
                                Clear
                            </button>
                        </div>
                    )}
                    <div className="pa-setting-row">
                        <div>
                            <strong>Wake word</strong>
                            <p>
                                {wakeInfo?.available
                                    ? `Local listener ready for “${wakeInfo.phrase}”.`
                                    : wakeInfo?.reason || "Checking local wake-word availability."}
                            </p>
                        </div>
                        <button
                            type="button"
                            className="pa-setting-button"
                            onClick={() => updateSettings({ wakeWord: !settings.wakeWord })}
                            disabled={!wakeInfo?.available}
                            aria-pressed={settings.wakeWord}
                            aria-label="Toggle wake word"
                        >
                            {settings.wakeWord ? "On" : "Off"}
                        </button>
                    </div>
                    {backend.voiceDetail && <p className="pa-hint">{backend.voiceDetail}</p>}
                </section>
            </div>
        </div>
    );
}
