import type { RouteObject } from 'react-router'

export const NavWhen = {
  Always: 'always',
  Guest: 'guest',
  Player: 'player',
} as const
export type NavWhen = (typeof NavWhen)[keyof typeof NavWhen]

export type NavItem = {
  to: string
  label: string
  primary?: boolean
  when: NavWhen
}

export type AppModule = {
  id: string
  routes: RouteObject[]
  nav?: NavItem[]
}
