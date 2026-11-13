import { useCallback, useEffect, useState } from "react";
import { Bell, BellDot, X } from "lucide-react";
import {
    getUnreadNotificationCount,
    listNotifications,
    markNotificationRead,
    markAllNotificationsRead,
} from "../services/assistant";

export default function NotificationBell() {
    const [unreadCount, setUnreadCount] = useState(0);
    const [open, setOpen] = useState(false);
    const [notifications, setNotifications] = useState([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);

    const loadCount = useCallback(async () => {
        try {
            const data = await getUnreadNotificationCount();
            setUnreadCount(data.unread_count || 0);
        } catch (err) {
            setError(err.message || "Failed to load notification count");
        }
    }, []);

    const loadNotifications = useCallback(async () => {
        setLoading(true);
        setError(null);
        try {
            const data = await listNotifications(true);
            setNotifications(data || []);
        } catch (err) {
            setError(err.message || "Failed to load notifications");
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        loadCount();
    }, [loadCount]);

    useEffect(() => {
        if (open) {
            loadNotifications();
        }
    }, [open, loadNotifications]);

    const handleMarkRead = useCallback(async (id) => {
        try {
            await markNotificationRead(id);
            setNotifications((prev) =>
                prev.map((n) => (n.id === id ? { ...n, read_at: new Date().toISOString() } : n))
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

    const handleToggle = () => {
        setOpen(!open);
        if (!open) {
            loadNotifications();
        }
    };

    const handleClose = () => setOpen(false);

    return (
        <div className="notification-bell-wrapper">
            <button
                type="button"
                className="notification-bell"
                onClick={handleToggle}
                aria-label={
                    unreadCount > 0
                        ? `${unreadCount} unread notifications`
                        : "Notifications"
                }
                aria-expanded={open}
            >
                {unreadCount > 0 ? <BellDot size={18} /> : <Bell size={18} />}
                {unreadCount > 0 && (
                    <span className="notification-badge">{unreadCount}</span>
                )}
            </button>

            {open && (
                <div
                    className="notification-dropdown"
                    onClick={(e) => e.stopPropagation()}
                >
                    <div className="notification-dropdown-header">
                        <h3>Notifications</h3>
                        <button
                            type="button"
                            className="notification-mark-all"
                            onClick={handleMarkAllRead}
                            disabled={unreadCount === 0 || loading}
                        >
                            Mark all as read
                        </button>
                        <button
                            type="button"
                            className="notification-close"
                            onClick={handleClose}
                        >
                            <X size={16} />
                        </button>
                    </div>

                    {error && (
                        <div className="notice notice--error" role="alert">
                            {error}
                        </div>
                    )}

                    {loading && notifications.length === 0 && (
                        <div className="notice">Loading…</div>
                    )}

                    {notifications.length === 0 && !loading && !error && (
                        <div className="notice">No notifications.</div>
                    )}

                    {!loading && notifications.map((n) => (
                        <div
                            key={n.id}
                            className={`notification-item ${n.read_at ? "notification-item--read" : "notification-item--unread"}`}
                            onClick={() => handleMarkRead(n.id)}
                        >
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
            )}
        </div>
    );
}
