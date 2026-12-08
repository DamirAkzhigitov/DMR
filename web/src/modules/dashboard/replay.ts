import type { Tick } from './types'

export const RECENT_SECONDS = 300
const BUCKET_SECONDS = 60

// Keep the first, high, low and last tick of completed historical buckets, in tape order.
export function sampleHistory(ticks: Tick[]): Tick[] {
  const last = ticks.at(-1)
  if (!last || last.sequence < RECENT_SECONDS + BUCKET_SECONDS - 1) return ticks
  const cutoff = Math.floor((last.sequence + 1 - RECENT_SECONDS) / BUCKET_SECONDS) * BUCKET_SECONDS
  const sampled: Tick[] = []
  let i = 0
  while (i < ticks.length && ticks[i].sequence < cutoff) {
    const first = ticks[i]
    let low = first,
      high = first,
      end = first
    const bound = (Math.floor(first.sequence / BUCKET_SECONDS) + 1) * BUCKET_SECONDS
    while (i < ticks.length && ticks[i].sequence < bound) {
      end = ticks[i++]
      if (end.priceCents < low.priceCents) low = end
      if (end.priceCents > high.priceCents) high = end
    }
    sampled.push(
      ...Array.from(new Set([first, low, high, end])).sort((a, b) => a.sequence - b.sequence)
    )
  }
  return sampled.concat(ticks.slice(i))
}

export function minuteBars(ticks: Tick[]) {
  const bars: { sequence: number; open: number; high: number; low: number; close: number }[] = []
  for (const tick of ticks) {
    const sequence = Math.floor(tick.sequence / BUCKET_SECONDS) * BUCKET_SECONDS
    const price = tick.priceCents / 100
    const bar = bars.at(-1)
    if (bar?.sequence === sequence) {
      bar.close = price
      bar.high = Math.max(bar.high, price)
      bar.low = Math.min(bar.low, price)
    } else {
      bars.push({ sequence, open: price, high: price, low: price, close: price })
    }
  }
  return bars
}
