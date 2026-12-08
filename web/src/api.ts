type Player = { handle: string }
export type Session = { player: Player | null; csrfToken: string }
type MarketStatus =
  'not_configured' | 'scheduled' | 'live' | 'closed' | 'skipped' | 'calendar_unavailable'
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

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number
  ) {
    super(message)
  }
}

async function request<T>(path: string, options?: RequestInit, query = ''): Promise<T> {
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

export const getSession = (signal?: AbortSignal) => request<Session>('account/session', { signal })
export const getReplay = (cursor: string | null, signal: AbortSignal) =>
  request<ReplayPage>(
    'market/ticks',
    { signal },
    cursor === null ? '' : `?${new URLSearchParams({ cursor })}`
  )

async function postWithCsrf<T>(path: string, fields: object, signal?: AbortSignal) {
  const { csrfToken } = await getSession(signal)
  return request<T>(path, {
    signal,
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
    body: JSON.stringify(fields),
  })
}

export const accountAction = (endpoint: string, fields: Record<string, string> = {}) =>
  postWithCsrf<Session | undefined>(`account/${endpoint}`, fields)

export function linkFields(hash: string, names: string[]) {
  const params = new URLSearchParams(hash.replace(/^#/, ''))
  return Object.fromEntries(names.map((name) => [name, params.get(name) ?? '']))
}

export type OrderDraft = {
  requestId: string
  side: 'buy' | 'sell'
  kind: 'market' | 'limit'
  quantity: string
  limitPrice?: string
}
export type TradeOrder = Pick<OrderDraft, 'side' | 'kind' | 'quantity'> & {
  id: string
  status: 'open' | 'filled' | 'canceled' | 'expired' | 'rejected'
  limitPriceCents: number | null
}
export type TradeFill = Pick<OrderDraft, 'side' | 'quantity'> & {
  id: string
  priceCents: number
  fee: string
  reason: 'player' | 'margin' | 'close'
  tickSequence: number
  executedAt: string
}
export type FillPage = { fills: TradeFill[]; nextBefore: string | null }
export type TradingSnapshot = FillPage & {
  date: string
  status: 'scheduled' | 'live' | 'closed'
  cash: string
  lockedShortProceeds: string
  position: string
  openOrders: TradeOrder[]
  settling: boolean
  result: { pnl: string; playerFills: number; automaticFills: number } | null
}

export const getTrading = (date: string, signal: AbortSignal) =>
  request<TradingSnapshot>(`trading/${date}`, { signal })
export const getFills = (date: string, before: string) =>
  request<FillPage>(
    `trading/${date}/fills`,
    { signal: AbortSignal.timeout(10_000) },
    `?${new URLSearchParams({ before })}`
  )
export const placeTradeOrder = (date: string, order: OrderDraft) =>
  postWithCsrf<TradeOrder>(`trading/${date}/orders`, order, AbortSignal.timeout(10_000))
export const cancelTradeOrder = (date: string, id: string) =>
  postWithCsrf<TradeOrder>(`trading/${date}/orders/${id}/cancel`, {}, AbortSignal.timeout(10_000))

export type Leaderboard = {
  date: string | null
  previousDate: string | null
  nextDate: string | null
  entries: {
    rank: number
    handle: string
    netPnl: string
    playerFills: number
    automaticFills: number
  }[]
}

export const getLeaderboard = (date: string | null, signal: AbortSignal) =>
  request<Leaderboard>(
    'leaderboard',
    { signal },
    date === null ? '' : `?${new URLSearchParams({ date })}`
  )

export type PlayerProfile = {
  handle: string
  daysPlayed: number
  winningDays: number
  losingDays: number
  flatDays: number
  playerTrades: number
  grossGains: string
  grossLosses: string
  netPnl: string
}

export const getPlayerProfile = (handle: string, signal: AbortSignal) =>
  request<PlayerProfile>(`players/${encodeURIComponent(handle)}`, { signal })
