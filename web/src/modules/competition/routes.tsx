import type { RouteObject } from 'react-router'
import { LeaderboardPage } from './pages/LeaderboardPage'
import { leaderboardPath } from './paths'

export const routes: RouteObject[] = [{ path: leaderboardPath(), element: <LeaderboardPage /> }]
