import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { ApiError, getLeaderboard, getPlayerProfile } from './api'
import { en } from './copy'

const text = en.competition

type LoadState<T> = { data: T } | { error: number }

function useResult<T, Key extends string | null>(
  key: Key,
  load: (key: Key, signal: AbortSignal) => Promise<T>
) {
  const [result, setResult] = useState<{ key: Key; state: LoadState<T> }>()
  useEffect(() => {
    const controller = new AbortController()
    load(key, AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)])).then(
      (data) => {
        if (!controller.signal.aborted) setResult({ key, state: { data } })
      },
      (error: unknown) => {
        if (!controller.signal.aborted)
          setResult({ key, state: { error: error instanceof ApiError ? error.status : 0 } })
      }
    )
    return () => controller.abort()
  }, [key, load])
  return result?.key === key ? result.state : undefined
}

const leaderboardPath = (date: string) => `/leaderboard?${new URLSearchParams({ date })}`

export function LeaderboardPage() {
  const [params, setParams] = useSearchParams()
  const date = params.get('date')
  const state = useResult(date, getLeaderboard)
  const board = state && 'data' in state ? state.data : undefined
  const chosen = date ?? board?.date ?? ''

  return (
    <section className="panel hero" aria-labelledby="leaderboard-title">
      <h1 id="leaderboard-title">{text.leaderboard}</h1>
      <p className="intro">{text.leaderboardIntro}</p>
      <form
        className="result-date"
        onSubmit={(event) => {
          event.preventDefault()
          const day = new FormData(event.currentTarget).get('date')
          if (typeof day === 'string' && day) setParams({ date: day })
        }}
      >
        <label>
          {text.sessionDate}
          <input key={chosen} type="date" name="date" defaultValue={chosen} required />
        </label>
        <button className="button primary" type="submit">
          {text.viewDate}
        </button>
      </form>
      <nav className="result-nav" aria-label={text.navigation}>
        {board?.previousDate && (
          <Link className="button" to={leaderboardPath(board.previousDate)}>
            {text.previous}
          </Link>
        )}
        {board?.nextDate && (
          <Link className="button" to={leaderboardPath(board.nextDate)}>
            {text.next}
          </Link>
        )}
        {date !== null && (
          <Link className="button" to="/leaderboard">
            {text.latest}
          </Link>
        )}
      </nav>
      {!state && <p role="status">{text.loading}</p>}
      {state && 'error' in state && (
        <p role="alert" className="error">
          {state.error === 404
            ? text.unavailableDate
            : state.error === 400
              ? text.invalidDate
              : text.loadFailed}
        </p>
      )}
      {board &&
        (board.date === null ? (
          <p role="status">{text.noResults}</p>
        ) : (
          <>
            <h2>
              <time dateTime={board.date}>{board.date}</time>
            </h2>
            {board.entries.length === 0 ? (
              <p role="status">{text.noPlayers}</p>
            ) : (
              <div
                className="result-table-wrap"
                role="region"
                aria-label={text.leaderboard}
                tabIndex={0}
              >
                <table className="result-table" aria-label={text.standings}>
                  <thead>
                    <tr>
                      <th scope="col">{text.rank}</th>
                      <th scope="col">{text.player}</th>
                      <th scope="col">
                        {text.netPnl} ({en.credits})
                      </th>
                      <th scope="col">{en.trading.playerFills}</th>
                      <th scope="col">{en.trading.automaticFills}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {board.entries.map((entry) => (
                      <tr key={entry.handle}>
                        <td>{entry.rank}</td>
                        <th scope="row">
                          <Link to={`/players/${encodeURIComponent(entry.handle)}`}>
                            {entry.handle}
                          </Link>
                        </th>
                        <td>{entry.netPnl}</td>
                        <td>{entry.playerFills}</td>
                        <td>{entry.automaticFills}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        ))}
    </section>
  )
}

export function PlayerProfilePage() {
  const { handle = '' } = useParams()
  const state = useResult(handle, getPlayerProfile)
  const profile = state && 'data' in state ? state.data : undefined
  const stats =
    profile &&
    ([
      [text.daysPlayed, profile.daysPlayed],
      [text.winningDays, profile.winningDays],
      [text.losingDays, profile.losingDays],
      [text.flatDays, profile.flatDays],
      [text.playerTrades, profile.playerTrades],
      [text.grossGains, `${profile.grossGains} ${en.credits}`],
      [text.grossLosses, `${profile.grossLosses} ${en.credits}`],
      [text.netPnl, `${profile.netPnl} ${en.credits}`],
    ] as const)

  return (
    <section className="panel hero" aria-labelledby="profile-title">
      {profile && <p className="market-meta">{text.profile}</p>}
      <h1 id="profile-title" className="profile-handle">
        {profile?.handle ?? text.profile}
      </h1>
      {!state && <p role="status">{text.loading}</p>}
      {state && 'error' in state && (
        <p role="alert" className="error">
          {state.error === 404 ? text.profileNotFound : text.loadFailed}
        </p>
      )}
      {stats && (
        <>
          <p className="intro">{text.profileIntro}</p>
          <dl className="metrics profile-metrics">
            {stats.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </>
      )}
      <div className="result-nav">
        <Link className="button" to="/leaderboard">
          {text.leaderboard}
        </Link>
      </div>
    </section>
  )
}
