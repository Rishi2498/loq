import { useEffect, useRef, useState } from "react";

import { BACKEND_URL } from "../services/api";

/**
 * Backend connectivity probe.
 *
 * Reads the real endpoints the backend exposes:
 *   GET /health        -> { status, service }
 *   GET /voice/health  -> { stt, tts_service, tts_url }
 *   GET /api/status    -> { pipeline, metrics, events }
 *
 * Nothing here is faked: an unreachable backend reports "offline",
 * and a voice service that is not running reports "unavailable".
 */

export const CONNECTION = {
    CHECKING: "checking",
    ONLINE: "online",
    DEGRADED: "degraded",
    OFFLINE: "offline",
};

const POLL_MS = 20000;
const PROBE_TIMEOUT_MS = 4000;

export default function useBackendStatus({ active = true, pollMs = POLL_MS } = {}) {
    const [state, setState] = useState({
        connection: CONNECTION.CHECKING,
        service: "",
        version: "",
        voice: "unknown",
        voiceDetail: "",
        pipeline: [],
        checkedAt: null,
    });

    useEffect(() => {
        if (!active) {
            return undefined;
        }

        let timer = null;
        let cancelled = false;

        async function probe() {
            try {
                const health = await getJson(`${BACKEND_URL}/health`);

                if (cancelled) return;

                const healthy =
                    health?.status === "healthy" || health?.status === "running";

                // Voice and pipeline detail are supporting information:
                // their failure must never turn a healthy backend red.
                const [voice, status] = await Promise.all([
                    getJson(`${BACKEND_URL}/voice/health`).catch(() => null),
                    getJson(`${BACKEND_URL}/api/status`).catch(() => null),
                ]);

                if (cancelled) return;

                setState({
                    connection: healthy
                        ? CONNECTION.ONLINE
                        : CONNECTION.DEGRADED,
                    service: health?.service || "LoqAI API",
                    version: health?.version || "",
                    voice: readVoice(voice),
                    voiceDetail: voice?.tts_url || "",
                    pipeline: readPipeline(status),
                    checkedAt: Date.now(),
                });
            } catch {
                if (cancelled) return;

                setState((previous) => ({
                    ...previous,
                    connection: CONNECTION.OFFLINE,
                    checkedAt: Date.now(),
                }));
            }

            if (!cancelled) {
                timer = setTimeout(probe, pollMs);
            }
        }

        probe();

        return () => {
            cancelled = true;

            if (timer) {
                clearTimeout(timer);
            }
        };
    }, [active, pollMs]);

    return state;
}

async function getJson(url) {
    const controller = new AbortController();

    const timer = setTimeout(() => controller.abort(), PROBE_TIMEOUT_MS);

    try {
        const response = await fetch(url, {
            signal: controller.signal,
            headers: { Accept: "application/json" },
        });

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }

        return await response.json();
    } finally {
        clearTimeout(timer);
    }
}

function readVoice(voice) {
    if (!voice) {
        return "unknown";
    }

    if (voice.tts_service === "reachable") {
        return "ready";
    }

    if (voice.stt === "ready") {
        return "stt-only";
    }

    return "unavailable";
}

function readPipeline(status) {
    const pipeline = status?.pipeline;

    if (!pipeline) {
        return [];
    }

    if (Array.isArray(pipeline)) {
        return pipeline
            .map((entry) => entry?.name)
            .filter((name) => typeof name === "string");
    }

    if (Array.isArray(pipeline.agents)) {
        return pipeline.agents
            .map((entry) => entry?.name ?? entry)
            .filter((name) => typeof name === "string");
    }

    return [];
}

/**
 * Elapsed-time ticker for a running task. Kept separate from the run
 * state so the clock re-renders on a timer rather than on every event.
 */
export function useElapsed(startedAt, running) {
    const [, force] = useState(0);
    const rafRef = useRef(null);

    useEffect(() => {
        if (startedAt == null || !running) {
            return undefined;
        }

        // One repaint per second: enough for a clock, cheap enough to
        // leave running on a laptop with no GPU.
        const tick = setInterval(() => force((value) => value + 1), 1000);

        return () => clearInterval(tick);
    }, [startedAt, running]);

    useEffect(() => () => cancelAnimationFrame(rafRef.current), []);

    if (startedAt == null) {
        return 0;
    }

    return Math.max(0, Date.now() - startedAt);
}
