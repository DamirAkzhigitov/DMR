export type OrderDraft = {
  requestId: string
  side: 'buy' | 'sell'
  kind: 'market' | 'limit'
  quantity: string
  limitPrice?: string
}
export type TradeOrder = Pick<OrderDraft, 'side' | 'kind' | 'quantity'> & {
  id: string
  status: 'open' | 'filled' | 'canceled' | 'expired' | 'rejected'
  limitPriceCents: number | null
}
export type TradeFill = Pick<OrderDraft, 'side' | 'quantity'> & {
  id: string
  priceCents: number
  fee: string
  reason: 'player' | 'margin' | 'close'
  tickSequence: number
  executedAt: string
}
export type FillPage = { fills: TradeFill[]; nextBefore: string | null }
export type TradingSnapshot = FillPage & {
  date: string
  status: 'scheduled' | 'live' | 'closed'
  cash: string
  lockedShortProceeds: string
  position: string
  openOrders: TradeOrder[]
  settling: boolean
  result: { pnl: string; playerFills: number; automaticFills: number } | null
}
