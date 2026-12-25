import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { Alert } from "../components/Alert";
import { Spinner } from "../components/Spinner";
import { useAuth } from "../hooks/useAuth";
import { getErrorMessage } from "../utils/errors";

interface LoginLocationState {
  from?: string;
  registered?: boolean;
  username?: string;
}

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const state = (location.state ?? {}) as LoginLocationState;
  const [username, setUsername] = useState(state.username ?? "");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(username.trim(), password);
      navigate(state.from && state.from !== "/login" ? state.from : "/", {
        replace: true,
      });
    } catch (reason: unknown) {
      setError(getErrorMessage(reason));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-card">
      <h2>Sign in</h2>
      <p className="muted">
        Use your campus account to review reports and coordinate maintenance.
      </p>

      {state.registered ? (
        <div style={{ marginBottom: "1rem" }}>
          <Alert tone="success" title="Account created">
            Your viewer account is ready. Sign in to continue.
          </Alert>
        </div>
      ) : null}

      {error ? (
        <div style={{ marginBottom: "1rem" }}>
          <Alert tone="error" title="Sign-in failed">
            {error}
          </Alert>
        </div>
      ) : null}

      <form className="form" onSubmit={handleSubmit}>
        <div className="form-field">
          <label className="form-label" htmlFor="username">
            Username
          </label>
          <input
            className="input"
            id="username"
            name="username"
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            required
            disabled={submitting}
          />
        </div>
        <div className="form-field">
          <label className="form-label" htmlFor="password">
            Password
          </label>
          <input
            className="input"
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            disabled={submitting}
          />
        </div>
        <button
          className="button button-primary auth-submit"
          type="submit"
          disabled={submitting}
        >
          {submitting ? <Spinner label="Signing in" /> : null}
          {submitting ? "Signing in…" : "Sign in"}
        </button>
      </form>

      <p className="auth-footer">
        New to the portal? <Link to="/register">Create a viewer account</Link>
      </p>
    </div>
  );
}
