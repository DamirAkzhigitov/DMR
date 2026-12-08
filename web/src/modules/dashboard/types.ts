export type MarketStatus =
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
