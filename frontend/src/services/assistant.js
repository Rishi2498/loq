import axios from "axios";
import { BACKEND_URL } from "./api";
import { authHeaders, isAuthenticated } from "./auth";

const assistantApi = axios.create({
    baseURL: `${BACKEND_URL}/api/assistant`,
    headers: {
        "Content-Type": "application/json",
    },
});

export const DEV_USER_ID = "dev-user";

export function assistantHeaders() {
    const headers = authHeaders();
    // In development without a JWT token, fall back to X-User-Id header
    // so the assistant works out of the box (AUTH_REQUIRED=false).
    if (!headers.Authorization && !isAuthenticated()) {
        headers["X-User-Id"] = DEV_USER_ID;
    }
    return headers;
}

// ---------------------------------------------------------------------------
// Sessions
// ---------------------------------------------------------------------------

export async function createSession(title) {
    const response = await assistantApi.post(
        "/sessions", { title }, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function listSessions() {
    const response = await assistantApi.get(
        "/sessions", { headers: assistantHeaders() }
    );
    return response.data;
}

export async function getSession(sessionId) {
    const response = await assistantApi.get(
        `/sessions/${sessionId}`, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function deleteSession(sessionId) {
    const response = await assistantApi.delete(
        `/sessions/${sessionId}`, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function listMessages(sessionId) {
    const response = await assistantApi.get(
        `/sessions/${sessionId}/messages`, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function addMessage(sessionId, role, content) {
    const response = await assistantApi.post(
        `/sessions/${sessionId}/messages`,
        { role, content },
        { headers: assistantHeaders() }
    );
    return response.data;
}

// ---------------------------------------------------------------------------
// Chat
// ---------------------------------------------------------------------------

export async function chat(message, sessionId, mode = "auto") {
    const response = await assistantApi.post(
        "/chat",
        { message, session_id: sessionId, mode },
        { headers: assistantHeaders() }
    );
    return response.data;
}

// ---------------------------------------------------------------------------
// Streaming chat
//
// Consumes /api/assistant/chat/stream as an SSE event stream and invokes
// onDelta(chunk) for every chat_delta frame. Resolves with the complete
// assistant message once the completed frame arrives. Rejects on error.
// ---------------------------------------------------------------------------

export async function chatStream(message, sessionId, onDelta, mode = "auto") {
    const controller = new AbortController();
    const response = await fetch(
        `${BACKEND_URL}/api/assistant/chat/stream`,
        {
            method: "POST",
            headers: {
                ...assistantHeaders(),
                Accept: "text/event-stream",
                "Content-Type": "application/json",
            },
            body: JSON.stringify({
                message,
                session_id: sessionId,
                mode,
            }),
            signal: controller.signal,
        }
    );

    if (!response.ok) {
        const err = await response.json().catch(() => ({}));
        throw new Error(err.detail || err.message || `Chat stream failed (${response.status})`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let fullMessage = "";
    let sessionIdResolved = sessionId;

    try {
        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split("\n\n");
            buffer = lines.pop() || ""; // keep incomplete last line in buffer

            for (const line of lines) {
                if (!line.startsWith("data:")) continue;
                const payload = line.slice(5).trim();
                if (!payload) continue;

                let parsed;
                try {
                    parsed = JSON.parse(payload);
                } catch {
                    continue;
                }

                const event = parsed.event;

                if (event === "accepted") {
                    if (parsed.session_id) sessionIdResolved = parsed.session_id;
                    continue;
                }

                if (event === "chat_delta") {
                    const delta = (parsed.data && parsed.data.delta) || "";
                    if (delta) {
                        fullMessage += delta;
                        if (onDelta) onDelta(delta, fullMessage);
                    }
                    continue;
                }

                if (event === "completed") {
                    return {
                        message: fullMessage,
                        session_id: parsed.session_id || sessionIdResolved,
                        mode: "personal",
                        intent: "personal_chat",
                        memories_used: (parsed.data && parsed.data.memories_used) || [],
                        memory_proposals: (parsed.data && parsed.data.memory_proposals) || [],
                        plan_available: false,
                        self_evolution_operation: null,
                    };
                }

                if (event === "error") {
                    throw new Error(parsed.message || "Chat stream error");
                }
            }
        }
    } finally {
        reader.releaseLock();
    }

    return {
        message: fullMessage,
        session_id: sessionIdResolved,
        mode: "personal",
        intent: "personal_chat",
    };
}

// ---------------------------------------------------------------------------
// Tasks
// ---------------------------------------------------------------------------

export async function listTasks(status) {
    const params = status ? { status } : {};
    const response = await assistantApi.get(
        "/tasks", { params, headers: assistantHeaders() }
    );
    return response.data;
}

export async function createTask(task) {
    const response = await assistantApi.post(
        "/tasks", task, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function getTask(taskId) {
    const response = await assistantApi.get(
        `/tasks/${taskId}`, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function updateTask(taskId, patch) {
    const response = await assistantApi.patch(
        `/tasks/${taskId}`, patch, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function deleteTask(taskId) {
    const response = await assistantApi.delete(
        `/tasks/${taskId}`, { headers: assistantHeaders() }
    );
    return response.data;
}

// ---------------------------------------------------------------------------
// Notes
// ---------------------------------------------------------------------------

export async function listNotes() {
    const response = await assistantApi.get(
        "/notes", { headers: assistantHeaders() }
    );
    return response.data;
}

export async function createNote(note) {
    const response = await assistantApi.post(
        "/notes", note, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function getNote(noteId) {
    const response = await assistantApi.get(
        `/notes/${noteId}`, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function updateNote(noteId, patch) {
    const response = await assistantApi.patch(
        `/notes/${noteId}`, patch, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function deleteNote(noteId) {
    const response = await assistantApi.delete(
        `/notes/${noteId}`, { headers: assistantHeaders() }
    );
    return response.data;
}

// ---------------------------------------------------------------------------
// Tools
// ---------------------------------------------------------------------------

export async function listTools() {
    const response = await assistantApi.get(
        "/tools", { headers: assistantHeaders() }
    );
    return response.data;
}

export async function executeTool(name, arguments_, approved = false) {
    const response = await assistantApi.post(
        `/tools/${name}/execute`,
        { name, arguments: arguments_ },
        { params: { approved }, headers: assistantHeaders() }
    );
    return response.data;
}

export async function approveTool(name) {
    const response = await assistantApi.post(
        `/tools/${name}/approve`,
        {},
        { headers: assistantHeaders() }
    );
    return response.data;
}

// ---------------------------------------------------------------------------
// Memories
// ---------------------------------------------------------------------------

export async function listMemories(category) {
    const params = category ? { category } : {};
    const response = await assistantApi.get(
        "/memories", { params, headers: assistantHeaders() }
    );
    return response.data;
}

export async function getMemory(memoryId) {
    const response = await assistantApi.get(
        `/memories/${memoryId}`, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function createMemory(memory) {
    const response = await assistantApi.post(
        "/memories", memory, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function updateMemory(memoryId, patch) {
    const response = await assistantApi.patch(
        `/memories/${memoryId}`, patch, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function deleteMemory(memoryId) {
    const response = await assistantApi.delete(
        `/memories/${memoryId}`, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function searchMemories(query, category) {
    const response = await assistantApi.post(
        "/memories/search",
        { query, category },
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function extractMemories(text) {
    const response = await assistantApi.post(
        "/memories/extract",
        { query: text },
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function reviewMemory(review) {
    const response = await assistantApi.post(
        "/memories/review",
        review,
        { headers: assistantHeaders() }
    );
    return response.data;
}

// ---------------------------------------------------------------------------
// Memory proposals (M13.5C)
// ---------------------------------------------------------------------------

export async function listProposals(status = "pending", limit = 50) {
    const params = { status, limit };
    const response = await assistantApi.get(
        "/memories/proposals", { params, headers: assistantHeaders() }
    );
    return response.data;
}

export async function acceptProposal(proposalId) {
    const response = await assistantApi.post(
        `/memories/proposals/${proposalId}/accept`,
        null,
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function rejectProposal(proposalId) {
    const response = await assistantApi.post(
        `/memories/proposals/${proposalId}/reject`,
        null,
        { headers: assistantHeaders() }
    );
    return response.data;
}

// ---------------------------------------------------------------------------
// Reminders & notifications (Phase 4A)
// ---------------------------------------------------------------------------

export async function listReminders(status) {
    const params = status ? { status } : {};
    const response = await assistantApi.get(
        "/reminders", { params, headers: assistantHeaders() }
    );
    return response.data;
}

export async function createReminder(reminder) {
    const response = await assistantApi.post(
        "/reminders", reminder, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function getReminder(reminderId) {
    const response = await assistantApi.get(
        `/reminders/${reminderId}`, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function completeReminder(reminderId) {
    const response = await assistantApi.post(
        `/reminders/${reminderId}/complete`,
        {},
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function snoozeReminder(reminderId, minutes = 30) {
    const response = await assistantApi.post(
        `/reminders/${reminderId}/snooze`,
        { minutes },
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function cancelReminder(reminderId) {
    const response = await assistantApi.post(
        `/reminders/${reminderId}/cancel`,
        {},
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function listNotifications(unreadOnly = false) {
    const response = await assistantApi.get(
        "/notifications",
        { params: { unread_only: unreadOnly }, headers: assistantHeaders() }
    );
    return response.data;
}

export async function getUnreadNotificationCount() {
    const response = await assistantApi.get(
        "/notifications/unread-count",
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function markNotificationRead(notificationId) {
    const response = await assistantApi.post(
        `/notifications/${notificationId}/read`,
        {},
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function markAllNotificationsRead() {
    const response = await assistantApi.post(
        "/notifications/read-all",
        {},
        { headers: assistantHeaders() }
    );
    return response.data;
}

// ---------------------------------------------------------------------------
// Tool planning & execution (Phase 2B)
// ---------------------------------------------------------------------------

export async function planTools(message, sessionId, autoExecuteReadOnly = true) {
    const response = await assistantApi.post(
        "/plan",
        { message, session_id: sessionId, auto_execute_readonly: autoExecuteReadOnly },
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function executePlan(message, sessionId, autoExecuteReadOnly = true, plan) {
    const body = { message, session_id: sessionId, auto_execute_readonly: autoExecuteReadOnly };
    if (plan) body.plan = plan;
    const response = await assistantApi.post(
        "/execute",
        body,
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function listExecutions(sessionId, limit = 50) {
    const params = sessionId ? { session_id: sessionId, limit } : { limit };
    const response = await assistantApi.get(
        "/executions", { params, headers: assistantHeaders() }
    );
    return response.data;
}

export async function listPendingApprovals() {
    const response = await assistantApi.get(
        "/approvals/pending", { headers: assistantHeaders() }
    );
    return response.data;
}

export async function approveToolExecution(approvalId) {
    const response = await assistantApi.post(
        `/approvals/${approvalId}/approve`,
        {},
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function rejectToolExecution(approvalId) {
    const response = await assistantApi.post(
        `/approvals/${approvalId}/reject`,
        {},
        { headers: assistantHeaders() }
    );
    return response.data;
}

// ---------------------------------------------------------------------------
// Agent plans (Phase 5)
// ---------------------------------------------------------------------------

export async function listAgentPlans(status, limit = 50) {
    const params = status ? { status, limit } : { limit };
    const response = await assistantApi.get(
        "/agent/plans", { params, headers: assistantHeaders() }
    );
    return response.data;
}

export async function createAgentPlan(goal) {
    const response = await assistantApi.post(
        "/agent/plan",
        { goal },
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function getAgentPlan(planId) {
    const response = await assistantApi.get(
        `/agent/plans/${planId}`, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function executeAgentPlan(planId, autoExecuteReadOnly = true) {
    const response = await assistantApi.post(
        `/agent/plans/${planId}/execute`,
        { auto_execute_readonly: autoExecuteReadOnly },
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function approveAgentSubtask(planId, subtaskId) {
    const response = await assistantApi.post(
        `/agent/plans/${planId}/approve`,
        { subtask_id: subtaskId },
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function cancelAgentPlan(planId) {
    const response = await assistantApi.post(
        `/agent/plans/${planId}/cancel`,
        {},
        { headers: assistantHeaders() }
    );
    return response.data;
}

// ---------------------------------------------------------------------------
// Email (Gmail)
// ---------------------------------------------------------------------------

export async function getEmailStatus() {
    const response = await assistantApi.get(
        "/email/status", { headers: assistantHeaders() }
    );
    return response.data;
}

export async function startGmailConnect() {
    const response = await assistantApi.post(
        "/email/connect/start", {}, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function listEmailMessages(maxResults = 20) {
    const response = await assistantApi.get(
        "/email/messages",
        { params: { max_results: maxResults }, headers: assistantHeaders() }
    );
    return response.data;
}

export async function createGmailDraft(message) {
    const response = await assistantApi.post(
        "/email/drafts", message, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function sendGmail(message) {
    const response = await assistantApi.post(
        "/email/send", message, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function disconnectGmail() {
    const response = await assistantApi.post(
        "/email/disconnect", {}, { headers: assistantHeaders() }
    );
    return response.data;
}

// ---------------------------------------------------------------------------
// Research briefs
// ---------------------------------------------------------------------------

export async function listResearchBriefs() {
    const response = await assistantApi.get(
        "/research/briefs", { headers: assistantHeaders() }
    );
    return response.data;
}

export async function createResearchBrief(brief) {
    const response = await assistantApi.post(
        "/research/briefs", brief, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function getResearchBrief(briefId) {
    const response = await assistantApi.get(
        `/research/briefs/${briefId}`, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function deleteResearchBrief(briefId) {
    const response = await assistantApi.delete(
        `/research/briefs/${briefId}`, { headers: assistantHeaders() }
    );
    return response.status;
}

export async function exportResearchBrief(briefId) {
    const response = await assistantApi.get(
        `/research/briefs/${briefId}/export`,
        { responseType: "blob", headers: assistantHeaders() }
    );
    return response.data;
}

export async function listResearchSchedules() {
    const response = await assistantApi.get(
        "/research/schedules", { headers: assistantHeaders() }
    );
    return response.data;
}

export async function createResearchSchedule(schedule) {
    const response = await assistantApi.post(
        "/research/schedules", schedule, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function getResearchSchedule(scheduleId) {
    const response = await assistantApi.get(
        `/research/schedules/${scheduleId}`, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function updateResearchSchedule(scheduleId, changes) {
    const response = await assistantApi.patch(
        `/research/schedules/${scheduleId}`, changes, { headers: assistantHeaders() }
    );
    return response.data;
}

export async function cancelResearchSchedule(scheduleId) {
    const response = await assistantApi.delete(
        `/research/schedules/${scheduleId}`, { headers: assistantHeaders() }
    );
    return response.data;
}

export default assistantApi;
