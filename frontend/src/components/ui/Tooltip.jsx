import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Accessible tooltip for icon-only controls.
 *
 * Implemented on top of the native `title` attribute so keyboard and
 * assistive-technology users get the same information, with a styled
 * tooltip layered on top for pointer users. Nothing is rendered into
 * the DOM until the control is hovered or focused.
 */
export default function Tooltip({ label, side = "top", children, disabled }) {
    const [visible, setVisible] = useState(false);
    const timerRef = useRef(null);

    const show = useCallback(() => {
        if (disabled || !label) return;

        // Small delay keeps tooltips from flickering while the pointer
        // crosses a row of adjacent icon buttons.
        timerRef.current = setTimeout(() => setVisible(true), 220);
    }, [disabled, label]);

    const hide = useCallback(() => {
        if (timerRef.current) {
            clearTimeout(timerRef.current);
            timerRef.current = null;
        }

        setVisible(false);
    }, []);

    useEffect(() => () => {
        if (timerRef.current) clearTimeout(timerRef.current);
    }, []);

    if (!label) {
        return children;
    }

    return (
        <span
            className="tooltip-anchor"
            onPointerEnter={show}
            onPointerLeave={hide}
            onPointerDown={hide}
            onFocusCapture={show}
            onBlurCapture={hide}
        >
            {children}

            <span
                role="tooltip"
                className={`tooltip tooltip-${side}${visible ? " is-visible" : ""}`}
                aria-hidden="true"
            >
                {label}
            </span>
        </span>
    );
}
