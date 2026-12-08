import type { RouteObject } from 'react-router'
import { ProfilePage } from './pages/ProfilePage'

export const routes: RouteObject[] = [{ path: '/players/:handle', element: <ProfilePage /> }]
