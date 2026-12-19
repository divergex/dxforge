import createClient, { type Middleware } from "openapi-fetch";

import type { components, paths } from "./schema";
import { auth } from "../lib/auth";

export type Schemas = components["schemas"];

export const api = createClient<paths>({ baseUrl: "" });

const authMiddleware: Middleware = {
  onRequest({ request }) {
    const key = auth.getKey();
    if (key) request.headers.set("Authorization", `Bearer ${key}`);
    return request;
  },
  onResponse({ response }) {
    if (response.status === 401) auth.clear();
    return response;
  },
};

api.use(authMiddleware);

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function describe(error: unknown): string {
  if (typeof error === "object" && error !== null && "detail" in error) {
    const detail = (error as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((item: { loc?: unknown[]; msg?: string }) =>
          [item.loc?.filter((part) => part !== "body").join("."), item.msg]
            .filter(Boolean)
            .join(": "),
        )
        .join("; ");
    }
  }
  return typeof error === "string" && error ? error : "request failed";
}

/** Unwraps an openapi-fetch result, throwing an ApiError carrying the server's `detail`. */
export function unwrap<T>(result: {
  data?: T;
  error?: unknown;
  response: Response;
}): T {
  if (result.error !== undefined || result.data === undefined) {
    if (result.response.ok) return undefined as T;
    throw new ApiError(result.response.status, describe(result.error));
  }
  return result.data;
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "unexpected error";
}

/** Multipart upload; openapi-fetch cannot serialise FormData bodies on its own. */
export async function uploadArchive(file: File): Promise<string> {
  const body = new FormData();
  body.append("file", file);
  const key = auth.getKey();
  const response = await fetch("/api/v1/upload", {
    method: "POST",
    body,
    headers: key ? { Authorization: `Bearer ${key}` } : {},
  });
  if (response.status === 401) auth.clear();
  const payload: unknown = await response.json().catch(() => undefined);
  if (!response.ok) throw new ApiError(response.status, describe(payload));
  return (payload as Schemas["UploadOut"]).file_id;
}
