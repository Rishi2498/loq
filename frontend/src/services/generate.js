import { BACKEND_URL } from "./api.js";
import {
    createSseParser,
    describeParseFailure,
    parsePayload,
} from "../lib/sse.js";

// ============================================================
// LoqAI streaming client
//
// Owns the single network contract with the backend:
//   POST /api/generate-stream   { prompt }  ->  SSE
//
// The backend accepts `prompt` or `user_request`
// (backend/api/routes.py generate_stream); `prompt` is sent, which
// is what the existing frontend used and what the route prefers.
//
// Nothing in this module decides success. It reports exactly the
// frames the backend produced and surfaces transport failures with
// enough detail for the UI to explain them.
// ============================================================

export const STREAM_ENDPOINT = "/api/generate-stream";

/**
 * Idle window before the stream is treated as dead.
 *
 * A LoqAI agent can spend a long time inside one blocking Ollama
 * call. The backend therefore emits `: keep-alive` comments every
 * `SSE_HEARTBEAT_INTERVAL` seconds (12s by default). This watchdog
 * is deliberately much longer than that interval so a healthy run
 * can never trip it, while a genuinely dead socket is still reported
 * instead of hanging forever.
 */
export const DEFAULT_IDLE_TIMEOUT_MS = 90_000;

/**
 * Default per-request id.
 *
 * The backend uses this to refuse a duplicate submission instead of
 * starting a second workflow. The UI also blocks a double submit, so
 * this mainly protects against a resubmit of the same logical task.
 */
export function createRequestId() {
    if (globalThis.crypto?.randomUUID) {
        return globalThis.crypto.randomUUID();
    }

    return `req-${Date.now().toString(36)}-${Math.random()
        .toString(36)
        .slice(2, 10)}`;
}

/**
 * Callback contract:
 *   onOpen()                     response headers received
 *   onAccepted(info)             backend acknowledged the request
 *   onHeartbeat()                a `: keep-alive` comment arrived
 *   onAgentEvent(event)          a raw frame carrying `agent`
 *   onTerminal(terminal)         completed/failed project event
 *   onReply(message)             conversational reply (data.message)
 *   onErrorEvent(error)          backend `event: "error"` frame
 *   onMalformed(frame)           unparseable frame
 *   onTransportError(error)      HTTP, network, abort or idle failure
 */
export async function streamGenerate({
    prompt,
    requestId,
    signal,
    idleTimeoutMs = DEFAULT_IDLE_TIMEOUT_MS,
    onOpen,
    onAccepted,
    onHeartbeat,
    onAgentEvent,
    onTerminal,
    onReply,
    onErrorEvent,
    onMalformed,
    onTransportError,
}) {
    const url = `${BACKEND_URL}${STREAM_ENDPOINT}`;

    let response;

    try {
        response = await fetch(url, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                Accept: "text/event-stream",
            },
            body: JSON.stringify({ prompt, request_id: requestId }),
            signal,
        });
    } catch (error) {
        // AbortError is user intent, surfaced by the caller.
        if (error?.name !== "AbortError") {
            onTransportError?.(describeNetworkError(url, error));
        }

        return { ok: false, aborted: false };
    }

    if (!response.ok) {
        onTransportError?.(
            await describeHttpError(response)
        );

        return { ok: false, aborted: false, httpStatus: response.status };
    }

    if (!response.body) {
        onTransportError?.(
            "The backend returned an empty response body, so no events could be read."
        );

        return { ok: false, aborted: false };
    }

    onOpen?.();

    const parser = createSseParser();
    const reader = response.body.getReader();
    const decoder = new TextDecoder();

    let terminal = null;
    let reply = "";
    let backendError = null;

    try {
        for (;;) {
            // -----------------------------------------
            // Idle watchdog
            //
            // Any bytes at all reset the timer, and the backend
            // sends a keep-alive comment every ~12s, so a working
            // agent never trips this. If it does fire, the socket
            // is genuinely dead: report it and stop. There is
            // deliberately no automatic retry, because a retry
            // after a read timeout is what previously launched a
            // second full workflow against the shared controller.
            // -----------------------------------------

            const result = await readWithIdleTimeout(
                reader,
                idleTimeoutMs,
                signal
            );

            if (result.timedOut) {
                onTransportError?.(describeIdleTimeout(idleTimeoutMs));

                return { ok: false, aborted: false, idleTimedOut: true };
            }

            if (result.aborted) {
                return { ok: false, aborted: true };
            }

            const { done, value } = result;

            if (done) {
                break;
            }

            // `stream: true` keeps multi-byte characters intact when a
            // split falls mid-codepoint.
            const text = decoder.decode(value, { stream: true });

            const { payloads, comments } = parser.push(text);

            // Keep-alives prove liveness without carrying data, so they
            // never reach the console or any agent status.
            if (comments.length > 0) {
                onHeartbeat?.(comments[comments.length - 1]);
            }

            for (const payload of payloads) {
                const parsed = parsePayload(payload);

                if (!parsed.ok) {
                    const description = describeParseFailure(parsed);

                    if (description) {
                        onMalformed?.(description);
                    }

                    continue;
                }

                route(parsed.event);
            }

            // The backend may stop after its only remaining signal is a
            // keep-alive and the socket closing, so stop reading once a
            // terminal frame has been seen.
            if (terminal || backendError) {
                break;
            }
        }

        // Final decode pass and any tail left by a truncated frame.
        const tail = decoder.decode();

        if (tail) {
            for (const payload of parser.push(tail).payloads) {
                const parsed = parsePayload(payload);

                if (parsed.ok) {
                    route(parsed.event);
                }
            }
        }

        for (const payload of parser.flush()) {
            const parsed = parsePayload(payload);

            if (parsed.ok) {
                route(parsed.event);
            }
        }
    } catch (error) {
        if (error?.name === "AbortError") {
            return { ok: false, aborted: true };
        }

        onTransportError?.(
            `The event stream ended unexpectedly after the response started. ${error?.message || ""}`.trim()
        );

        return { ok: false, aborted: false, interrupted: true };
    } finally {
        reader.releaseLock?.();
    }

    if (backendError) {
        onErrorEvent?.(backendError.message, backendError);

        return { ok: false, aborted: false, backendError };
    }

    if (reply) {
        onReply?.(reply);

        return { ok: true, kind: "chat", reply };
    }

    if (!terminal) {
        onTransportError?.(
            "The stream closed without a completion event, so the run's result is unknown."
        );

        return { ok: false, aborted: false, interrupted: true };
    }

    onTerminal?.(terminal);

    return {
        ok: true,
        kind: "workflow",
        terminal,
    };

    // -------------------------------------------------------

    function route(event) {
        const kind = String(event.event || "").toLowerCase();

        // Agent lifecycle frames reuse the terminal vocabulary
        // ("started" / "running" / "completed" / "failed" / "error") but
        // always carry the emitting `agent`, and never carry `project`,
        // `workspace` or `files`. The terminal frame is the inverse: it
        // has those result fields and no `agent`.
        //
        // This check must come first. Without it the first agent to
        // finish (Planner, typically ~40s into a run) is mistaken for the
        // run's own completion, the reader stops early, and the real
        // result and project card never arrive.
        if (event.agent) {
            onAgentEvent?.(event);

            return;
        }

        if (kind === "accepted") {
            // The backend acknowledged the request and is about to
            // start the pipeline. Carries no agent status.
            onAccepted?.({
                requestId: event.request_id || requestId,
                heartbeatInterval:
                    typeof event.heartbeat_interval === "number"
                        ? event.heartbeat_interval
                        : null,
            });

            return;
        }

        if (kind === "error") {
            backendError = {
                message:
                    firstMessage(event) ||
                    "The LoqAI backend reported an error.",
                code: event.code || "",
                requestId: event.request_id || "",
            };

            return;
        }

        if (kind === "completed" || kind === "failed") {
            // Chat replies arrive as a completed event carrying only
            // `data.message`, with no project.
            const message = firstMessage(event);

            if (!event.project && message) {
                reply = message;

                return;
            }

            terminal = {
                success:
                    event.success === undefined
                        ? kind === "completed"
                        : Boolean(event.success),
                project:
                    event.project && typeof event.project === "object"
                        ? event.project
                        : null,
                workspace: typeof event.workspace === "string" ? event.workspace : "",
                files: Array.isArray(event.files) ? event.files : [],
                message,
            };

            return;
        }
    }
}

/**
 * Read one chunk, failing if nothing arrives within `idleTimeoutMs`.
 *
 * Resolves to `{ timedOut }`, `{ aborted }` or the reader's own
 * `{ done, value }`, so the caller can tell the three cases apart
 * without inspecting exceptions.
 */
async function readWithIdleTimeout(reader, idleTimeoutMs, signal) {
    if (!Number.isFinite(idleTimeoutMs) || idleTimeoutMs <= 0) {
        // No watchdog requested.
        return reader.read();
    }

    let timer;
    let onExternalAbort;

    const idle = new Promise((resolve) => {
        timer = setTimeout(
            () => resolve({ timedOut: true }),
            idleTimeoutMs
        );
    });

    const cancellation = new Promise((resolve) => {
        if (!signal) {
            return;
        }

        if (signal.aborted) {
            resolve({ aborted: true });
            return;
        }

        onExternalAbort = () => resolve({ aborted: true });

        signal.addEventListener("abort", onExternalAbort, {
            once: true,
        });
    });

    try {
        return await Promise.race([
            reader.read(),
            idle,
            cancellation,
        ]);
    } finally {
        clearTimeout(timer);

        if (onExternalAbort && signal) {
            signal.removeEventListener("abort", onExternalAbort);
        }
    }
}

function describeIdleTimeout(idleTimeoutMs) {
    const seconds = Math.round(idleTimeoutMs / 1000);

    return (
        `No data arrived from the LoqAI backend for ${seconds}s, so the ` +
        `stream was closed. The run was not restarted automatically, ` +
        `because retrying could start a second workflow against the ` +
        `shared controller. Check the backend, then submit again.`
    );
}

function firstMessage(event) {
    for (const candidate of [event.data?.message, event.message, event.detail]) {
        if (typeof candidate === "string" && candidate.trim()) {
            return candidate.trim();
        }
    }

    return "";
}

function describeNetworkError(url, error) {
    return (
        `Could not reach the LoqAI backend at ${url}. ` +
        `Check that the backend is running, then try again. ` +
        `(${error?.message || "network error"})`
    );
}

async function describeHttpError(response) {
    // The API registers handlers that return `detail`, but a proxy or
    // crash can produce HTML or an empty body, so read defensively.
    let detail = "";

    try {
        const body = await response.text();

        if (body) {
            try {
                const parsed = JSON.parse(body);

                detail =
                    (typeof parsed.detail === "string" && parsed.detail) ||
                    (typeof parsed.message === "string" && parsed.message) ||
                    "";
            } catch {
                detail = body.slice(0, 200);
            }
        }
    } catch {
        // Body already consumed or unreadable; the status alone is enough.
    }

    return (
        `The backend returned HTTP ${response.status}` +
        (detail ? `: ${detail}` : ".")
    );
}
