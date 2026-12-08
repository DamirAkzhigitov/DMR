import type { RouteObject } from 'react-router'
import { AccountPage } from './pages/AccountPage'
import { invitePath, joinPath, resetPath, resetRequestPath, signInPath } from './paths'
import type { Mode } from './types'

const modePath: Record<Mode, string> = {
  'sign-in': signInPath,
  invite: invitePath,
  join: joinPath,
  'reset-request': resetRequestPath,
  reset: resetPath,
}

export const routes: RouteObject[] = (Object.entries(modePath) as [Mode, string][]).map(
  ([mode, path]) => ({
    path,
    element: <AccountPage mode={mode} />,
  })
)
