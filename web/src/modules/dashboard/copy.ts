import { MarketStatus } from './types'

export const copy = {
  eyebrow: 'SIMULATED TRADING',
  headline: 'One market. Same starting line.',
  intro:
    'Trade DMR with virtual credits. Everyone sees the same fictional market and starts each session with the same balance.',
  marketStatus: {
    [MarketStatus.NotConfigured]: 'No session configured',
    [MarketStatus.Scheduled]: 'Scheduled',
    [MarketStatus.Live]: 'Live replay',
    [MarketStatus.Closed]: 'Market closed',
    [MarketStatus.Skipped]: 'Session skipped',
    [MarketStatus.CalendarUnavailable]: 'Calendar unavailable',
  },
  loadingMarket: 'Checking market status…',
  reconnecting: 'Connection interrupted · retrying',
  catchingUp: 'Catching up…',
  chartHeading: 'DMR price replay',
  chartLabel: 'Chart of released DMR prices in virtual credits',
  chartEmpty: 'Prices appear when an approved session opens.',
  chartDetail:
    'Each candle shows the opening, high, low, and closing price for one minute. Times shown in New York.',
  recentChartDetail:
    'Every released tick from the last five minutes is shown. Times shown in New York.',
  chartRange: 'Chart time range',
  fullSession: 'Full session',
  lastFiveMinutes: 'Last 5 minutes',
  quote: 'Latest received price',
  chartCredit: 'TradingView Lightweight Charts™',
  chartCopyright: 'Copyright © 2025 TradingView, Inc.',
  marketHours:
    'Hours: 4:00 a.m.–8:00 p.m. New York time on regular trading days; 5:00 p.m. on early-close days.',
  fitChart: 'Fit chart to data',
  starting: 'Starting balance',
  cadence: 'Tick interval',
  second: '1 second',
} as const

export const creditBalance = new Intl.NumberFormat('en').format(10_000)
