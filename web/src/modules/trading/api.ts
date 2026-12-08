import { postWithCsrf, request } from '@/shared/api/client'
import type { FillPage, OrderDraft, TradeOrder, TradingSnapshot } from './types'

export type { FillPage, OrderDraft, TradeOrder, TradingSnapshot }

export const getTrading = (date: string, signal: AbortSignal) =>
  request<TradingSnapshot>(`trading/${date}`, { signal })
export const getFills = (date: string, before: string) =>
  request<FillPage>(
    `trading/${date}/fills`,
    { signal: AbortSignal.timeout(10_000) },
    `?${new URLSearchParams({ before })}`
  )
export const placeTradeOrder = (date: string, order: OrderDraft) =>
  postWithCsrf<TradeOrder>(`trading/${date}/orders`, order, AbortSignal.timeout(10_000))
export const cancelTradeOrder = (date: string, id: string) =>
  postWithCsrf<TradeOrder>(`trading/${date}/orders/${id}/cancel`, {}, AbortSignal.timeout(10_000))
