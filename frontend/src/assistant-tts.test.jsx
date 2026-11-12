import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AssistantChat from "./components/AssistantChat";

const speechToTextMock = vi.fn().mockResolvedValue({ text: "" });
const textToSpeechMock = vi.fn();
const chatMock = vi.fn();

vi.mock("./services/voice", () => ({
    speechToText: (...args) => speechToTextMock(...args),
    textToSpeech: (...args) => textToSpeechMock(...args),
}));

vi.mock("./services/assistant", () => ({
    chat: (...args) => chatMock(...args),
}));

let audioInstances = [];

class FakeAudio {
    constructor(url) {
        this.src = url;
        this.play = vi.fn(() => Promise.resolve());
        this.pause = vi.fn();
        this.onended = null;
        audioInstances.push(this);
    }
}

const createdUrls = [];
const revokeMock = vi.fn();
const createObjectURLMock = vi.fn(() => {
    createdUrls.push(`blob:mock-${createdUrls.length}`);
    return `blob:mock-${createdUrls.length - 1}`;
});

beforeEach(() => {
    audioInstances = [];
    createdUrls.length = 0;
    window.Audio = FakeAudio;
    window.URL.createObjectURL = createObjectURLMock;
    window.URL.revokeObjectURL = revokeMock;
    window.localStorage.clear();
    textToSpeechMock.mockReset().mockResolvedValue(
        new Blob([new Uint8Array([82, 73, 70, 70])], { type: "audio/wav" })
    );
    chatMock.mockReset().mockResolvedValue({ message: "You have 3 tasks today." });
});

afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
});

async function sendMessage(user, text = "what tasks do I have today?") {
    await user.type(screen.getByPlaceholderText(/ask your assistant/i), text);
    await user.click(screen.getByRole("button", { name: "Send" }));
    await screen.findAllByText("You have 3 tasks today.");
}

describe("AssistantChat spoken responses", () => {
    it("keeps voice responses disabled by default", async () => {
        render(<AssistantChat />);
        expect(
            screen.getByRole("button", { name: "Enable spoken responses" })
                .getAttribute("aria-pressed")
        ).toBe("false");
    });

    it("does not request TTS while disabled, but keeps a play button", async () => {
        const user = userEvent.setup();
        render(<AssistantChat />);
        await sendMessage(user);

        expect(textToSpeechMock).not.toHaveBeenCalled();
        expect(
            screen.getByRole("button", { name: "Play this response as speech" })
        ).toBeTruthy();
    });

    it("enabling the toggle speaks new replies and keeps text visible", async () => {
        const user = userEvent.setup();
        render(<AssistantChat />);

        await user.click(screen.getByRole("button", { name: "Enable spoken responses" }));
        await sendMessage(user, "hello there");

        await waitFor(() => expect(textToSpeechMock).toHaveBeenCalledTimes(1));
        expect(textToSpeechMock).toHaveBeenCalledWith("You have 3 tasks today.");
        await waitFor(() => expect(audioInstances[0]?.play).toHaveBeenCalled());
        // Text response remains visible and untouched.
        expect(screen.getByText("You have 3 tasks today.")).toBeTruthy();
    });

    it("disabling again stops new TTS requests", async () => {
        const user = userEvent.setup();
        render(<AssistantChat />);

        await user.click(screen.getByRole("button", { name: "Enable spoken responses" }));
        await sendMessage(user, "first");
        await waitFor(() => expect(textToSpeechMock).toHaveBeenCalledTimes(1));

        await user.click(screen.getByRole("button", { name: "Disable spoken responses" }));
        await sendMessage(user, "second");
        // Wait for the second round-trip to actually complete.
        await waitFor(() => expect(chatMock).toHaveBeenCalledTimes(2));
        await waitFor(() =>
            expect(screen.getAllByText("You have 3 tasks today.").length).toBe(2)
        );
        expect(textToSpeechMock).toHaveBeenCalledTimes(1);
    });

    it("enabling never speaks older conversation history", async () => {
        const user = userEvent.setup();
        render(<AssistantChat />);
        await sendMessage(user, "old message");
        expect(textToSpeechMock).not.toHaveBeenCalled();

        await user.click(screen.getByRole("button", { name: "Enable spoken responses" }));
        // No new reply arrives after enabling: nothing is spoken.
        expect(textToSpeechMock).not.toHaveBeenCalled();
    });

    it("play button generates and plays audio for one response", async () => {
        const user = userEvent.setup();
        render(<AssistantChat />);
        await sendMessage(user);

        await user.click(screen.getByRole("button", { name: "Play this response as speech" }));

        await waitFor(() => expect(textToSpeechMock).toHaveBeenCalledTimes(1));
        await waitFor(() => expect(audioInstances[0]?.play).toHaveBeenCalled());
        expect(screen.getByRole("button", { name: "Stop playback" })).toBeTruthy();
    });

    it("stop button pauses playback", async () => {
        const user = userEvent.setup();
        render(<AssistantChat />);
        await sendMessage(user);

        await user.click(screen.getByRole("button", { name: "Play this response as speech" }));
        await waitFor(() => expect(audioInstances[0]?.play).toHaveBeenCalled());

        await user.click(screen.getByRole("button", { name: "Stop playback" }));
        expect(audioInstances[0].pause).toHaveBeenCalled();
    });

    it("shows a retry affordance and recovers after TTS failure", async () => {
        const user = userEvent.setup();
        render(<AssistantChat />);
        await sendMessage(user);

        textToSpeechMock.mockRejectedValueOnce(
            Object.assign(new Error("down"), {
                response: { data: { detail: "Voice service unavailable" } },
            })
        );
        await user.click(screen.getByRole("button", { name: "Play this response as speech" }));

        const retryButton = await screen.findByRole("button", { name: "Retry speech playback" });
        await user.click(retryButton);

        await waitFor(() => expect(textToSpeechMock).toHaveBeenCalledTimes(2));
        await waitFor(() => expect(audioInstances[0]?.play).toHaveBeenCalled());
    });

    it("does not re-request synthesis when replaying the same response", async () => {
        const user = userEvent.setup();
        render(<AssistantChat />);
        await sendMessage(user);

        const play = () =>
            user.click(screen.getByRole("button", { name: "Play this response as speech" }));
        await play();
        await waitFor(() => expect(audioInstances.length).toBe(1));
        // Simulate playback finishing; the blob stays cached for replay.
        audioInstances[0].onended?.();
        expect(
            await screen.findByRole("button", { name: "Play this response as speech" })
        ).toBeTruthy();

        await play();
        await waitFor(() => expect(audioInstances.length).toBe(2));
        // Only one synthesis for one response.
        expect(textToSpeechMock).toHaveBeenCalledTimes(1);
    });

    it("falls back to a play button when autoplay is blocked", async () => {
        const user = userEvent.setup();
        window.Audio = class {
            constructor(url) {
                this.src = url;
                this.play = vi.fn(() =>
                    Promise.reject(
                        Object.assign(new Error("blocked"), { name: "NotAllowedError" })
                    )
                );
                this.pause = vi.fn();
                audioInstances.push(this);
            }
        };
        render(<AssistantChat />);

        await user.click(screen.getByRole("button", { name: "Enable spoken responses" }));
        await sendMessage(user, "autoplay blocked please");

        // Reply stays visible, no error thrown, and playback is offered
        // explicitly instead of auto-playing.
        expect(screen.getByText("You have 3 tasks today.")).toBeTruthy();
        expect(
            await screen.findByRole("button", { name: "Play this response as speech" })
        ).toBeTruthy();
    });

    it("revokes object URLs on unmount", async () => {
        const user = userEvent.setup();
        const { unmount } = render(<AssistantChat />);
        await sendMessage(user);

        await user.click(screen.getByRole("button", { name: "Play this response as speech" }));
        await waitFor(() => expect(createdUrls.length).toBe(1));

        unmount();
        expect(revokeMock).toHaveBeenCalledWith("blob:mock-0");
    });

    it("chat keeps working when the voice service is down", async () => {
        const user = userEvent.setup();
        render(<AssistantChat />);

        await user.click(screen.getByRole("button", { name: "Enable spoken responses" }));
        textToSpeechMock.mockRejectedValue(new Error("connection refused"));
        await sendMessage(user, "voice is down but chat must work");

        // The text reply is still rendered despite the TTS failure.
        expect(screen.getByText("You have 3 tasks today.")).toBeTruthy();
        await screen.findByRole("button", { name: "Retry speech playback" });
    });
});
