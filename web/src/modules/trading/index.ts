import './module.css'
import { TradingPanel } from './components/TradingPanel'
import { routes } from './routes'

export const tradingModule = {
  id: 'trading',
  routes,
  nav: [],
}

export { TradingPanel }
export type { TradeOrder, TradingSnapshot } from './types'
