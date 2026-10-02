import { PanelLeftClose, Plus, Settings, Sparkles, TerminalSquare } from "lucide-react";
import { memo } from "react";

import Tooltip from "../ui/Tooltip";
import { CONNECTION } from "../../hooks/useBackendStatus";

/**
 * Application sidebar.
 *
 * Shows only what the backend actually supports:
 *   - New task          clears the current run (implemented)
 *   - Recent projects   GET /api/projects, real persisted projects
 *   - Console           focuses the execution console (implemented)
 *   - Settings          opens the settings panel (implemented, client-side)
 *
 * Anything the backend does not expose is either absent or labelled
 * unavailable. No invented project history.
 */

function connectionLabel(connection) {
    switch (connection) {
        case CONNECTION.ONLINE:
            return "Connected";
        case CONNECTION.DEGRADED:
            return "Degraded";
        case CONNECTION.OFFLINE:
            return "Offline";
        default:
            return "Checking";
    }
}

function Sidebar({
    collapsed,
    onToggleCollapse,
    onNewTask,
    onOpenSettings,
    onFocusConsole,
    backend,
    projects,
    running,
}) {
    const tone =
        backend.connection === CONNECTION.ONLINE
            ? "success"
            : backend.connection === CONNECTION.OFFLINE
                ? "danger"
                : backend.connection === CONNECTION.DEGRADED
                    ? "warning"
                    : "neutral";

    return (
        <aside
            className={`sidebar${collapsed ? " is-collapsed" : ""}`}
            aria-label="Workspace navigation"
        >
            <div className="sidebar-header">
                <div className="brand">
                    <span className="brand-mark" aria-hidden="true">
                        <Sparkles size={15} />
                    </span>

                    {!collapsed && (
                        <span className="brand-text">
                            <span className="brand-name">LoqAI</span>
                            <span className="brand-sub">
                                Autonomous coding agent
                            </span>
                        </span>
                    )}
                </div>

                <Tooltip
                    label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                >
                    <button
                        type="button"
                        className="icon-button"
                        onClick={onToggleCollapse}
                        aria-label={
                            collapsed
                                ? "Expand sidebar"
                                : "Collapse sidebar"
                        }
                    >
                        <PanelLeftClose
                            size={16}
                            style={
                                collapsed
                                    ? { transform: "rotate(180deg)" }
                                    : undefined
                            }
                        />
                    </button>
                </Tooltip>
            </div>

            <div className="sidebar-body">
                <button
                    type="button"
                    className="new-task-button"
                    onClick={onNewTask}
                    disabled={running}
                    title={
                        running
                            ? "A task is already running"
                            : "Start a new task"
                    }
                >
                    <Plus size={16} aria-hidden="true" />

                    {!collapsed && <span>New task</span>}
                </button>

                <nav className="sidebar-nav" aria-label="Sections">
                    <p className="sidebar-heading">
                        {!collapsed && "Console"}
                    </p>

                    <Tooltip label="Execution console" side="right">
                        <button
                            type="button"
                            className="sidebar-item"
                            onClick={onFocusConsole}
                        >
                            <TerminalSquare
                                size={15}
                                aria-hidden="true"
                            />

                            {!collapsed && <span>Console</span>}
                        </button>
                    </Tooltip>
                </nav>

                <section className="sidebar-section">
                    <p className="sidebar-heading">
                        {!collapsed && "Recent projects"}
                    </p>

                    {projects.loading && !collapsed && (
                        <p className="sidebar-note">
                            Reading project index…
                        </p>
                    )}

                    {!projects.loading &&
                        !projects.available &&
                        !collapsed && (
                            <p className="sidebar-note">
                                Project index unavailable. The
                                backend did not answer
                                <code>GET /api/projects</code>.
                            </p>
                        )}

                    {!projects.loading &&
                        projects.available &&
                        projects.projects.length === 0 &&
                        !collapsed && (
                            <p className="sidebar-note">
                                No persisted projects yet. Each run
                                creates one in the workspace.
                            </p>
                        )}

                    <ul className="project-list">
                        {projects.projects.slice(0, 24).map((project) => (
                            <li key={project.id}>
                                <Tooltip
                                    label={`${project.project_name} — ${project.workspace}`}
                                    side="right"
                                >
                                    <div className="project-item">
                                        <span className="project-name">
                                            {project.project_name}
                                        </span>

                                        <span className="project-meta">
                                            {[
                                                project.status,
                                                (project.technologies ||
                                                    [])[0],
                                            ]
                                                .filter(Boolean)
                                                .join(" · ")}
                                        </span>
                                    </div>
                                </Tooltip>
                            </li>
                        ))}
                    </ul>
                </section>
            </div>

            <div className="sidebar-footer">
                <Tooltip
                    label="Settings"
                    side="right"
                >
                    <button
                        type="button"
                        className="sidebar-item"
                        onClick={onOpenSettings}
                    >
                        <Settings size={15} aria-hidden="true" />

                        {!collapsed && <span>Settings</span>}
                    </button>
                </Tooltip>

                <Tooltip
                    label={`${backend.service || "LoqAI API"} — ${connectionLabel(backend.connection)}`}
                    side="right"
                >
                    <div className={`connection connection-${tone}`}>
                        <span
                            className="connection-dot"
                            aria-hidden="true"
                        />

                        {!collapsed && (
                            <span className="connection-text">
                                {connectionLabel(backend.connection)}
                            </span>
                        )}
                    </div>
                </Tooltip>
            </div>
        </aside>
    );
}

export default memo(Sidebar);
