// Kept in memory only for the current registration flow.
let pending: { email: string; password: string; expires: number } | null = null;

export function rememberRegistration(email: string, password: string) {
  pending = { email: email.trim().toLowerCase(), password, expires: Date.now() + 600000 };
  const entry = pending;
  if (typeof window !== "undefined") {
    window.setTimeout(() => { if (pending === entry) pending = null; }, 600000);
  }
}

export function registrationPassword(email: string): string {
  if (!pending || pending.expires <= Date.now()) {
    pending = null;
    return "";
  }
  return pending.email === email.trim().toLowerCase() ? pending.password : "";
}

export function clearRegistration() {
  pending = null;
}

export function normalizeOtp(value: string): string {
  return value.replace(/[^0-9]/g, "").slice(0, 6);
}

export function otpCountdown(requestedAt: number, now: number, seconds: number): number {
  return requestedAt ? Math.max(0, Math.ceil((requestedAt + seconds * 1000 - now) / 1000)) : 0;
}
