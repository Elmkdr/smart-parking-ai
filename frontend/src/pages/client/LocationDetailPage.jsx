import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Clock, ExternalLink, MapPin, ParkingSquare, Wallet } from 'lucide-react'
import Badge from '../../components/ui/Badge'
import Card, { CardHeader } from '../../components/ui/Card'
import { PageLoader } from '../../components/ui/Spinner'
import { EmptyState, ErrorState } from '../../components/ui/States'
import AvailabilityBar from '../../components/parking/AvailabilityBar'
import ParkingMap from '../../components/parking/ParkingMap'
import SpaceGrid from '../../components/parking/SpaceGrid'
import ForecastCard from '../../components/parking/ForecastCard'
import WindowPicker, { durationOptions, startOptions } from '../../components/booking/WindowPicker'
import BookingSummary from '../../components/booking/BookingSummary'
import { locationsApi, reservationsApi, vehiclesApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'
import { useInterval } from '../../hooks/useDebounced'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { dateToZoned, zonedToDate } from '../../utils/datetime'
import { formatMoney, openingHours, SPACE_TYPE_LABELS } from '../../utils/format'

const MAX_ADVANCE_DAYS = 30 // same rule as the API

/** First bookable window: next free quarter hour today, else the next opening day. */
export function defaultWindow(location, now = new Date()) {
  for (let day = 0; day < 7; day++) {
    const date = dateToZoned(new Date(now.getTime() + day * 86400000)).date
    const starts = startOptions(location, date, now)
    if (starts.length) {
      const time = starts[0]
      const durations = durationOptions(location, time)
      return { date, time, duration: durations.includes(60) ? 60 : durations[0] ?? 60 }
    }
  }
  return { date: dateToZoned(now).date, time: '', duration: 60 }
}

export default function LocationDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const { isAuthenticated } = useAuth()
  const [win, setWin] = useState(null)
  const [typeFilter, setTypeFilter] = useState('ALL')
  const [space, setSpace] = useState(null)
  const [vehicleId, setVehicleId] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [bookingError, setBookingError] = useState(null)

  const loc = useAsync(() => locationsApi.get(id), [id])
  const location = loc.data
  useEffect(() => {
    if (location && !win) setWin(defaultWindow(location))
  }, [location, win])

  // Selected window as UTC instants
  const { start, end } = useMemo(() => {
    if (!win?.time || !win?.duration) return {}
    const s = zonedToDate(win.date, win.time)
    return { start: s, end: new Date(s.getTime() + win.duration * 60000) }
  }, [win])
  const startIso = start?.toISOString()
  const endIso = end?.toISOString()

  const spaces = useAsync(() => locationsApi.spaces(id, { start: startIso, end: endIso }), [id, startIso, endIso], {
    enabled: !!startIso,
  })
  const quote = useAsync(() => locationsApi.quote(id, startIso, endIso), [id, startIso, endIso], { enabled: !!startIso })
  const vehicles = useAsync(() => vehiclesApi.list(), [isAuthenticated], { enabled: isAuthenticated })

  // live refresh of availability
  const refresh = useCallback(() => {
    loc.reload({ silent: true })
    if (startIso) spaces.reload({ silent: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loc.reload, spaces.reload, startIso])
  useInterval(refresh, 30000)

  // drop the selection when the space is no longer available for the window
  useEffect(() => {
    if (space && spaces.data && !spaces.data.find((s) => s.id === space.id)?.is_available) setSpace(null)
  }, [spaces.data, space])
  useEffect(() => setBookingError(null), [startIso, endIso, space])

  const confirm = async () => {
    setSubmitting(true)
    setBookingError(null)
    try {
      const r = await reservationsApi.create({ space_id: space.id, vehicle_id: vehicleId, start_time: startIso, end_time: endIso })
      toast.success(`Space ${r.space.code} booked — ${formatMoney(r.total_price)}`)
      navigate('/reservations/current')
    } catch (err) {
      setBookingError(err.message)
      if (err.status === 409) spaces.reload({ silent: true }) // someone was faster: show the new state
    } finally {
      setSubmitting(false)
    }
  }

  if (loc.loading && !location) return <PageLoader />
  if (loc.error) {
    return loc.error.status === 404 ? (
      <EmptyState icon={ParkingSquare} title="Car park not found" description="It may have been removed." action={<Link to="/parkings" className="font-semibold text-brand">Back to the list</Link>} />
    ) : (
      <ErrorState error={loc.error} onRetry={loc.reload} />
    )
  }

  const types = ['ALL', ...new Set((spaces.data ?? []).map((s) => s.space_type))]
  const shown = (spaces.data ?? []).filter((s) => typeFilter === 'ALL' || s.space_type === typeFilter)
  const freeForWindow = (spaces.data ?? []).filter((s) => s.is_available).length
  const maxDate = dateToZoned(new Date(Date.now() + MAX_ADVANCE_DAYS * 86400000)).date
  const directions = `https://www.openstreetmap.org/directions?to=${location.latitude}%2C${location.longitude}`

  return (
    <>
      <Link to="/parkings" className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-navy-600 hover:text-navy-950">
        <ArrowLeft className="size-4" /> All car parks
      </Link>

      <div className="mb-6 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-navy-950 sm:text-3xl">{location.name}</h1>
            <Badge tone={location.is_open_now ? 'green' : 'slate'}>{location.is_open_now ? 'Open now' : 'Closed now'}</Badge>
          </div>
          <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm text-navy-600">
            <span className="inline-flex items-center gap-1.5"><MapPin className="size-4" /> {location.address}, {location.city}</span>
            <span className="inline-flex items-center gap-1.5"><Clock className="size-4" /> {openingHours(location)}</span>
            <span className="inline-flex items-center gap-1.5"><Wallet className="size-4" /> {formatMoney(location.hourly_rate)} / hour</span>
            <a href={directions} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 font-medium text-brand hover:underline">
              Directions <ExternalLink className="size-3.5" />
            </a>
          </div>
        </div>
        <div className="w-full max-w-sm">
          <p className="mb-1.5 text-sm text-navy-600">
            Right now: <b className="text-navy-950">{location.availability.free_spaces}</b> of {location.availability.total_spaces} spaces free
          </p>
          <AvailabilityBar availability={location.availability} showLegend />
        </div>
      </div>

      {location.description && <p className="mb-6 max-w-3xl text-sm text-navy-600">{location.description}</p>}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="space-y-6">
          <Card>
            <CardHeader title="1. When?" subtitle="Times are local (Africa/Tunis). You are billed per started hour." />
            <div className="px-5 py-4">{win && <WindowPicker location={location} value={win} onChange={setWin} maxDate={maxDate} />}</div>
          </Card>

          <Card>
            <CardHeader
              title="2. Choose your space"
              subtitle={spaces.data ? `${freeForWindow} space${freeForWindow === 1 ? '' : 's'} available for this period` : 'Select a time first'}
            />
            <div className="px-5 py-4">
              {types.length > 2 && (
                <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Filter by space type">
                  {types.map((t) => (
                    <button key={t} onClick={() => setTypeFilter(t)} aria-pressed={typeFilter === t}
                      className={`rounded-full px-3 py-1 text-xs font-semibold ring-1 ring-inset ${typeFilter === t ? 'bg-navy-900 text-white ring-navy-900' : 'bg-white text-navy-700 ring-navy-200 hover:bg-navy-50'}`}>
                      {t === 'ALL' ? 'All' : SPACE_TYPE_LABELS[t]}
                    </button>
                  ))}
                </div>
              )}
              {spaces.error ? (
                <ErrorState error={spaces.error} onRetry={spaces.reload} />
              ) : spaces.loading && !spaces.data ? (
                <div className="grid grid-cols-[repeat(auto-fill,minmax(4.25rem,1fr))] gap-2">
                  {Array.from({ length: 18 }, (_, i) => <div key={i} className="h-14 animate-pulse rounded-lg bg-navy-50" />)}
                </div>
              ) : !startIso ? (
                <p className="text-sm text-navy-500">Choose an arrival time to see which spaces are available.</p>
              ) : (
                // inert while the availability of the new window loads: a click on stale data would be lost
                <div aria-busy={spaces.loading} inert={spaces.loading} className={spaces.loading ? 'opacity-60 transition-opacity' : ''}>
                  <SpaceGrid spaces={shown} selectedId={space?.id} onSelect={setSpace} />
                </div>
              )}
            </div>
          </Card>

          {win?.date && <ForecastCard locationId={location.id} date={win.date} arrival={win.time} />}

          <ParkingMap locations={[location]} selectedId={location.id} className="h-72" interactive={false} />
        </div>

        <aside className="lg:sticky lg:top-24 lg:self-start">
          <BookingSummary
            space={space}
            start={start}
            end={end}
            quote={quote.data}
            quoteLoading={quote.loading}
            vehicles={vehicles.data ?? []}
            vehicleId={vehicleId}
            onVehicleChange={setVehicleId}
            onConfirm={confirm}
            submitting={submitting}
            error={bookingError}
            isAuthenticated={isAuthenticated}
            returnTo={`/parkings/${id}`}
          />
        </aside>
      </div>
    </>
  )
}
