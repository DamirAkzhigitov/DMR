import { request } from '@/shared/api/client'
import type { PlayerProfile } from './types'

export const getPlayerProfile = (handle: string, signal: AbortSignal) =>
  request<PlayerProfile>(`players/${encodeURIComponent(handle)}`, { signal })
