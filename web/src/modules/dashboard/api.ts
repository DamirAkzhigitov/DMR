import { request } from '@/shared/api/client'
import type { ReplayPage } from './types'

export const getReplay = (cursor: string | null, signal: AbortSignal) =>
  request<ReplayPage>(
    'market/ticks',
    { signal },
    cursor === null ? '' : `?${new URLSearchParams({ cursor })}`
  )
