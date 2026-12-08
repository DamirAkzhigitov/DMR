import { useEffect, useState } from 'react'
import { getReplay } from '../api'
import { sampleHistory } from '../replay'
import type { ReplayPage, Tick } from '../types'

type Replay = Omit<ReplayPage, 'ticks' | 'nextCursor'> & { points: Tick[] }

export function useReplay() {
  const [replay, setReplay] = useState<Replay>()
  const [disconnected, setDisconnected] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    let cursor: string | null = null
    let timer: number

    async function poll() {
      let delay = 2000
      try {
        const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)])
        const { ticks, nextCursor, ...market } = await getReplay(cursor, signal)
        if (controller.signal.aborted) return
        if (market.hasMore && (nextCursor === cursor || nextCursor === null)) throw new Error()
        cursor = nextCursor
        setReplay((previous) => {
          const history =
            previous?.session?.date === market.session?.date ? (previous?.points ?? []) : []
          return {
            ...market,
            points: ticks.length ? sampleHistory(history.concat(ticks)) : history,
          }
        })
        setDisconnected(false)
        if (market.hasMore) delay = 0
      } catch {
        if (!controller.signal.aborted) setDisconnected(true)
      } finally {
        if (!controller.signal.aborted) {
          timer = window.setTimeout(() => {
            void poll()
          }, delay)
        }
      }
    }

    void poll()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [])

  return { replay, disconnected }
}
