import axios from "axios";
import { BACKEND_URL } from "./api";

const assistantApi = axios.create({
    baseURL: `${BACKEND_URL}/api/assistant`,
    headers: {
        "Content-Type": "application/json",
    },
});

// Development identity boundary: resolved from the X-User-Id header by
// the backend. In the browser we send a fixed dev id so personal data
// stays scoped without a real auth layer (Phase 7 adds real auth).
export const DEV_USER_ID = "dev-user";

export function assistantHeaders() {
    return { "X-User-Id": DEV_USER_ID };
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

export default assistantApi;
