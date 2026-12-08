import { Link, NavLink } from 'react-router'
import { useSession } from '@/shared/session'
import { shellCopy } from './copy'
import { AppRoutes, visibleNav } from './router'

export function App() {
  const { player, error, signOut } = useSession()
  const nav = visibleNav(player !== null)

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
        {shellCopy.skip}
      </a>
      <header className="shell topbar">
        <Link className="brand" to="/">
          {shellCopy.brand}
        </Link>
        <nav aria-label="Main">
          {nav.map((item) => (
            <NavLink
              key={item.to}
              className={item.primary ? 'button primary' : 'button'}
              to={item.to}
            >
              {item.label}
            </NavLink>
          ))}
          {player ? (
            <>
              <span>{player.handle}</span>
              <button className="button" onClick={() => void signOut()}>
                {shellCopy.signOut}
              </button>
            </>
          ) : null}
        </nav>
      </header>
      <main id="content" className="shell" tabIndex={-1}>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <AppRoutes />
      </main>
      <footer className="shell">{shellCopy.disclaimer}</footer>
    </>
  )
}
