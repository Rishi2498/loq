import { useEffect, useState } from "react";
import api from "../services/api";

const POLL_MS = 30000;

export default function useSystemStatus(active = true) {
    const [status, setStatus] = useState({
        backend: "checking",
        model: "—",
        agents: "—",
        voice: "checking",
    });

    useEffect(() => {
        if (!active) {
            return undefined;
        }

        const controller = new AbortController();
        let timer = null;

        async function poll() {
            try {
                const [health, voice] = await Promise.all([
                    api.get("/health", {
                        signal: controller.signal,
                    }),
                    api.get("/voice/health", {
                        signal: controller.signal,
                    }).catch(() => null),
                ]);

                setStatus({
                    backend:
                        health?.data?.status === "healthy" ||
                        health?.data?.status === "running"
                            ? "online"
                            : "degraded",
                    model: health?.data?.model || "—",
                    agents: "ready",
                    voice:
                        voice?.data?.tts_service === "reachable"
                            ? "online"
                            : "stt-only",
                });
            } catch (error) {
                if (error && error.name === "CanceledError") {
                    return;
                }

                setStatus(prev => ({
                    ...prev,
                    backend: "offline",
                }));
            }

            timer = setTimeout(poll, POLL_MS);
        }

        poll();

        return () => {
            controller.abort();

            if (timer) {
                clearTimeout(timer);
            }
        };
    }, [active]);

    return status;
}
