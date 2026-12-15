import axios from "axios";

export const api = axios.create({
  baseURL: "/api/v1",
  timeout: 5000,
});

export interface HealthResponse {
  status: string;
  service: string;
}

export async function getBackendHealth(): Promise<HealthResponse> {
  const response = await api.get<HealthResponse>("/health");
  return response.data;
}
