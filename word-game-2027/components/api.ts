import type { FieldErrors } from "@/lib/validation";

export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly fields: FieldErrors = {},
  ) {
    super(message);
  }
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("OFFLINE", "אין חיבור לשרת. כדאי לבדוק את האינטרנט ולנסות שוב");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || data === null) {
    throw new ApiError(data?.code ?? "SERVER_ERROR", data?.message ?? "משהו השתבש. אפשר לנסות שוב", data?.fields);
  }
  return data as T;
}
