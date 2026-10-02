// ============================================================
// Console log model
//
// One append-only, capped list of display lines derived from real
// backend frames. Each line carries a severity so the terminal can
// style information, success, warning and error differently, and a
// timestamp taken from the backend event when it supplies one.
// ============================================================

export const LEVEL = {
    INFO: "info",
    SUCCESS: "success",
    WARN: "warn",
    ERROR: "error",
    MUTED: "muted",
};

/** Hard cap so a very long run cannot grow React state without bound. */
export const MAX_CONSOLE_LINES = 600;

/**
 * Convert one raw SSE payload into zero or more console lines.
 * An unparseable frame yields a single warn/error line so nothing is
 * silently swallowed.
 *
 * @returns {Array<{id:number, level:string, time:number, timestamp:string|null,
 *                  agent:string|null, text:string, duration:number|null}>}
 */
export function linesFromPayload(payload, id, receivedAt) {
    const text = String(payload ?? "").trim();

    if (!text) {
        return [];
    }

    let parsed;

    try {
        parsed = JSON.parse(text);
    } catch {
        return [
            makeLine({
                id,
                level: LEVEL.ERROR,
                receivedAt,
                text: `Unreadable event frame: ${clip(text, 240)}`,
            }),
        ];
    }

    if (!parsed || typeof parsed !== "object") {
        return [
            makeLine({
                id,
                level: LEVEL.MUTED,
                receivedAt,
                text: clip(text, 240),
            }),
        ];
    }

    // Terminal project event: summarise, do not dump raw JSON.
    if (isTerminal(parsed)) {
        return terminalLines(parsed, id, receivedAt);
    }

    if (isError(parsed)) {
        return [
            makeLine({
                id,
                level: LEVEL.ERROR,
                receivedAt,
                timestamp: readTime(parsed),
                text: readMessage(parsed) || "The LoqAI backend reported an error.",
            }),
        ];
    }

    if (parsed.agent) {
        const level = levelForEvent(parsed);

        const message = readMessage(parsed);

        const duration = toNumberOrNull(parsed.duration);

        const suffix = duration != null ? ` (${formatSeconds(duration)})` : "";

        const attempt = readAttempt(message);

        const body = message
            ? `${message}${duration != null && !message.includes(suffix.trim()) ? suffix : ""}`
            : describeEvent(parsed);

        return [
            makeLine({
                id,
                level,
                receivedAt,
                timestamp: readTime(parsed),
                agent: parsed.agent,
                text: body + (attempt ? ` · ${attempt}` : ""),
                duration,
            }),
        ];
    }

    // Chat reply / any other shaped payload.
    if (parsed.data?.message) {
        return [
            makeLine({
                id,
                level: LEVEL.INFO,
                receivedAt,
                text: String(parsed.data.message),
            }),
        ];
    }

    if (parsed.message) {
        return [
            makeLine({
                id,
                level: LEVEL.INFO,
                receivedAt,
                text: String(parsed.message),
            }),
        ];
    }

    return [
        makeLine({
            id,
            level: LEVEL.MUTED,
            receivedAt,
            text: clip(text, 240),
        }),
    ];
}

function terminalLines(event, id, receivedAt) {
    const lines = [];

    const success = event.success === undefined
        ? String(event.event).toLowerCase() === "completed"
        : Boolean(event.success);

    const project = event.project || {};

    lines.push(
        makeLine({
            id: id,
            level: success ? LEVEL.SUCCESS : LEVEL.ERROR,
            receivedAt,
            text: success
                ? "Workflow completed."
                : "Workflow failed.",
        })
    );

    if (project.project_name) {
        lines.push(
            makeLine({
                id: id + 1,
                level: LEVEL.MUTED,
                receivedAt,
                text: `Project: ${project.project_name}`,
            })
        );
    }

    if (project.project_location || event.workspace) {
        lines.push(
            makeLine({
                id: id + 2,
                level: LEVEL.MUTED,
                receivedAt,
                text: `Workspace: ${project.project_location || event.workspace}`,
            })
        );
    }

    for (const [key, label] of [
        ["build_command", "Build command"],
        ["run_command", "Run command"],
    ]) {
        if (project[key]) {
            lines.push(
                makeLine({
                    id: id + 3 + lines.length,
                    level: LEVEL.MUTED,
                    receivedAt,
                    text: `${label}: ${project[key]}`,
                })
            );
        }
    }

    if (Array.isArray(project.errors) && project.errors.length) {
        for (const [index, error] of project.errors.entries()) {
            lines.push(
                makeLine({
                    id: id + 10 + index,
                    level: LEVEL.ERROR,
                    receivedAt,
                    text: String(error),
                })
            );
        }
    }

    return lines;
}

function levelForEvent(event) {
    const kind = String(event.event || "").toLowerCase();

    switch (kind) {
        case "success":
        case "completed":
            return LEVEL.SUCCESS;

        case "failed":
        case "error":
            return LEVEL.ERROR;

        case "retry":
        case "rollback":
            return LEVEL.WARN;

        case "skipped":
            return LEVEL.MUTED;

        default:
            return LEVEL.INFO;
    }
}

function describeEvent(event) {
    const kind = String(event.event || "event");

    return kind.charAt(0).toUpperCase() + kind.slice(1);
}

function isTerminal(event) {
    const kind = String(event.event || "").toLowerCase();

    return kind === "completed" || kind === "failed";
}

function isError(event) {
    return String(event.event || "").toLowerCase() === "error";
}

function readMessage(event) {
    for (const candidate of [event.message, event.data?.message]) {
        if (typeof candidate === "string" && candidate.trim()) {
            return candidate.trim();
        }
    }

    return "";
}

function readAttempt(message) {
    const match = /\(attempt\s+(\d+)\)/i.exec(String(message || ""));

    return match ? `attempt ${match[1]}` : "";
}

function readTime(event) {
    const value = event.time || event.timestamp;

    return typeof value === "string" ? value : null;
}

function makeLine({
    id,
    level,
    receivedAt,
    timestamp = null,
    agent = null,
    text,
    duration = null,
}) {
    return {
        id,
        level,
        // Wall-clock arrival time, used for the visible clock column.
        at: receivedAt,
        // Backend-reported time, preferred when present.
        timestamp,
        agent,
        text,
        duration,
    };
}

function toNumberOrNull(value) {
    const numeric = Number(value);

    return Number.isFinite(numeric) ? numeric : null;
}

function clip(value, max) {
    const text = String(value ?? "");

    return text.length > max ? `${text.slice(0, max)}…` : text;
}

export function formatSeconds(seconds) {
    const numeric = Number(seconds);

    if (!Number.isFinite(numeric)) {
        return "";
    }

    if (numeric < 1) {
        return `${Math.round(numeric * 1000)}ms`;
    }

    if (numeric < 60) {
        return `${numeric.toFixed(1)}s`;
    }

    const minutes = Math.floor(numeric / 60);
    const rest = Math.round(numeric % 60);

    return `${minutes}m ${rest}s`;
}

/** Clock column: backend time wins, arrival time is the fallback. */
export function formatLineTime(line) {
    if (line.timestamp) {
        const parsed = Date.parse(line.timestamp);

        if (!Number.isNaN(parsed)) {
            return new Date(parsed).toLocaleTimeString([], {
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit",
                hour12: false,
            });
        }
    }

    return new Date(line.at).toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false,
    });
}

/**
 * Plain-text rendering of the console for the copy button.
 */
export function consoleToText(lines) {
    return lines
        .map((line) => {
            const time = formatLineTime(line);
            const agent = line.agent ? `[${line.agent}] ` : "";

            return `${time} ${agent}${line.text}`;
        })
        .join("\n");
}
