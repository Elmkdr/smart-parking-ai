import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { axisProps, CHART } from './theme'
import { TooltipBox } from './ChartCard'

const SEGMENTS = [
  { key: 'free_spaces', label: 'Free', color: CHART.free },
  { key: 'reserved_spaces', label: 'Reserved', color: CHART.reserved },
  { key: 'occupied_spaces', label: 'Occupied', color: CHART.occupied },
]

/**
 * Current state of each car park as a horizontal stacked bar. Three series:
 * legend always shown, 2px surface gaps between segments, exact counts in the
 * tooltip and the table view, so colour is never the only cue.
 */
export default function LocationStatusChart({ data }) {
  return (
    <div>
      <div className="mb-3 flex flex-wrap gap-x-4 gap-y-1 px-2 text-xs text-navy-600">
        {SEGMENTS.map((s) => (
          <span key={s.key} className="inline-flex items-center gap-1.5">
            <span className="size-2.5 rounded-sm" style={{ background: s.color }} aria-hidden />
            {s.label}
          </span>
        ))}
      </div>
      <ResponsiveContainer width="100%" height={Math.max(160, data.length * 52)}>
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 16, left: 0, bottom: 0 }} barCategoryGap={14}>
          <CartesianGrid horizontal={false} stroke={CHART.grid} />
          <XAxis type="number" {...axisProps} allowDecimals={false} />
          <YAxis type="category" dataKey="name" {...axisProps} width={130} tick={{ fill: CHART.text, fontSize: 12 }} />
          <Tooltip
            cursor={{ fill: CHART.series1Soft, opacity: 0.35 }}
            content={({ active, payload }) =>
              active && payload?.length ? (
                <TooltipBox
                  title={payload[0].payload.name}
                  items={[
                    ...SEGMENTS.map((s) => ({ color: s.color, label: s.label, value: payload[0].payload[s.key] })),
                    { label: 'Occupancy', value: `${Math.round(payload[0].payload.occupancy_rate * 100)}%` },
                  ]}
                />
              ) : null
            }
          />
          {SEGMENTS.map((s, i) => (
            <Bar
              key={s.key}
              dataKey={s.key}
              name={s.label}
              stackId="state"
              fill={s.color}
              stroke={CHART.surface}
              strokeWidth={2}
              radius={i === SEGMENTS.length - 1 ? [0, 4, 4, 0] : 0}
              maxBarSize={26}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
