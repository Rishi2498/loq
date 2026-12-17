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

export async function chat(message, sessionId, mode = "personal") {
    const response = await assistantApi.post(
        "/chat",
        { message, session_id: sessionId, mode },
        { headers: assistantHeaders() }
    );
    return response.data;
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

// ---------------------------------------------------------------------------
// Memory proposals: durable suggestions the user reviews explicitly.
// Nothing becomes a memory unless acceptMemoryProposal is called.
// ---------------------------------------------------------------------------

export async function listMemoryProposals(status = "pending") {
    const response = await assistantApi.get(
        "/memories/proposals",
        { params: { status }, headers: assistantHeaders() }
    );
    return response.data;
}

export async function getMemoryProposalCount() {
    const response = await assistantApi.get(
        "/memories/proposals/count", { headers: assistantHeaders() }
    );
    return response.data;
}

export async function acceptMemoryProposal(proposalId, edits = {}) {
    const response = await assistantApi.post(
        `/memories/proposals/${encodeURIComponent(proposalId)}/accept`,
        edits,
        { headers: assistantHeaders() }
    );
    return response.data;
}

export async function rejectMemoryProposal(proposalId) {
    const response = await assistantApi.post(
        `/memories/proposals/${encodeURIComponent(proposalId)}/reject`,
        {},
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

export async function executePlan(message, sessionId, autoExecuteReadOnly = true) {
    const response = await assistantApi.post(
        "/execute",
        { message, session_id: sessionId, auto_execute_readonly: autoExecuteReadOnly },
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

export default assistantApi;
