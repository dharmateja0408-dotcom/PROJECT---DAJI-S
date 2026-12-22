import { useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import axios from "axios";
import { api } from "../lib/api";
import "./Auth.css";

type Mode = "resend" | "verify" | "forgot" | "reset";

export default function EmailAction({ mode }: { mode: Mode }) {
  const location = useLocation();
  const [email, setEmail] = useState((location.state as { email?: string } | null)?.email ?? "");
  const [token] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const titles = { resend: "Verify your email", verify: "Verify email", forgot: "Recover your account", reset: "Reset password" };

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setMessage("");
    setBusy(true);
    try {
      const endpoint = { resend: "resend-verification", verify: "verify-email", forgot: "forgot-password", reset: "reset-password" }[mode];
      const body = mode === "reset" ? { token, password } : mode === "verify" ? { token } : { email };
      const response = await api.post(`/auth/${endpoint}`, body);
      setMessage(response.data.message);
      if (mode === "verify" || mode === "reset") window.history.replaceState(null, "", window.location.pathname);
    } catch (err) {
      setError(axios.isAxiosError(err) && typeof err.response?.data?.detail === "string"
        ? err.response.data.detail : "Unable to complete the request. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  const needsEmail = mode === "resend" || mode === "forgot";
  return (
    <div className="auth-page"><div className="auth-card">
      <div className="auth-brand">DAJIS<span>.</span></div>
      <h1>{titles[mode]}</h1>
      {mode === "resend" && <p className="auth-subtitle">Open the verification link in your email, or request another link.</p>}
      <form onSubmit={submit}>
        {needsEmail && <><label htmlFor="action-email">Email address</label>
          <input id="action-email" type="email" value={email} onChange={e => setEmail(e.target.value)} required /></>}
        {mode === "reset" && <><label htmlFor="new-password">New password</label>
          <input id="new-password" type="password" autoComplete="new-password" minLength={12} maxLength={128}
            value={password} onChange={e => setPassword(e.target.value)} required /></>}
        {!needsEmail && !token && <div className="auth-error">This link is missing its token. Request a new link.</div>}
        {error && <div className="auth-error" role="alert">{error}</div>}
        {message && <p role="status">{message}</p>}
        {!message && <button type="submit" disabled={busy || (!needsEmail && !token)}>
          {busy ? "Working..." : mode === "resend" ? "Resend verification" : mode === "forgot" ? "Request recovery" : titles[mode]}
        </button>}
      </form>
      <p className="auth-footer"><Link to="/login">Back to sign in</Link></p>
    </div></div>
  );
}
