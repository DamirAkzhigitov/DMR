import type { RouteObject } from 'react-router'

export type NavItem = {
  to: string
  label: string
  primary?: boolean
  when: 'always' | 'guest' | 'player'
}

export type AppModule = {
  id: string
  routes: RouteObject[]
  nav?: NavItem[]
}
