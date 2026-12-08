import { useEffect, useState } from 'react'
import { ApiError } from '../api/client'

type LoadState<T> = { data: T } | { error: number }

export function useResult<T, Key extends string | null>(
  key: Key,
  load: (key: Key, signal: AbortSignal) => Promise<T>
) {
  const [result, setResult] = useState<{ key: Key; state: LoadState<T> }>()
  useEffect(() => {
    const controller = new AbortController()
    load(key, AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)])).then(
      (data) => {
        if (!controller.signal.aborted) setResult({ key, state: { data } })
      },
      (error: unknown) => {
        if (!controller.signal.aborted)
          setResult({ key, state: { error: error instanceof ApiError ? error.status : 0 } })
      }
    )
    return () => controller.abort()
  }, [key, load])
  return result?.key === key ? result.state : undefined
}
