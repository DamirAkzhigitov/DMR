type Player = { handle: string }
export type Session = { player: Player | null; csrfToken: string }
type MarketStatus = 'not_configured' | 'scheduled' | 'live' | 'closed' | 'skipped' | 'calendar_unavailable'
export type MarketSession = { date: string; opensAt: string; closesAt: string }
export type Tick = { sequence: number; priceCents: number }
export type ReplayPage = {
  ticker: string
  marketStatus: MarketStatus
  simulated: boolean
  session: MarketSession | null
  ticks: Tick[]
  nextCursor: string | null
  hasMore: boolean
}

async function request<T>(path: string, options?: RequestInit, query = ''): Promise<T> {
  const response = await fetch(`/api/v1/${path}/${query}`, {
    credentials: 'same-origin',
    ...options,
  })
  const body: unknown = response.headers.get('content-type')?.includes('application/json')
    ? await response.json()
    : undefined
  if (!response.ok) throw new Error(readError(body))
  return body as T
}

export function readError(body: unknown): string {
  if (body && typeof body === 'object') {
    for (const value of Object.values(body)) {
      if (typeof value === 'string') return value
      if (Array.isArray(value) && typeof value[0] === 'string') return value[0]
    }
  }
  return ''
}

export const getSession = () => request<Session>('account/session')
export const getReplay = (cursor: string | null, signal: AbortSignal) => request<ReplayPage>(
  'market/ticks', { signal }, cursor === null ? '' : `?${new URLSearchParams({ cursor })}`,
)

export async function accountAction(endpoint: string, fields: Record<string, string> = {}) {
  const { csrfToken } = await getSession()
  return request<Session | undefined>(`account/${endpoint}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
    body: JSON.stringify(fields),
  })
}

export function linkFields(hash: string, names: string[]) {
  const params = new URLSearchParams(hash.replace(/^#/, ''))
  return Object.fromEntries(names.map((name) => [name, params.get(name) ?? '']))
}
