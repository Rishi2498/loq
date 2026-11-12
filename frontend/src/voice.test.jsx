import { cleanup, render, screen, waitFor, act } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import useVoiceRecorder from "./hooks/useVoiceRecorder";
import AssistantChat from "./components/AssistantChat";

// ---------------------------------------------------------------------------
// Browser media + STT mocks (no real microphone or model anywhere)
// ---------------------------------------------------------------------------

let recorderInstance;

function fakeTrack() {
    return { stop: vi.fn() };
}

function setMediaDevices(value) {
    // jsdom exposes navigator properties as prototype getters, so a
    // plain assignment can throw in strict mode — shadow instead.
    Object.defineProperty(navigator, "mediaDevices", {
        value,
        configurable: true,
        writable: true,
    });
}

function installMediaStub({ getUserMediaError } = {}) {
    const track = fakeTrack();
    const stream = { getTracks: () => [track] };

    recorderInstance = {
        state: "inactive",
        start: vi.fn(function () { this.state = "recording"; }),
        stop: vi.fn(function () {
            this.state = "inactive";
            // Simulate the browser firing the stop event.
            this.onstop?.();
        }),
        ondataavailable: null,
        onstop: null,
    };
    // A plain function so `new MediaRecorder(...)` works (arrow mocks
    // are not constructible).
    window.MediaRecorder = vi.fn(function () { return recorderInstance; });

    if (getUserMediaError) {
        setMediaDevices({ getUserMedia: vi.fn().mockRejectedValue(getUserMediaError) });
    } else {
        setMediaDevices({ getUserMedia: vi.fn().mockResolvedValue(stream) });
    }
    return { stream, track };
}

const speechToTextMock = vi.fn();
vi.mock("./services/voice", () => ({
    speechToText: (...args) => speechToTextMock(...args),
}));

// Hook test harness ----------------------------------------------------------

function HookHarness({ onTranscript }) {
    const voice = useVoiceRecorder({ onTranscript });
    return (
        <div>
            <span data-testid="state">{voice.state}</span>
            <span data-testid="error">{voice.error || ""}</span>
            <span data-testid="supported">{String(voice.supported)}</span>
            <button data-testid="start" onClick={voice.start}>start</button>
            <button data-testid="stop" onClick={voice.stop}>stop</button>
            <button data-testid="cancel" onClick={voice.cancel}>cancel</button>
        </div>
    );
}

beforeEach(() => {
    speechToTextMock.mockReset();
    setMediaDevices({ getUserMedia: vi.fn() });
});

afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
});

// ---------------------------------------------------------------------------
// useVoiceRecorder
// ---------------------------------------------------------------------------

describe("useVoiceRecorder", () => {
    it("reports unsupported browsers without touching the microphone", async () => {
        setMediaDevices(undefined);
        window.MediaRecorder = undefined;
        const user = userEvent.setup();
        render(<HookHarness />);

        expect(screen.getByTestId("supported").textContent).toBe("false");
        await user.click(screen.getByTestId("start"));

        await waitFor(() => {
            expect(screen.getByTestId("state").textContent).toBe("error");
        });
        expect(screen.getByTestId("error").textContent).toMatch(/not supported/i);
    });

    it("moves idle → recording after permission granted", async () => {
        installMediaStub();
        const user = userEvent.setup();
        render(<HookHarness />);

        await user.click(screen.getByTestId("start"));

        await waitFor(() => {
            expect(screen.getByTestId("state").textContent).toBe("recording");
        });
        expect(navigator.mediaDevices.getUserMedia).toHaveBeenCalledTimes(1);
        expect(recorderInstance.start).toHaveBeenCalledTimes(1);
    });

    it("reports a friendly message when permission is denied", async () => {
        installMediaStub({
            getUserMediaError: Object.assign(new Error("denied"), { name: "NotAllowedError" }),
        });
        const user = userEvent.setup();
        render(<HookHarness />);

        await user.click(screen.getByTestId("start"));

        await waitFor(() => {
            expect(screen.getByTestId("state").textContent).toBe("error");
        });
        expect(screen.getByTestId("error").textContent).toMatch(/permission denied/i);
    });

    it("reports a friendly message when no microphone exists", async () => {
        installMediaStub({
            getUserMediaError: Object.assign(new Error("none"), { name: "NotFoundError" }),
        });
        const user = userEvent.setup();
        render(<HookHarness />);

        await user.click(screen.getByTestId("start"));

        await waitFor(() => {
            expect(screen.getByTestId("error").textContent).toMatch(/no microphone/i);
        });
    });

    it("transcribes on stop and delivers the transcript once", async () => {
        installMediaStub();
        const onTranscript = vi.fn();
        speechToTextMock.mockResolvedValue({ text: "  hello there  " });
        const user = userEvent.setup();
        render(<HookHarness onTranscript={onTranscript} />);

        await user.click(screen.getByTestId("start"));
        await waitFor(() => expect(screen.getByTestId("state").textContent).toBe("recording"));
        await act(async () => { await user.click(screen.getByTestId("stop")); });

        await waitFor(() => expect(screen.getByTestId("state").textContent).toBe("idle"));
        expect(onTranscript).toHaveBeenCalledTimes(1);
        expect(onTranscript).toHaveBeenCalledWith("hello there");
        expect(speechToTextMock).toHaveBeenCalledTimes(1);
    });

    it("stops all media tracks after transcription", async () => {
        const { track } = installMediaStub();
        speechToTextMock.mockResolvedValue({ text: "hi" });
        const user = userEvent.setup();
        render(<HookHarness />);

        await user.click(screen.getByTestId("start"));
        await act(async () => { await user.click(screen.getByTestId("stop")); });

        await waitFor(() => expect(track.stop).toHaveBeenCalled());
    });

    it("cancel discards audio without transcribing", async () => {
        const { track } = installMediaStub();
        const user = userEvent.setup();
        render(<HookHarness />);

        await user.click(screen.getByTestId("start"));
        await waitFor(() => expect(screen.getByTestId("state").textContent).toBe("recording"));
        await user.click(screen.getByTestId("cancel"));

        expect(track.stop).toHaveBeenCalled();
        await waitFor(() => expect(screen.getByTestId("state").textContent).toBe("idle"));
        expect(speechToTextMock).not.toHaveBeenCalled();
    });

    it("surfaces a retryable error when transcription fails", async () => {
        installMediaStub();
        speechToTextMock.mockRejectedValue(new Error("backend down"));
        const user = userEvent.setup();
        render(<HookHarness />);

        await user.click(screen.getByTestId("start"));
        await act(async () => { await user.click(screen.getByTestId("stop")); });

        await waitFor(() => expect(screen.getByTestId("state").textContent).toBe("error"));
        expect(screen.getByTestId("error").textContent).toMatch(/transcription failed/i);
        // Retry: a fresh session succeeds.
        speechToTextMock.mockResolvedValue({ text: "recovered" });
        await user.click(screen.getByTestId("start"));
        await act(async () => { await user.click(screen.getByTestId("stop")); });
        await waitFor(() => expect(screen.getByTestId("state").textContent).toBe("idle"));
    });
});

// ---------------------------------------------------------------------------
// AssistantChat integration
// ---------------------------------------------------------------------------

vi.mock("./services/assistant", () => ({
    chat: vi.fn().mockResolvedValue({ message: "assistant reply" }),
}));

describe("AssistantChat voice input", () => {
    it("inserts the transcript into the input without sending it", async () => {
        installMediaStub();
        speechToTextMock.mockResolvedValue({ text: "create a task for tomorrow" });
        const user = userEvent.setup();
        render(<AssistantChat />);

        await user.click(screen.getByRole("button", { name: /start voice input/i }));
        await waitFor(() => expect(recorderInstance.state).toBe("recording"));
        await act(async () => {
            recorderInstance.stop();
        });

        const input = await screen.findByDisplayValue("create a task for tomorrow");
        expect(input).toBeTruthy();
        // The transcript must not have been sent to the assistant.
        const { chat } = await import("./services/assistant");
        expect(chat).not.toHaveBeenCalled();
    });

    it("keeps normal text chat working alongside voice", async () => {
        render(<AssistantChat />);
        const { chat } = await import("./services/assistant");
        const user = userEvent.setup();

        await user.type(screen.getByPlaceholderText(/ask your assistant/i), "plain text hello");
        await user.click(screen.getByRole("button", { name: /send/i }));

        await waitFor(() => expect(chat).toHaveBeenCalledTimes(1));
        expect(chat).toHaveBeenCalledWith("plain text hello", undefined, "personal");
        expect(await screen.findByText("assistant reply")).toBeTruthy();
    });

    it("hides the mic button when the browser cannot record", () => {
        setMediaDevices(undefined);
        render(<AssistantChat />);
        expect(screen.queryByRole("button", { name: /voice input/i })).toBeNull();
    });
});
