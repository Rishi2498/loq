import axios from "axios";
import { BACKEND_URL } from "./api";
import { assistantHeaders } from "./assistant";

const client = axios.create({
    baseURL: `${BACKEND_URL}/api/ai-providers`,
    headers: { "Content-Type": "application/json" },
});

// Turn an axios failure into a message a person can act on. Never includes
// request data, so a key can't end up in an error shown on screen.
export function describeError(err) {
    const detail = err && err.response && err.response.data && err.response.data.detail;
    if (typeof detail === "string" && detail) return detail;
    if (err && err.response) {
        if (err.response.status === 401 || err.response.status === 403) {
            return "You are not signed in, or your session expired. Sign in again.";
        }
        return `The LoqAI backend returned an error (HTTP ${err.response.status}).`;
    }
    return "Could not reach the LoqAI backend. Check that it is running.";
}

async function call(request) {
    try {
        return (await request()).data;
    } catch (err) {
        const wrapped = new Error(describeError(err));
        wrapped.status = err && err.response ? err.response.status : undefined;
        throw wrapped;
    }
}

const opts = () => ({ headers: assistantHeaders() });

export const getProviders = () => call(() => client.get("", opts()));

export const saveProvider = (provider, body) =>
    call(() => client.put(`/${provider}`, body, opts()));

export const removeProviderKey = (provider) =>
    call(() => client.delete(`/${provider}/key`, opts()));

export const testProvider = (provider, apiKey) =>
    call(() =>
        client.post(
            `/${provider}/test`,
            apiKey ? { api_key: apiKey } : {},
            opts()
        )
    );

export const setDefaultProvider = (provider, model) =>
    call(() => client.put("/default", { provider, model: model || null }, opts()));
