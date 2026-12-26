import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import React from "react";
import AIProvidersSettings from "./AIProvidersSettings";

const KEY = "sk-test-SECRET-1234567890abcd";

const mockGet = vi.fn();
const mockSave = vi.fn();
const mockRemove = vi.fn();
const mockTest = vi.fn();
const mockDefault = vi.fn();

vi.mock("../../services/aiProviders", () => ({
    getProviders: (...a) => mockGet(...a),
    saveProvider: (...a) => mockSave(...a),
    removeProviderKey: (...a) => mockRemove(...a),
    testProvider: (...a) => mockTest(...a),
    setDefaultProvider: (...a) => mockDefault(...a),
}));

function listing(overrides = {}) {
    const base = {
        default_provider: "ollama",
        providers: [
            { id: "ollama", label: "Ollama (local)", requires_key: false, configured: true, key_hint: null, selected_model: "qwen3:8b", is_default: true },
            { id: "openai", label: "OpenAI", requires_key: true, configured: false, key_hint: null, selected_model: null, is_default: false },
            { id: "anthropic", label: "Anthropic", requires_key: true, configured: true, key_hint: "••••wxyz", selected_model: "claude-x", is_default: false },
            { id: "gemini", label: "Google Gemini", requires_key: true, configured: false, key_hint: null, selected_model: null, is_default: false },
        ],
    };
    return { ...base, ...overrides };
}

beforeEach(() => {
    vi.resetAllMocks();
    mockGet.mockResolvedValue(listing());
});

async function open(name) {
    render(<AIProvidersSettings />);
    fireEvent.click(await screen.findByRole("button", { name: new RegExp(`configure ${name}`, "i") }));
}

describe("AIProvidersSettings", () => {
    it("shows loading, then the four supported providers with status and model", async () => {
        mockGet.mockReturnValue(new Promise(() => {}));
        const { unmount } = render(<AIProvidersSettings />);
        expect(screen.getByText(/loading providers/i)).not.toBeNull();
        unmount();

        mockGet.mockResolvedValue(listing());
        render(<AIProvidersSettings />);
        for (const label of ["Ollama (local)", "OpenAI", "Anthropic", "Google Gemini"]) {
            expect(await screen.findByText(label)).not.toBeNull();
        }
        expect(screen.getAllByRole("button", { name: /^configure /i })).toHaveLength(4);
        expect(screen.getAllByText("Configured")).toHaveLength(2);
        expect(screen.getAllByText("Not configured")).toHaveLength(2);
        expect(screen.getByText("Default")).not.toBeNull();
        expect(screen.getByText(/model: qwen3:8b/i)).not.toBeNull();
        expect(screen.getByText(/key ••••wxyz/i)).not.toBeNull();
    });

    it("shows an actionable error with retry when the backend is unreachable", async () => {
        mockGet.mockRejectedValueOnce(new Error("Could not reach the LoqAI backend. Check that it is running."));
        render(<AIProvidersSettings />);
        expect((await screen.findByRole("alert")).textContent).toMatch(/could not reach the loqai backend/i);
        mockGet.mockResolvedValueOnce(listing());
        fireEvent.click(screen.getByRole("button", { name: /retry/i }));
        expect(await screen.findByText("OpenAI")).not.toBeNull();
    });

    it("Ollama needs no API key field", async () => {
        await open("ollama");
        expect(screen.queryByLabelText(/api key/i)).toBeNull();
        expect(screen.getByText(/no api key is needed/i)).not.toBeNull();
        expect(screen.getByRole("button", { name: /test connection/i })).not.toBeNull();
    });

    it("tests Ollama without sending a key and offers the models", async () => {
        mockTest.mockResolvedValue({ ok: true, models: ["qwen3:8b", "llama3.2"], message: "Connected to Ollama (local). 2 model(s) available." });
        await open("ollama");
        fireEvent.click(screen.getByRole("button", { name: /test connection/i }));
        expect((await screen.findByRole("status")).textContent).toMatch(/connected to ollama/i);
        expect(mockTest).toHaveBeenCalledWith("ollama", "");
        expect(document.querySelectorAll("datalist option")).toHaveLength(2);
    });

    it("keyed providers get a masked password field", async () => {
        await open("openai");
        const field = screen.getByLabelText(/api key/i);
        expect(field.getAttribute("type")).toBe("password");
        expect(field.getAttribute("autocomplete")).toBe("off");
    });

    it("shows an actionable error when the connection test fails and never echoes the key", async () => {
        mockTest.mockResolvedValue({ ok: false, models: [], message: "OpenAI rejected the API key. Check that it is correct, active and allowed to use this API." });
        await open("openai");
        fireEvent.change(screen.getByLabelText(/api key/i), { target: { value: KEY } });
        fireEvent.click(screen.getByRole("button", { name: /test connection/i }));
        const alert = await screen.findByRole("alert");
        expect(alert.textContent).toMatch(/rejected the api key/i);
        expect(mockTest).toHaveBeenCalledWith("openai", KEY);
        expect(document.body.textContent).not.toContain(KEY);
    });

    it("shows a loading state while testing", async () => {
        mockTest.mockReturnValue(new Promise(() => {}));
        await open("openai");
        fireEvent.change(screen.getByLabelText(/api key/i), { target: { value: KEY } });
        fireEvent.click(screen.getByRole("button", { name: /test connection/i }));
        expect(await screen.findByRole("button", { name: /testing…/i })).toHaveProperty("disabled", true);
    });

    it("requires a key before saving a new keyed provider", async () => {
        await open("openai");
        fireEvent.click(screen.getByRole("button", { name: /^save$/i }));
        expect((await screen.findByRole("alert")).textContent).toMatch(/enter an api key/i);
        expect(mockSave).not.toHaveBeenCalled();
    });

    it("saves key and model, makes it default, clears the key field and never shows the key", async () => {
        const saved = listing();
        saved.providers[1] = { ...saved.providers[1], configured: true, key_hint: "••••abcd", selected_model: "gpt-4o" };
        const asDefault = { ...saved, default_provider: "openai" };
        asDefault.providers = saved.providers.map((p) => ({ ...p, is_default: p.id === "openai" }));
        mockSave.mockResolvedValue(saved);
        mockDefault.mockResolvedValue(asDefault);

        await open("openai");
        fireEvent.change(screen.getByLabelText(/api key/i), { target: { value: KEY } });
        fireEvent.change(screen.getByLabelText(/^model$/i), { target: { value: "gpt-4o" } });
        fireEvent.click(screen.getByLabelText(/use as the default provider/i));
        fireEvent.click(screen.getByRole("button", { name: /^save$/i }));

        expect((await screen.findByRole("status")).textContent).toMatch(/openai settings saved/i);
        expect(mockSave).toHaveBeenCalledWith("openai", { api_key: KEY, selected_model: "gpt-4o" });
        expect(mockDefault).toHaveBeenCalledWith("openai", "gpt-4o");
        expect(screen.getByLabelText(/api key/i).value).toBe("");
        expect(document.body.textContent).not.toContain(KEY);
        expect(screen.getAllByText("Default")).toHaveLength(1);
    });

    it("replaces a saved key and keeps the old one blank in the UI", async () => {
        const replaced = listing();
        replaced.providers[2] = { ...replaced.providers[2], key_hint: "••••9999" };
        mockSave.mockResolvedValue(replaced);
        await open("anthropic");
        expect(screen.getByLabelText(/api key/i).getAttribute("placeholder")).toMatch(/••••wxyz/);
        fireEvent.change(screen.getByLabelText(/api key/i), { target: { value: KEY } });
        fireEvent.click(screen.getByRole("button", { name: /^save$/i }));
        await waitFor(() => expect(mockSave).toHaveBeenCalledWith("anthropic", { api_key: KEY, selected_model: "claude-x" }));
        expect(await screen.findByText(/key ••••9999/i)).not.toBeNull();
    });

    it("removes a key only after confirmation and reports the fallback to Ollama", async () => {
        const after = listing();
        after.providers[2] = { ...after.providers[2], configured: false, key_hint: null };
        mockRemove.mockResolvedValue({ ...after, default_reset: true });
        await open("anthropic");
        const remove = screen.getByRole("button", { name: /remove key/i });
        fireEvent.click(remove);
        expect(mockRemove).not.toHaveBeenCalled();
        fireEvent.click(screen.getByRole("button", { name: /click again to remove key/i }));
        await waitFor(() => expect(mockRemove).toHaveBeenCalledWith("anthropic"));
        expect((await screen.findByRole("status")).textContent).toMatch(/back to local ollama/i);
        expect(screen.queryByRole("button", { name: /remove key/i })).toBeNull();
    });

    it("surfaces a server-side save error", async () => {
        mockSave.mockRejectedValue(new Error("That does not look like an API key. Paste it exactly as issued, without spaces or line breaks."));
        await open("openai");
        fireEvent.change(screen.getByLabelText(/api key/i), { target: { value: "bad key" } });
        fireEvent.click(screen.getByRole("button", { name: /^save$/i }));
        expect((await screen.findByRole("alert")).textContent).toMatch(/does not look like an api key/i);
        expect(document.body.textContent).not.toContain("bad key");
    });

    it("switches the default back to Ollama", async () => {
        const anthropicDefault = listing();
        anthropicDefault.providers = anthropicDefault.providers.map((p) => ({ ...p, is_default: p.id === "anthropic" }));
        mockGet.mockResolvedValue(anthropicDefault);
        mockSave.mockResolvedValue(anthropicDefault);
        mockDefault.mockResolvedValue(listing());
        await open("ollama");
        fireEvent.click(screen.getByLabelText(/use as the default provider/i));
        fireEvent.click(screen.getByRole("button", { name: /^save$/i }));
        await waitFor(() => expect(mockDefault).toHaveBeenCalledWith("ollama", "qwen3:8b"));
    });
});
