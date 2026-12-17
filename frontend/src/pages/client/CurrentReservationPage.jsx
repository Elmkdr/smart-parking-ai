import { useCallback, useEffect, useState } from 'react'
import { CalendarClock, Car, Clock, ExternalLink, History, Map, MapPin, Wallet, XCircle } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import { PageLoader } from '../../components/ui/Spinner'
import { EmptyState, ErrorState } from '../../components/ui/States'
import ParkingMap from '../../components/parking/ParkingMap'
import { canCancel, StatusBadge } from '../../components/reservations/ReservationCard'
import { reservationsApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'
import { useInterval } from '../../hooks/useDebounced'
import { formatDate, formatDuration, formatTime } from '../../utils/datetime'
import { formatMoney, SPACE_TYPE_LABELS } from '../../utils/format'
import { useCancelReservation } from './useCancelReservation'

/** Re-render every second for the countdown. */
function useNow() {
  const [now, setNow] = useState(Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(id)
  }, [])
  return now
}

function Countdown({ reservation }) {
  const now = useNow()
  const start = new Date(reservation.start_time).getTime()
  const end = new Date(reservation.end_time).getTime()
  const started = now >= start
  const progress = started ? Math.min(100, ((now - start) / (end - start)) * 100) : 0
  const remaining = started ? end - now : start - now
  return (
    <div>
      <p className="text-sm font-medium text-navy-300">{started ? 'Time remaining' : 'Starts in'}</p>
      <p className="mt-1 text-4xl font-bold tabular-nums tracking-tight sm:text-5xl">
        {formatDuration(Math.max(0, remaining))}
      </p>
      {started && (
        <div className="mt-5">
          <div className="h-2 overflow-hidden rounded-full bg-white/15" role="progressbar" aria-valuenow={Math.round(progress)} aria-valuemin={0} aria-valuemax={100} aria-label="Elapsed time">
            <div className="h-full rounded-full bg-accent transition-[width] duration-1000" style={{ width: `${progress}%` }} />
          </div>
          <div className="mt-1.5 flex justify-between text-xs text-navy-300">
            <span>{formatTime(reservation.start_time)}</span>
            <span>{formatTime(reservation.end_time)}</span>
          </div>
        </div>
      )}
    </div>
  )
}

export default function CurrentReservationPage() {
  const { data: r, error, loading, reload } = useAsync(() => reservationsApi.current(), [])
  const silent = useCallback(() => reload({ silent: true }), [reload])
  useInterval(silent, 30000) // the status moves CONFIRMED -> ACTIVE -> COMPLETED with time
  const { askCancel, dialog } = useCancelReservation(() => reload())

  if (loading && r === undefined) return <PageLoader />
  if (error) return <ErrorState error={error} onRetry={reload} />

  return (
    <>
      <PageHeader eyebrow="My booking" title="Current reservation" subtitle="Your booking in progress, or the next one coming up." />
      {!r ? (
        <EmptyState
          icon={CalendarClock}
          title="No current or upcoming booking"
          description="When you book a space, you can follow it here in real time."
          action={
            <div className="flex gap-2">
              <Button to="/parkings" icon={Map}>Find parking</Button>
              <Button variant="secondary" to="/reservations" icon={History}>History</Button>
            </div>
          }
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <div className="space-y-6">
            <div className="relative overflow-hidden rounded-2xl bg-navy-950 p-6 text-white shadow-card sm:p-8">
              <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(56,189,248,0.2),transparent_60%)]" />
              <div className="relative">
                <div className="flex items-center justify-between">
                  <StatusBadge status={r.status} />
                  <span className="text-xs text-navy-300">Booking #{r.id}</span>
                </div>
                <div className="mt-6 flex items-end justify-between gap-6">
                  <Countdown reservation={r} />
                  <div className="text-right">
                    <p className="text-sm text-navy-300">Space</p>
                    <p className="text-5xl font-bold">{r.space.code}</p>
                  </div>
                </div>
              </div>
            </div>

            <Card className="p-5">
              <dl className="grid gap-4 text-sm sm:grid-cols-2">
                <Item icon={MapPin} label="Car park" value={`${r.location.name}`} sub={`${r.location.address}, ${r.location.city}`} />
                <Item icon={Clock} label="Period" value={`${formatTime(r.start_time)} – ${formatTime(r.end_time)}`} sub={formatDate(r.start_time)} />
                <Item icon={Car} label="Vehicle" value={r.vehicle_plate ?? 'Not specified'} sub={`${SPACE_TYPE_LABELS[r.space.space_type]} space${r.space.level ? `, level ${r.space.level}` : ''}`} />
                <Item icon={Wallet} label="Price" value={formatMoney(r.total_price)} sub="Pay on site" />
              </dl>
              <div className="mt-5 flex flex-wrap gap-2 border-t border-navy-100 pt-4">
                <Button
                  variant="dark"
                  icon={ExternalLink}
                  href={`https://www.openstreetmap.org/directions?to=${r.location.latitude}%2C${r.location.longitude}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  Directions
                </Button>
                <Button variant="secondary" to={`/parkings/${r.location.id}`}>View car park</Button>
                {canCancel(r) && (
                  <Button variant="danger-ghost" icon={XCircle} onClick={() => askCancel(r)}>Cancel booking</Button>
                )}
              </div>
              {r.status === 'ACTIVE' && (
                <p className="mt-3 text-xs text-navy-500">A booking that has started can no longer be cancelled online. Contact the operator if needed.</p>
              )}
            </Card>
          </div>
          <ParkingMap
            locations={[r.location]}
            labelFor={() => r.space.code}
            colorFor={() => '#1d4ed8'}
            popups={false}
            className="h-80 lg:h-full lg:min-h-[28rem]"
          />
        </div>
      )}
      {dialog}
    </>
  )
}

function Item({ icon: Icon, label, value, sub }) {
  return (
    <div className="flex gap-3">
      <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-navy-50 text-navy-600"><Icon className="size-4" /></span>
      <div>
        <dt className="text-xs uppercase tracking-wider text-navy-500">{label}</dt>
        <dd className="font-semibold text-navy-950">{value}</dd>
        {sub && <dd className="text-navy-500">{sub}</dd>}
      </div>
    </div>
  )
}
