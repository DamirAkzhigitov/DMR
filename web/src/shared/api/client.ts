export type Session = { player: { handle: string } | null; csrfToken: string }

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number
  ) {
    super(message)
  }
}

export async function request<T>(path: string, options?: RequestInit, query = ''): Promise<T> {
  const response = await fetch(`/api/v1/${path}/${query}`, {
    credentials: 'same-origin',
    ...options,
  })
  const body: unknown = response.headers.get('content-type')?.includes('application/json')
    ? await response.json()
    : undefined
  if (!response.ok) throw new ApiError(readError(body), response.status)
  return body as T
}

export function readError(body: unknown): string {
  if (body && typeof body === 'object') {
    if ('detail' in body && typeof body.detail === 'string') return body.detail
    for (const value of Object.values(body)) {
      if (typeof value === 'string') return value
      if (Array.isArray(value) && typeof value[0] === 'string') return value[0]
    }
  }
  return ''
}

export async function postWithCsrf<T>(path: string, fields: object, signal?: AbortSignal) {
  const { csrfToken } = await request<Session>('account/session', { signal })
  return request<T>(path, {
    signal,
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
    body: JSON.stringify(fields),
  })
}
