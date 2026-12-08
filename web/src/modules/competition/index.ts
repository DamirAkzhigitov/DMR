import type { NavItem } from '@/shared/module'
import { copy } from './copy'
import './module.css'
import { leaderboardPath } from './paths'
import { routes } from './routes'

const nav = [{ to: leaderboardPath(), label: copy.leaderboard, when: 'always' }] satisfies NavItem[]

export const competitionModule = {
  id: 'competition',
  routes,
  nav,
}
