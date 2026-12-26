import { useCallback, useEffect, useState } from "react";
import {
    getProviders,
    removeProviderKey,
    saveProvider,
    setDefaultProvider,
    testProvider,
} from "../../services/aiProviders";
import "./AIProvidersSettings.css";

const BLANK = {
    apiKey: "",
    model: "",
    makeDefault: false,
    models: [],
    test: { state: "idle", message: "" }, // idle | testing | ok | error
    saving: false,
    removing: false,
    confirmRemove: false,
    notice: null, // { kind: "ok" | "error", text }
};

function ProviderCard({ provider, open, form, onToggle, onChange, onTest, onSave, onRemove }) {
    const id = provider.id;
    const keyId = `ai-key-${id}`;
    const modelId = `ai-model-${id}`;
    const busy = form.saving || form.removing || form.test.state === "testing";
    const status = provider.configured ? "Configured" : "Not configured";

    return (
        <li className="ai-provider" data-provider={id}>
            <div className="ai-provider__summary">
                <div className="ai-provider__title">
                    <span className="ai-provider__name">{provider.label}</span>
                    <span
                        className={`ai-badge ${provider.configured ? "ai-badge--ok" : "ai-badge--off"}`}
                    >
                        {status}
                    </span>
                    {provider.is_default ? (
                        <span className="ai-badge ai-badge--default">Default</span>
                    ) : null}
                </div>
                <div className="ai-provider__meta">
                    {provider.selected_model
                        ? `Model: ${provider.selected_model}`
                        : "No model selected"}
                    {provider.key_hint ? ` · Key ${provider.key_hint}` : ""}
                </div>
                <button
                    type="button"
                    className="btn"
                    aria-expanded={open}
                    aria-controls={`ai-panel-${id}`}
                    aria-label={`${open ? "Close" : "Configure"} ${provider.label}`}
                    onClick={onToggle}
                >
                    {open ? "Close" : "Configure"}
                </button>
            </div>

            {open ? (
                <div className="ai-provider__panel" id={`ai-panel-${id}`}>
                    {provider.requires_key ? (
                        <div className="ai-field">
                            <label htmlFor={keyId}>API key</label>
                            <input
                                id={keyId}
                                type="password"
                                autoComplete="off"
                                spellCheck={false}
                                value={form.apiKey}
                                placeholder={
                                    provider.key_hint
                                        ? `Saved (${provider.key_hint}). Enter a new key to replace it.`
                                        : "Paste your API key"
                                }
                                onChange={(e) => onChange({ apiKey: e.target.value })}
                            />
                            <span className="ai-help">
                                Stored encrypted on the server. It is never shown again.
                            </span>
                        </div>
                    ) : (
                        <p className="ai-help">
                            Runs on your computer. No API key is needed.
                        </p>
                    )}

                    <div className="ai-field">
                        <label htmlFor={modelId}>Model</label>
                        <input
                            id={modelId}
                            list={`${modelId}-options`}
                            autoComplete="off"
                            spellCheck={false}
                            value={form.model}
                            placeholder={
                                form.models.length
                                    ? "Choose or type a model"
                                    : "Test the connection to list models, or type one"
                            }
                            onChange={(e) => onChange({ model: e.target.value })}
                        />
                        <datalist id={`${modelId}-options`}>
                            {form.models.map((m) => (
                                <option key={m} value={m} />
                            ))}
                        </datalist>
                    </div>

                    <label className="ai-check">
                        <input
                            type="checkbox"
                            checked={form.makeDefault}
                            onChange={(e) => onChange({ makeDefault: e.target.checked })}
                        />
                        Use as the default provider for chat
                    </label>

                    <div className="ai-actions">
                        <button
                            type="button"
                            className="btn"
                            disabled={busy}
                            onClick={onTest}
                        >
                            {form.test.state === "testing" ? "Testing…" : "Test connection"}
                        </button>
                        <button
                            type="button"
                            className="btn btn--primary"
                            disabled={busy}
                            onClick={onSave}
                        >
                            {form.saving ? "Saving…" : "Save"}
                        </button>
                        {provider.requires_key && provider.configured ? (
                            <button
                                type="button"
                                className="btn btn--ghost ai-remove"
                                disabled={busy}
                                onClick={onRemove}
                            >
                                {form.removing
                                    ? "Removing…"
                                    : form.confirmRemove
                                      ? "Click again to remove key"
                                      : "Remove key"}
                            </button>
                        ) : null}
                    </div>

                    {form.test.state === "ok" ? (
                        <p className="ai-msg ai-msg--ok" role="status">
                            {form.test.message}
                        </p>
                    ) : null}
                    {form.test.state === "error" ? (
                        <p className="ai-msg ai-msg--error" role="alert">
                            {form.test.message}
                        </p>
                    ) : null}
                    {form.notice ? (
                        <p
                            className={`ai-msg ai-msg--${form.notice.kind === "ok" ? "ok" : "error"}`}
                            role={form.notice.kind === "ok" ? "status" : "alert"}
                        >
                            {form.notice.text}
                        </p>
                    ) : null}
                </div>
            ) : null}
        </li>
    );
}

export default function AIProvidersSettings() {
    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(true);
    const [loadError, setLoadError] = useState(null);
    const [openId, setOpenId] = useState(null);
    const [forms, setForms] = useState({});

    const load = useCallback(async () => {
        setLoading(true);
        setLoadError(null);
        try {
            setData(await getProviders());
        } catch (err) {
            setLoadError(err.message);
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        load();
    }, [load]);

    const patch = useCallback((id, changes) => {
        setForms((prev) => ({
            ...prev,
            [id]: { ...BLANK, ...(prev[id] || {}), ...changes },
        }));
    }, []);

    const toggle = (provider) => {
        if (openId === provider.id) {
            setOpenId(null);
            patch(provider.id, { apiKey: "", confirmRemove: false });
            return;
        }
        setOpenId(provider.id);
        setForms((prev) => ({
            ...prev,
            [provider.id]: {
                ...BLANK,
                model: provider.selected_model || "",
                makeDefault: provider.is_default,
            },
        }));
    };

    const form = (id) => forms[id] || BLANK;

    const runTest = async (provider) => {
        const f = form(provider.id);
        patch(provider.id, { test: { state: "testing", message: "" }, notice: null });
        try {
            const result = await testProvider(provider.id, f.apiKey.trim());
            patch(provider.id, {
                test: {
                    state: result.ok ? "ok" : "error",
                    message: result.message,
                },
                models: result.models || [],
            });
        } catch (err) {
            patch(provider.id, { test: { state: "error", message: err.message } });
        }
    };

    const runSave = async (provider) => {
        const f = form(provider.id);
        const apiKey = f.apiKey.trim();
        const model = f.model.trim();
        if (provider.requires_key && !provider.configured && !apiKey) {
            patch(provider.id, {
                notice: { kind: "error", text: `Enter an API key for ${provider.label} first.` },
            });
            return;
        }
        patch(provider.id, { saving: true, notice: null, confirmRemove: false });
        try {
            const body = {};
            if (apiKey) body.api_key = apiKey;
            if (model) body.selected_model = model;
            let next = Object.keys(body).length
                ? await saveProvider(provider.id, body)
                : data;
            if (f.makeDefault && !provider.is_default) {
                next = await setDefaultProvider(provider.id, model);
            }
            setData(next);
            patch(provider.id, {
                apiKey: "",
                saving: false,
                test: { state: "idle", message: "" },
                notice: { kind: "ok", text: `${provider.label} settings saved.` },
            });
        } catch (err) {
            patch(provider.id, {
                saving: false,
                notice: { kind: "error", text: err.message },
            });
        }
    };

    const runRemove = async (provider) => {
        const f = form(provider.id);
        if (!f.confirmRemove) {
            patch(provider.id, { confirmRemove: true, notice: null });
            return;
        }
        patch(provider.id, { removing: true, notice: null });
        try {
            const next = await removeProviderKey(provider.id);
            setData(next);
            patch(provider.id, {
                removing: false,
                confirmRemove: false,
                apiKey: "",
                models: [],
                makeDefault: false,
                test: { state: "idle", message: "" },
                notice: {
                    kind: "ok",
                    text: next.default_reset
                        ? "Key removed. Chat is back to local Ollama."
                        : "Key removed.",
                },
            });
        } catch (err) {
            patch(provider.id, {
                removing: false,
                confirmRemove: false,
                notice: { kind: "error", text: err.message },
            });
        }
    };

    return (
        <section className="ai-providers" aria-labelledby="ai-providers-title">
            <h3 id="ai-providers-title" className="ai-providers__title">
                AI Providers
            </h3>

            {loading ? <p className="ai-help">Loading providers…</p> : null}

            {loadError ? (
                <div className="ai-msg ai-msg--error" role="alert">
                    {loadError}{" "}
                    <button type="button" className="btn btn--ghost" onClick={load}>
                        Retry
                    </button>
                </div>
            ) : null}

            {data ? (
                <ul className="ai-provider-list">
                    {data.providers.map((provider) => (
                        <ProviderCard
                            key={provider.id}
                            provider={provider}
                            open={openId === provider.id}
                            form={form(provider.id)}
                            onToggle={() => toggle(provider)}
                            onChange={(changes) => patch(provider.id, changes)}
                            onTest={() => runTest(provider)}
                            onSave={() => runSave(provider)}
                            onRemove={() => runRemove(provider)}
                        />
                    ))}
                </ul>
            ) : null}
        </section>
    );
}
