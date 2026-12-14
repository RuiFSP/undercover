import type {
  ClaimDetail,
  Handler,
  Instructions,
  QueueClaim,
  Run,
} from "./types";

class RequestError extends Error {
  readonly status: number;

  constructor(status: number) {
    super(`Request failed: ${String(status)}`);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    throw new RequestError(response.status);
  }
  return (await response.json()) as T;
}

export function fetchQueue(): Promise<QueueClaim[]> {
  return request<QueueClaim[]>("/api/claims");
}

export async function fetchCurrentRun(): Promise<Run | null> {
  try {
    return await request<Run>("/api/runs/current");
  } catch (error) {
    if (error instanceof RequestError && error.status === 404) {
      return null;
    }
    throw error;
  }
}

export function fetchClaim(claimId: string): Promise<ClaimDetail> {
  return request<ClaimDetail>(`/api/claims/${claimId}`);
}

export function fetchHandlers(): Promise<Handler[]> {
  return request<Handler[]>("/api/handlers");
}

export function fetchInstructions(): Promise<Instructions> {
  return request<Instructions>("/api/instructions");
}

export function signOff(
  claimId: string,
  handlerId: string,
): Promise<ClaimDetail> {
  return request<ClaimDetail>(`/api/claims/${claimId}/sign-off`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ handler_id: handlerId }),
  });
}
