import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { accountAction, linkFields, type Session } from './api'
import { en } from './copy'

export type Mode = 'sign-in' | 'invite' | 'join' | 'reset-request' | 'reset'

const titles: Record<Mode, string> = {
  'sign-in': en.signIn,
  invite: en.invite,
  join: en.join,
  'reset-request': en.resetRequest,
  reset: en.reset,
}

export function AccountForm({
  mode,
  onSignedIn,
}: {
  mode: Mode
  onSignedIn: (session: Session) => void
}) {
  const location = useLocation()
  const { hash } = location
  const state = location.state as unknown
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [busy, setBusy] = useState(false)
  const emailRequired = ['sign-in', 'invite', 'reset-request'].includes(mode)
  const passwordRequired = ['sign-in', 'join', 'reset'].includes(mode)
  const link = linkFields(
    hash,
    mode === 'join' ? ['token'] : mode === 'reset' ? ['uid', 'token'] : []
  )
  const missingLink = Object.values(link).some((value) => !value)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || missingLink) return
    const fields = Object.fromEntries(
      [...new FormData(event.currentTarget)].flatMap(([key, value]) =>
        typeof value === 'string' ? [[key, value]] : []
      )
    )
    setError('')
    setBusy(true)
    try {
      const session = await accountAction(mode, { ...fields, ...link })
      if (mode === 'sign-in') {
        if (session) onSignedIn(session)
        await navigate('/', { replace: true })
      } else if (mode === 'join' || mode === 'reset') {
        await navigate('/sign-in', {
          replace: true,
          state: mode === 'join' ? en.accountCreated : en.passwordChanged,
        })
      } else {
        setSuccess(mode === 'invite' ? en.invitationSent : en.resetSent)
      }
    } catch (reason) {
      setError(reason instanceof Error && reason.message ? reason.message : en.requestFailed)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="panel form-panel">
      <h1>{titles[mode]}</h1>
      {mode === 'sign-in' && typeof state === 'string' && <p role="status">{state}</p>}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {missingLink ? (
        <p>{en.missingLink}</p>
      ) : success ? (
        <p role="status">{success}</p>
      ) : (
        <form
          onSubmit={(event) => {
            void submit(event)
          }}
        >
          {emailRequired && (
            <label>
              {en.email}
              <input name="email" type="email" autoComplete="email" required maxLength={254} />
            </label>
          )}
          {mode === 'join' && (
            <label>
              {en.handle}
              <input name="handle" autoComplete="nickname" pattern="[A-Za-z0-9_]{3,24}" required />
            </label>
          )}
          {passwordRequired && (
            <label>
              {mode === 'sign-in' ? en.password : en.newPassword}
              <input
                name="password"
                type="password"
                autoComplete={mode === 'sign-in' ? 'current-password' : 'new-password'}
                required
                maxLength={128}
              />
            </label>
          )}
          <button className="button primary" type="submit" disabled={busy}>
            {busy ? en.working : titles[mode]}
          </button>
        </form>
      )}
      {mode === 'sign-in' && (
        <Link className="form-link" to="/reset-request">
          {en.forgot}
        </Link>
      )}
    </section>
  )
}
