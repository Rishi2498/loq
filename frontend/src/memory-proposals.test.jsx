import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import MemoryProposalInbox from "./components/MemoryProposalInbox";

const listMock = vi.fn();
const acceptMock = vi.fn();
const rejectMock = vi.fn();

vi.mock("./services/assistant", () => ({
    listMemoryProposals: (...args) => listMock(...args),
    acceptMemoryProposal: (...args) => acceptMock(...args),
    rejectMemoryProposal: (...args) => rejectMock(...args),
}));

const PROPOSALS = [
    {
        id: "p1",
        category: "profile",
        content: "User's name is Alice.",
        reason: "stated by user",
        status: "pending",
    },
    {
        id: "p2",
        category: "important_fact",
        content: "User lives in Paris.",
        reason: null,
        status: "pending",
    },
];

function httpError(status, detail) {
    const err = new Error(detail);
    err.response = { status, data: { detail } };
    return err;
}

beforeEach(() => {
    listMock.mockReset().mockResolvedValue(PROPOSALS);
    acceptMock.mockReset().mockResolvedValue({
        proposal: { id: "p1", status: "accepted" },
        memory: { id: "m1", content: "User's name is Alice." },
        changed: true,
    });
    rejectMock.mockReset().mockResolvedValue({
        proposal: { id: "p1", status: "rejected" },
        memory: null,
        changed: true,
    });
});

afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
});

describe("MemoryProposalInbox", () => {
    it("lists pending suggestions and never accepts anything on its own", async () => {
        render(<MemoryProposalInbox />);

        expect(await screen.findByText("User's name is Alice.")).toBeTruthy();
        expect(screen.getByText("User lives in Paris.")).toBeTruthy();
        expect(listMock).toHaveBeenCalledWith("pending");
        expect(acceptMock).not.toHaveBeenCalled();
        expect(rejectMock).not.toHaveBeenCalled();
        expect(screen.getByText(/nothing is saved until you accept/i)).toBeTruthy();
    });

    it("shows an empty state when nothing is waiting", async () => {
        listMock.mockResolvedValue([]);
        render(<MemoryProposalInbox />);

        expect(
            await screen.findByText(/no memory suggestions waiting for review/i)
        ).toBeTruthy();
    });

    it("accepts a suggestion explicitly, removes it and reports the new memory", async () => {
        const onAccepted = vi.fn();
        const user = userEvent.setup();
        render(<MemoryProposalInbox onAccepted={onAccepted} />);

        await user.click(
            await screen.findByRole("button", {
                name: "Accept suggestion: User's name is Alice.",
            })
        );

        await waitFor(() =>
            expect(screen.queryByText("User's name is Alice.")).toBeNull()
        );
        expect(acceptMock).toHaveBeenCalledTimes(1);
        expect(acceptMock).toHaveBeenCalledWith("p1", {});
        expect(onAccepted).toHaveBeenCalledWith({
            id: "m1",
            content: "User's name is Alice.",
        });
        expect(screen.getByText("User lives in Paris.")).toBeTruthy();
    });

    it("rejects a suggestion without creating a memory", async () => {
        const onAccepted = vi.fn();
        const user = userEvent.setup();
        render(<MemoryProposalInbox onAccepted={onAccepted} />);

        await user.click(
            await screen.findByRole("button", {
                name: "Reject suggestion: User lives in Paris.",
            })
        );

        await waitFor(() =>
            expect(screen.queryByText("User lives in Paris.")).toBeNull()
        );
        expect(rejectMock).toHaveBeenCalledWith("p2");
        expect(acceptMock).not.toHaveBeenCalled();
        expect(onAccepted).not.toHaveBeenCalled();
    });

    it("lets the user edit before accepting and sends the edited text", async () => {
        const user = userEvent.setup();
        render(<MemoryProposalInbox />);

        await user.click(
            await screen.findByRole("button", {
                name: "Edit suggestion: User's name is Alice.",
            })
        );
        const box = screen.getByRole("textbox", { name: "Edit suggestion" });
        await user.clear(box);
        await user.type(box, "User is called Alicia.");
        await user.click(screen.getByRole("button", { name: /save & accept/i }));

        await waitFor(() => expect(acceptMock).toHaveBeenCalledTimes(1));
        expect(acceptMock).toHaveBeenCalledWith("p1", {
            content: "User is called Alicia.",
        });
    });

    it("cancelling an edit changes nothing", async () => {
        const user = userEvent.setup();
        render(<MemoryProposalInbox />);

        await user.click(
            await screen.findByRole("button", {
                name: "Edit suggestion: User's name is Alice.",
            })
        );
        await user.click(screen.getByRole("button", { name: "Cancel" }));

        expect(acceptMock).not.toHaveBeenCalled();
        expect(screen.getByText("User's name is Alice.")).toBeTruthy();
    });

    it("keeps the suggestion and shows the server error when accepting fails", async () => {
        acceptMock.mockRejectedValue(
            httpError(400, "Memory content contains a secret and cannot be stored.")
        );
        const user = userEvent.setup();
        render(<MemoryProposalInbox />);

        await user.click(
            await screen.findByRole("button", {
                name: "Accept suggestion: User's name is Alice.",
            })
        );

        const alert = await screen.findByRole("alert");
        expect(alert.textContent).toMatch(/contains a secret/i);
        expect(screen.getByText("User's name is Alice.")).toBeTruthy();
    });

    it("reloads the list when the server says the suggestion was already resolved", async () => {
        acceptMock.mockRejectedValue(httpError(409, "Proposal already rejected"));
        const user = userEvent.setup();
        render(<MemoryProposalInbox />);

        await user.click(
            await screen.findByRole("button", {
                name: "Accept suggestion: User's name is Alice.",
            })
        );

        await screen.findByRole("alert");
        await waitFor(() => expect(listMock).toHaveBeenCalledTimes(2));
    });

    it("shows a load error instead of an empty inbox", async () => {
        listMock.mockRejectedValue(new Error("Network Error"));
        render(<MemoryProposalInbox />);

        const alert = await screen.findByRole("alert");
        expect(alert.textContent).toMatch(/network error/i);
        expect(screen.queryByText(/no memory suggestions waiting/i)).toBeNull();
    });

    it("refreshes on demand", async () => {
        const user = userEvent.setup();
        render(<MemoryProposalInbox />);
        await screen.findByText("User's name is Alice.");

        await user.click(
            screen.getByRole("button", { name: "Refresh memory suggestions" })
        );

        await waitFor(() => expect(listMock).toHaveBeenCalledTimes(2));
    });
});
