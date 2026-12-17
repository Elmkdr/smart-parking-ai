import { Area, AreaChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { axisProps, CHART } from './theme'
import { TooltipBox } from './ChartCard'
import { formatPercent } from '../../utils/format'
import { APP_TZ } from '../../utils/datetime'

const fmt = (opts) => new Intl.DateTimeFormat('en-GB', { timeZone: APP_TZ, ...opts })
const tickFmt = fmt({ weekday: 'short', day: 'numeric' })
const fullFmt = fmt({ weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })

/**
 * Booked share of capacity, hour by hour. One measure -> one hue; the "now"
 * reference line separates history from already-booked upcoming hours.
 */
export default function OccupancyTimelineChart({ data }) {
  const points = data.map((p) => ({ ...p, t: new Date(p.hour).getTime(), pct: p.occupancy_rate * 100 }))
  const nowPoint = points.find((p) => p.is_future)
  // a tick at every local midnight
  const ticks = points.filter((p) => fmt({ hour: '2-digit', hourCycle: 'h23' }).format(p.t) === '00').map((p) => p.t)
  return (
    <ResponsiveContainer width="100%" height={260}>
      <AreaChart data={points} margin={{ top: 16, right: 12, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id="occFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={CHART.series1} stopOpacity={0.28} />
            <stop offset="100%" stopColor={CHART.series1} stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid vertical={false} stroke={CHART.grid} />
        <XAxis dataKey="t" type="number" scale="time" domain={['dataMin', 'dataMax']} ticks={ticks} tickFormatter={(t) => tickFmt.format(t)} {...axisProps} />
        <YAxis {...axisProps} width={44} domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tickFormatter={(v) => `${v}%`} />
        <Tooltip
          cursor={{ stroke: CHART.axis, strokeDasharray: '3 3' }}
          content={({ active, payload }) =>
            active && payload?.length ? (
              <TooltipBox
                title={`${fullFmt.format(payload[0].payload.t)}${payload[0].payload.is_future ? ' (upcoming)' : ''}`}
                items={[
                  { color: CHART.series1, label: 'Booked', value: formatPercent(payload[0].payload.occupancy_rate, 1) },
                  { label: 'Spaces', value: `${payload[0].payload.booked_spaces} / ${payload[0].payload.total_spaces}` },
                ]}
              />
            ) : null
          }
        />
        {nowPoint && (
          <ReferenceLine x={nowPoint.t} stroke={CHART.text} strokeDasharray="4 4" label={{ value: 'now', position: 'top', fill: CHART.text, fontSize: 11 }} />
        )}
        <Area type="monotone" dataKey="pct" stroke={CHART.series1} strokeWidth={2} fill="url(#occFill)" dot={false} activeDot={{ r: 4, stroke: CHART.surface, strokeWidth: 2 }} isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  )
}
