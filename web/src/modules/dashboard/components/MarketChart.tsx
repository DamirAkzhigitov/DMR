import {CandlestickSeries, ColorType, createChart, LineSeries, type Time, type UTCTimestamp,} from 'lightweight-charts'
import {useEffect, useRef} from 'react'
import {copy} from '../copy'
import {minuteBars, RECENT_SECONDS} from '../replay'
import type {Tick} from '../types'

const axisTime = new Intl.DateTimeFormat('en', {
  timeZone: 'America/New_York',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})
const exactTime = new Intl.DateTimeFormat('en', {
  timeZone: 'America/New_York',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23',
})

function chartTimeLabel(time: Time, withSeconds: boolean) {
  if (typeof time === 'number') return (withSeconds ? exactTime : axisTime).format(time * 1000)
  if (typeof time === 'string') return time
  return null
}

function setupChart(container: HTMLDivElement, recent: boolean) {
  const chart = createChart(container, {
    autoSize: true,
    layout: {
      background: {type: ColorType.Solid, color: '#101b26'},
      textColor: '#abbaca',
      attributionLogo: false,
    },
    grid: {vertLines: {color: '#263646'}, horzLines: {color: '#263646'}},
    rightPriceScale: {borderColor: '#425365'},
    timeScale: {
      borderColor: '#425365',
      timeVisible: true,
      secondsVisible: recent,
      minBarSpacing: 0.05,
      tickMarkFormatter: (time: Time) => chartTimeLabel(time, recent),
    },
    localization: {
      timeFormatter: (time: Time) => chartTimeLabel(time, true) ?? '',
    },
  })
  const putData = recent ? createRecentWriter() : createSessionWriter()
  return {chart, putData}

  function createRecentWriter() {
    const series = chart.addSeries(LineSeries, {
      color: '#72edc3',
      lineWidth: 2,
      priceLineVisible: false,
    })
    return (points: Tick[], origin: number) => {
      const latest = points.at(-1)?.sequence ?? 0
      series.setData(
        points
          .filter((tick) => tick.sequence > latest - RECENT_SECONDS)
          .map((tick) => ({
            time: (origin + tick.sequence) as UTCTimestamp,
            value: tick.priceCents / 100,
          }))
      )
    }
  }

  function createSessionWriter() {
    const up = '#72edc3',
      down = '#ffb2a7'
    const series = chart.addSeries(CandlestickSeries, {
      upColor: up,
      borderUpColor: up,
      wickUpColor: up,
      downColor: down,
      borderDownColor: down,
      wickDownColor: down,
      priceLineVisible: false,
    })
    return (points: Tick[], origin: number) => {
      series.setData(
        minuteBars(points).map(({sequence, ...prices}) => ({
          ...prices,
          time: (origin + sequence) as UTCTimestamp,
        }))
      )
    }
  }
}

export function MarketChart({
                              points,
                              opensAt,
                              hasMore,
                              recent,
                            }: {
  points: Tick[]
  opensAt: string
  hasMore: boolean
  recent: boolean
}) {
  const host = useRef<HTMLDivElement>(null)
  const view = useRef<ReturnType<typeof setupChart> | null>(null)
  const fitted = useRef(false)

  useEffect(() => {
    if (!host.current) return
    const instance = setupChart(host.current, recent)
    view.current = instance
    fitted.current = false
    return () => {
      instance.chart.remove()
      view.current = null
    }
  }, [recent])

  useEffect(() => {
    if (!view.current) return
    const origin = Date.parse(opensAt) / 1000
    const {putData, chart} = view.current
    putData(points, origin)
    if (!hasMore && !fitted.current) {
      chart.timeScale().fitContent()
      fitted.current = true
    }
  }, [points, opensAt, hasMore, recent])

  return (
    <>
      <div ref={host} className="price-chart" role="img" aria-label={copy.chartLabel}/>
      <button
        type="button"
        className="button"
        onClick={() => view.current?.chart.timeScale().fitContent()}
      >
        {copy.fitChart}
      </button>
    </>
  )
}
