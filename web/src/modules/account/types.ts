export type Mode = 'sign-in' | 'invite' | 'join' | 'reset-request' | 'reset'

export const EmailRequired = {
  SignIn: 'sign-in',
  Invite: 'invite',
  ResetRequest: 'reset-request',
} as const satisfies Record<string, Mode>

export const PasswordRequired = {
  SignIn: 'sign-in',
  Join: 'join',
  Reset: 'reset',
} as const satisfies Record<string, Mode>
