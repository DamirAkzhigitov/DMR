import { Link, useSearchParams } from 'react-router'
import { profilePath } from '@/modules/profile/paths'
import { sharedCopy } from '@/shared/copy'
import { useResult } from '@/shared/hooks/useResult'
import { signedTone } from '@/shared/money'
import { getLeaderboard } from '../api'
import { copy } from '../copy'
import { leaderboardPath } from '../paths'

export function LeaderboardPage() {
  const [params, setParams] = useSearchParams()
  const date = params.get('date')
  const state = useResult(date, getLeaderboard)
  const board = state && 'data' in state ? state.data : undefined
  const chosen = date ?? board?.date ?? ''

  return (
    <section className="module-competition panel hero" aria-labelledby="leaderboard-title">
      <h1 id="leaderboard-title">{copy.leaderboard}</h1>
      <p className="intro">{copy.leaderboardIntro}</p>
      <form
        className="result-date"
        onSubmit={(event) => {
          event.preventDefault()
          const day = new FormData(event.currentTarget).get('date')
          if (typeof day === 'string' && day) setParams({ date: day })
        }}
      >
        <label>
          {copy.sessionDate}
          <input key={chosen} type="date" name="date" defaultValue={chosen} required />
        </label>
        <button className="button primary" type="submit">
          {copy.viewDate}
        </button>
      </form>
      <nav className="result-nav" aria-label={copy.navigation}>
        {board?.previousDate && (
          <Link className="button" to={leaderboardPath(board.previousDate)}>
            {copy.previous}
          </Link>
        )}
        {board?.nextDate && (
          <Link className="button" to={leaderboardPath(board.nextDate)}>
            {copy.next}
          </Link>
        )}
        {date !== null && (
          <Link className="button" to={leaderboardPath()}>
            {copy.latest}
          </Link>
        )}
      </nav>
      {!state && <p role="status">{copy.loading}</p>}
      {state && 'error' in state && (
        <p role="alert" className="error">
          {state.error === 404
            ? copy.unavailableDate
            : state.error === 400
              ? copy.invalidDate
              : copy.loadFailed}
        </p>
      )}
      {board &&
        (board.date === null ? (
          <p role="status">{copy.noResults}</p>
        ) : (
          <>
            <h2>
              <time dateTime={board.date}>{board.date}</time>
            </h2>
            {board.entries.length === 0 ? (
              <p role="status">{copy.noPlayers}</p>
            ) : (
              <div
                className="result-table-wrap"
                role="region"
                aria-label={copy.leaderboard}
                tabIndex={0}
              >
                <table className="result-table" aria-label={copy.standings}>
                  <thead>
                    <tr>
                      <th scope="col">{copy.rank}</th>
                      <th scope="col">{copy.player}</th>
                      <th scope="col">
                        {copy.netPnl} ({sharedCopy.credits})
                      </th>
                      <th scope="col">{copy.playerFills}</th>
                      <th scope="col">{copy.automaticFills}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {board.entries.map((entry) => (
                      <tr key={entry.handle}>
                        <td>{entry.rank}</td>
                        <th scope="row">
                          <Link to={profilePath(entry.handle)}>{entry.handle}</Link>
                        </th>
                        <td className={signedTone(entry.netPnl)}>{entry.netPnl}</td>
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
