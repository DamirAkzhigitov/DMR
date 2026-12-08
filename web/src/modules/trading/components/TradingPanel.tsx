import { type FormEvent, useEffect, useState } from 'react'
import { ApiError } from '@/shared/api/client'
import { sharedCopy } from '@/shared/copy'
import { signedTone } from '@/shared/money'
import {
  cancelTradeOrder,
  type FillPage,
  getFills,
  getTrading,
  type OrderDraft,
  placeTradeOrder,
  type TradingSnapshot,
} from '../api'
import { copy } from '../copy'
import { OrderKind, OrderSide, OrderStatus, SessionStatus } from '../types'

const text = copy
const integers = new Intl.NumberFormat('en')
const prices = new Intl.NumberFormat('en', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const times = new Intl.DateTimeFormat('en', { timeZone: 'America/New_York', timeStyle: 'medium' })

function credits(decimal: string) {
  const [whole, fraction] = decimal.replace(/^-/, '').split('.')
  return `${decimal.startsWith('-') ? '−' : ''}${integers.format(BigInt(whole))}.${fraction.replace(/0+$/, '').padEnd(2, '0')}`
}

export function TradingPanel({ date, marketLive }: { date: string; marketLive: boolean }) {
  const [snapshot, setSnapshot] = useState<TradingSnapshot>()
  const [unavailable, setUnavailable] = useState(false)
  const [side, setSide] = useState<OrderDraft['side']>(OrderSide.Buy)
  const [kind, setKind] = useState<OrderDraft['kind']>(OrderKind.Market)
  const [quantity, setQuantity] = useState('')
  const [limitPrice, setLimitPrice] = useState('')
  const [pending, setPending] = useState<OrderDraft>()
  const [busy, setBusy] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const [feedback, setFeedback] = useState('')
  const [error, setError] = useState('')
  const [older, setOlder] = useState<FillPage>()
  const [loadingOlder, setLoadingOlder] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    let timer: number

    async function poll() {
      let again = true
      try {
        const state = await getTrading(
          date,
          AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)])
        )
        if (controller.signal.aborted) return
        setSnapshot(state)
        setUnavailable(false)
        again = state.status === SessionStatus.Live || state.settling
      } catch (failure) {
        if (controller.signal.aborted) return
        if (failure instanceof ApiError && [401, 403].includes(failure.status)) {
          setSnapshot(undefined)
          setOlder(undefined)
        }
        setUnavailable(true)
      } finally {
        if (again && !controller.signal.aborted) {
          timer = window.setTimeout(() => {
            void poll()
          }, 2000)
        }
      }
    }

    void poll()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [date, marketLive, refresh])

  const live = marketLive && snapshot?.status === SessionStatus.Live && !unavailable
  const cursor = older ? older.nextBefore : snapshot?.nextBefore
  const fills = older?.fills ?? snapshot?.fills ?? []

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || (!live && !pending)) return
    const order: OrderDraft = pending ?? {
      requestId: crypto.randomUUID(),
      side,
      kind,
      quantity,
      ...(kind === OrderKind.Limit ? { limitPrice } : {}),
    }
    setBusy(true)
    setError('')
    setFeedback('')
    try {
      const result = await placeTradeOrder(date, order)
      setPending(undefined)
      if (result.status !== OrderStatus.Rejected) setQuantity('')
      setFeedback(text.outcomes[result.status])
    } catch (failure) {
      if (failure instanceof ApiError && failure.status < 500) {
        // A throttled retry has not checked whether the original order committed.
        if (failure.status !== 429) setPending(undefined)
        setError(failure.message || sharedCopy.requestFailed)
      } else {
        setPending(order)
        setError(text.uncertain)
      }
    } finally {
      setRefresh((value) => value + 1)
      setBusy(false)
    }
  }

  async function cancel(id: string) {
    setBusy(true)
    setError('')
    setFeedback('')
    try {
      setFeedback(text.outcomes[(await cancelTradeOrder(date, id)).status])
    } catch (failure) {
      setError(
        failure instanceof ApiError
          ? failure.message || sharedCopy.requestFailed
          : sharedCopy.requestFailed
      )
    } finally {
      setRefresh((value) => value + 1)
      setBusy(false)
    }
  }

  async function loadEarlier() {
    if (!cursor || !snapshot) return
    setLoadingOlder(true)
    setError('')
    try {
      const page = await getFills(date, cursor)
      setOlder((previous) => ({
        ...page,
        fills: [...(previous?.fills ?? snapshot.fills), ...page.fills],
      }))
    } catch {
      setError(sharedCopy.requestFailed)
    } finally {
      setLoadingOlder(false)
    }
  }

  return (
    <section className="module-trading panel trading-panel" aria-labelledby="trading-heading">
      <h2 id="trading-heading">{text.heading}</h2>
      {unavailable && (
        <p className="error" role="alert">
          {text.unavailable}
        </p>
      )}
      {!snapshot && !unavailable && <p>{text.loading}</p>}
      {snapshot && (
        <>
          <dl className="metrics">
            <div>
              <dt>{text.cash}</dt>
              <dd>
                {credits(snapshot.cash)} <small>{sharedCopy.credits}</small>
              </dd>
            </div>
            <div>
              <dt>{text.position}</dt>
              <dd>{snapshot.position}</dd>
            </div>
            <div>
              <dt>{text.locked}</dt>
              <dd>
                {credits(snapshot.lockedShortProceeds)} <small>{sharedCopy.credits}</small>
              </dd>
            </div>
          </dl>
          <p className="replay-note" id="trading-rules">
            {text.rules}
          </p>
          {!live && <p>{snapshot.settling ? text.settling : text.notLive}</p>}
          {(live || pending || busy) && (
            <form aria-describedby="trading-rules" onSubmit={(event) => void submit(event)}>
              <fieldset disabled={!live || busy || Boolean(pending)}>
                <label>
                  {text.side}
                  <select
                    value={side}
                    onChange={(event) => setSide(event.target.value as OrderSide)}
                  >
                    <option value={OrderSide.Buy}>{text.sides[OrderSide.Buy]}</option>
                    <option value={OrderSide.Sell}>{text.sides[OrderSide.Sell]}</option>
                  </select>
                </label>
                <label>
                  {text.kind}
                  <select
                    value={kind}
                    onChange={(event) => setKind(event.target.value as OrderKind)}
                  >
                    <option value={OrderKind.Market}>{text.kinds[OrderKind.Market]}</option>
                    <option value={OrderKind.Limit}>{text.kinds[OrderKind.Limit]}</option>
                  </select>
                </label>
                <label>
                  {text.quantity}
                  <input
                    inputMode="decimal"
                    pattern="[0-9]{1,19}(\.[0-9]{1,3})?"
                    maxLength={23}
                    required
                    value={quantity}
                    onChange={(event) => setQuantity(event.target.value)}
                  />
                </label>
                {kind === OrderKind.Limit && (
                  <label>
                    {text.price}
                    <input
                      inputMode="decimal"
                      pattern="[0-9]{1,8}(\.[0-9]{1,2})?"
                      maxLength={11}
                      required
                      value={limitPrice}
                      onChange={(event) => setLimitPrice(event.target.value)}
                    />
                  </label>
                )}
              </fieldset>
              <button className="button primary" disabled={busy || (!live && !pending)}>
                {busy ? sharedCopy.working : pending ? text.retry : text.place}
              </button>
            </form>
          )}
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <p className="trade-feedback" role="status">
            {feedback}
          </p>
          {snapshot.result && (
            <dl className="metrics">
              <div>
                <dt>{text.result}</dt>
                <dd className={signedTone(snapshot.result.pnl)}>
                  {credits(snapshot.result.pnl)} <small>{sharedCopy.credits}</small>
                </dd>
              </div>
              <div>
                <dt>{text.playerFills}</dt>
                <dd>{snapshot.result.playerFills}</dd>
              </div>
              <div>
                <dt>{text.automaticFills}</dt>
                <dd>{snapshot.result.automaticFills}</dd>
              </div>
            </dl>
          )}
          <div className="trade-activity">
            <div>
              <h3>{text.openOrders}</h3>
              {snapshot.openOrders.length ? (
                <ul className="trade-list">
                  {snapshot.openOrders.map((order) => (
                    <li key={order.id}>
                      <span>
                        {text.sides[order.side]} {order.quantity} DMR ·{' '}
                        {prices.format(order.limitPriceCents! / 100)} {sharedCopy.credits}
                      </span>
                      <button
                        type="button"
                        className="button"
                        aria-label={`${text.cancel} ${order.id}`}
                        disabled={!live || busy}
                        onClick={() => void cancel(order.id)}
                      >
                        {text.cancel}
                      </button>
                    </li>
                  ))}
                </ul>
              ) : (
                <p>{text.noOrders}</p>
              )}
            </div>
            <div>
              <h3>{text.fills}</h3>
              {fills.length ? (
                <ul className="trade-list">
                  {fills.map((fill) => (
                    <li key={fill.id}>
                      <span>
                        <strong>
                          {text.sides[fill.side]} {fill.quantity} DMR
                        </strong>{' '}
                        · {prices.format(fill.priceCents / 100)} {sharedCopy.credits}
                      </span>
                      <small>
                        {text.reasons[fill.reason]} ·{' '}
                        <time dateTime={fill.executedAt}>
                          {times.format(new Date(fill.executedAt))}
                        </time>{' '}
                        {sharedCopy.easternTime} · {sharedCopy.fee}: {credits(fill.fee)}{' '}
                        {sharedCopy.credits}
                      </small>
                    </li>
                  ))}
                </ul>
              ) : (
                <p>{text.noFills}</p>
              )}
              {(older || cursor) && (
                <div className="chart-modes">
                  {cursor && (
                    <button
                      type="button"
                      className="button"
                      disabled={loadingOlder}
                      onClick={() => void loadEarlier()}
                    >
                      {text.older}
                    </button>
                  )}
                  {older && (
                    <button
                      type="button"
                      className="button"
                      disabled={loadingOlder}
                      onClick={() => setOlder(undefined)}
                    >
                      {text.latest}
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </section>
  )
}
