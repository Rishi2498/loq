// ============================================================
// Pipeline event model
//
// Turns raw SSE payloads into the shapes the UI renders. Every
// field here is derived from what the backend actually sent; no
// stage is ever marked successful unless an event said so.
//
// Backend vocabulary (backend/collaboration/pipeline_events.py and
// execution_controller.py):
//
//   agent events: { time|timestamp, agent, event, message, duration }
//     event ∈ started | running | completed | success | failed |
//             retry | rollback | error
//
//   terminal event: { event: "completed"|"failed", success, project,
//                     workspace, files }
//   chat reply:     { event: "completed", success, data: { message } }
//   error:          { event: "error", success?, message? , data?: { message } }
//
// NOTE ON STREAMING: routes.py calls controller.execute() to
// completion before yielding any frame, so agent events arrive
// grouped at the end of the response. isBufferedStream() detects
// that condition so the UI can say so instead of implying live
// progress it cannot observe.
// ============================================================

/** Ordered pipeline stages shown in the timeline. */
export const STAGE_ORDER = [
    "Planner",
    "Workspace",
    "Coder",
    "Validator",
    "Tester",
    "Executor",
    "Reviewer",
    "Fixer",
    "Installer",
    "Scaffold",
    "DockerRepair",
    "GitRecovery",
    "MemoryAware",
];

/** Stage -> short description shown under the name. */
const STAGE_DESCRIPTIONS = {
    Planner: "Decomposes the request into a plan",
    Workspace: "Prepares an isolated project directory",
    Coder: "Writes and edits the source files",
    Validator: "Static validation of the generated code",
    Tester: "Runs the project's test suite if one exists",
    Executor: "Installs dependencies and launches the app",
    Reviewer: "Final review of the delivered project",
    Fixer: "Repairs issues raised by review or execution",
    Installer: "Resolves and installs project dependencies",
    Scaffold: "Creates the base project structure",
    DockerRepair: "Repairs container and compose problems",
    GitRecovery: "Recovers version-control state after failure",
    MemoryAware: "Applies repository memory to the plan",
};

export const STAGE_STATUS = {
    WAITING: "waiting",
    RUNNING: "running",
    COMPLETED: "completed",
    FAILED: "failed",
    SKIPPED: "skipped",
};

/**
 * Classify a backend lifecycle event into a timeline transition.
 * Returns null for events that carry no agent lifecycle meaning
 * (the terminal completion event, malformed payloads, etc).
 */
export function classifyAgentEvent(raw) {
    if (!raw || typeof raw !== "object") {
        return null;
    }

    const agent = typeof raw.agent === "string" ? raw.agent.trim() : "";

    if (!agent) {
        return null;
    }

    const kind = String(raw.event || "").toLowerCase();
    const status = String(raw.status || "").toLowerCase();

    let next = null;

    switch (kind) {
        case "started":
        case "running":
        case "in_progress":
            next = STAGE_STATUS.RUNNING;
            break;

        case "completed":
        case "success":
            next = STAGE_STATUS.COMPLETED;
            break;

        case "failed":
        case "error":
            next = STAGE_STATUS.FAILED;
            break;

        case "retry":
            // A retry re-enters the same stage.
            next = STAGE_STATUS.RUNNING;
            break;

        case "skipped":
            next = STAGE_STATUS.SKIPPED;
            break;

        case "rollback":
            // The stage is no longer running and did not succeed.
            next = STAGE_STATUS.FAILED;
            break;

        default:
            break;
    }

    if (!next && status) {
        // Some emitters only populate `status` rather than `event`.
        if (status.includes("complete") || status.includes("success")) {
            next = STAGE_STATUS.COMPLETED;
        } else if (status.includes("fail") || status.includes("error")) {
            next = STAGE_STATUS.FAILED;
        } else if (status.includes("skip")) {
            next = STAGE_STATUS.SKIPPED;
        } else if (status.includes("run") || status.includes("progress")) {
            next = STAGE_STATUS.RUNNING;
        }
    }

    if (!next) {
        return null;
    }

    return {
        agent,
        status: next,
        message: typeof raw.message === "string" ? raw.message : "",
        duration: toNumberOrNull(raw.duration),
        timestamp: readTimestamp(raw),
        // `completed` and `success` are two events for one
        // transition; the second carries the duration and attempt.
        isSummary: kind === "success" || kind === "completed",
    };
}

/**
 * Build the ordered timeline from all agent events seen so far.
 *
 * Stages are ordered by first appearance when the backend reports an
 * agent outside STAGE_ORDER (e.g. a repair agent), so a real run is
 * never silently dropped from the timeline.
 *
 * An agent that never received a lifecycle event is NOT listed as
 * completed: it stays absent (or waiting, when a run is in flight and
 * the pipeline is known from a prior stage list).
 */
export function buildTimeline(events, { inFlight = false } = {}) {
    const stages = new Map();

    for (const event of events) {
        const transition = classifyAgentEvent(event);

        if (!transition) {
            continue;
        }

        const existing = stages.get(transition.agent);

        if (!existing) {
            stages.set(transition.agent, {
                name: transition.agent,
                description: describeStage(transition.agent),
                status: transition.status,
                message: transition.message,
                duration: transition.duration,
                startedAt: transition.timestamp,
                completedAt: null,
                attempts: 1,
            });

            continue;
        }

        existing.status = transition.status;
        existing.attempts += 1;

        if (transition.message) {
            existing.message = transition.message;
        }

        if (transition.duration != null) {
            existing.duration = transition.duration;
        }

        if (transition.status === STAGE_STATUS.RUNNING && !existing.startedAt) {
            existing.startedAt = transition.timestamp;
        }

        if (transition.status === STAGE_STATUS.COMPLETED) {
            existing.completedAt = transition.timestamp;
        }

        // A retry re-opens a stage that had previously finished.
        if (transition.status === STAGE_STATUS.FAILED) {
            existing.completedAt = transition.timestamp;
        }
    }

    const ordered = orderStages(stages);

    if (!inFlight) {
        return ordered;
    }

    // While a run is in flight, show the known-upcoming stages as
    // explicitly waiting so the pipeline shape is visible. These are
    // labelled as waiting, never as completed.
    const present = new Set(ordered.map((stage) => stage.name));

    for (const name of STAGE_ORDER) {
        if (!present.has(name)) {
            ordered.push({
                name,
                description: describeStage(name),
                status: STAGE_STATUS.WAITING,
                message: "",
                duration: null,
                startedAt: null,
                completedAt: null,
                attempts: 0,
            });
        }
    }

    return ordered;
}

/**
 * Summary counters derived strictly from observed events.
 */
export function summariseTimeline(stages) {
    let completed = 0;
    let failed = 0;
    let running = 0;
    let waiting = 0;
    let skipped = 0;
    let attempts = 0;
    let totalDuration = 0;

    const active = [];

    for (const stage of stages) {
        attempts += stage.attempts || 0;

        if (stage.duration != null && Number.isFinite(stage.duration)) {
            totalDuration += stage.duration;
        }

        switch (stage.status) {
            case STAGE_STATUS.COMPLETED:
                completed += 1;
                break;
            case STAGE_STATUS.FAILED:
                failed += 1;
                break;
            case STAGE_STATUS.RUNNING:
                running += 1;
                active.push(stage);
                break;
            case STAGE_STATUS.SKIPPED:
                skipped += 1;
                break;
            default:
                waiting += 1;
        }
    }

    return {
        total: stages.length,
        completed,
        failed,
        running,
        waiting,
        skipped,
        attempts,
        // Only durations the backend actually reported.
        totalDuration: totalDuration > 0 ? totalDuration : null,
        active: active[0] || null,
    };
}

/**
 * Distinguish the terminal project event from everything else.
 */
export function readTerminalEvent(raw) {
    if (!raw || typeof raw !== "object") {
        return null;
    }

    const kind = String(raw.event || "").toLowerCase();

    if (kind !== "completed" && kind !== "failed") {
        return null;
    }

    // A completed chat reply carries a message, not a project.
    const reply = typeof raw.data?.message === "string" ? raw.data.message : "";

    return {
        kind,
        // `success` is authoritative when present: the Project Card and
        // the stream's flag are derived from the same backend value and
        // must not disagree.
        success: raw.success === undefined ? kind === "completed" : Boolean(raw.success),
        project: raw.project && typeof raw.project === "object" ? raw.project : null,
        workspace: typeof raw.workspace === "string" ? raw.workspace : "",
        files: Array.isArray(raw.files) ? raw.files : [],
        reply,
    };
}

/**
 * Read the backend's error frame into a message string, or null when
 * the frame carries no error detail.
 */
export function readErrorEvent(raw) {
    if (!raw || typeof raw !== "object") {
        return null;
    }

    if (String(raw.event || "").toLowerCase() !== "error") {
        return null;
    }

    const candidates = [
        raw.data?.message,
        raw.message,
        raw.detail,
        raw.error,
    ];

    for (const candidate of candidates) {
        if (typeof candidate === "string" && candidate.trim()) {
            return candidate.trim();
        }
    }

    return "The LoqAI backend reported an error.";
}

/**
 * The backend runs the whole workflow before flushing any frame
 * (backend/api/routes.py generate_stream). When the first agent event
 * lands well after the request started, the stream is buffered and the
 * UI must not imply live per-stage updates.
 *
 * @param {number} startedAt  epoch ms when the request was sent
 * @param {number|null} firstAgentEventAt epoch ms of the first agent event
 */
export function isBufferedStream(startedAt, firstAgentEventAt) {
    if (firstAgentEventAt == null) {
        return false;
    }

    return firstAgentEventAt - startedAt >= BUFFERED_STREAM_THRESHOLD_MS;
}

const BUFFERED_STREAM_THRESHOLD_MS = 2000;

function orderStages(stages) {
    const known = [];

    for (const name of STAGE_ORDER) {
        const stage = stages.get(name);

        if (stage) {
            known.push(stage);
        }
    }

    // Anything the backend reported that is not in the canonical list.
    const extra = [];

    for (const stage of stages.values()) {
        if (!STAGE_ORDER.includes(stage.name)) {
            extra.push(stage);
        }
    }

    return [...known, ...extra];
}

function describeStage(name) {
    return STAGE_DESCRIPTIONS[name] || "Reported by the LoqAI pipeline";
}

function readTimestamp(raw) {
    // `time` is what PipelineEvents emits; `timestamp` appears in the
    // realtime queue shape. Accept both.
    const value = raw.time || raw.timestamp || null;

    if (!value) {
        return null;
    }

    const parsed = Date.parse(value);

    return Number.isNaN(parsed) ? null : parsed;
}

function toNumberOrNull(value) {
    const numeric = Number(value);

    return Number.isFinite(numeric) ? numeric : null;
}
