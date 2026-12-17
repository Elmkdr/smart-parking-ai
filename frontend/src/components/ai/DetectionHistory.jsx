import { History } from 'lucide-react'
import Card, { CardHeader } from '../ui/Card'
import Pagination from '../ui/Pagination'
import { EmptyState, ErrorState } from '../ui/States'
import { formatDateTime } from '../../utils/datetime'
import { METHODS } from './DetectionForm'

/** Stored detection runs, newest first; selecting one shows it above. */
export default function DetectionHistory({ page, offset, onOffset, selectedId, onSelect }) {
  const { data, error, loading, reload } = page
  return (
    <Card>
      <CardHeader icon={History} title="Detection history" subtitle="Every run is stored with its source and annotated images." />
      {error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : data && data.items.length === 0 ? (
        <EmptyState icon={History} title="No detection yet" description="Run a detection above; it will be listed here." />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm" aria-busy={loading || undefined}>
            <thead>
              <tr className="border-b border-navy-100 text-left text-xs uppercase tracking-wider text-navy-500">
                <th className="px-5 py-2.5 font-semibold">When</th>
                <th className="px-3 py-2.5 font-semibold">Location</th>
                <th className="px-3 py-2.5 font-semibold">Method</th>
                <th className="px-3 py-2.5 font-semibold">Source</th>
                <th className="px-3 py-2.5 text-right font-semibold">Occupied</th>
                <th className="px-3 py-2.5 text-right font-semibold">Occupancy</th>
                <th className="px-5 py-2.5 font-semibold">Live status</th>
              </tr>
            </thead>
            <tbody>
              {(data?.items ?? []).map((r) => (
                <tr key={r.id} className={`border-b border-navy-50 ${selectedId === r.id ? 'bg-navy-50' : 'hover:bg-navy-50/60'}`}>
                  <td className="px-5 py-2.5">
                    <button type="button" onClick={() => onSelect(r.id)} className="font-medium text-brand hover:underline"
                            aria-current={selectedId === r.id || undefined}>
                      {formatDateTime(r.created_at)}
                    </button>
                  </td>
                  <td className="px-3 py-2.5 text-navy-800">{r.location_name ?? '—'}</td>
                  <td className="px-3 py-2.5 text-navy-800">{METHODS[r.method]?.label ?? r.method}</td>
                  <td className="px-3 py-2.5 capitalize text-navy-600">{r.source_kind}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{r.occupied_count}/{r.total_spaces}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{(100 * r.occupancy_rate).toFixed(1)} %</td>
                  <td className="px-5 py-2.5 text-navy-600">{r.applied_to_spaces ? 'Applied' : 'Not applied'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && <div className="px-4"><Pagination total={data.total} limit={data.limit} offset={offset} onChange={onOffset} /></div>}
    </Card>
  )
}
