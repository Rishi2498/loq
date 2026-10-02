import axios from "axios";

// Single source of truth for the backend address. The launcher sets
// VITE_BACKEND_URL when the backend runs on a non-default port;
// otherwise the default development backend is used.
export function resolveBackendUrl(env) {
    const fromEnv = env && env.VITE_BACKEND_URL;
    if (typeof fromEnv === "string" && fromEnv.trim()) {
        return fromEnv.trim();
    }
    return "http://127.0.0.1:8000";
}

export const BACKEND_URL = resolveBackendUrl(
    typeof import.meta !== "undefined" ? import.meta.env : undefined
);

const api = axios.create({

    baseURL: BACKEND_URL,

    headers: {

        "Content-Type": "application/json"

    }

});

export default api;