import type { RouteObject } from 'react-router'
import { AccountPage } from './pages/AccountPage'
import { invitePath, joinPath, resetPath, resetRequestPath, signInPath } from './paths'
import { EmailRequired, PasswordRequired, type Mode } from './types'

const modePath: Record<Mode, string> = {
  [EmailRequired.SignIn]: signInPath,
  [EmailRequired.Invite]: invitePath,
  [PasswordRequired.Join]: joinPath,
  [EmailRequired.ResetRequest]: resetRequestPath,
  [PasswordRequired.Reset]: resetPath,
}

export const routes: RouteObject[] = (Object.entries(modePath) as [Mode, string][]).map(
  ([mode, path]) => ({
    path,
    element: <AccountPage mode={mode} />,
  })
)
