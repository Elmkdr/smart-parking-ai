import { Area, AreaChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { axisProps, CHART } from './theme'
import { DataTable, TooltipBox } from './ChartCard'
import { formatPercent } from '../../utils/format'

const minutes = (t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5))

/** The slot containing `time`, or null when it is outside the predicted hours (never clamped to an edge). */
export function markSlotFor(points, time) {
  if (!time || !points.length) return null
  const m = minutes(time)
  if (m < minutes(points[0].time) || m >= minutes(points[points.length - 1].time) + 30) return null
  return [...points].reverse().find((p) => minutes(p.time) <= m) ?? null
}

/**
 * Predicted occupied share per 30-minute slot. One measure -> one hue, no
 * legend box (the card title names it); an optional dashed marker line ("now",
 * or the chosen arrival time). Points: [{ time: "HH:MM", predicted_rate, predicted_free? }].
 */
export default function ForecastChart({ points, markTime, markLabel = 'now', height = 260 }) {
  const data = points.map((p) => ({ ...p, pct: p.predicted_rate * 100 }))
  const markSlot = markSlotFor(data, markTime)
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 20, right: 28, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id="forecastFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={CHART.series1} stopOpacity={0.28} />
            <stop offset="100%" stopColor={CHART.series1} stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid vertical={false} stroke={CHART.grid} />
        <XAxis dataKey="time" {...axisProps} interval="preserveStartEnd" minTickGap={24} />
        <YAxis {...axisProps} width={44} domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tickFormatter={(v) => `${v}%`} />
        <Tooltip
          cursor={{ stroke: CHART.axis, strokeDasharray: '3 3' }}
          content={({ active, payload }) =>
            active && payload?.length ? (
              <TooltipBox
                title={payload[0].payload.time}
                items={[
                  { color: CHART.series1, label: 'Predicted occupied', value: formatPercent(payload[0].payload.predicted_rate) },
                  ...(payload[0].payload.predicted_free != null
                    ? [{ label: 'Predicted free spaces', value: payload[0].payload.predicted_free }]
                    : []),
                ]}
              />
            ) : null
          }
        />
        {markSlot && (
          <ReferenceLine x={markSlot.time} stroke={CHART.text} strokeDasharray="4 4"
                         label={{ value: markLabel, position: 'top', fill: CHART.text, fontSize: 11 }} />
        )}
        <Area type="monotone" dataKey="pct" stroke={CHART.series1} strokeWidth={2} fill="url(#forecastFill)" dot={false}
              activeDot={{ r: 4, stroke: CHART.surface, strokeWidth: 2 }} isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  )
}

export function ForecastTable({ points }) {
  const withFree = points.some((p) => p.predicted_free != null)
  return (
    <DataTable
      caption="Predicted occupancy per 30 minutes"
      columns={[
        { key: 'time', label: 'Time' },
        { key: 'rate', label: 'Predicted occupied', align: 'right', render: (p) => formatPercent(p.predicted_rate) },
        ...(withFree ? [{ key: 'predicted_free', label: 'Predicted free', align: 'right' }] : []),
      ]}
      rows={points}
    />
  )
}
