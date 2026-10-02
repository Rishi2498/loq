import {
    Bot,
    CircleDot,
    CircleSlash,
    Cpu,
    HardDrive,
    Mic,
    PanelRight,
    Pause,
    Radio,
    Volume2,
} from "lucide-react";
import { memo } from "react";

import StatusBadge from "../ui/StatusBadge";
import Tooltip from "../ui/Tooltip";
import { RUN_PHASE } from "../../hooks/useAgentRun";
import { formatSeconds } from "../../lib/console";

/**
 * Context bar: workspace identity, live run state and system status.
 * Every value shown here comes from the backend or from the current
 * run's own state.
 */

const PHASE_TONE = {
    [RUN_PHASE.IDLE]: "neutral",
    [RUN_PHASE.RUNNING]: "active",
    [RUN_PHASE.SUCCEEDED]: "success",
    [RUN_PHASE.FAILED]: "danger",
    [RUN_PHASE.CANCELLED]: "warning",
    [RUN_PHASE.INTERRUPTED]: "danger",
};

const PHASE_LABEL = {
    [RUN_PHASE.IDLE]: "Idle",
    [RUN_PHASE.RUNNING]: "Running",
    [RUN_PHASE.SUCCEEDED]: "Complete",
    [RUN_PHASE.FAILED]: "Failed",
    [RUN_PHASE.CANCELLED]: "Cancelled",
    [RUN_PHASE.INTERRUPTED]: "Interrupted",
};

function TopBar({
    phase,
    running,
    activeStage,
    elapsed,
    buffered,
    project,
    workspace,
    backend,
    voice,
    voiceStatus,
    onCancel,
    onToggleConsole,
    consoleOpen,
    title = "Command center",
}) {
    const context = project?.name || workspace || "No workspace selected";

    return (
        <header className="topbar">
            <div className="topbar-context">
                <span className="topbar-title">{title}</span>

                <span className="topbar-separator" aria-hidden="true">
                    /
                </span>

                <span
                    className="topbar-workspace"
                    title={workspace || undefined}
                >
                    {context}
                </span>
            </div>

            <div className="topbar-status">
                {running && (
                    <>
                        <span
                            className="live-indicator"
                            role="status"
                            aria-live="polite"
                        >
                            <Radio size={13} aria-hidden="true" />

                            <span>
                                {activeStage
                                    ? `${activeStage.name} running`
                                    : "Workflow running"}
                            </span>
                        </span>

                        <span
                            className="topbar-timer"
                            title="Elapsed time since the request was sent"
                        >
                            {formatSeconds(elapsed / 1000)}
                        </span>

                        {buffered && (
                            <Tooltip
                                label="This backend runs the whole workflow before flushing any agent events, so stages appear in a batch when the response is sent."
                                side="bottom"
                            >
                                <span className="topbar-flag">
                                    <CircleDot
                                        size={12}
                                        aria-hidden="true"
                                    />
                                    Buffered events
                                </span>
                            </Tooltip>
                        )}

                        <Tooltip label="Stop this run" side="bottom">
                            <button
                                type="button"
                                className="icon-button icon-button-danger"
                                onClick={onCancel}
                                aria-label="Stop this run"
                            >
                                <Pause size={15} />
                            </button>
                        </Tooltip>
                    </>
                )}

                {!running && (
                    <StatusBadge
                        tone={PHASE_TONE[phase]}
                        label={PHASE_LABEL[phase] || "Idle"}
                        icon={
                            phase === RUN_PHASE.CANCELLED
                                ? CircleSlash
                                : Bot
                        }
                        size="sm"
                    />
                )}

                <Tooltip
                    label={`${backend.service || "LoqAI API"} — ${backend.connection}`}
                    side="bottom"
                >
                    <span
                        className={`system-chip system-chip-${
                            backend.connection === "online"
                                ? "ok"
                                : backend.connection === "offline"
                                    ? "down"
                                    : "idle"
                        }`}
                    >
                        <Cpu size={12} aria-hidden="true" />

                        {backend.connection === "online"
                            ? "Backend online"
                            : backend.connection === "offline"
                                ? "Backend offline"
                                : "Checking backend"}
                    </span>
                </Tooltip>

                {voice !== "unknown" && (
                    <Tooltip
                        label={
                            voice === "ready"
                                ? `Voice output available${voiceStatus.ttsUrl ? ` at ${voiceStatus.ttsUrl}` : ""}`
                                : voice === "stt-only"
                                    ? "Voice input ready. The text-to-speech service is not reachable, so LoqAI will not speak replies."
                                    : "Voice services are unavailable."
                        }
                        side="bottom"
                    >
                        <span
                            className={`system-chip system-chip-${
                                voice === "ready" ? "ok" : "idle"
                            }`}
                        >
                            {voice === "ready" ? (
                                <Volume2 size={12} aria-hidden="true" />
                            ) : (
                                <Mic size={12} aria-hidden="true" />
                            )}

                            Voice {voice === "ready" ? "ready" : voice === "stt-only" ? "input only" : "off"}
                        </span>
                    </Tooltip>
                )}

                {project?.location && (
                    <Tooltip label={project.location} side="bottom">
                        <span className="system-chip">
                            <HardDrive size={12} aria-hidden="true" />

                            {project.workspaceName ||
                                "Workspace"}
                        </span>
                    </Tooltip>
                )}

                <Tooltip
                    label={
                        consoleOpen
                            ? "Hide console"
                            : "Show console"
                    }
                    side="bottom"
                >
                    <button
                        type="button"
                        className="icon-button"
                        onClick={onToggleConsole}
                        aria-label={
                            consoleOpen
                                ? "Hide console"
                                : "Show console"
                        }
                        aria-pressed={consoleOpen}
                    >
                        <PanelRight size={16} />
                    </button>
                </Tooltip>
            </div>
        </header>
    );
}

export default memo(TopBar);
