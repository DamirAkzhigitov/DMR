export const MarketStatus = {
  NotConfigured: 'not_configured',
  Scheduled: 'scheduled',
  Live: 'live',
  Closed: 'closed',
  Skipped: 'skipped',
  CalendarUnavailable: 'calendar_unavailable',
} as const
export type MarketStatus = (typeof MarketStatus)[keyof typeof MarketStatus]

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
