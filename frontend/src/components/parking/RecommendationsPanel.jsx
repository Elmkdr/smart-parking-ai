import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronDown, Sparkles } from 'lucide-react'
import Card from '../ui/Card'
import Spinner from '../ui/Spinner'
import { predictionsApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'
import { useInterval } from '../../hooks/useDebounced'
import { CHART } from '../charts/theme'
import { formatDistance, formatMoney } from '../../utils/format'

/** Weight presets (distance, free now, price, predicted availability); the API renormalises. */
export const PRESETS = {
  balanced: { label: 'Balanced', w: { w_distance: 0.4, w_free_now: 0.3, w_price: 0.15, w_predicted: 0.15 } },
  closest: { label: 'Closest', w: { w_distance: 0.7, w_free_now: 0.2, w_price: 0.05, w_predicted: 0.05 } },
  cheapest: { label: 'Cheapest', w: { w_distance: 0.15, w_free_now: 0.2, w_price: 0.5, w_predicted: 0.15 } },
  space: { label: 'Most space', w: { w_distance: 0.15, w_free_now: 0.4, w_price: 0.1, w_predicted: 0.35 } },
}

const COMPONENTS = {
  distance: 'Distance',
  free_now: 'Free spaces now',
  price: 'Price',
  predicted: 'Predicted availability',
}

/** One component of the score: its value (0-1), the weight used, and its share of the score. */
function ComponentRow({ name, c }) {
  const contribution = c.value == null ? null : c.value * c.weight
  return (
    <li className="grid grid-cols-[8.5rem_minmax(0,1fr)_3rem] items-center gap-3 text-xs">
      <span className="font-medium text-navy-800">{COMPONENTS[name]}</span>
      <span className="min-w-0">
        <span className="block text-navy-600">{c.detail}</span>
        {c.value != null && (
          <span className="mt-1 block h-1.5 rounded-full bg-navy-100" aria-hidden>
            <span className="block h-1.5 rounded-full" style={{ width: `${c.value * 100}%`, background: CHART.series1 }} />
          </span>
        )}
      </span>
      <span className="text-right tabular-nums text-navy-950" title="weight × value: this component's points in the score">
        {contribution == null ? '—' : `+${Math.round(contribution * 100)}`}
      </span>
    </li>
  )
}

/**
 * "Recommended for you": the API ranks the open car parks with a weighted,
 * explained score; each card shows why (component values, weights, points).
 */
export default function RecommendationsPanel({ position }) {
  const [preset, setPreset] = useState('balanced')
  const [open, setOpen] = useState(null)
  const rec = useAsync(
    () => predictionsApi.recommendations({ lat: position?.[0], lng: position?.[1], limit: 3, ...PRESETS[preset].w }),
    [position, preset],
  )
  const silent = useCallback(() => rec.reload({ silent: true }), [rec.reload]) // eslint-disable-line react-hooks/exhaustive-deps
  useInterval(silent, 30000)
  const items = rec.data?.items ?? []

  return (
    <Card className="mb-6" aria-labelledby="rec-title">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-navy-100 px-5 py-4">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 grid size-9 place-items-center rounded-lg bg-navy-50 text-navy-700"><Sparkles className="size-5" aria-hidden /></span>
          <div>
            <h2 id="rec-title" className="font-semibold text-navy-950">Recommended for you</h2>
            <p className="mt-0.5 text-sm text-navy-500">
              Ranked by distance, free spaces now, price and predicted availability{position ? '' : ' — use “Near me” to include distance'}.
            </p>
          </div>
        </div>
        <div className="flex rounded-lg bg-navy-100 p-0.5" role="group" aria-label="Priority">
          {Object.entries(PRESETS).map(([key, p]) => (
            <button key={key} onClick={() => setPreset(key)} aria-pressed={preset === key}
              className={`rounded-md px-2.5 py-1 text-xs font-semibold ${preset === key ? 'bg-white text-navy-950 shadow-sm' : 'text-navy-600'}`}>
              {p.label}
            </button>
          ))}
        </div>
      </div>
      <div className="px-5 py-4" aria-busy={rec.loading}>
        {rec.error ? (
          <p className="text-sm text-navy-500">Recommendations are unavailable right now.</p>
        ) : rec.loading && !rec.data ? (
          <div className="grid h-24 place-items-center"><Spinner /></div>
        ) : items.length === 0 ? (
          <p className="text-sm text-navy-500">No car park is open right now.</p>
        ) : (
          <ol className="grid gap-3 md:grid-cols-3">
            {items.map((i) => (
              <li key={i.location_id} className="rounded-xl border border-navy-100 p-3" data-testid="recommendation">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="text-xs font-semibold uppercase tracking-wider text-navy-500">#{i.rank}</p>
                    <Link to={`/parkings/${i.location_id}`} className="block truncate font-semibold text-navy-950 hover:text-brand">{i.name}</Link>
                    <p className="text-xs text-navy-500">
                      {i.free_spaces}/{i.total_spaces} free · {formatMoney(i.hourly_rate)}/h{i.distance_km != null ? ` · ${formatDistance(i.distance_km)}` : ''}
                    </p>
                  </div>
                  <p className="text-right">
                    <span className="block text-2xl font-bold tabular-nums text-navy-950">{Math.round(i.score * 100)}</span>
                    <span className="text-[11px] text-navy-500">score / 100</span>
                  </p>
                </div>
                <button onClick={() => setOpen(open === i.location_id ? null : i.location_id)} aria-expanded={open === i.location_id}
                  className="mt-2 flex items-center gap-1 text-xs font-semibold text-brand">
                  Why? <ChevronDown className={`size-3.5 transition ${open === i.location_id ? 'rotate-180' : ''}`} aria-hidden />
                </button>
                {open === i.location_id && (
                  <div className="mt-2">
                    <ul className="space-y-2">
                      {Object.entries(i.components).map(([name, c]) => <ComponentRow key={name} name={name} c={c} />)}
                    </ul>
                    {i.missing.length > 0 && (
                      <p className="mt-2 text-[11px] text-navy-500">
                        Not available: {i.missing.map((m) => COMPONENTS[m].toLowerCase()).join(', ')} — the other weights were scaled up to sum to 1.
                      </p>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ol>
        )}
      </div>
    </Card>
  )
}
