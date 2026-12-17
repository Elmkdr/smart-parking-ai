import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Info, LineChart, MapPin, TriangleAlert } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card, { CardHeader } from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import { Input, Select } from '../../components/ui/Field'
import { ErrorState } from '../../components/ui/States'
import Spinner from '../../components/ui/Spinner'
import ChartCard, { DataTable } from '../../components/charts/ChartCard'
import ForecastChart, { ForecastTable, markSlotFor } from '../../components/charts/ForecastChart'
import { adminApi, predictionsApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'
import { dateToZoned } from '../../utils/datetime'
import { hhmm, modelLabel, seriesName } from '../../utils/forecast'

const pp = (v) => <span className="whitespace-nowrap">{v == null ? '—' : `${v.toFixed(1)} pp`}</span>
const weekday = (d) => new Intl.DateTimeFormat('en-GB', { weekday: 'long', timeZone: 'UTC' }).format(new Date(`${d}T12:00:00Z`))

/**
 * Occupancy prediction (admin): the deployed forecaster, its day profiles
 * (interactive chart + table) and how it was measured on held-out days.
 * Every number comes from the AI service (model card + evaluation file).
 */
export default function PredictionsPage() {
  const today = dateToZoned(new Date()).date
  const info = useAsync(() => predictionsApi.modelInfo(), [])
  const locations = useAsync(() => adminApi.locations(), [])
  const [series, setSeries] = useState('pklot-ufpr05')
  const [day, setDay] = useState(today)
  const forecast = useAsync(() => predictionsApi.seriesForecast(series, day), [series, day], { enabled: !!info.data && !!day })
  const now = dateToZoned(new Date())

  const points = useMemo(
    () => (forecast.data?.points ?? []).map((p) => ({ time: p.time, predicted_rate: p.rate })),
    [forecast.data],
  )
  const linked = (locations.data ?? []).filter((l) => l.camera_id && info.data?.series?.includes(l.camera_id))

  if (info.error) {
    return (
      <>
        <PageHeader eyebrow="Administration" title="Occupancy prediction" />
        <ErrorState error={info.error} onRetry={info.reload} title="The prediction model is not available" />
      </>
    )
  }
  const card = info.data
  const ev = card?.evaluation
  const deployed = ev?.deployed

  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="Occupancy prediction"
        subtitle="Predicted occupied share every 30 minutes, learned from real recorded car parks."
      />
      {!card ? (
        <div className="grid place-items-center py-16"><Spinner className="size-8" /></div>
      ) : (
        <div className="space-y-6">
          <ChartCard
            title={`Predicted occupancy — ${seriesName(series)}`}
            subtitle={forecast.data ? `${weekday(day)} ${day} · ${forecast.data.day_type} profile · model ${modelLabel(forecast.data.model).code} (${forecast.data.model_version})` : ' '}
            controls={
              <>
                <Select aria-label="Car park" value={series} onChange={(e) => setSeries(e.target.value)} className="w-72">
                  {card.series.map((s) => <option key={s} value={s}>{seriesName(s)}</option>)}
                </Select>
                <Input aria-label="Date" type="date" value={day} onChange={(e) => setDay(e.target.value)} className="w-40" />
              </>
            }
            table={points.length ? <ForecastTable points={points} /> : null}
            footer={
              <>
                {day === now.date && points.length > 0 && !markSlotFor(points, now.time) && `Now (${now.time}) is outside the predicted hours. `}
                Hours shown: {hhmm(card.valid_hours[series].first_slot_min)}–{hhmm(card.valid_hours[series].last_slot_min)}, the
                slots recorded on at least half of the days. The model predicts a typical {forecast.data?.day_type ?? 'day'} of
                the recorded period ({card.data_period[series].join(' → ')}), not live events.
              </>
            }
          >
            {forecast.error ? (
              <ErrorState error={forecast.error} onRetry={forecast.reload} />
            ) : forecast.loading && !forecast.data ? (
              <div className="grid h-64 place-items-center"><Spinner className="size-6" /></div>
            ) : (
              <ForecastChart points={points} markTime={day === now.date ? now.time : null} />
            )}
          </ChartCard>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <Card>
              <CardHeader icon={LineChart} title="How the model was chosen and tested"
                          subtitle={`Error in percentage points (pp) of occupancy, on ${ev?.test_slots ?? '…'} half-hour slots of later, held-out days`} />
              <div className="overflow-x-auto px-5 py-4">
                {ev ? (
                  <DataTable
                    caption="Validation and test error per candidate model"
                    columns={[
                      { key: 'model', label: 'Model', render: (r) => (
                        <span className="flex flex-col">
                          <span className="font-semibold text-navy-950">{modelLabel(r.key).code} {r.key === deployed && <Badge tone="green" className="ml-1">deployed</Badge>}</span>
                          <span className="text-xs text-navy-500">{modelLabel(r.key).description}</span>
                        </span>) },
                      { key: 'val', label: 'Validation MAE', align: 'right', render: (r) => pp(r.val) },
                      { key: 'test', label: 'Test MAE', align: 'right', render: (r) => pp(r.test.mae_pp) },
                      { key: 'served', label: 'Test MAE, served hours', align: 'right', render: (r) => pp(r.test.served_hours_mae_pp) },
                    ]}
                    rows={Object.entries(ev.test).map(([key, test]) => ({ key, test, val: ev.validation_mae_pp[key] }))}
                  />
                ) : <p className="text-sm text-navy-500">Evaluation file not found in the AI service.</p>}
                <p className="mt-3 text-xs text-navy-500">
                  Chosen by the lowest validation error ({ev?.selection ?? 'validation only'}), then tested once.
                  Differences below about 1 pp are not meaningful with 3–5 test days per car park.
                </p>
              </div>
            </Card>

            <Card>
              <CardHeader icon={MapPin} title="Error of the deployed model per car park" subtitle="Test days only" />
              <div className="overflow-x-auto px-5 py-4">
                {ev && (
                  <DataTable
                    caption="Test error per car park"
                    columns={[
                      { key: 'name', label: 'Car park', render: (r) => seriesName(r.s) },
                      { key: 'period', label: 'Recorded', render: (r) => <span className="whitespace-nowrap">{card.data_period[r.s].join(' → ')}</span> },
                      { key: 'days', label: 'Test days', align: 'right', render: (r) => ev.test_days[r.s].length },
                      { key: 'mae', label: 'Test MAE', align: 'right', render: (r) => pp(ev.test[deployed].by_series_mae_pp[r.s]) },
                    ]}
                    rows={card.series.map((s) => ({ s }))}
                  />
                )}
                <p className="mt-3 flex gap-2 text-xs text-navy-500">
                  <TriangleAlert className="size-4 shrink-0 text-amber-600" aria-hidden />
                  UFPR04 is hard for every model: much of its history falls in the end-of-year holidays (lot nearly empty
                  on weekdays), while its test days are normal weekdays. Day and time cannot express a calendar.
                </p>
              </div>
            </Card>
          </div>

          <Card>
            <CardHeader icon={Info} title="Where predictions appear in the app" />
            <div className="space-y-3 px-5 py-4 text-sm text-navy-700">
              <p>
                Only car parks with real recorded history get a prediction. An app location is linked to one through its
                camera (created from <Link to="/admin/ai" className="font-semibold text-brand hover:underline">AI detection</Link>).
                The demo car parks have no history, so they get no prediction rather than an invented one; the
                recommendations then use their live availability, distance and price only, and say so.
              </p>
              {linked.length ? (
                <ul className="flex flex-wrap gap-2">
                  {linked.map((l) => (
                    <li key={l.id}>
                      <Link to={`/parkings/${l.id}`} className="inline-flex items-center gap-1 rounded-lg bg-navy-50 px-3 py-1.5 font-medium text-navy-800 hover:bg-navy-100">
                        <MapPin className="size-3.5" aria-hidden /> {l.name} <span className="text-navy-500">· {seriesName(l.camera_id)}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-navy-500">No app location is linked to a recorded car park yet.</p>
              )}
            </div>
          </Card>
        </div>
      )}
    </>
  )
}
