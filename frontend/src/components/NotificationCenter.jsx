import { useCallback, useEffect, useState } from "react";
import { Bell, CheckCircle2 } from "lucide-react";
import {
    getUnreadNotificationCount,
    listNotifications,
    markNotificationRead,
    markAllNotificationsRead,
} from "../services/assistant";

export default function NotificationCenter() {
    const [notifications, setNotifications] = useState([]);
    const [unreadCount, setUnreadCount] = useState(0);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);
    const [filter, setFilter] = useState("all"); // all | unread | read

    const load = useCallback(async () => {
        setLoading(true);
        setError(null);
        try {
            const [data, countData] = await Promise.all([
                listNotifications(),
                getUnreadNotificationCount(),
            ]);
            setNotifications(data || []);
            setUnreadCount(countData.unread_count || 0);
        } catch (err) {
            setError(err.message || "Failed to load notifications");
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        load();
    }, [load]);

    const handleMarkRead = useCallback(async (id) => {
        try {
            await markNotificationRead(id);
            setNotifications((prev) =>
                prev.map((n) =>
                    n.id === id ? { ...n, read_at: new Date().toISOString() } : n
                )
            );
            setUnreadCount((prev) => Math.max(0, prev - 1));
        } catch (err) {
            setError(err.message || "Failed to mark notification as read");
        }
    }, []);

    const handleMarkAllRead = useCallback(async () => {
        try {
            await markAllNotificationsRead();
            setNotifications((prev) =>
                prev.map((n) => ({ ...n, read_at: new Date().toISOString() }))
            );
            setUnreadCount(0);
        } catch (err) {
            setError(err.message || "Failed to mark all notifications as read");
        }
    }, []);

    const visible = notifications.filter((n) => {
        if (filter === "unread") return !n.read_at;
        if (filter === "read") return !!n.read_at;
        return true;
    });

    return (
        <section className="notification-center">
            <div className="notification-center-header">
                <Bell size={20} aria-hidden="true" />
                <h1>Notifications</h1>
                <span className="notification-count-badge">{unreadCount} unread</span>
            </div>

            {error && (
                <div className="notice notice--error" role="alert">{error}</div>
            )}

            {loading && !error && (
                <div className="assistant-loading">Loading notifications…</div>
            )}

            {!loading && !error && (
                <>
                    <div className="notification-filters">
                        <button
                            type="button"
                            className={`filter-btn ${filter === "all" ? "filter-btn--active" : ""}`}
                            onClick={() => setFilter("all")}
                        >
                            All
                        </button>
                        <button
                            type="button"
                            className={`filter-btn ${filter === "unread" ? "filter-btn--active" : ""}`}
                            onClick={() => setFilter("unread")}
                        >
                            Unread
                        </button>
                        <button
                            type="button"
                            className={`filter-btn ${filter === "read" ? "filter-btn--active" : ""}`}
                            onClick={() => setFilter("read")}
                        >
                            Read
                        </button>
                        <button
                            type="button"
                            className="btn btn--primary"
                            onClick={handleMarkAllRead}
                            disabled={unreadCount === 0 || loading}
                        >
                            Mark all as read
                        </button>
                    </div>

                    <div className="notification-list">
                        {visible.length === 0 && (
                            <div className="notice">
                                {filter === "unread"
                                    ? "No unread notifications."
                                    : filter === "read"
                                      ? "No read notifications."
                                      : "No notifications yet."}
                            </div>
                        )}
                        {visible.map((n) => (
                            <div
                                key={n.id}
                                className={`notification-item ${n.read_at ? "notification-item--read" : "notification-item--unread"}`}
                                onClick={() => handleMarkRead(n.id)}
                            >
                                <div className="notification-item-checkbox">
                                    {!n.read_at && (
                                        <CheckCircle2 size={16} />
                                    )}
                                </div>
                                <div className="notification-item-content">
                                    <div className="notification-item-title">{n.title}</div>
                                    <div className="notification-item-body">{n.body}</div>
                                    {n.created_at && (
                                        <div className="notification-item-time">
                                            {new Date(n.created_at).toLocaleString()}
                                        </div>
                                    )}
                                </div>
                            </div>
                        ))}
                    </div>
                </>
            )}
        </section>
    );
}
