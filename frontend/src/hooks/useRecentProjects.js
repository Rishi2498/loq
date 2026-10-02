import { useCallback, useEffect, useState } from "react";

import { BACKEND_URL } from "../services/api";

/**
 * Recent projects, read from the backend's own project index.
 *
 * GET /api/projects walks the workspace for persisted project state
 * (backend/api/routes.py list_projects), so this is real data with no
 * client-side persistence and no invented history. When the endpoint
 * is unavailable the list stays empty and `available` is false, so
 * the sidebar can say the feature is unavailable rather than showing
 * an empty list that looks like "no projects yet".
 */
export default function useRecentProjects({ enabled = true, refreshMs = 60000 } = {}) {
    const [state, setState] = useState({
        projects: [],
        available: null,
        loading: true,
        error: null,
    });

    const load = useCallback(async (signal) => {
        try {
            const response = await fetch(`${BACKEND_URL}/api/projects`, {
                signal,
                headers: { Accept: "application/json" },
            });

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }

            const payload = await response.json();

            const projects = Array.isArray(payload?.projects)
                ? payload.projects
                : [];

            setState({
                projects,
                available: true,
                loading: false,
                error: null,
            });
        } catch (error) {
            if (error?.name === "AbortError") {
                return;
            }

            setState({
                projects: [],
                available: false,
                loading: false,
                error: "The project index could not be read from the backend.",
            });
        }
    }, []);

    useEffect(() => {
        if (!enabled) {
            return undefined;
        }

        const controller = new AbortController();

        load(controller.signal);

        const timer = setInterval(
            () => load(controller.signal),
            refreshMs
        );

        return () => {
            controller.abort();
            clearInterval(timer);
        };
    }, [enabled, refreshMs, load]);

    return state;
}
