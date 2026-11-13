import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AgentPanel from "./components/Agents/AgentPanel";

const listAgentPlansMock = vi.fn();
const createAgentPlanMock = vi.fn();
const getAgentPlanMock = vi.fn();
const executeAgentPlanMock = vi.fn();
const approveAgentSubtaskMock = vi.fn();
const cancelAgentPlanMock = vi.fn();

vi.mock("./services/assistant", () => ({
    listAgentPlans: (...args) => listAgentPlansMock(...args),
    createAgentPlan: (...args) => createAgentPlanMock(...args),
    getAgentPlan: (...args) => getAgentPlanMock(...args),
    executeAgentPlan: (...args) => executeAgentPlanMock(...args),
    approveAgentSubtask: (...args) => approveAgentSubtaskMock(...args),
    cancelAgentPlan: (...args) => cancelAgentPlanMock(...args),
}));

function plan(overrides = {}) {
    return {
        id: "p1",
        goal: "Write a report",
        status: "ready",
        subtasks: [
            {
                id: "s1",
                step_order: 1,
                description: "Draft the report",
                tool: "notes_create",
                status: "pending",
                error: null,
            },
        ],
        ...overrides,
    };
}

beforeEach(() => {
    listAgentPlansMock.mockReset().mockResolvedValue([]);
    createAgentPlanMock.mockReset().mockResolvedValue(plan());
    getAgentPlanMock.mockReset().mockResolvedValue(plan());
    executeAgentPlanMock.mockReset().mockResolvedValue(plan());
    approveAgentSubtaskMock.mockReset().mockResolvedValue(plan());
    cancelAgentPlanMock.mockReset().mockResolvedValue(plan());
});

afterEach(() => {
    cleanup();
});

describe("AgentPanel", () => {
    it("creates a plan and shows its subtasks", async () => {
        const user = userEvent.setup();
        render(<AgentPanel />);

        await user.type(
            screen.getByPlaceholderText(/multi-step task/i),
            "Write a report"
        );
        await user.click(screen.getByRole("button", { name: "Plan" }));

        expect(createAgentPlanMock).toHaveBeenCalledWith("Write a report");
        expect(await screen.findByText("Draft the report")).toBeTruthy();
        expect(screen.getByText("notes_create")).toBeTruthy();
    });

    it("opens a plan and approves a waiting subtask", async () => {
        const waiting = plan({
            status: "waiting_for_approval",
            subtasks: [
                {
                    id: "s1",
                    step_order: 1,
                    description: "Send the report",
                    tool: "notes_create",
                    status: "waiting_for_approval",
                    error: null,
                },
            ],
        });
        listAgentPlansMock.mockResolvedValue([waiting]);
        getAgentPlanMock.mockResolvedValue(waiting);

        const user = userEvent.setup();
        render(<AgentPanel />);

        await user.click(
            await screen.findByRole("button", { name: /write a report/i })
        );
        await user.click(
            await screen.findByRole("button", { name: "Approve" })
        );

        await waitFor(() =>
            expect(approveAgentSubtaskMock).toHaveBeenCalledWith("p1", "s1")
        );
    });
});
