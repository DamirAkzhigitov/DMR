import { Link, useParams } from 'react-router'
import { leaderboardPath } from '@/modules/competition/paths'
import { sharedCopy } from '@/shared/copy'
import { useResult } from '@/shared/hooks/useResult'
import { signedTone } from '@/shared/money'
import { getPlayerProfile } from '../api'
import { copy } from '../copy'

export function ProfilePage() {
  const { handle = '' } = useParams()
  const state = useResult(handle, getPlayerProfile)
  const profile = state && 'data' in state ? state.data : undefined
  const stats =
    profile &&
    ([
      [copy.daysPlayed, profile.daysPlayed],
      [copy.winningDays, profile.winningDays],
      [copy.losingDays, profile.losingDays],
      [copy.flatDays, profile.flatDays],
      [copy.playerTrades, profile.playerTrades],
      [copy.grossGains, `${profile.grossGains} ${sharedCopy.credits}`],
      [copy.grossLosses, `${profile.grossLosses} ${sharedCopy.credits}`],
      [copy.netPnl, `${profile.netPnl} ${sharedCopy.credits}`],
    ] as const)

  return (
    <section className="module-profile panel hero" aria-labelledby="profile-title">
      {profile && <p className="market-meta">{copy.profile}</p>}
      <h1 id="profile-title" className="profile-handle">
        {profile?.handle ?? copy.profile}
      </h1>
      {!state && <p role="status">{copy.loading}</p>}
      {state && 'error' in state && (
        <p role="alert" className="error">
          {state.error === 404 ? copy.profileNotFound : copy.loadFailed}
        </p>
      )}
      {stats && (
        <>
          <p className="intro">{copy.profileIntro}</p>
          <dl className="metrics profile-metrics">
            {stats.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd className={label === copy.netPnl ? signedTone(profile.netPnl) : undefined}>
                  {value}
                </dd>
              </div>
            ))}
          </dl>
        </>
      )}
      <div className="result-nav">
        <Link className="button" to={leaderboardPath()}>
          {copy.leaderboard}
        </Link>
      </div>
    </section>
  )
}
