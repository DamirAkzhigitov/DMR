import { type FormEvent, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { homePath } from '@/modules/dashboard/paths'
import { sharedCopy } from '@/shared/copy'
import { useSession } from '@/shared/session'
import { accountAction, linkFields } from '../api'
import { copy } from '../copy'
import { resetRequestPath, signInPath } from '../paths'
import { EmailRequired, PasswordRequired, type Mode } from '../types'

const titles: Record<Mode, string> = {
  [EmailRequired.SignIn]: copy.signIn,
  [EmailRequired.Invite]: copy.invite,
  [PasswordRequired.Join]: copy.join,
  [EmailRequired.ResetRequest]: copy.resetRequest,
  [PasswordRequired.Reset]: copy.reset,
}

const emailRequiredModes: readonly Mode[] = [
  EmailRequired.SignIn,
  EmailRequired.Invite,
  EmailRequired.ResetRequest,
]
const passwordRequiredModes: readonly Mode[] = [
  PasswordRequired.SignIn,
  PasswordRequired.Join,
  PasswordRequired.Reset,
]

export function AccountPage({ mode }: { mode: Mode }) {
  const location = useLocation()
  const { hash } = location
  const state = location.state as unknown
  const navigate = useNavigate()
  const { signIn } = useSession()
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [busy, setBusy] = useState(false)
  const emailRequired = emailRequiredModes.includes(mode)
  const passwordRequired = passwordRequiredModes.includes(mode)
  const link = linkFields(
    hash,
    mode === PasswordRequired.Join
      ? ['token']
      : mode === PasswordRequired.Reset
        ? ['uid', 'token']
        : []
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
      if (mode === EmailRequired.SignIn) {
        if (session) signIn(session)
        await navigate(homePath, { replace: true })
      } else if (mode === PasswordRequired.Join || mode === PasswordRequired.Reset) {
        await navigate(signInPath, {
          replace: true,
          state: mode === PasswordRequired.Join ? copy.accountCreated : copy.passwordChanged,
        })
      } else {
        setSuccess(mode === EmailRequired.Invite ? copy.invitationSent : copy.resetSent)
      }
    } catch (reason) {
      setError(
        reason instanceof Error && reason.message ? reason.message : sharedCopy.requestFailed
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="module-account panel form-panel">
      <h1>{titles[mode]}</h1>
      {mode === EmailRequired.SignIn && typeof state === 'string' && <p role="status">{state}</p>}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {missingLink ? (
        <p>{copy.missingLink}</p>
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
              {copy.email}
              <input name="email" type="email" autoComplete="email" required maxLength={254} />
            </label>
          )}
          {mode === PasswordRequired.Join && (
            <label>
              {copy.handle}
              <input name="handle" autoComplete="nickname" pattern="[A-Za-z0-9_]{3,24}" required />
            </label>
          )}
          {passwordRequired && (
            <label>
              {mode === PasswordRequired.SignIn ? copy.password : copy.newPassword}
              <input
                name="password"
                type="password"
                autoComplete={
                  mode === PasswordRequired.SignIn ? 'current-password' : 'new-password'
                }
                required
                maxLength={128}
              />
            </label>
          )}
          <button className="button primary" type="submit" disabled={busy}>
            {busy ? sharedCopy.working : titles[mode]}
          </button>
        </form>
      )}
      {mode === EmailRequired.SignIn && (
        <Link className="form-link" to={resetRequestPath}>
          {copy.forgot}
        </Link>
      )}
    </section>
  )
}
