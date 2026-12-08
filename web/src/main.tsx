import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, NavLink, Route, Routes } from 'react-router'
import { AccountForm, type Mode } from './AccountForm'
import { accountAction, getSession, type Session } from './api'
import { MarketHome } from './MarketHome'
import { LeaderboardPage, PlayerProfilePage } from './Competition'
import { en } from './copy'
import './style.css'

const modes: Mode[] = ['sign-in', 'invite', 'join', 'reset-request', 'reset']

function App() {
  const [player, setPlayer] = useState<Session['player']>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let mounted = true
    getSession().then(
      (session) => {
        if (mounted) setPlayer(session.player)
      },
      () => {
        if (mounted) setError(en.sessionFailed)
      }
    )
    return () => {
      mounted = false
    }
  }, [])

  function signedIn(session: Session) {
    setPlayer(session.player)
    setError('')
  }

  async function signOut() {
    try {
      await accountAction('sign-out')
      setPlayer(null)
      setError('')
    } catch {
      setError(en.requestFailed)
    }
  }

  return (
    <>
      <a
        className="skip-link"
        href="#content"
        onClick={(event) => {
          event.preventDefault()
          document.getElementById('content')?.focus()
        }}
      >
        {en.skip}
      </a>
      <header className="shell topbar">
        <Link className="brand" to="/">
          {en.brand}
        </Link>
        <nav aria-label="Main">
          <NavLink className="button" to="/leaderboard">
            {en.competition.leaderboard}
          </NavLink>
          {player ? (
            <>
              <span>{player.handle}</span>
              <button className="button" onClick={() => void signOut()}>
                {en.signOut}
              </button>
            </>
          ) : (
            <>
              <Link className="button" to="/sign-in">
                {en.signIn}
              </Link>
              <Link className="button primary" to="/invite">
                {en.invite}
              </Link>
            </>
          )}
        </nav>
      </header>
      <main id="content" className="shell" tabIndex={-1}>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <Routes>
          <Route path="/" element={<MarketHome playerHandle={player?.handle} />} />
          <Route path="/leaderboard" element={<LeaderboardPage />} />
          <Route path="/players/:handle" element={<PlayerProfilePage />} />
          {modes.map((mode) => (
            <Route
              key={mode}
              path={`/${mode}`}
              element={<AccountForm key={mode} mode={mode} onSignedIn={signedIn} />}
            />
          ))}
          <Route
            path="*"
            element={
              <section className="panel">
                <h1>{en.notFound}</h1>
                <Link to="/">{en.home}</Link>
              </section>
            }
          />
        </Routes>
      </main>
      <footer className="shell">{en.disclaimer}</footer>
    </>
  )
}

createRoot(document.getElementById('root')!).render(
  <BrowserRouter>
    <App />
  </BrowserRouter>
)
