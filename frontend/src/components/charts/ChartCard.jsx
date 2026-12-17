import { useState } from 'react'
import { BarChart3, Table2 } from 'lucide-react'
import Card from '../ui/Card'

/**
 * Card wrapper for a chart with a chart/table toggle: every chart has an
 * accessible table view of the same numbers.
 */
export default function ChartCard({ title, subtitle, controls, table, children, footer }) {
  const [view, setView] = useState('chart')
  return (
    <Card className="flex flex-col">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-navy-100 px-5 py-4">
        <div>
          <h2 className="font-semibold text-navy-950">{title}</h2>
          {subtitle && <p className="mt-0.5 text-sm text-navy-500">{subtitle}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {controls}
          {table && (
            <div className="flex rounded-lg bg-navy-100 p-0.5" role="group" aria-label="View">
              {[['chart', BarChart3, 'Chart'], ['table', Table2, 'Table']].map(([key, Icon, label]) => (
                <button key={key} onClick={() => setView(key)} aria-pressed={view === key} title={`${label} view`}
                  className={`flex items-center gap-1 rounded-md px-2 py-1 text-xs font-semibold ${view === key ? 'bg-white text-navy-950 shadow-sm' : 'text-navy-600'}`}>
                  <Icon className="size-3.5" /> {label}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
      <div className="flex-1 px-3 py-4 sm:px-5">{view === 'table' && table ? <div className="max-h-80 overflow-auto">{table}</div> : children}</div>
      {footer && <div className="border-t border-navy-100 px-5 py-3 text-xs text-navy-500">{footer}</div>}
    </Card>
  )
}

/** Simple accessible table used by the table views. */
export function DataTable({ columns, rows, caption }) {
  return (
    <table className="w-full text-left text-sm">
      {caption && <caption className="sr-only">{caption}</caption>}
      <thead className="sticky top-0 bg-white">
        <tr className="border-b border-navy-100 text-xs uppercase tracking-wider text-navy-500">
          {columns.map((c) => <th key={c.key} scope="col" className={`px-2 py-2 font-semibold ${c.align === 'right' ? 'text-right' : ''}`}>{c.label}</th>)}
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i} className="border-b border-navy-50">
            {columns.map((c) => <td key={c.key} className={`px-2 py-1.5 tabular-nums text-navy-800 ${c.align === 'right' ? 'text-right' : ''}`}>{c.render ? c.render(r) : r[c.key]}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** Tooltip shell shared by all charts (text uses text inks, a swatch carries identity). */
export function TooltipBox({ title, items }) {
  return (
    <div className="rounded-lg border border-navy-100 bg-white px-3 py-2 text-xs shadow-card">
      <p className="mb-1 font-semibold text-navy-950">{title}</p>
      {items.map(({ color, label, value }) => (
        <p key={label} className="flex items-center gap-2 text-navy-700">
          {color && <span className="size-2.5 rounded-sm" style={{ background: color }} aria-hidden />}
          <span>{label}</span>
          <b className="ml-auto pl-3 font-semibold tabular-nums text-navy-950">{value}</b>
        </p>
      ))}
    </div>
  )
}
