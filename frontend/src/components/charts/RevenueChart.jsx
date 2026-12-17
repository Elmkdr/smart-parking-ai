import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { axisProps, CHART } from './theme'
import { TooltipBox } from './ChartCard'
import { formatMoney } from '../../utils/format'

const dayLabel = (iso) => new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })

/** Daily revenue: one series -> one hue, no legend box (the card title names it). */
export default function RevenueChart({ data }) {
  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barCategoryGap={2}>
        <CartesianGrid vertical={false} stroke={CHART.grid} />
        <XAxis dataKey="day" {...axisProps} tickFormatter={dayLabel} minTickGap={24} />
        <YAxis {...axisProps} width={48} tickFormatter={(v) => `${v}`} allowDecimals={false} />
        <Tooltip
          cursor={{ fill: CHART.series1Soft, opacity: 0.5 }}
          content={({ active, payload }) =>
            active && payload?.length ? (
              <TooltipBox
                title={new Date(`${payload[0].payload.day}T12:00:00Z`).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}
                items={[
                  { color: CHART.series1, label: 'Revenue', value: formatMoney(payload[0].payload.revenue) },
                  { label: 'Reservations', value: payload[0].payload.reservations },
                ]}
              />
            ) : null
          }
        />
        <Bar dataKey={(d) => Number(d.revenue)} name="Revenue" fill={CHART.series1} radius={[4, 4, 0, 0]} maxBarSize={18} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  )
}
