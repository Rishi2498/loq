import axios from "axios";
import { BACKEND_URL } from "./api";

const authApi = axios.create({
    baseURL: `${BACKEND_URL}`,
    headers: {
        "Content-Type": "application/json",
    },
});

export const TOKEN_STORAGE_KEY = "loqai_access_token";

export function getStoredToken() {
    if (typeof localStorage === "undefined") return null;
    return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token) {
    if (typeof localStorage === "undefined") return;
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
}

export function removeStoredToken() {
    if (typeof localStorage === "undefined") return;
    localStorage.removeItem(TOKEN_STORAGE_KEY);
}

export async function register({ email, username, password }) {
    const response = await authApi.post("/auth/register", {
        email,
        username,
        password,
    });
    return response.data;
}

export async function login({ username, password }) {
    const response = await authApi.post("/auth/login", {
        username,
        password,
    });
    const { access_token } = response.data;
    setStoredToken(access_token);
    return response.data;
}

export async function logout() {
    removeStoredToken();
}

export async function getCurrentUser() {
    const token = getStoredToken();
    if (!token) return null;
    const response = await authApi.get("/auth/me", {
        headers: { Authorization: `Bearer ${token}` },
    });
    return response.data;
}

export function authHeaders() {
    const token = getStoredToken();
    if (token) {
        return { Authorization: `Bearer ${token}` };
    }
    return {};
}

export function isAuthenticated() {
    return !!getStoredToken();
}

// ---------------------------------------------------------------------------
// Browser notifications
// ---------------------------------------------------------------------------

export function isBrowserNotificationSupported() {
    return typeof window !== "undefined" && "Notification" in window;
}

export function getBrowserNotificationPermission() {
    if (!isBrowserNotificationSupported()) return "unsupported";
    return Notification.permission;
}

export async function requestBrowserNotificationPermission() {
    if (!isBrowserNotificationSupported()) {
        return "unsupported";
    }
    if (Notification.permission === "granted") {
        return "granted";
    }
    if (Notification.permission === "denied") {
        return "denied";
    }
    const permission = await Notification.requestPermission();
    return permission;
}

export function showBrowserNotification(title, options = {}) {
    if (!isBrowserNotificationSupported()) return null;
    if (Notification.permission !== "granted") return null;
    return new Notification(title, {
        icon: "/favicon.svg",
        ...options,
    });
}

