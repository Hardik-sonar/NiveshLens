const BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? "";

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${BASE_URL}/health`, { signal });
  if (!response.ok) {
    throw new Error(`Health check failed with status ${response.status}`);
  }
  const body = (await response.json()) as Partial<HealthResponse>;
  if (body.status !== "ok") {
    throw new Error("Unexpected health response");
  }
  return body as HealthResponse;
}
