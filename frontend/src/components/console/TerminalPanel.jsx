import { ArrowDownToLine, Ban, Trash2 } from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import CopyButton from "../ui/CopyButton";
import Tooltip from "../ui/Tooltip";
import { formatLineTime } from "../../lib/console";

/**
 * Execution console.
 *
 * Appends real backend output only. Nothing here synthesises shell
 * commands, build logs or success text: every line is derived from a
 * frame the backend sent, and an unreadable frame is shown as an
 * unreadable frame.
 *
 * Auto-scroll follows the tail only while the user is already at the
 * bottom, so scrolling up to inspect earlier output is never fought
 * by the view.
 */

const AUTOSCROLL_SLACK_PX = 48;

export default function TerminalPanel({
    lines,
    consoleText,
    running,
    phase,
    cleared,
    onClear,
}) {
    const scrollRef = useRef(null);
    const [pinned, setPinned] = useState(true);

    const handleScroll = useCallback(() => {
        const node = scrollRef.current;

        if (!node) return;

        const distance =
            node.scrollHeight - node.scrollTop - node.clientHeight;

        setPinned(distance <= AUTOSCROLL_SLACK_PX);
    }, []);

    // Scroll before paint so the console never visibly jumps.
    useLayoutEffect(() => {
        const node = scrollRef.current;

        if (node && pinned) {
            node.scrollTop = node.scrollHeight;
        }
    }, [lines, pinned]);

    useEffect(() => {
        setPinned(true);
    }, [cleared]);

    const hasOutput = lines.length > 0;

    return (
        <section
            className="panel console-panel"
            aria-label="Execution console"
        >
            <div className="console-header">
                <div className="console-title-group">
                    <h2 className="panel-title">Console</h2>

                    <span className="console-count">
                        {hasOutput
                            ? `${lines.length} ${lines.length === 1 ? "line" : "lines"}`
                            : "empty"}
                    </span>
                </div>

                <div className="console-actions">
                    {!pinned && hasOutput && (
                        <Tooltip
                            label="Jump to latest output"
                            side="bottom"
                        >
                            <button
                                type="button"
                                className="icon-button icon-button-sm"
                                onClick={() => {
                                    const node = scrollRef.current;

                                    if (node) {
                                        node.scrollTop =
                                            node.scrollHeight;
                                    }

                                    setPinned(true);
                                }}
                                aria-label="Jump to latest output"
                            >
                                <ArrowDownToLine size={14} />
                            </button>
                        </Tooltip>
                    )}

                    <CopyButton
                        value={consoleText}
                        label="Copy console output"
                        variant="quiet"
                    />

                    <Tooltip
                        label="Clear the visible console. Backend logs are not deleted."
                        side="bottom"
                    >
                        <button
                            type="button"
                            className="icon-button icon-button-sm"
                            onClick={onClear}
                            disabled={!hasOutput}
                            aria-label="Clear console output"
                        >
                            <Trash2 size={14} />
                        </button>
                    </Tooltip>
                </div>
            </div>

            <div
                className="console-body"
                ref={scrollRef}
                onScroll={handleScroll}
                role="log"
                aria-live="polite"
                aria-relevant="additions text"
                tabIndex={0}
            >
                {!hasOutput ? (
                    <ConsoleEmpty phase={phase} />
                ) : (
                    <ol className="console-lines">
                        {lines.map((line) => (
                            <li
                                key={line.id}
                                className={`console-line console-${line.level}`}
                            >
                                <span className="console-time">
                                    {formatLineTime(line)}
                                </span>

                                {line.agent ? (
                                    <span className="console-agent">
                                        {line.agent}
                                    </span>
                                ) : (
                                    <span className="console-agent console-agent-empty">
                                        —
                                    </span>
                                )}

                                <span className="console-text">
                                    {line.text}
                                </span>
                            </li>
                        ))}
                    </ol>
                )}
            </div>

            <p className="console-footer">
                {running
                    ? "Stream open. The backend emits agent events over SSE."
                    : hasOutput
                        ? "Stream closed."
                        : "Output appears here when LoqAI reports it."}
            </p>
        </section>
    );
}

function ConsoleEmpty({ phase }) {
    return (
        <div className="console-empty">
            <Ban size={20} aria-hidden="true" />

            <p className="console-empty-title">
                No output yet
            </p>

            <p className="console-empty-body">
                {phase === "idle"
                    ? "Submit a task and every event the LoqAI backend reports will stream here with timestamps."
                    : "Waiting for the first frame from POST /api/generate-stream."}
            </p>
        </div>
    );
}
