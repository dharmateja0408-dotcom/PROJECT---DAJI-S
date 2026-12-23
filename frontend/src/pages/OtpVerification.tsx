import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import axios from "axios";
import { api } from "../lib/api";
import { clearRegistration, normalizeOtp, otpCountdown, registrationPassword } from "../lib/otp";
import "./Auth.css";

export default function OtpVerification() {
  const location = useLocation();
  const initial = location.state as { email?: string; requestedAt?: number } | null;
  const [email, setEmail] = useState(initial?.email ?? "");
  const [password, setPassword] = useState(() => registrationPassword(initial?.email ?? ""));
  const [code, setCode] = useState("");
  const [requestedAt, setRequestedAt] = useState(initial?.requestedAt ?? 0);
  const [now, setNow] = useState(Date.now);
  const [busy, setBusy] = useState(false);
  const [verified, setVerified] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const cooldown = otpCountdown(requestedAt, now, 60);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  async function verify(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.post("/auth/verify-otp", { email: email.trim(), code, password });
      clearRegistration();
      setPassword("");
      setVerified(true);
      setCode("");
    } catch (err) {
      setError(axios.isAxiosError(err) && typeof err.response?.data?.detail === "string"
        ? err.response.data.detail : "Unable to verify the code. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  async function resend() {
    if (!email.trim() || cooldown > 0) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.post("/auth/resend-verification", { email: email.trim() });
      const time = Date.now();
      setRequestedAt(time);
      setNow(time);
      setCode("");
      setNotice("If this address is eligible for verification, a new code will be sent.");
    } catch {
      setError("Unable to request a code. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-page"><div className="auth-card">
      <div className="auth-brand">DAJIS<span>.</span></div>
      <h1>{verified ? "Email verified" : "Verify your email"}</h1>
      {verified ? <><p role="status">Your account is ready. You can sign in now.</p>
        <p className="auth-footer"><Link to="/login">Sign in</Link></p></> : <>
        <p className="auth-subtitle">If this address is eligible for verification, DAJIS will send a six-digit code. Check your inbox and spam folder. If you do not receive a code, you can request another one below.</p>
        <form onSubmit={verify}>
          <label htmlFor="otp-email">Email address</label>
          <input id="otp-email" type="email" autoComplete="email" value={email}
            onChange={e => { setEmail(e.target.value); setPassword(""); }} required />
          <label htmlFor="otp-code">Verification code</label>
          <input id="otp-code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}"
            maxLength={6} value={code} onChange={e => setCode(normalizeOtp(e.target.value))} required />
          <label htmlFor="otp-password">Registration password</label>
          <input id="otp-password" type="password" autoComplete="current-password" minLength={12}
            maxLength={128} value={password} onChange={e => setPassword(e.target.value)} required />
          {requestedAt > 0 && <p className="auth-subtitle">
            Verification codes expire after 10 minutes. The server checks the actual code expiry.
          </p>}
          {error && <div className="auth-error" role="alert">{error}</div>}
          {notice && <p role="status">{notice}</p>}
          <button disabled={busy || code.length !== 6 || !password}> {busy ? "Working..." : "Verify email"} </button>
          <button type="button" disabled={busy || cooldown > 0 || !email.trim()} onClick={resend}>
            {cooldown ? `Resend in ${cooldown}s` : "Resend code"}
          </button>
        </form>
        <p className="auth-footer"><Link to="/register">Back to registration</Link> · <Link to="/login">Sign in</Link></p>
      </>}
    </div></div>
  );
}
