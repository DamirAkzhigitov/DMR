import type { RouteObject } from 'react-router'
import { DashboardPage } from './pages/DashboardPage'
import { homePath } from './paths'

export const routes: RouteObject[] = [{ path: homePath, element: <DashboardPage /> }]
