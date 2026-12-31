const FALLBACK_DETAIL = "요청을 처리하지 못했습니다";
const NETWORK_DETAIL = "서버에 연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요";

/** A non-2xx answer from the server. `detail` is safe to show as is. */
export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

/** True for the answer the server gives when the session cookie is missing or expired. */
export function isSignedOut(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}

export type ApiInit = RequestInit & {
  /** Sent as `X-Folio-Confirm`, percent-encoded. The server checks it for dangerous actions. */
  confirm?: string;
};

/**
 * Calls the server on this same site (`path` starts with `/api/` or `/memory/`).
 * The session lives in the httpOnly `folio_session` cookie, so the browser sends
 * it by itself (`credentials: "include"`); there is no token here. A 401 is thrown
 * as an ApiError like any other answer: the app shell sees it on `/api/me` and
 * shows the sign-in screen.
 */
export async function apiFetch<T>(path: string, init: ApiInit = {}): Promise<T> {
  const { confirm, ...request } = init;
  let response: Response;
  try {
    response = await fetch(path, {
      ...request,
      credentials: "include",
      headers: buildHeaders(request, confirm),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiError(0, NETWORK_DETAIL);
  }

  if (!response.ok) {
    throw await toApiError(response);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  const text = await response.text();
  if (!text) {
    return undefined as T;
  }
  try {
    return JSON.parse(text) as T;
  } catch {
    throw new ApiError(response.status, FALLBACK_DETAIL);
  }
}

/** `{ method, body }` for a JSON request. */
export function json(method: string, body: unknown): RequestInit {
  return { method, body: JSON.stringify(body) };
}

type QueryValue = string | number | boolean | null | undefined;

/** `?a=b&c=d` without empty values (null, undefined, ""); false and 0 stay. "" when nothing is left. */
export function buildQuery(params: Record<string, QueryValue>): string {
  const parts: string[] = [];
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === "") continue;
    parts.push(`${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`);
  }
  return parts.length ? `?${parts.join("&")}` : "";
}

/** One encoded URL path segment. Characters that would change the path are refused. */
export function pathSegment(value: string): string {
  if (/[/#?\\]/.test(value)) {
    throw new Error("이름에 / # ? \\ 는 쓸 수 없습니다");
  }
  return encodeURIComponent(value);
}

function buildHeaders(init: RequestInit, confirm: string | undefined): Headers {
  const headers = new Headers(init.headers);
  if (confirm !== undefined) {
    headers.set("X-Folio-Confirm", encodeURIComponent(confirm));
  }
  if (init.body != null && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  return headers;
}

async function toApiError(response: Response): Promise<ApiError> {
  let detail: unknown;
  try {
    detail = ((await response.json()) as { detail?: unknown } | null)?.detail;
  } catch {
    detail = undefined;
  }
  return new ApiError(response.status, sentence(detail) ?? FALLBACK_DETAIL);
}

/** What FastAPI puts before the text of a check the server wrote itself. */
const OWN_CHECK = "Value error, ";

/**
 * The sentence in `detail`. A refused body (422) carries a list of what is wrong instead: the
 * server's own checks are written for people, the framework's ("Field required") are not.
 */
function sentence(detail: unknown): string | null {
  if (typeof detail === "string") return detail || null;
  if (!Array.isArray(detail)) return null;
  for (const problem of detail as ({ msg?: unknown } | null)[]) {
    const msg = problem?.msg;
    if (typeof msg === "string" && msg.startsWith(OWN_CHECK)) return msg.slice(OWN_CHECK.length);
  }
  return null;
}
