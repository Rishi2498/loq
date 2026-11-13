# Phase 5 — Multi-Step Agent Orchestration & Execution

This document explains the architecture and implementation of Phase 5 in LOQ: multi-step agent planning, task dependency resolution, execution orchestration, tool integration, approval workflows, and the frontend AgentPanel.

## A. Overview

Phase 5 introduces autonomous agent orchestration to LOQ. Building upon the personal assistant capabilities, notification center, and tool registry established in earlier phases, Phase 5 enables users to submit complex goals that are automatically decomposed into structured plans with ordered subtasks, dependency mapping, selective approval gates, and stateful execution recovery.

## B. Architecture

### 1. Backend Orchestrator & Services
- **`backend/assistant/agent_orchestrator.py`**: Core engine handling plan execution, dependency ordering, tool invocation, permission checking, and `APPROVAL_PENDING` state management.
- **`backend/assistant/planning.py`**: Goal decomposition and plan generation logic.
- **`backend/assistant/execution.py`**: Subtask runner and orchestration loop.
- **`backend/assistant/tools/registry.py`**: Registry of available tools mapped to agent execution capabilities.
- **`backend/assistant/crud.py` & `models.py`**: Persistence layer for `AgentPlan` and `AgentSubtask`.

### 2. API Routes
- **`backend/api/assistant_routes.py`**: REST endpoints under `/api/assistant/agent/` for creating plans, listing plans, fetching plan details, executing execution steps, approving pending actions, and cancelling plans.

### 3. Frontend AgentPanel
- **`frontend/src/components/Agents/AgentPanel.jsx`**: User interface for goal submission, plan visualization, subtask dependency trees, approval prompts, and status monitoring.
- **`frontend/src/services/assistant.js`**: API helper methods for agent interactions.
- **`frontend/src/agent-panel.test.jsx`**: Unit tests verifying agent panel behavior.

## C. Execution Lifecycle

1. **Goal Submission**: The user enters a natural language goal in the AgentPanel.
2. **Plan Creation**: The backend planning service decomposes the goal into a series of subtasks with step numbers and dependencies.
3. **Dependency Mapping**: Subtask step numbers are mapped to database primary keys (subtask IDs) during persistence.
4. **Execution Loop**: The orchestrator checks subtask readiness (dependencies completed) and executes ready subtasks sequentially/concurrently.
5. **Approval Gates**: Subtasks requiring tool approval transition to `APPROVAL_PENDING`. Execution pauses until explicitly approved or rejected by the user.
6. **Result Persistence**: Outputs, errors, and status changes are recorded in the database and mirrored to the frontend via state updates.
7. **Completion / Failure**: The plan status updates to `completed` or `failed` depending on subtask outcomes.

## D. API Documentation

Endpoints implemented under `/api/assistant/agent/`:

| Endpoint | Method | Description | Auth |
|----------|--------|-------------|------+ |
| `/api/assistant/agent/plans` | POST | Create a new agent plan from a goal | JWT / Dev |
| `/api/assistant/agent/plans` | GET | List user agent plans | JWT / Dev |
| `/api/assistant/agent/plans/{id}` | GET | Get plan details and subtasks | JWT / Dev |
| `/api/assistant/agent/plans/{id}/execute` | POST | Execute pending plan subtasks | JWT / Dev |
| `/api/assistant/agent/subtasks/{id}/approve` | POST | Approve a pending approval subtask | JWT / Dev |
| `/api/assistant/agent/plans/{id}/cancel` | POST | Cancel an active plan | JWT / Dev |

## E. Database

- **Models**:
  - `AgentPlan`: Stores user ownership, original goal, overall status (`pending`, `running`, `completed`, `failed`, `cancelled`), timestamps.
  - `AgentSubtask`: Stores plan reference, step index, title, tool name, arguments, status (`pending`, `running`, `completed`, `failed`, `approval_pending`, `skipped`), dependencies (JSON list), result, and error.
- **Migration**: `backend/alembic/versions/fe3c1e7b075d_agent_plans_and_subtasks.py`.

## F. Frontend

- **AgentPanel (`AgentPanel.jsx`)**: Integrated into the main LOQ application shell (`App.jsx`). Allows users to input goals, view generated subtask trees, inspect tool execution progress, handle approval requests interactively, and cancel running plans.

## G. Setup and Migration

Run the following Windows PowerShell commands from the repository root (`C:\Users\rishikesh\loq`):

```powershell
# Run backend migrations
cd backend
python -m alembic upgrade head

# Run backend agent tests
python -m pytest tests/test_agent_orchestrator.py tests/test_agent_routes.py -q

# Run frontend tests
cd ../frontend
npm run test:unit -- --run
```

## H. Testing

- **Backend Agent Tests**: 13 tests passed (`test_agent_orchestrator.py`, `test_agent_routes.py`).
- **Frontend Unit Tests**: 25 tests passed across 3 test files, including `src/agent-panel.test.jsx`.
- **Frontend Build & Lint**: Build passed successfully; lint passed with existing warnings only.

## I. Known Limitations

- Complex multi-agent parallel delegation is scoped to single-user orchestrated execution plans.
- Layout verification includes minor pre-existing strictness warnings on specific small viewports.

## J. Manual Verification Checklist

1. Navigate to the AgentPanel in the LOQ interface.
2. Submit a sample goal (e.g., "Analyze repository structure and create summary note").
3. Verify that the plan is created and subtasks appear with correct dependencies.
4. Trigger execution and observe subtask status progression.
5. Verify approval prompt when a tool requiring confirmation is encountered.
6. Approve or cancel and verify UI updates accordingly.
