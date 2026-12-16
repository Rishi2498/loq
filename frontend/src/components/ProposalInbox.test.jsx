import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import React from "react";
import ProposalInbox from "./ProposalInbox";

const baseProposal = {
    id: "prop-1",
    user_id: "user1",
    job_id: "job-1",
    session_id: "s1",
    source_message_id: "m1",
    category: "profile",
    content: "User's name is Alice.",
    source_reference: "m1",
    importance_score: 8,
    confidence_score: 9,
    reason: "name",
    status: "pending",
    resolved_at: null,
    accepted_memory_id: null,
    created_at: "2026-12-12T12:00:00.000000",
};

const mockListProposals = vi.fn();
const mockAcceptProposal = vi.fn();
const mockRejectProposal = vi.fn();

vi.mock("../services/assistant", () => ({
    listProposals: (...args) => mockListProposals(...args),
    acceptProposal: (...args) => mockAcceptProposal(...args),
    rejectProposal: (...args) => mockRejectProposal(...args),
}));

beforeEach(() => {
    vi.resetAllMocks();
    localStorage.clear();
});

afterEach(() => {
    vi.unstubAllGlobals();
});

describe("ProposalInbox", () => {
    it("shows loading state initially", async () => {
        mockListProposals.mockReturnValue(new Promise(() => {}));
        render(<ProposalInbox />);
        expect(screen.getByText(/loading…/i)).not.toBeNull();
    });

    it("shows empty state when no proposals", async () => {
        mockListProposals.mockResolvedValue([]);
        render(<ProposalInbox />);
        await waitFor(() =>
            expect(screen.getByText(/no pending memory proposals/i)).not.toBeNull()
        );
        expect(screen.queryByText(/loading…/i)).toBeNull();
    });

    it("lists pending proposals with content and metadata", async () => {
        mockListProposals.mockResolvedValue([baseProposal]);
        render(<ProposalInbox />);
        await waitFor(() =>
            expect(screen.getByText("User's name is Alice.")).not.toBeNull()
        );
        expect(screen.getByText(/profile/i)).not.toBeNull();
        expect(screen.getByText(/imp 8\/10/i)).not.toBeNull();
        expect(screen.getByText(/conf 9\/10/i)).not.toBeNull();
    });

    it("accept removes proposal and calls API", async () => {
        mockListProposals.mockResolvedValue([baseProposal]);
        mockAcceptProposal.mockResolvedValue({
            id: "mem-1",
            user_id: "user1",
            category: "profile",
            content: "User's name is Alice.",
            importance_score: 8,
            confidence_score: 9,
            created_at: "2026-12-12T12:00:00.000000",
        });
        render(<ProposalInbox />);
        await waitFor(() =>
            expect(screen.getByText("User's name is Alice.")).not.toBeNull()
        );
        fireEvent.click(screen.getByText(/accept/i));
        await waitFor(() => expect(mockAcceptProposal).toHaveBeenCalledWith("prop-1"));
        await waitFor(() =>
            expect(screen.queryByText("User's name is Alice.")).toBeNull()
        );
    });

    it("reject removes proposal and calls API", async () => {
        mockListProposals.mockResolvedValue([baseProposal]);
        mockRejectProposal.mockResolvedValue(undefined);
        render(<ProposalInbox />);
        await waitFor(() =>
            expect(screen.getByText("User's name is Alice.")).not.toBeNull()
        );
        fireEvent.click(screen.getByText(/reject/i));
        await waitFor(() => expect(mockRejectProposal).toHaveBeenCalledWith("prop-1"));
        await waitFor(() =>
            expect(screen.queryByText("User's name is Alice.")).toBeNull()
        );
    });

    it("shows error when fetch fails", async () => {
        mockListProposals.mockRejectedValue(new Error("network down"));
        render(<ProposalInbox />);
        await waitFor(() =>
            expect(screen.getByText(/network down/i)).not.toBeNull()
        );
    });

    it("refresh reloads proposals", async () => {
        mockListProposals.mockResolvedValueOnce([]).mockResolvedValueOnce([baseProposal]);
        render(<ProposalInbox />);
        await waitFor(() =>
            expect(screen.getByText(/no pending memory proposals/i)).not.toBeNull()
        );
        fireEvent.click(screen.getByTitle(/refresh/i));
        await waitFor(() =>
            expect(screen.getByText("User's name is Alice.")).not.toBeNull()
        );
        expect(mockListProposals).toHaveBeenCalledTimes(2);
    });

    it("disables buttons while deciding", async () => {
        let resolveAccept;
        mockListProposals.mockResolvedValue([baseProposal]);
        mockAcceptProposal.mockImplementation(
            () => new Promise((resolve) => (resolveAccept = resolve))
        );
        render(<ProposalInbox />);
        await waitFor(() =>
            expect(screen.getByText("User's name is Alice.")).not.toBeNull()
        );
        fireEvent.click(screen.getByText(/accept/i));
        // Button should show saving state while deciding.
        await waitFor(() =>
            expect(screen.getByText(/saving…/i)).not.toBeNull()
        );
        resolveAccept();
        await waitFor(() =>
            expect(screen.queryByText("User's name is Alice.")).toBeNull()
        );
    });
});
