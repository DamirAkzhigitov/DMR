import { describe, expect, it } from 'vitest'
import { minuteBars, sampleHistory } from './replay'

const tape = (count: number) =>
  Array.from({ length: count }, (_, sequence) => ({
    sequence,
    priceCents: sequence % 60 === 30 ? 11_000 : sequence % 60 === 54 ? 9_000 : 10_000,
  }))

describe('chart history', () => {
  it('keeps every recent tick and the older bucket boundaries and extremes in order', () => {
    const ticks = tape(360)
    expect(sampleHistory(ticks.slice(0, -1))).toEqual(ticks.slice(0, -1))
    const sampled = sampleHistory(ticks)
    expect(sampled.slice(0, 4)).toEqual([ticks[0], ticks[30], ticks[54], ticks[59]])
    expect(sampled.slice(4)).toEqual(ticks.slice(60))
    expect(minuteBars(sampled)).toEqual(minuteBars(ticks))
    expect(minuteBars(sampled)[0]).toEqual({
      sequence: 0,
      open: 100,
      high: 110,
      low: 90,
      close: 100,
    })
  })

  it('uses bounded chart points and produces the same result page-by-page or all at once', () => {
    const ticks = tape(57_600)
    const wholeSession = sampleHistory(ticks)
    let paged: typeof ticks = []
    for (let offset = 0; offset < ticks.length; offset += 2048) {
      paged = sampleHistory(paged.concat(ticks.slice(offset, offset + 2048)))
    }
    expect(paged).toEqual(wholeSession)
    expect(paged.length).toBeLessThan(4200)
    expect(paged.at(-1)).toEqual(ticks.at(-1))
  })
})
