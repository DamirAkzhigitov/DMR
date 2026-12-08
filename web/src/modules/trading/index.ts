import './module.css'
import { TradingPanel } from './components/TradingPanel'
import { routes } from './routes'

export const tradingModule = {
  id: 'trading',
  routes,
  nav: [],
}

export { TradingPanel }
export {
  FillReason,
  OrderKind,
  OrderSide,
  OrderStatus,
  SessionStatus,
  type TradeOrder,
  type TradingSnapshot,
} from './types'
