import { createContext, useContext, useEffect, useState } from "react";
import {
    getCurrentUser,
    isAuthenticated,
    logout,
    removeStoredToken,
    setStoredToken,
} from "../services/auth";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
    const [user, setUser] = useState(null);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        let mounted = true;
        (async () => {
            try {
                if (isAuthenticated()) {
                    const data = await getCurrentUser();
                    if (mounted && data) setUser(data);
                }
            } catch {
                // Token invalid or expired: clear it.
                if (mounted) {
                    removeStoredToken();
                    setUser(null);
                }
            } finally {
                if (mounted) setLoading(false);
            }
        })();
        return () => { mounted = false; };
    }, []);

    const handleLogin = (token) => {
        setStoredToken(token);
        setLoading(true);
        getCurrentUser()
            .then((data) => {
                if (data) setUser(data);
            })
            .catch(() => {
                setUser(null);
            })
            .finally(() => setLoading(false));
    };

    const handleLogout = () => {
        logout();
        setUser(null);
        // Reload to clear any stale state.
        window.location.reload();
    };

    const value = {
        user,
        loading,
        isAuthenticated: !!user,
        login: handleLogin,
        logout: handleLogout,
    };

    return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
    const context = useContext(AuthContext);
    if (!context) {
        throw new Error("useAuth must be used within an AuthProvider");
    }
    return context;
}

export default AuthContext;
