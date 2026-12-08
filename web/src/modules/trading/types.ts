export const OrderSide = {
  Buy: 'buy',
  Sell: 'sell',
} as const
export type OrderSide = (typeof OrderSide)[keyof typeof OrderSide]

export const OrderKind = {
  Market: 'market',
  Limit: 'limit',
} as const
export type OrderKind = (typeof OrderKind)[keyof typeof OrderKind]

export const OrderStatus = {
  Open: 'open',
  Filled: 'filled',
  Canceled: 'canceled',
  Expired: 'expired',
  Rejected: 'rejected',
} as const
export type OrderStatus = (typeof OrderStatus)[keyof typeof OrderStatus]

export const FillReason = {
  Player: 'player',
  Margin: 'margin',
  Close: 'close',
} as const
export type FillReason = (typeof FillReason)[keyof typeof FillReason]

export const SessionStatus = {
  Scheduled: 'scheduled',
  Live: 'live',
  Closed: 'closed',
} as const
export type SessionStatus = (typeof SessionStatus)[keyof typeof SessionStatus]

export type OrderDraft = {
  requestId: string
  side: OrderSide
  kind: OrderKind
  quantity: string
  limitPrice?: string
}
export type TradeOrder = Pick<OrderDraft, 'side' | 'kind' | 'quantity'> & {
  id: string
  status: OrderStatus
  limitPriceCents: number | null
}
export type TradeFill = Pick<OrderDraft, 'side' | 'quantity'> & {
  id: string
  priceCents: number
  fee: string
  reason: FillReason
  tickSequence: number
  executedAt: string
}
export type FillPage = { fills: TradeFill[]; nextBefore: string | null }
export type TradingSnapshot = FillPage & {
  date: string
  status: SessionStatus
  cash: string
  lockedShortProceeds: string
  position: string
  openOrders: TradeOrder[]
  settling: boolean
  result: { pnl: string; playerFills: number; automaticFills: number } | null
}
