import { Check, Copy } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import Tooltip from "./Tooltip";

/**
 * Copy-to-clipboard button.
 *
 * Uses the async Clipboard API where available and falls back to a
 * hidden textarea + execCommand, because `127.0.0.1` is a secure
 * context but some Windows browsers still refuse the async API
 * outside a user gesture. Reports the real outcome, so a failed copy
 * never shows a success tick.
 */
export default function CopyButton({
    value,
    label = "Copy",
    size = 14,
    variant = "ghost",
    className = "",
}) {
    const [state, setState] = useState("idle");
    const timerRef = useRef(null);

    useEffect(
        () => () => {
            if (timerRef.current) clearTimeout(timerRef.current);
        },
        []
    );

    const copy = useCallback(
        async (event) => {
            event.stopPropagation();

            if (!value) return;

            const ok = await writeToClipboard(value);

            setState(ok ? "copied" : "failed");

            if (timerRef.current) clearTimeout(timerRef.current);

            timerRef.current = setTimeout(() => setState("idle"), 1800);
        },
        [value]
    );

    const copied = state === "copied";

    return (
        <Tooltip
            label={
                state === "copied"
                    ? "Copied"
                    : state === "failed"
                        ? "Copy failed"
                        : label
            }
        >
            <button
                type="button"
                className={`copy-button copy-button-${variant} ${className} ${
                    state === "copied" ? "is-copied" : ""
                } ${state === "failed" ? "is-failed" : ""}`}
                onClick={copy}
                aria-label={label}
                disabled={!value}
            >
                {copied ? (
                    <Check size={size} aria-hidden="true" />
                ) : (
                    <Copy size={size} aria-hidden="true" />
                )}
            </button>
        </Tooltip>
    );
}

export async function writeToClipboard(text) {
    const value = String(text ?? "");

    if (!value) return false;

    if (navigator.clipboard?.writeText) {
        try {
            await navigator.clipboard.writeText(value);

            return true;
        } catch {
            // Fall through to the legacy path.
        }
    }

    try {
        const area = document.createElement("textarea");

        area.value = value;
        area.setAttribute("readonly", "");
        area.style.position = "fixed";
        area.style.opacity = "0";
        area.style.pointerEvents = "none";

        document.body.appendChild(area);
        area.select();

        const ok = document.execCommand("copy");

        document.body.removeChild(area);

        return ok;
    } catch {
        return false;
    }
}
