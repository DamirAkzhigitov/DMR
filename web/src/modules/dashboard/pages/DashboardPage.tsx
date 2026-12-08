import { useState } from 'react'
import { TradingPanel } from '@/modules/trading'
import { sharedCopy } from '@/shared/copy'
import { useSession } from '@/shared/session'
import { MarketChart } from '../components/MarketChart'
import { copy, creditBalance } from '../copy'
import { useReplay } from '../hooks/useReplay'
import { MarketStatus } from '../types'

const dateFormat = new Intl.DateTimeFormat('en', {
  timeZone: 'America/New_York',
  dateStyle: 'medium',
})
const timeFormat = new Intl.DateTimeFormat('en', {
  timeZone: 'America/New_York',
  hour: 'numeric',
  minute: '2-digit',
})
const quoteTime = new Intl.DateTimeFormat('en', {
  timeZone: 'America/New_York',
  timeStyle: 'medium',
})
const priceFormat = new Intl.NumberFormat('en', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

export function DashboardPage() {
  const { player } = useSession()
  const { replay, disconnected } = useReplay()
  const [recent, setRecent] = useState(false)
  const badge = disconnected
    ? copy.reconnecting
    : replay?.hasMore
      ? copy.catchingUp
      : replay
        ? copy.marketStatus[replay.marketStatus]
        : copy.loadingMarket
  const session = replay?.session
  const last = replay?.points.at(-1)
  const releasedAt = session && last ? Date.parse(session.opensAt) + last.sequence * 1000 : null

  return (
    <div className="module-dashboard">
      <section className="panel hero">
        <div className="market-meta">
          <span>{copy.eyebrow}</span>
          <span className="badge" role="status">
            {badge}
          </span>
        </div>
        <p className="ticker">{replay?.ticker ?? 'DMR'}</p>
        <h1>{copy.headline}</h1>
        <p className="intro">{copy.intro}</p>
        <dl className="metrics">
          <div>
            <dt>{copy.starting}</dt>
            <dd>
              {creditBalance} <small>{sharedCopy.credits}</small>
            </dd>
          </div>
          <div>
            <dt>{copy.cadence}</dt>
            <dd>{copy.second}</dd>
          </div>
          <div>
            <dt>{sharedCopy.fee}</dt>
            <dd>{sharedCopy.credit}</dd>
          </div>
        </dl>
      </section>
      <section className="panel replay-panel" aria-labelledby="replay-heading">
        <div className="replay-header">
          <div>
            <h2 id="replay-heading">{copy.chartHeading}</h2>
            <p className="replay-note">
              {session
                ? `${dateFormat.format(new Date(session.opensAt))} · ${timeFormat.formatRange(new Date(session.opensAt), new Date(session.closesAt))} ${sharedCopy.easternTime}`
                : copy.marketHours}
            </p>
          </div>
          {last && releasedAt !== null && (
            <dl className="quote">
              <dt>{copy.quote}</dt>
              <dd>
                <strong>{priceFormat.format(last.priceCents / 100)}</strong> {sharedCopy.credits}
              </dd>
              <dd>
                <time dateTime={new Date(releasedAt).toISOString()}>
                  {quoteTime.format(releasedAt)}
                </time>{' '}
                {sharedCopy.easternTime}
              </dd>
            </dl>
          )}
        </div>
        {session && last && replay ? (
          <>
            <div className="chart-modes" role="group" aria-label={copy.chartRange}>
              <button
                type="button"
                className="button"
                aria-pressed={!recent}
                onClick={() => setRecent(false)}
              >
                {copy.fullSession}
              </button>
              <button
                type="button"
                className="button"
                aria-pressed={recent}
                onClick={() => setRecent(true)}
              >
                {copy.lastFiveMinutes}
              </button>
            </div>
            <MarketChart
              key={session.date}
              opensAt={session.opensAt}
              points={replay.points}
              hasMore={replay.hasMore}
              recent={recent}
            />
            <p className="replay-note">{recent ? copy.recentChartDetail : copy.chartDetail}</p>
          </>
        ) : (
          <p className="chart-empty">{copy.chartEmpty}</p>
        )}
        <p className="replay-note">
          <a href="https://www.tradingview.com/">{copy.chartCredit}</a> · {copy.chartCopyright}
        </p>
      </section>
      {player?.handle && session && (
        <TradingPanel
          key={`${player.handle}:${session.date}`}
          date={session.date}
          marketLive={replay?.marketStatus === MarketStatus.Live}
        />
      )}
    </div>
  )
}
