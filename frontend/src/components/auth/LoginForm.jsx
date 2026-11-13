import { useState } from "react";
import { login, register } from "../../services/auth";
import { useAuth } from "../../context/AuthContext";
import { AlertCircle, Lock, UserPlus } from "lucide-react";

export default function LoginForm() {
    const { login: contextLogin } = useAuth();
    const [mode, setMode] = useState("login"); // "login" | "register"
    const [email, setEmail] = useState("");
    const [username, setUsername] = useState("");
    const [password, setPassword] = useState("");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);

    const handleSubmit = async (event) => {
        event.preventDefault();
        setError(null);
        setLoading(true);
        try {
            if (mode === "login") {
                await login({ username, password });
            } else {
                await register({ email, username, password });
                await login({ username, password });
            }
            const token = localStorage.getItem("loqai_access_token");
            if (token) contextLogin(token);
        } catch (err) {
            setError(
                err.response?.data?.detail ||
                err.message ||
                "Authentication failed."
            );
        } finally {
            setLoading(false);
        }
    };

    return (
        <section className="assistant-auth-panel">
            <div className="assistant-auth-card">
                <div className="assistant-auth-header">
                    {mode === "login" ? (
                        <>
                            <Lock size={24} aria-hidden="true" />
                            <h2>Sign in to LOQ</h2>
                        </>
                    ) : (
                        <>
                            <UserPlus size={24} aria-hidden="true" />
                            <h2>Create an account</h2>
                        </>
                    )}
                </div>

                {error && (
                    <div className="notice notice--error" role="alert">
                        <AlertCircle size={14} aria-hidden="true" />
                        {error}
                    </div>
                )}

                <form onSubmit={handleSubmit}>
                    {mode === "register" && (
                        <div className="auth-field">
                            <label htmlFor="email">Email address</label>
                            <input
                                id="email"
                                type="email"
                                required
                                autoComplete="email"
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                disabled={loading}
                            />
                        </div>
                    )}
                    <div className="auth-field">
                        <label htmlFor="username">Username</label>
                        <input
                            id="username"
                            type="text"
                            required
                            autoComplete="username"
                            value={username}
                            onChange={(e) => setUsername(e.target.value)}
                            disabled={loading}
                        />
                    </div>
                    <div className="auth-field">
                        <label htmlFor="password">Password</label>
                        <input
                            id="password"
                            type="password"
                            required
                            minLength={8}
                            autoComplete="current-password"
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                            disabled={loading}
                        />
                    </div>
                    <button
                        type="submit"
                        className="composer-send"
                        disabled={loading}
                    >
                        {mode === "login" ? "Sign in" : "Create account"}
                    </button>
                </form>

                <p className="assistant-auth-toggle">
                    {mode === "login"
                        ? "Don't have an account? "
                        : "Already have an account? "}
                    <button
                        type="button"
                        onClick={() =>
                            setMode(mode === "login" ? "register" : "login")
                        }
                    >
                        {mode === "login" ? "Register" : "Sign in"}
                    </button>
                </p>
            </div>
        </section>
    );
}
