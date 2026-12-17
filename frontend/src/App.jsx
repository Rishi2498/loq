import { useCallback, useMemo, useState } from "react";
import { Bot, MessageSquare, Sparkles, Lock } from "lucide-react";

import Sidebar from "./components/layout/Sidebar";
import TopBar from "./components/layout/TopBar";
import TaskComposer from "./components/composer/TaskComposer";
import AgentTimeline from "./components/Agents/AgentTimeline";
import TerminalPanel from "./components/console/TerminalPanel";
import ProjectResultCard from "./components/project/ProjectResultCard";
import VoiceButton from "./components/Input/VoiceButton";
import ModeToggle from "./components/ModeToggle";
import AssistantChat from "./components/AssistantChat";
import TaskList from "./components/TaskList";
import NoteList from "./components/NoteList";
import ReminderList from "./components/ReminderList";
import NotificationBell from "./components/NotificationBell";
import NotificationCenter from "./components/NotificationCenter";
import MemoryList from "./components/MemoryList";
import MemoryProposalInbox from "./components/MemoryProposalInbox";
import ToolPlanDisplay from "./components/ToolPlanDisplay";
import AgentPanel from "./components/Agents/AgentPanel";
import LoginForm from "./components/auth/LoginForm";

import { useAuth } from "./context/AuthContext";

import useAgentRun from "./hooks/useAgentRun";
import useBackendStatus from "./hooks/useBackendStatus";
import useRecentProjects from "./hooks/useRecentProjects";
import { useAssistant } from "./context/AssistantContext";
import { RUN_PHASE } from "./hooks/useAgentRun";

import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/components.css";
import "./styles/workspace.css";

/**
 * LoqAI command center.
 *
 * The shell owns layout and nothing else: all run state lives in
 * `useAgentRun`, all network work in `services/generate.js`, and all
 * shape derivation in `lib/`. No component here decides whether a
 * project succeeded; that verdict is whatever the backend reported.
 */

// ---------------------------------------------------------------------------
// Quick-start prompts. Each one submits a real request when clicked.
// ---------------------------------------------------------------------------

const QUICK_STARTS = [
    {
        label: "React dashboard",
        prompt: "Build a React dashboard with a dark theme and sample data.",
    },
    {
        label: "FastAPI backend",
        prompt:
            "Build a FastAPI backend with a health endpoint, a models module and a test suite.",
    },
    {
        label: "Jarvis UI",
        prompt:
            "Build a professional Jarvis-style AI workspace UI in React with a dark futuristic theme.",
    },
    {
        label: "Analyse a project",
        prompt:
            "Analyse this project and report its structure, technologies and any problems you find.",
    },
];

// ---------------------------------------------------------------------------

function greeting() {
    const hour = new Date().getHours();

    if (hour < 12) {
        return "Good morning.";
    }

    if (hour < 18) {
        return "Good afternoon.";
    }

    return "Good evening.";
}

// ---------------------------------------------------------------------------

function AuthenticatedApp() {
    const { logout } = useAuth();

    const [settingsOpen, setSettingsOpen] = useState(false);
    const [memoryVersion, setMemoryVersion] = useState(0);
    const [consoleOpen, setConsoleOpen] = useState(false);
    const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
    const [draft, setDraft] = useState("");

    const backend = useBackendStatus();
    const projects = useRecentProjects({ enabled: !settingsOpen });
    const { isDeveloper } = useAssistant();

    const run = useAgentRun();

    const {
        running,
        phase,
        timeline,
        summary,
        project,
        reply,
        error,
        warnings,
        consoleText,
        lines,
        elapsed,
        submit,
        cancel,
        reset,
        clearConsole,
    } = run;

    const idle = phase === RUN_PHASE.IDLE;

    // The stage currently reported as running, for the top bar.
    const activeStage = useMemo(
        () =>
            timeline.find((stage) => stage.status === "running") || null,
        [timeline]
    );

    // Validation lives with the composer's own rules, but the reason a
    // submit is refused is surfaced here so the two cannot disagree.
    const disabledReason = running
        ? "A LoqAI run is already in progress."
        : backend.connection === "offline"
          ? "The LoqAI backend is not reachable."
          : "";

    const handleSubmit = useCallback(
        async (value) => {
            const text = String(value ?? "").trim();

            // A duplicate submit must never reach the network: the
            // backend refuses it, and a refusal would replace a
            // healthy run with an error on screen.
            if (!text || running) {
                return;
            }

            // Clear the composer only once the run actually starts.
            setDraft("");

            await submit(text);
        },
        [running, submit]
    );

    const handleQuickStart = useCallback(
        (value) => {
            handleSubmit(value);
        },
        [handleSubmit]
    );

    const handleNewTask = useCallback(() => {
        setDraft("");
        reset();
    }, [reset]);

    const focusConsole = useCallback(() => {
        setConsoleOpen(true);
    }, []);

    // ---------------------------------------------------------------
    // Result surface
    //
    // Exactly one of: an error, a conversational reply, a project card,
    // or nothing. A chat reply must never be rendered as a build.
    // ---------------------------------------------------------------

    const result = (() => {
        if (running) {
            return null;
        }

        if (error) {
            return (
                <section className="notice notice--error" role="alert">
                    <h3 className="notice-title">Run could not complete</h3>

                    <p className="notice-body">{error}</p>

                    <p className="notice-hint">
                        The run was not restarted automatically. Check the
                        console for detail, then submit again when ready.
                    </p>

                    <div className="notice-actions">
                        <button
                            type="button"
                            className="btn btn--primary"
                            onClick={() => focusConsole()}
                        >
                            View console
                        </button>

                        <button
                            type="button"
                            className="btn"
                            onClick={handleNewTask}
                        >
                            New task
                        </button>
                    </div>
                </section>
            );
        }

        if (reply) {
            return (
                <section className="notice notice--reply">
                    <h3 className="notice-title">LoqAI</h3>

                    <p className="notice-body">{reply}</p>
                </section>
            );
        }

        if (project) {
            return <ProjectResultCard project={project} elapsed={elapsed} />;
        }

        return null;
    })();

    // ---------------------------------------------------------------
    // Errors recovered from the backend (unsupported backend, etc.)
    // ---------------------------------------------------------------

    const serviceWarnings = [
        ...warnings,
        ...(projects.error ? [projects.error] : []),
    ];

    const handleLogout = () => {
        logout();
    };

    return (
        <div className="workspace">
            <Sidebar
                collapsed={sidebarCollapsed}
                onToggleCollapse={() =>
                    setSidebarCollapsed((previous) => !previous)
                }
                onNewTask={handleNewTask}
                onOpenSettings={() => setSettingsOpen(true)}
                onFocusConsole={focusConsole}
                backend={backend}
                projects={projects}
                running={running}
            />

            <main className="workspace-main">
                <TopBar
                    phase={phase}
                    running={running}
                    activeStage={activeStage}
                    elapsed={elapsed}
                    buffered={run.buffered}
                    project={project}
                    workspace={project?.location || run.events?.[0]?.workspace || ""}
                    backend={backend}
                    voice={backend.voice}
                    voiceStatus={{
                        ttsUrl: backend.voiceDetail,
                    }}
                    onCancel={cancel}
                    onToggleConsole={() =>
                        setConsoleOpen((previous) => !previous)
                    }
                    consoleOpen={consoleOpen}
                />

                <div className="topbar-mode">
                    <ModeToggle />
                    <NotificationBell />
                </div>

                <div className="workspace-body">
                    {isDeveloper ? (
                        <>
                            {idle && !project && !reply ? (
                                <section className="welcome">
                                    <p className="welcome-greeting">
                                        {greeting()}
                                    </p>

                                    <h1 className="welcome-title">
                                        What should LoqAI build today?
                                    </h1>

                                    <p className="welcome-body">
                                        LoqAI plans, writes, validates, tests
                                        and reviews code on your machine. Every
                                        status below comes from the agents
                                        themselves.
                                    </p>

                                    <div
                                        className="quick-starts"
                                        role="group"
                                        aria-label="Quick start tasks"
                                    >
                                        {QUICK_STARTS.map((item) => (
                                            <button
                                                key={item.label}
                                                type="button"
                                                className="quick-start"
                                                onClick={() =>
                                                    handleQuickStart(item.prompt)
                                                }
                                                disabled={running}
                                            >
                                                <Sparkles
                                                    size={14}
                                                    aria-hidden="true"
                                                />
                                                {item.label}
                                            </button>
                                        ))}
                                    </div>
                                </section>
                            ) : null}

                            {/* ------------------------------------- */}
                            {/* Live pipeline + console               */}
                            {/* ------------------------------------- */}

                            <div className="workspace-panels">
                                <AgentTimeline
                                    stages={timeline}
                                    summary={summary}
                                    running={running}
                                    buffered={run.buffered}
                                    error={error}
                                />

                                <div
                                    className={`console-slot${
                                        consoleOpen ? " is-open" : ""
                                    }`}
                                >
                                    <TerminalPanel
                                        lines={lines}
                                        consoleText={consoleText}
                                        running={running}
                                        phase={phase}
                                        cleared={
                                            lines.length === 0 && !running
                                        }
                                        onClear={clearConsole}
                                    />
                                </div>
                            </div>

                            {/* ------------------------------------- */}
                            {/* Result                                 */}
                            {/* ------------------------------------- */}

                            {result}

                            {/* ------------------------------------- */}
                            {/* Recoverable problems                   */}
                            {/* ------------------------------------- */}

                            {serviceWarnings.length > 0 && !running ? (
                                <details className="warnings">
                                    <summary className="warnings-summary">
                                        {`${serviceWarnings.length} warning${
                                            serviceWarnings.length === 1
                                                ? ""
                                                : "s"
                                        } from the stream`}
                                    </summary>

                                    <ul className="warnings-list">
                                        {serviceWarnings.map(
                                            (warning, index) => (
                                                <li
                                                    key={`${warning}-${index}`}
                                                >
                                                    {warning}
                                                </li>
                                            )
                                        )}
                                    </ul>
                                </details>
                            ) : null}
                        </>
                    ) : (
                        <div className="assistant-personal">
                            <button
                                type="button"
                                className="btn btn--danger"
                                onClick={handleLogout}
                                style={{
                                    position: "absolute",
                                    top: 12,
                                    right: 12,
                                }}
                            >
                                Sign out
                            </button>
                            <AssistantChat />
                            <div className="assistant-side">
                                <ReminderList />
                                <NotificationCenter />
                                <TaskList />
                                <NoteList />
                                <MemoryProposalInbox
                                    onAccepted={() => setMemoryVersion((v) => v + 1)}
                                />
                                <MemoryList refreshKey={memoryVersion} />
                                <ToolPlanDisplay />
                                <AgentPanel />
                            </div>
                        </div>
                    )}
                </div>

                {/* ------------------------------------- */}
                {/* Composer                              */}
                {/* ------------------------------------- */}

                <div className="workspace-composer">
                    <TaskComposer
                        value={draft}
                        onChange={setDraft}
                        onSubmit={handleSubmit}
                        onCancel={cancel}
                        running={running}
                        disabled={backend.connection === "offline"}
                        disabledReason={disabledReason}
                        voiceControls={
                            <VoiceButton
                                onResult={(text) => setDraft(text)}
                                onSend={(text) => handleSubmit(text)}
                            />
                        }
                    />
                </div>
            </main>

            {/* ------------------------------------------------- */}
            {/* Settings                                                */}
            {/* ------------------------------------------------- */}

            {settingsOpen ? (
                <div
                    className="modal-backdrop"
                    role="dialog"
                    aria-modal="true"
                    aria-label="Settings"
                    onClick={(event) => {
                        if (event.target === event.currentTarget) {
                            setSettingsOpen(false);
                        }
                    }}
                >
                    <div className="modal">
                        <header className="modal-head">
                            <h2 className="modal-title">
                                <Bot
                                    size={16}
                                    aria-hidden="true"
                                />
                                Settings
                            </h2>

                            <button
                                type="button"
                                className="btn btn--ghost"
                                onClick={() => setSettingsOpen(false)}
                            >
                                Close
                            </button>
                        </header>

                        <dl className="settings-list">
                            <div className="settings-row">
                                <dt>Backend</dt>
                                <dd>{backend.service || "LoqAI API"}</dd>
                            </div>

                            {backend.version ? (
                                <div className="settings-row">
                                    <dt>Version</dt>
                                    <dd>{backend.version}</dd>
                                </div>
                            ) : null}

                            <div className="settings-row">
                                <dt>Connection</dt>
                                <dd>{backend.connection}</dd>
                            </div>

                            <div className="settings-row">
                                <dt>Voice services</dt>
                                <dd>{backend.voice}</dd>
                            </div>

                            <div className="settings-row">
                                <dt>
                                    <MessageSquare
                                        size={13}
                                        aria-hidden="true"
                                    />
                                    Recent projects
                                </dt>
                                <dd>
                                    {projects.available === false
                                        ? "Not provided by this backend"
                                        : projects.available
                                          ? `${projects.projects.length} available`
                                          : "Unknown"}
                                </dd>
                            </div>
                        </dl>

                        <p className="settings-note">
                            Model, agent and workspace settings are managed
                            in the LoqAI backend configuration, not in
                            the browser.
                        </p>
                    </div>
                </div>
            ) : null}
        </div>
    );
}

// ---------------------------------------------------------------------------
// App root: provides AuthContext and gates the shell behind authentication.
// ---------------------------------------------------------------------------

export default function App() {
    const { loading, isAuthenticated: isAuthed } = useAuth();

    // While the auth state is being resolved, show a neutral loading state.
    if (loading) {
        return (
            <div className="workspace">
                <div className="assistant-auth-panel">
                    <div className="assistant-auth-card">
                        <div className="assistant-auth-header">
                            <Lock size={24} aria-hidden="true" />
                            <h2>Loading…</h2>
                        </div>
                        <div className="assistant-loading">Loading…</div>
                    </div>
                </div>
            </div>
        );
    }

    // When not authenticated, show the login/register form.
    if (!isAuthed) {
        return (
            <div className="workspace">
                <div className="assistant-auth-panel">
                    <div className="assistant-auth-card">
                        <LoginForm />
                    </div>
                </div>
            </div>
        );
    }

    return <AuthenticatedApp />;
}
