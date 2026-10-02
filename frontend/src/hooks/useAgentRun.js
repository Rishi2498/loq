import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { createRequestId, streamGenerate } from "../services/generate";
import {
    MAX_CONSOLE_LINES,
    consoleToText,
    linesFromPayload,
} from "../lib/console";
import {
    buildTimeline,
    isBufferedStream,
    summariseTimeline,
} from "../lib/pipeline";
import { normaliseProject } from "../lib/project";

/**
 * Elapsed run duration in ms, ticking once a second while running so
 * the shell can show live progress rather than a frozen value.
 *
 * `Date.now()` is not reactive, so a plain `useMemo` would only update
 * when some other state changed.
 */
function useElapsed(startedAt, finishedAt) {
    const [now, setNow] = useState(() => Date.now());

    useEffect(() => {
        if (startedAt == null || finishedAt != null) {
            return;
        }

        setNow(Date.now());

        const timer = setInterval(() => setNow(Date.now()), 1000);

        return () => clearInterval(timer);
    }, [startedAt, finishedAt]);

    return useMemo(() => {
        if (startedAt == null) {
            return null;
        }

        return Math.max(0, (finishedAt ?? now) - startedAt);
    }, [startedAt, finishedAt, now]);
}

/**
 * Phase of the visible run. Deliberately distinct from the backend's
 * own statuses so the shell can render transport state without
 * guessing at workflow state.
 */
export const RUN_PHASE = {
    IDLE: "idle",
    RUNNING: "running",
    SUCCEEDED: "succeeded",
    FAILED: "failed",
    CANCELLED: "cancelled",
    INTERRUPTED: "interrupted",
};

/**
 * Owns one LoqAI run end to end: submission, SSE consumption,
 * duplicate-submit protection, cancellation and the derived views the
 * UI renders (timeline, console lines, project card).
 *
 * All network interaction lives in services/generate.js; all shape
 * derivation lives in lib/. This hook only sequences them.
 */
export default function useAgentRun({ onReply } = {}) {
    const [phase, setPhase] = useState(RUN_PHASE.IDLE);
    const [prompt, setPrompt] = useState(null);
    const [reply, setReply] = useState(null);
    const [project, setProject] = useState(null);
    const [events, setEvents] = useState([]);
    const [lines, setLines] = useState([]);
    const [error, setError] = useState(null);
    const [warnings, setWarnings] = useState([]);
    const [startedAt, setStartedAt] = useState(null);
    const [finishedAt, setFinishedAt] = useState(null);
    const [buffered, setBuffered] = useState(false);
    const [requestId, setRequestId] = useState(null);
    const [lastEventAt, setLastEventAt] = useState(null);

    const controllerRef = useRef(null);
    const lineIdRef = useRef(0);
    const runIdRef = useRef(0);
    const firstAgentEventAtRef = useRef(null);
    const replyHandlerRef = useRef(onReply);

    replyHandlerRef.current = onReply;

    // Stop any audio and abort an in-flight request on unmount.
    useEffect(() => {
        return () => {
            controllerRef.current?.abort();
        };
    }, []);

    const running = phase === RUN_PHASE.RUNNING;

    const submit = useCallback(
        async (text) => {
            const value = String(text ?? "").trim();

            // Guard: an empty prompt is a validation error handled by the
            // composer, and a second submit while running is refused.
            if (!value || controllerRef.current) {
                return false;
            }

            const runId = runIdRef.current + 1;

            runIdRef.current = runId;

            const controller = new AbortController();

            controllerRef.current = controller;

            lineIdRef.current = 0;
            firstAgentEventAtRef.current = null;

            const beganAt = Date.now();

            setPhase(RUN_PHASE.RUNNING);
            setPrompt(value);
            setReply(null);
            setProject(null);
            setEvents([]);
            setLines([]);
            setError(null);
            setWarnings([]);
            setBuffered(false);
            setStartedAt(beganAt);
            setFinishedAt(null);
            setRequestId(null);
            setLastEventAt(beganAt);

            const isCurrent = () => runIdRef.current === runId;

            const appendLines = (payloads, receivedAt) => {
                const additions = [];

                for (const payload of payloads) {
                    lineIdRef.current += 1;

                    additions.push(
                        ...linesFromPayload(payload, lineIdRef.current, receivedAt)
                    );
                }

                if (!additions.length) {
                    return;
                }

                setLines((previous) => {
                    const next = [...previous, ...additions];

                    return next.length > MAX_CONSOLE_LINES
                        ? next.slice(next.length - MAX_CONSOLE_LINES)
                        : next;
                });
            };

            // One id per run. The backend refuses a duplicate id rather
            // than starting a second workflow, so a resubmit of the same
            // logical task can never double-run the pipeline.
            const requestId = createRequestId();

            setRequestId(requestId);

            const result = await streamGenerate({
                prompt: value,
                requestId,
                signal: controller.signal,
                onAccepted: () => {
                    if (!isCurrent()) return;

                    appendLines(
                        [
                            JSON.stringify({
                                event: "info",
                                message: `Request accepted (id ${requestId}). The pipeline is running server-side.`,
                            }),
                        ],
                        Date.now()
                    );
                },
                onHeartbeat: () => {
                    // Proof of liveness only. Deliberately not logged:
                    // keep-alives are transport noise, not console output.
                    setLastEventAt(Date.now());
                },
                onOpen: () => {
                    if (!isCurrent()) return;

                    // Recorded as a real event: the request reached the
                    // backend. No agent outcome is implied.
                    appendLines(
                        [
                            JSON.stringify({
                                event: "info",
                                message:
                                    "Request accepted by the LoqAI backend. The pipeline runs server-side.",
                            }),
                        ],
                        Date.now()
                    );
                },
                onAgentEvent: (event) => {
                    if (!isCurrent()) return;

                    const receivedAt = Date.now();

                    if (firstAgentEventAtRef.current == null) {
                        firstAgentEventAtRef.current = receivedAt;
                        setBuffered(
                            isBufferedStream(beganAt, receivedAt)
                        );
                    }

                    setEvents((previous) => [...previous, event]);
                    setLastEventAt(receivedAt);
                    appendLines([JSON.stringify(event)], receivedAt);
                },
                onTerminal: (terminal) => {
                    if (!isCurrent()) return;

                    const receivedAt = Date.now();

                    appendLines([JSON.stringify({ event: terminal.success ? "completed" : "failed", project: terminal.project, workspace: terminal.workspace })], receivedAt);

                    setProject(normaliseProject(terminal.project));
                    setPhase(
                        terminal.success
                            ? RUN_PHASE.SUCCEEDED
                            : RUN_PHASE.FAILED
                    );
                    setFinishedAt(receivedAt);
                },
                onReply: (message) => {
                    if (!isCurrent()) return;

                    setReply(message);
                    setPhase(RUN_PHASE.SUCCEEDED);
                    setFinishedAt(Date.now());
                    replyHandlerRef.current?.(message);
                },
                onErrorEvent: (message, info = {}) => {
                    if (!isCurrent()) return;

                    setError(
                        info.code === "duplicate_request"
                            ? `${message} No second workflow was started.`
                            : message
                    );
                    setPhase(RUN_PHASE.FAILED);
                    setFinishedAt(Date.now());

                    appendLines(
                        [
                            JSON.stringify({
                                event: "error",
                                message,
                            }),
                        ],
                        Date.now()
                    );
                },
                onMalformed: (description) => {
                    if (!isCurrent()) return;

                    setWarnings((previous) => [...previous, description]);
                },
                onTransportError: (message) => {
                    if (!isCurrent()) return;

                    setError(message);
                    setPhase(RUN_PHASE.INTERRUPTED);
                    setFinishedAt(Date.now());
                },
            });

            if (controllerRef.current === controller) {
                controllerRef.current = null;
            }

            return result.ok;
        },
        []
    );

    const cancel = useCallback(() => {
        const controller = controllerRef.current;

        if (!controller) {
            return;
        }

        controller.abort();
        controllerRef.current = null;

        // A cancelled run has no trustworthy result, so no stage is
        // promoted to a completed state here.
        setPhase(RUN_PHASE.CANCELLED);
        setFinishedAt(Date.now());
        setWarnings((previous) => [
            ...previous,
            "Run cancelled from the interface. The backend workflow was not allowed to report a result.",
        ]);
    }, []);

    const reset = useCallback(() => {
        controllerRef.current?.abort();
        controllerRef.current = null;

        runIdRef.current += 1;

        setPhase(RUN_PHASE.IDLE);
        setPrompt(null);
        setReply(null);
        setProject(null);
        setEvents([]);
        setLines([]);
        setError(null);
        setWarnings([]);
        setStartedAt(null);
        setFinishedAt(null);
        setBuffered(false);
        setRequestId(null);
        setLastEventAt(null);
    }, []);

    /**
     * Clear only what is on screen. Backend logs are untouched, and the
     * timeline and project result are preserved so clearing the console
     * never hides the outcome of a run.
     */
    const clearConsole = useCallback(() => {
        setLines([]);
    }, []);

    const timeline = useMemo(
        () => buildTimeline(events, { inFlight: running }),
        [events, running]
    );

    const summary = useMemo(() => summariseTimeline(timeline), [timeline]);

    const consoleText = useMemo(() => consoleToText(lines), [lines]);

    const elapsed = useElapsed(startedAt, finishedAt);

    return {
        phase,
        running,
        prompt,
        reply,
        project,
        events,
        lines,
        consoleText,
        error,
        warnings,
        buffered,
        timeline,
        summary,
        startedAt,
        finishedAt,
        elapsed,
        requestId,
        lastEventAt,
        submit,
        cancel,
        reset,
        clearConsole,
    };
}
