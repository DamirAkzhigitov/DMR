import { postWithCsrf, request, type Session } from '@/shared/api/client'

export type { Session }

export const getSession = (signal?: AbortSignal) => request<Session>('account/session', { signal })

export const accountAction = (endpoint: string, fields: Record<string, string> = {}) =>
  postWithCsrf<Session | undefined>(`account/${endpoint}`, fields)

export function linkFields(hash: string, names: string[]) {
  const params = new URLSearchParams(hash.replace(/^#/, ''))
  return Object.fromEntries(names.map((name) => [name, params.get(name) ?? '']))
}
