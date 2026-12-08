import { useState } from 'react'
import { MarketChart } from './MarketChart'
import { creditBalance, en } from './copy'
import { TradingPanel } from './TradingPanel'
import { useReplay } from './useReplay'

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

export function MarketHome({ playerHandle }: { playerHandle?: string }) {
  const { replay, disconnected } = useReplay()
  const [recent, setRecent] = useState(false)
  const badge = disconnected
    ? en.reconnecting
    : replay?.hasMore
      ? en.catchingUp
      : replay
        ? en.marketStatus[replay.marketStatus]
        : en.loadingMarket
  const session = replay?.session
  const last = replay?.points.at(-1)
  const releasedAt = session && last ? Date.parse(session.opensAt) + last.sequence * 1000 : null

  return (
    <>
      <section className="panel hero">
        <div className="market-meta">
          <span>{en.eyebrow}</span>
          <span className="badge" role="status">
            {badge}
          </span>
        </div>
        <p className="ticker">{replay?.ticker ?? 'DMR'}</p>
        <h1>{en.headline}</h1>
        <p className="intro">{en.intro}</p>
        <dl className="metrics">
          <div>
            <dt>{en.starting}</dt>
            <dd>
              {creditBalance} <small>{en.credits}</small>
            </dd>
          </div>
          <div>
            <dt>{en.cadence}</dt>
            <dd>{en.second}</dd>
          </div>
          <div>
            <dt>{en.fee}</dt>
            <dd>{en.credit}</dd>
          </div>
        </dl>
      </section>
      <section className="panel replay-panel" aria-labelledby="replay-heading">
        <div className="replay-header">
          <div>
            <h2 id="replay-heading">{en.chartHeading}</h2>
            <p className="replay-note">
              {session
                ? `${dateFormat.format(new Date(session.opensAt))} · ${timeFormat.formatRange(new Date(session.opensAt), new Date(session.closesAt))} ${en.easternTime}`
                : en.marketHours}
            </p>
          </div>
          {last && releasedAt !== null && (
            <dl className="quote">
              <dt>{en.quote}</dt>
              <dd>
                <strong>{priceFormat.format(last.priceCents / 100)}</strong> {en.credits}
              </dd>
              <dd>
                <time dateTime={new Date(releasedAt).toISOString()}>
                  {quoteTime.format(releasedAt)}
                </time>{' '}
                {en.easternTime}
              </dd>
            </dl>
          )}
        </div>
        {session && last && replay ? (
          <>
            <div className="chart-modes" role="group" aria-label={en.chartRange}>
              <button
                type="button"
                className="button"
                aria-pressed={!recent}
                onClick={() => setRecent(false)}
              >
                {en.fullSession}
              </button>
              <button
                type="button"
                className="button"
                aria-pressed={recent}
                onClick={() => setRecent(true)}
              >
                {en.lastFiveMinutes}
              </button>
            </div>
            <MarketChart
              key={session.date}
              opensAt={session.opensAt}
              points={replay.points}
              hasMore={replay.hasMore}
              recent={recent}
            />
            <p className="replay-note">{recent ? en.recentChartDetail : en.chartDetail}</p>
          </>
        ) : (
          <p className="chart-empty">{en.chartEmpty}</p>
        )}
        <p className="replay-note">
          <a href="https://www.tradingview.com/">{en.chartCredit}</a> · {en.chartCopyright}
        </p>
      </section>
      {playerHandle && session && (
        <TradingPanel
          key={`${playerHandle}:${session.date}`}
          date={session.date}
          marketLive={replay?.marketStatus === 'live'}
        />
      )}
    </>
  )
}
