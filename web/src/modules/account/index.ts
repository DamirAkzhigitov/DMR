import type { NavItem } from '@/shared/module'
import { copy } from './copy'
import './module.css'
import { invitePath, signInPath } from './paths'
import { routes } from './routes'

const nav = [
  { to: signInPath, label: copy.signIn, when: 'guest' },
  { to: invitePath, label: copy.invite, primary: true, when: 'guest' },
] satisfies NavItem[]

export const accountModule = {
  id: 'account',
  routes,
  nav,
}

export { accountAction, getSession } from './api'
export type { Session } from './api'
