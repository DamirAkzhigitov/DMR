import { request } from '@/shared/api/client'
import type { Leaderboard } from './types'

export const getLeaderboard = (date: string | null, signal: AbortSignal) =>
  request<Leaderboard>(
    'leaderboard',
    { signal },
    date === null ? '' : `?${new URLSearchParams({ date })}`
  )
