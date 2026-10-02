/**
 * Deterministic tests for the LoqAI SSE client and parser.
 *
 * These cover the defect that produced
 * `SSE read timed out [retrying in 2s attempt #4]`: a read timeout was
 * retried, and the retry started a second full workflow against the
 * shared controller.
 *
 * Run with: npm.cmd run test:sse
 *
 * No test framework is used, matching the existing
 * scripts/verify-voice-urls.mjs, so no dependency is added.
 */
import assert from "node:assert/strict";

import {
    createRequestId,
    DEFAULT_IDLE_TIMEOUT_MS,
    streamGenerate,
} from "../src/services/generate.js";
import {
    createSseParser,
    parsePayload,
} from "../src/lib/sse.js";

let passed = 0;
let failed = 0;

function test(name, fn) {
    try {
        const result = fn();

        if (result && typeof result.then === "function") {
            return result.then(
                () => {
                    passed += 1;
                    console.log(`  ok   ${name}`);
                },
                (error) => {
                    failed += 1;
                    console.error(`  FAIL ${name}`);
                    console.error(`       ${error.message}`);
                }
            );
        }

        passed += 1;
        console.log(`  ok   ${name}`);
    } catch (error) {
        failed += 1;
        console.error(`  FAIL ${name}`);
        console.error(`       ${error.message}`);
    }

    return Promise.resolve();
}

// ============================================================
// Fetch stub
// ============================================================

/**
 * Build a Response whose body emits the supplied chunks with optional
 * delays, so idle-timeout and heartbeat behaviour is observable
 * without real timers of long duration.
 */
function stubResponse(
    chunks,
    { delayMs = 0, ok = true, status = 200, hang = false } = {}
) {
    const encoder = new TextEncoder();
    let index = 0;

    return {
        ok,
        status,
        headers: new Map(),
        body: {
            getReader() {
                return {
                    read() {
                        if (index >= chunks.length) {
                            // `hang` models a dead socket: the read never
                            // settles and never yields another chunk, so
                            // only the idle watchdog can end the wait.
                            if (hang) {
                                return new Promise(() => {});
                            }

                            return Promise.resolve({
                                done: true,
                                value: undefined,
                            });
                        }

                        const chunk = chunks[index];
                        index += 1;

                        const value = encoder.encode(chunk);

                        if (delayMs > 0 && index < chunks.length) {
                            return new Promise((resolve) =>
                                setTimeout(
                                    () => resolve({ done: false, value }),
                                    delayMs
                                )
                            );
                        }

                        return Promise.resolve({ done: false, value });
                    },
                    releaseLock() {},
                };
            },
        },
        text: async () => "",
    };
}

function sse(payload) {
    return `data: ${JSON.stringify(payload)}\n\n`;
}

function agentFrame(agent, event, extra = {}) {
    return sse({ agent, event, ...extra });
}

function withFetch(response, capture) {
    const previous = globalThis.fetch;

    globalThis.fetch = async (url, init) => {
        if (capture) {
            capture.url = url;
            capture.init = init;
        }

        return response;
    };

    return () => {
        globalThis.fetch = previous;
    };
}

/** Collect every callback invocation into a log. */
function recorder() {
    const log = {
        opened: 0,
        accepted: [],
        heartbeats: [],
        agents: [],
        terminals: [],
        replies: [],
        errors: [],
        malformed: [],
        transportErrors: [],
    };

    return {
        log,
        handlers: {
            onOpen: () => {
                log.opened += 1;
            },
            onAccepted: (info) => log.accepted.push(info),
            onHeartbeat: (text) => log.heartbeats.push(text),
            onAgentEvent: (event) => log.agents.push(event),
            onTerminal: (terminal) => log.terminals.push(terminal),
            onReply: (message) => log.replies.push(message),
            onErrorEvent: (message, info) =>
                log.errors.push({ message, info }),
            onMalformed: (text) => log.malformed.push(text),
            onTransportError: (message) =>
                log.transportErrors.push(message),
        },
    };
}

// ============================================================
// Parser
// ============================================================

console.log("\nsse parser");

await test("parses a single complete frame", () => {
    const parser = createSseParser();
    const { payloads } = parser.push(sse({ event: "accepted" }));

    assert.equal(payloads.length, 1);
    assert.deepEqual(JSON.parse(payloads[0]), { event: "accepted" });
});

await test("reassembles a frame split across chunks", () => {
    const parser = createSseParser();
    const frame = sse({ event: "completed", success: true });

    assert.equal(parser.push(frame.slice(0, 12)).payloads.length, 0);
    assert.equal(parser.push(frame.slice(12)).payloads.length, 1);
});

await test("reports keep-alive comments separately, not as data", () => {
    const parser = createSseParser();
    const { payloads, comments } = parser.push(": keep-alive\n\n");

    assert.equal(comments.length, 1);
    assert.match(comments[0], /keep-alive/);

    // A keep-alive must never become a payload the UI can render.
    assert.equal(payloads.length, 0);
});

await test("handles a keep-alive batched with a real frame", () => {
    const parser = createSseParser();
    const { payloads, comments } = parser.push(
        `: keep-alive\n\n${agentFrame("Planner", "started")}`
    );

    assert.equal(comments.length, 1);
    assert.equal(payloads.length, 1);
});

await test("accepts CRLF framing", () => {
    const parser = createSseParser();
    const { payloads } = parser.push(
        'data: {"event":"accepted"}\r\n\r\n'
    );

    assert.equal(payloads.length, 1);
});

await test("flush recovers a truncated final frame", () => {
    const parser = createSseParser();

    parser.push('data: {"event":"completed"}');

    const tail = parser.flush();

    assert.equal(tail.length, 1);
});

await test("reports malformed JSON instead of throwing", () => {
    const result = parsePayload("{not json");

    assert.equal(result.ok, false);
    assert.equal(result.reason, "invalid-json");
});

await test("ignores a [DONE] sentinel", () => {
    const result = parsePayload("[DONE]");

    assert.equal(result.ok, false);
    assert.equal(result.reason, "done");
});

// ============================================================
// Request contract
// ============================================================

console.log("\nrequest contract");

await test("sends prompt and a stable request id", async () => {
    const capture = {};
    const restore = withFetch(
        stubResponse([sse({ event: "completed", success: true })]),
        capture
    );

    try {
        await streamGenerate({
            prompt: "Build a dashboard",
            requestId: "req-fixed-1",
        });

        const body = JSON.parse(capture.init.body);

        assert.equal(body.prompt, "Build a dashboard");
        assert.equal(body.request_id, "req-fixed-1");
        assert.equal(capture.init.method, "POST");
    } finally {
        restore();
    }
});

await test("generateRequestId produces unique ids", () => {
    const ids = new Set();

    for (let i = 0; i < 500; i += 1) {
        ids.add(createRequestId());
    }

    assert.equal(ids.size, 500);
});

await test("idle timeout defaults above the backend heartbeat", () => {
    // Backend heartbeats every 12s by default; the client watchdog must
    // be well beyond that or a healthy run could trip it.
    assert.ok(DEFAULT_IDLE_TIMEOUT_MS > 12_000);
});

// ============================================================
// Live delivery
// ============================================================

console.log("\nlive delivery");

await test("forwards agent events as they arrive", async () => {
    const { log, handlers } = recorder();

    const restore = withFetch(
        stubResponse([
            sse({ event: "accepted", request_id: "r1" }),
            agentFrame("Planner", "started"),
            agentFrame("Planner", "running"),
            agentFrame("Coder", "started"),
            sse({
                event: "completed",
                success: true,
                project: { success: true },
            }),
        ])
    );

    try {
        await streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            ...handlers,
        });

        assert.equal(log.agents.length, 3);
        assert.equal(log.agents[0].agent, "Planner");
        assert.equal(log.agents[2].agent, "Coder");

        assert.equal(log.terminals.length, 1);
        assert.equal(log.terminals[0].success, true);
    } finally {
        restore();
    }
});

await test("surfaces the acceptance event and its heartbeat interval", async () => {
    const { log, handlers } = recorder();

    const restore = withFetch(
        stubResponse([
            sse({ event: "accepted", request_id: "r1", heartbeat_interval: 12 }),
            sse({ event: "completed", success: true, project: {} }),
        ])
    );

    try {
        await streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            ...handlers,
        });

        assert.equal(log.accepted.length, 1);
        assert.equal(log.accepted[0].requestId, "r1");
        assert.equal(log.accepted[0].heartbeatInterval, 12);
    } finally {
        restore();
    }
});

await test("keep-alives are reported but never become agent events", async () => {
    const { log, handlers } = recorder();

    const restore = withFetch(
        stubResponse([
            agentFrame("Coder", "running"),
            ": keep-alive\n\n",
            ": keep-alive\n\n",
            sse({ event: "completed", success: true, project: {} }),
        ])
    );

    try {
        await streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            ...handlers,
        });

        assert.ok(log.heartbeats.length >= 1);

        // A keep-alive must not invent or advance an agent status.
        assert.equal(log.agents.length, 1);
        assert.equal(log.agents[0].event, "running");
        assert.equal(log.terminals.length, 1);
    } finally {
        restore();
    }
});

await test("a keep-alive arriving after the terminal frame does not reopen it", async () => {
    const { log, handlers } = recorder();

    const restore = withFetch(
        stubResponse([
            sse({ event: "completed", success: true, project: {} }),
            ": keep-alive\n\n",
            agentFrame("Reviewer", "running"),
        ])
    );

    try {
        await streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            ...handlers,
        });

        assert.equal(log.terminals.length, 1);
        assert.equal(log.agents.length, 0);
    } finally {
        restore();
    }
});

// ============================================================
// Failure handling
// ============================================================

console.log("\nfailure handling");

await test("reports an idle timeout instead of hanging", async () => {
    const { log, handlers } = recorder();

    // A single chunk, then a socket that never yields again: the
    // watchdog must fire rather than the read hanging forever.
    const restore = withFetch(
        stubResponse([agentFrame("Planner", "running")], {
            hang: true,
        })
    );

    try {
        const result = await streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            idleTimeoutMs: 40,
            ...handlers,
        });

        assert.equal(result.ok, false);
        assert.equal(result.idleTimedOut, true);
        assert.equal(log.transportErrors.length, 1);
        assert.match(
            log.transportErrors[0],
            /not restarted automatically/i
        );

        // No result may be invented for an interrupted run.
        assert.equal(log.terminals.length, 0);
    } finally {
        restore();
    }
});

await test("an idle timeout does not retry the request", async () => {
    let calls = 0;

    const previous = globalThis.fetch;

    globalThis.fetch = async () => {
        calls += 1;
        return stubResponse([agentFrame("Planner", "running")], {
            hang: true,
        });
    };

    try {
        await streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            idleTimeoutMs: 40,
        });

        // Exactly one attempt: a retry is what launched the duplicate
        // workflow in production.
        assert.equal(calls, 1);
    } finally {
        globalThis.fetch = previous;
    }
});

await test("keep-alives prevent a false idle timeout", async () => {
    const { log, handlers } = recorder();

    // Each gap is 25ms with a 60ms watchdog: without heartbeats this
    // would time out.
    const chunks = [];

    for (let i = 0; i < 6; i += 1) {
        chunks.push(": keep-alive\n\n");
    }

    chunks.push(sse({ event: "completed", success: true, project: {} }));

    const restore = withFetch(
        stubResponse(chunks, { delayMs: 25 })
    );

    try {
        const result = await streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            idleTimeoutMs: 60,
            ...handlers,
        });

        assert.equal(result.ok, true);
        assert.equal(log.transportErrors.length, 0);
        assert.equal(log.terminals.length, 1);
    } finally {
        restore();
    }
});

await test("surfaces a backend error frame with its code", async () => {
    const { log, handlers } = recorder();

    const restore = withFetch(
        stubResponse([
            sse({
                event: "error",
                code: "duplicate_request",
                message: "A LoqAI workflow is already running.",
                request_id: "r1",
            }),
        ])
    );

    try {
        const result = await streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            ...handlers,
        });

        assert.equal(result.ok, false);
        assert.equal(log.errors.length, 1);
        assert.equal(log.errors[0].info.code, "duplicate_request");
        assert.equal(log.terminals.length, 0);
    } finally {
        restore();
    }
});

await test("reports a stream that ends with no completion event", async () => {
    const { log, handlers } = recorder();

    const restore = withFetch(
        stubResponse([agentFrame("Coder", "running")])
    );

    try {
        const result = await streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            ...handlers,
        });

        assert.equal(result.ok, false);
        assert.equal(result.interrupted, true);
        assert.equal(log.terminals.length, 0);
        assert.match(log.transportErrors[0], /without a completion event/i);
    } finally {
        restore();
    }
});

await test("reports an HTTP error without inventing a result", async () => {
    const { log, handlers } = recorder();

    const restore = withFetch(
        stubResponse([], { ok: false, status: 503 })
    );

    try {
        const result = await streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            ...handlers,
        });

        assert.equal(result.ok, false);
        assert.equal(result.httpStatus, 503);
        assert.match(log.transportErrors[0], /HTTP 503/);
        assert.equal(log.terminals.length, 0);
    } finally {
        restore();
    }
});

await test("reports an unreachable backend", async () => {
    const { log, handlers } = recorder();

    const previous = globalThis.fetch;

    globalThis.fetch = async () => {
        throw new Error("ECONNREFUSED");
    };

    try {
        const result = await streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            ...handlers,
        });

        assert.equal(result.ok, false);
        assert.match(log.transportErrors[0], /Could not reach/i);
    } finally {
        globalThis.fetch = previous;
    }
});

await test("a malformed frame does not abort a healthy run", async () => {
    const { log, handlers } = recorder();

    const restore = withFetch(
        stubResponse([
            agentFrame("Planner", "started"),
            "data: {broken json\n\n",
            sse({ event: "completed", success: true, project: {} }),
        ])
    );

    try {
        const result = await streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            ...handlers,
        });

        assert.equal(result.ok, true);
        assert.equal(log.malformed.length, 1);
        assert.equal(log.terminals.length, 1);
    } finally {
        restore();
    }
});

await test("aborting reports cancellation and sends no result", async () => {
    const { log, handlers } = recorder();

    const controller = new AbortController();

    // A dead socket with a long watchdog, so only the abort can end it.
    const restore = withFetch(
        stubResponse([agentFrame("Planner", "running")], {
            hang: true,
        })
    );

    try {
        const pending = streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            signal: controller.signal,
            idleTimeoutMs: 60_000,
            ...handlers,
        });

        // Give the reader a moment to block, then cancel.
        await new Promise((resolve) => setTimeout(resolve, 10));

        controller.abort();

        const result = await pending;

        assert.equal(result.ok, false);
        assert.equal(result.aborted, true);

        // A cancelled run has no trustworthy result.
        assert.equal(log.terminals.length, 0);
    } finally {
        restore();
    }
});

// ============================================================
// Result handling
// ============================================================

console.log("\nresult handling");

await test("passes the real project card through unchanged", async () => {
    const project = {
        project_name: "Test Project",
        build_success: true,
        build_command: "npm run build",
        run_command: "npm run dev",
        tests_available: false,
        tests_passed: false,
        success: true,
    };

    const { log, handlers } = recorder();

    const restore = withFetch(
        stubResponse([sse({ event: "completed", success: true, project })])
    );

    try {
        await streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            ...handlers,
        });

        const card = log.terminals[0].project;

        assert.equal(card.build_command, "npm run build");
        assert.equal(card.run_command, "npm run dev");
        assert.equal(card.tests_available, false);

        // The client must not upgrade an unconfigured test suite.
        assert.equal(card.tests_passed, false);
    } finally {
        restore();
    }
});

await test("reports a backend failure as failure", async () => {
    const { log, handlers } = recorder();

    const restore = withFetch(
        stubResponse([
            sse({
                event: "failed",
                success: false,
                project: { success: false, errors: ["Executor failed"] },
            }),
        ])
    );

    try {
        const result = await streamGenerate({
            prompt: "Build something",
            requestId: "r1",
            ...handlers,
        });

        assert.equal(result.ok, true);
        assert.equal(log.terminals[0].success, false);
        assert.deepEqual(log.terminals[0].project.errors, [
            "Executor failed",
        ]);
    } finally {
        restore();
    }
});

await test("routes a chat reply to the reply callback", async () => {
    const { log, handlers } = recorder();

    const restore = withFetch(
        stubResponse([
            sse({
                event: "completed",
                success: true,
                data: { message: "I am LoqAI." },
            }),
        ])
    );

    try {
        const result = await streamGenerate({
            prompt: "Explain what LoqAI does.",
            requestId: "r1",
            ...handlers,
        });

        assert.equal(result.kind, "chat");
        assert.deepEqual(log.replies, ["I am LoqAI."]);
        assert.equal(log.terminals.length, 0);
    } finally {
        restore();
    }
});

// ============================================================
// Agent frames vs the terminal frame
//
// The backend reuses one vocabulary for both: agent lifecycle frames
// carry `agent` plus `event: started|running|completed|failed|error`,
// and the run's terminal frame carries `event: completed|failed` plus
// `project`/`workspace`/`files` and no `agent`.
//
// Routing on `event` alone made the first agent to finish look like the
// end of the run: the client stopped reading ~40s into a ~230s run and
// never received the project card. These tests pin the disambiguation.
// ============================================================

console.log("\nagent frames vs terminal frame");

await test(
    "an agent 'completed' frame is progress, not the run result",
    async () => {
        const { log, handlers } = recorder();

        const restore = withFetch(stubResponse([
            sse({ event: "accepted", request_id: "r1" }),
            sse({
                timestamp: "2026-10-02T05:15:14.780933+00:00",
                agent: "Planner",
                event: "completed",
                message: "",
                duration: 40,
            }),
            sse({
                event: "failed",
                success: false,
                project: { project_name: "Python", success: false },
                workspace: "C:/ws",
                files: [],
            }),
        ]));

        try {
            const result = await streamGenerate({
                prompt: "Build something",
                requestId: "r1",
                ...handlers,
            });

            assert.equal(result.kind, "workflow");
            assert.equal(log.terminals.length, 1);
            assert.equal(log.terminals[0].project.project_name, "Python");
            assert.equal(log.terminals[0].success, false);
        } finally {
            restore();
        }
    }
);

await test(
    "an agent 'failed' frame does not end the run as a backend error",
    async () => {
        const { log, handlers } = recorder();

        const restore = withFetch(stubResponse([
            sse({ timestamp: "t", agent: "Coder", event: "failed" }),
            sse({ timestamp: "t", agent: "Coder", event: "error" }),
            sse({
                event: "completed",
                success: true,
                project: { project_name: "Python", success: true },
                workspace: "C:/ws",
                files: ["main.py"],
            }),
        ]));

        try {
            const result = await streamGenerate({
                prompt: "Build something",
                requestId: "r1",
                ...handlers,
            });

            assert.equal(log.errors.length, 0);
            assert.equal(result.kind, "workflow");
            assert.equal(log.terminals.length, 1);
            assert.equal(log.terminals[0].success, true);
            assert.deepEqual(log.terminals[0].files, ["main.py"]);
        } finally {
            restore();
        }
    }
);

await test(
    "agent frames after the first are still delivered as progress",
    async () => {
        const { log, handlers } = recorder();

        const restore = withFetch(stubResponse([
            sse({ timestamp: "t", agent: "Planner", event: "completed" }),
            sse({ timestamp: "t", agent: "Workspace", event: "completed" }),
            sse({ timestamp: "t", agent: "Coder", event: "started" }),
            sse({
                event: "failed",
                success: false,
                project: { project_name: "Python", success: false },
                workspace: "C:/ws",
                files: [],
            }),
        ]));

        try {
            await streamGenerate({
                prompt: "Build something",
                requestId: "r1",
                ...handlers,
            });

            assert.equal(log.agents.length, 3);
            assert.equal(log.terminals.length, 1);
        } finally {
            restore();
        }
    }
);

// ============================================================

console.log(
    `\n${passed} passed, ${failed} failed\n`
);

process.exit(failed === 0 ? 0 : 1);

