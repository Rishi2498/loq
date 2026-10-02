// ============================================================
// SSE stream parser
//
// LoqAI's backend frames every message as `data: {json}\n\n`
// (see backend/api/routes.py generate_stream). This parser is
// deliberately tolerant because a dropped connection or a proxy
// can deliver partial frames:
//
//   - frames split across TCP/stream chunks are buffered until the
//     blank-line terminator arrives
//   - `data:` may carry more than one line (spec allows it)
//   - comment lines (`:` keep-alives) are ignored
//   - a bare JSON object with no `data:` prefix is still accepted,
//     matching the previous frontend behaviour
//   - malformed JSON is reported, never thrown, so one bad frame
//     cannot abort an otherwise healthy run
// ============================================================

const DONE_SENTINELS = new Set(["[DONE]", "DONE"]);

/**
 * Incremental SSE parser. Feed it string chunks; it returns the
 * payload strings of any frames that completed in that chunk.
 */
export function createSseParser() {
    let buffer = "";

    return {
        /**
         * @param {string} chunk raw text from the response stream
         * @returns {{ payloads: string[], comments: string[] }}
         */
        push(chunk) {
            buffer += chunk;

            const payloads = [];
            const comments = [];

            // A frame ends at a blank line (\n\n or \r\n\r\n).
            const FRAME_BOUNDARY = /(\r?\n){2}/;

            let match;

            while ((match = FRAME_BOUNDARY.exec(buffer)) !== null) {
                const frame = buffer.slice(0, match.index);
                buffer = buffer.slice(match.index + match[0].length);

                const { data, comment } = readFrame(frame);

                if (comment) {
                    comments.push(comment);
                    continue;
                }

                if (data) {
                    payloads.push(data);
                }
            }

            return { payloads, comments };
        },

        /**
         * Anything left once the stream closes. The backend always
         * terminates its last frame with a blank line, but a
         * truncated response can leave a tail without one.
         */
        flush() {
            const tail = buffer.trim();

            buffer = "";

            if (!tail) {
                return [];
            }

            const { data, comment } = readFrame(tail);

            if (comment || !data) {
                return [];
            }

            return [data];
        },
    };
}

/**
 * Split one SSE frame into its data payload and any comment text.
 */
function readFrame(frame) {
    const dataLines = [];
    const comments = [];

    for (const rawLine of frame.split(/\r?\n/)) {
        const line = rawLine.trimEnd();

        if (!line) {
            continue;
        }

        // Comment / keep-alive line.
        if (line.startsWith(":")) {
            comments.push(line.slice(1).trim());
            continue;
        }

        const colon = line.indexOf(":");
        const field = colon === -1 ? line : line.slice(0, colon);
        let value = colon === -1 ? "" : line.slice(colon + 1);

        if (value.startsWith(" ")) {
            value = value.slice(1);
        }

        if (field === "data") {
            dataLines.push(value);
        }

        // `event:`, `id:` and `retry:` carry no meaning for LoqAI:
        // the payload itself identifies the event type.
    }

    return {
        data: dataLines.join("\n"),
        comment: comments.join(" ").trim(),
    };
}

/**
 * Parse a single SSE payload into a JSON event.
 *
 * @returns {{ ok: true, event: object }
 *          | { ok: false, reason: string, raw: string }}
 */
export function parsePayload(payload) {
    const raw = String(payload ?? "").trim();

    if (!raw) {
        return { ok: false, reason: "empty", raw: "" };
    }

    if (DONE_SENTINELS.has(raw)) {
        return { ok: false, reason: "done", raw };
    }

    try {
        const parsed = JSON.parse(raw);

        if (parsed && typeof parsed === "object") {
            return { ok: true, event: parsed };
        }

        return { ok: false, reason: "not-an-object", raw };
    } catch {
        return { ok: false, reason: "invalid-json", raw };
    }
}

/**
 * Human-readable explanation for an unparseable payload, used by
 * the console so malformed frames are visible instead of silent.
 */
export function describeParseFailure(failure) {
    switch (failure.reason) {
        case "empty":
            return "Empty event frame received.";

        case "done":
            return null; // Normal stream terminator, not a problem.

        case "invalid-json":
            return `Malformed event (invalid JSON): ${truncate(failure.raw, 200)}`;

        case "not-an-object":
            return `Unexpected event payload: ${truncate(failure.raw, 200)}`;

        default:
            return `Unreadable event: ${truncate(failure.raw, 200)}`;
    }
}

function truncate(value, max) {
    const text = String(value ?? "");

    return text.length > max ? `${text.slice(0, max)}…` : text;
}
