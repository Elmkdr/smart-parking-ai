import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, RefreshCw } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card, { CardHeader } from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import { ErrorState } from '../../components/ui/States'
import { Legend } from '../../components/parking/AvailabilityBar'
import { adminApi, locationsApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'
import { useInterval } from '../../hooks/useDebounced'
import { formatTime } from '../../utils/datetime'

const REFRESH_MS = 10_000

/** Effective state of a space right now (same rules as the API view). */
export function liveState(s) {
  if (s.status === 'OUT_OF_SERVICE') return 'offline'
  if (s.status === 'OCCUPIED') return 'occupied'
  if (s.is_reserved_now) return 'reserved'
  return 'free'
}
const LABEL = { free: 'Free', reserved: 'Reserved', occupied: 'Occupied', offline: 'Out of service' }
const TILE = {
  free: 'bg-free text-white',
  reserved: 'bg-reserved text-white',
  occupied: 'bg-occupied text-white',
  // offline also differs by texture, not only by colour
  offline: 'bg-[repeating-linear-gradient(45deg,#cbd5e1_0_4px,#e2e8f0_4px_8px)] text-navy-700',
}

async function loadAll() {
  const locations = (await adminApi.locations()).filter((l) => l.is_active)
  const spaces = await Promise.all(locations.map((l) => locationsApi.spaces(l.id)))
  return { at: new Date(), locations: locations.map((l, i) => ({ ...l, spaces: spaces[i] })) }
}

export default function LiveMonitorPage() {
  const { data, error, loading, reload } = useAsync(loadAll, [])
  const [auto, setAuto] = useState(true)
  const tick = useCallback(() => reload({ silent: true }), [reload])
  useInterval(tick, auto ? REFRESH_MS : null)

  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="Live monitor"
        subtitle="Current state of every space. Reserved = a booking covers this moment; occupied / out of service = space status (set by staff now, by the AI module later)."
        actions={
          <>
            <label className="flex items-center gap-2 rounded-lg px-3 text-sm font-medium text-navy-700">
              <input type="checkbox" className="size-4 accent-brand" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
              Auto-refresh (10 s)
            </label>
            <Button variant="secondary" icon={RefreshCw} onClick={() => reload({ silent: true })}>Refresh</Button>
          </>
        }
      />
      {error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : loading && !data ? (
        <div className="grid gap-6">{[0, 1].map((i) => <div key={i} className="h-64 animate-pulse rounded-2xl bg-white" />)}</div>
      ) : (
        <>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3 text-sm text-navy-600">
            <div className="flex flex-wrap gap-4">
              {Object.keys(LABEL).map((k) => <Legend key={k} color={`${TILE[k]} ${k === 'offline' ? 'ring-1 ring-navy-400' : ''}`} label={LABEL[k]} />)}
            </div>
            <span className="inline-flex items-center gap-1.5"><Activity className="size-4 text-free" aria-hidden /> Updated at {formatTime(data.at)}</span>
          </div>
          <div className="grid gap-6">
            {data.locations.map((l) => {
              const counts = { free: 0, reserved: 0, occupied: 0, offline: 0 }
              l.spaces.forEach((s) => counts[liveState(s)]++)
              return (
                <Card key={l.id} className="overflow-hidden">
                  <CardHeader
                    title={<Link to={`/admin/locations/${l.id}`} className="hover:text-brand">{l.name}</Link>}
                    subtitle={Object.entries(counts).map(([k, n]) => `${n} ${LABEL[k].toLowerCase()}`).join(' · ')}
                  />
                  <ul className="grid grid-cols-[repeat(auto-fill,minmax(3.5rem,1fr))] gap-1.5 p-5" aria-label={`Spaces of ${l.name}`}>
                    {l.spaces.map((s) => {
                      const st = liveState(s)
                      return (
                        <li key={s.id} title={`${s.code} — ${LABEL[st]}`} aria-label={`${s.code}: ${LABEL[st]}`} data-state={st}
                          className={`grid h-9 place-items-center rounded text-[11px] font-semibold tabular-nums ${TILE[st]}`}>
                          {s.code}
                        </li>
                      )
                    })}
                  </ul>
                </Card>
              )
            })}
          </div>
        </>
      )}
    </>
  )
}
