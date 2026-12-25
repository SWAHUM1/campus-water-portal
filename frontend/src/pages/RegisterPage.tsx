import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Alert } from "../components/Alert";
import { Spinner } from "../components/Spinner";
import { registerRequest } from "../services/auth";
import { getErrorMessage } from "../utils/errors";

export function RegisterPage() {
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);

    if (password !== confirmation) {
      setError("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      await registerRequest(username.trim(), password);
      navigate("/login", {
        replace: true,
        state: { registered: true, username: username.trim() },
      });
    } catch (reason: unknown) {
      setError(getErrorMessage(reason));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-card">
      <h2>Create an account</h2>
      <p className="muted">
        Public registration creates a viewer account. An administrator can
        upgrade you to field user when you need to submit reports.
      </p>

      {error ? (
        <div style={{ marginBottom: "1rem" }}>
          <Alert tone="error" title="Registration failed">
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
            minLength={3}
            maxLength={64}
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            required
            disabled={submitting}
          />
          <p className="form-hint">3–64 characters.</p>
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
            autoComplete="new-password"
            minLength={10}
            maxLength={128}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            disabled={submitting}
          />
          <p className="form-hint">10–128 characters, not whitespace only.</p>
        </div>
        <div className="form-field">
          <label className="form-label" htmlFor="confirmation">
            Confirm password
          </label>
          <input
            className="input"
            id="confirmation"
            name="confirmation"
            type="password"
            autoComplete="new-password"
            minLength={10}
            maxLength={128}
            value={confirmation}
            onChange={(event) => setConfirmation(event.target.value)}
            required
            disabled={submitting}
          />
        </div>
        <button
          className="button button-primary auth-submit"
          type="submit"
          disabled={submitting}
        >
          {submitting ? <Spinner label="Creating account" /> : null}
          {submitting ? "Creating account…" : "Create account"}
        </button>
      </form>

      <p className="auth-footer">
        Already have an account? <Link to="/login">Sign in</Link>
      </p>
    </div>
  );
}
