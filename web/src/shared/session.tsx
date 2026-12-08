import { createContext, type ReactNode, useContext, useEffect, useState } from 'react'
import { accountAction, getSession, type Session } from '@/modules/account/api'
import { sharedCopy } from './copy'

type SessionState = {
  player: Session['player']
  error: string
  signIn: (session: Session) => void
  signOut: () => Promise<void>
}

const SessionContext = createContext<SessionState | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [player, setPlayer] = useState<Session['player']>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let mounted = true
    getSession().then(
      (session) => {
        if (mounted) setPlayer(session.player)
      },
      () => {
        if (mounted) setError(sharedCopy.sessionFailed)
      }
    )
    return () => {
      mounted = false
    }
  }, [])

  function signIn(session: Session) {
    setPlayer(session.player)
    setError('')
  }

  async function signOut() {
    try {
      await accountAction('sign-out')
      setPlayer(null)
      setError('')
    } catch {
      setError(sharedCopy.requestFailed)
    }
  }

  return (
    <SessionContext.Provider value={{ player, error, signIn, signOut }}>
      {children}
    </SessionContext.Provider>
  )
}

export function useSession() {
  const session = useContext(SessionContext)
  if (!session) throw new Error('useSession must be used within SessionProvider')
  return session
}
