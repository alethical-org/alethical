import { REQUEST_TIMEOUT_MS } from '../../api/client';

/** What a policy ad write answered. Only a 2xx answer counts as saved; every
 * other answer keeps what the reader typed on screen. */
export type WriteAnswer<T> =
  | { ok: true; data: T }
  /** The server refused this content (422) or the request changed first (409). */
  | { ok: false; status: number; detail: string; code: string }
  /** No answer, or one that could not be read: nothing is marked saved. */
  | { ok: false; status: 0; detail: ''; code: '' };

const FAILED = { ok: false, status: 0, detail: '', code: '' } as const;

/** Uploads take longer than a JSON save; a stuck upload still ends. */
const UPLOAD_TIMEOUT_MS = 10 * 60_000;

async function send<T>(
  apiBaseUrl: string,
  accessToken: string | null,
  method: 'POST' | 'PUT' | 'PATCH',
  path: string,
  body: BodyInit,
  contentType: string,
  timeoutMs: number,
  fetcher: typeof fetch,
): Promise<WriteAnswer<T>> {
  let response: Response;
  try {
    response = await fetcher(`${apiBaseUrl}/api/v1/${path}`, {
      method,
      headers: {
        'Content-Type': contentType,
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      },
      body,
      cache: 'no-store',
      signal:
        typeof AbortSignal.timeout === 'function' ? AbortSignal.timeout(timeoutMs) : undefined,
    });
  } catch {
    return FAILED;
  }
  let parsed: unknown = null;
  try {
    parsed = await response.json();
  } catch {
    parsed = null;
  }
  const answer = (parsed && typeof parsed === 'object' ? parsed : {}) as {
    data?: T;
    detail?: unknown;
    type?: unknown;
  };
  if (response.ok) return answer.data === undefined ? FAILED : { ok: true, data: answer.data };
  const detail = typeof answer.detail === 'string' ? answer.detail : '';
  const code = typeof answer.type === 'string' ? (answer.type.split('/').pop() ?? '') : '';
  return { ok: false, status: response.status, detail, code };
}

/** 1 JSON write (create, revise, review, prepare, suspend). Nothing is retried:
 * a repeated save is the reader's own choice. */
export function writeJson<T>(
  apiBaseUrl: string,
  accessToken: string | null,
  method: 'POST' | 'PUT' | 'PATCH',
  path: string,
  body: unknown,
  fetcher: typeof fetch = fetch,
): Promise<WriteAnswer<T>> {
  return send<T>(
    apiBaseUrl,
    accessToken,
    method,
    path,
    JSON.stringify(body),
    'application/json',
    REQUEST_TIMEOUT_MS,
    fetcher,
  );
}

/** 1 file upload as the raw request body, its name in the address. */
export function uploadFile<T>(
  apiBaseUrl: string,
  accessToken: string | null,
  path: string,
  file: Blob,
  fetcher: typeof fetch = fetch,
): Promise<WriteAnswer<T>> {
  return send<T>(
    apiBaseUrl,
    accessToken,
    'POST',
    path,
    file,
    file.type || 'application/octet-stream',
    UPLOAD_TIMEOUT_MS,
    fetcher,
  );
}
