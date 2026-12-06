/**
 * Shared HTTP helpers for browser API calls.
 * Note: Identity headers (such as Remote-User) are strictly managed by the
 * authenticating reverse proxy / server and must never be injected by the client.
 */
export function getHeaders(includeJsonContentType = true): HeadersInit {
  const headers: Record<string, string> = {
    'X-Requested-With': 'XMLHttpRequest',
  };
  if (includeJsonContentType) {
    headers['Content-Type'] = 'application/json';
  }
  return headers;
}

export function encodePathSegment(value: string): string {
  return encodeURIComponent(value);
}

/**
 * Extracts a human-readable error message from an API response.
 */
export async function parseErrorMessage(response: Response, defaultMessage: string): Promise<string> {
  try {
    const data = await response.json();
    if (data && typeof data === 'object') {
      if (typeof data.error === 'string') return data.error;
      if (Array.isArray(data.details)) {
        return data.details.map((d: any) => d.msg || JSON.stringify(d)).join(', ');
      }
      if (typeof data.message === 'string') return data.message;
    }
  } catch {
    try {
      const text = await response.text();
      if (text) return text;
    } catch {
      // ignore fallback read errors
    }
  }
  return `${defaultMessage} (${response.status})`;
}

/**
 * Executes a JSON fetch call with shared headers and standardized API error parsing.
 */
export async function requestJson<T>(
  url: string,
  options: RequestInit,
  defaultErrorMessage: string
): Promise<T> {
  const hasJsonBody = options.body !== undefined && options.body !== null && !(options.body instanceof FormData);
  const response = await fetch(url, {
    ...options,
    headers: {
      ...getHeaders(hasJsonBody),
      ...(options.headers || {}),
    },
  });

  if (!response.ok) {
    throw new Error(await parseErrorMessage(response, defaultErrorMessage));
  }

  if (response.status === 204 || response.status === 205) {
    return undefined as T;
  }

  const text = await response.text();
  if (!text) {
    return undefined as T;
  }
  return JSON.parse(text) as T;
}

/**
 * Executes a multipart FormData upload without forcing Content-Type
 * so the browser sets the boundary automatically while keeping X-Requested-With for CSRF protection.
 */
export async function requestMultipart<T>(
  url: string,
  formData: FormData,
  defaultErrorMessage: string
): Promise<T> {
  const response = await fetch(url, {
    method: 'POST',
    headers: {
      'X-Requested-With': 'XMLHttpRequest',
    },
    body: formData,
  });

  if (!response.ok) {
    throw new Error(await parseErrorMessage(response, defaultErrorMessage));
  }

  return response.json();
}
