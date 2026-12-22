import axios, { type InternalAxiosRequestConfig } from "axios";

export const api = axios.create({
  baseURL: "/api/v1",
  timeout: 10000,
  withCredentials: true,
});

let accessToken: string | null = null;
let refreshPromise: Promise<TokenResponse> | null = null;

type RetryConfig = InternalAxiosRequestConfig & {
  _retry?: boolean;
};

export function setAccessToken(token: string | null) {
  accessToken = token;
}

// Serialize cookie rotation across tabs, including startup restoration.
export function refreshAccessToken(): Promise<TokenResponse> {
  if (!refreshPromise) {
    if (!navigator.locks) {
      return Promise.reject(new Error("Secure browser session coordination is unavailable. Sign in again."));
    }
    refreshPromise = navigator.locks.request("dajis-refresh-session", async () => {
      const response = await api.post<TokenResponse>("/auth/refresh");
      setAccessToken(response.data.access_token);
      return response.data;
    }).finally(() => { refreshPromise = null; });
  }
  return refreshPromise;
}

// Browsers cannot set Authorization on WebSocket handshakes.
export function openCollaborationSocket(businessId: string, runId: string): WebSocket {
  if (!accessToken) throw new Error("Sign in before opening a collaboration stream.");
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  const path = `/api/v1/businesses/${encodeURIComponent(businessId)}/collaboration/runs/${encodeURIComponent(runId)}/ws`;
  return new WebSocket(`${protocol}//${window.location.host}${path}`, ["dajis", `bearer.${accessToken}`]);
}

api.interceptors.request.use((config) => {
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`;
  } else {
    delete config.headers.Authorization;
  }

  return config;
});

export interface HealthResponse {
  status: string;
  service: string;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

export interface Business {
  id: string;
  name: string;
  business_type: string;
  timezone: string;
  membership_role: "owner" | "manager" | "analyst" | "viewer";
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export async function getBackendHealth(): Promise<HealthResponse> {
  const response = await api.get<HealthResponse>("/health");
  return response.data;
}

// Automatically renew expired access tokens for protected API requests.
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config as RetryConfig | undefined;

    if (
      error.response?.status !== 401 ||
      !originalRequest ||
      originalRequest._retry
    ) {
      return Promise.reject(error);
    }

    const url = originalRequest.url ?? "";

    const excludedEndpoints = [
      "/auth/",
    ];

    if (excludedEndpoints.some((endpoint) => url.includes(endpoint))) {
      return Promise.reject(error);
    }

    originalRequest._retry = true;

    const newToken = await refreshAccessToken()
      .then(response => response.access_token)
      .catch(() => { setAccessToken(null); return null; });

    if (!newToken) {
      return Promise.reject(error);
    }

    originalRequest.headers.Authorization = `Bearer ${newToken}`;

    return api.request(originalRequest);
  }
);

// Fetch a same-origin authenticated response without buffering its streaming body.
export async function authenticatedStream(path: string, body: unknown, signal: AbortSignal): Promise<Response> {
  const send = () => fetch(`/api/v1${path}`, {
    method: "POST", credentials: "same-origin", signal,
    headers: { "Content-Type": "application/json", ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}) },
    body: JSON.stringify(body),
  });
  let response = await send();
  if (response.status === 401 && !signal.aborted) {
    await refreshAccessToken();
    response = await send();
  }
  if (!response.ok) throw new Error(response.status === 429
    ? "AI request limit reached. Please wait before retrying."
    : response.status === 401 || response.status === 403 || response.status === 404
      ? "Your voice session is no longer authorized. Sign in again."
      : "The voice response could not be started.");
  return response;
}
