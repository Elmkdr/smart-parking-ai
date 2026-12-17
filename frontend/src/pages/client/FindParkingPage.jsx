import { useCallback, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Crosshair, List, Map as MapIcon, ParkingSquare, Search } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Button from '../../components/ui/Button'
import { Input } from '../../components/ui/Field'
import { EmptyState, ErrorState } from '../../components/ui/States'
import ParkingMap from '../../components/parking/ParkingMap'
import LocationCard from '../../components/parking/LocationCard'
import RecommendationsPanel from '../../components/parking/RecommendationsPanel'
import { locationsApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'
import { useDebounced, useInterval } from '../../hooks/useDebounced'
import { useToast } from '../../context/ToastContext'

const REFRESH_MS = 30000

export default function FindParkingPage() {
  const toast = useToast()
  const [params, setParams] = useSearchParams()
  const [query, setQuery] = useState(params.get('q') ?? '')
  const [onlyAvailable, setOnlyAvailable] = useState(false)
  const [position, setPosition] = useState(null)
  const [locating, setLocating] = useState(false)
  const [selectedId, setSelectedId] = useState(null)
  const [mobileView, setMobileView] = useState('list')
  const q = useDebounced(query.trim(), 300)

  const { data, error, loading, reload } = useAsync(
    () =>
      locationsApi.list({
        q: q || undefined,
        only_available: onlyAvailable || undefined,
        lat: position?.[0],
        lng: position?.[1],
      }),
    [q, onlyAvailable, position],
  )
  const silentRefresh = useCallback(() => reload({ silent: true }), [reload])
  useInterval(silentRefresh, REFRESH_MS)

  const onQuery = (value) => {
    setQuery(value)
    setParams(value ? { q: value } : {}, { replace: true })
  }

  const locate = () => {
    if (!navigator.geolocation) return toast.error('Geolocation is not supported by this browser.')
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setPosition([pos.coords.latitude, pos.coords.longitude])
        setLocating(false)
        toast.info('Car parks are now sorted by distance from you.')
      },
      (err) => {
        setLocating(false)
        toast.error(err.code === 1 ? 'Location permission denied.' : 'Could not determine your location.')
      },
      { enableHighAccuracy: true, timeout: 10000 },
    )
  }

  const locations = data ?? []
  return (
    <>
      <PageHeader
        eyebrow="Find parking"
        title="Car parks near you"
        subtitle="Live availability, refreshed automatically every 30 seconds."
      />

      <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-end">
        <Input
          className="flex-1"
          aria-label="Search by name, address or city"
          placeholder="Search by name, address or city…"
          icon={Search}
          value={query}
          onChange={(e) => onQuery(e.target.value)}
          type="search"
        />
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" icon={Crosshair} onClick={locate} loading={locating}>
            {position ? 'Update my position' : 'Near me'}
          </Button>
          <label className="inline-flex h-10 cursor-pointer items-center gap-2 rounded-lg bg-white px-3 text-sm font-medium text-navy-800 ring-1 ring-inset ring-navy-200">
            <input type="checkbox" className="size-4 accent-brand" checked={onlyAvailable} onChange={(e) => setOnlyAvailable(e.target.checked)} />
            Available only
          </label>
        </div>
      </div>

      {!error && <RecommendationsPanel position={position} />}

      {/* mobile: switch between list and map */}
      <div className="mb-4 grid grid-cols-2 gap-1 rounded-lg bg-navy-100 p-1 lg:hidden" role="tablist">
        {[['list', List, 'List'], ['map', MapIcon, 'Map']].map(([key, Icon, label]) => (
          <button key={key} role="tab" aria-selected={mobileView === key} onClick={() => setMobileView(key)}
            className={`flex items-center justify-center gap-2 rounded-md py-2 text-sm font-semibold ${mobileView === key ? 'bg-white text-navy-950 shadow-sm' : 'text-navy-600'}`}>
            <Icon className="size-4" /> {label}
          </button>
        ))}
      </div>

      {error ? (
        <ErrorState error={error} onRetry={reload} title="Could not load car parks" />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
          <section className={`${mobileView === 'list' ? '' : 'hidden'} lg:block`} aria-label="Car park list" aria-busy={loading}>
            <p className="mb-3 text-sm text-navy-500">
              {loading ? 'Searching…' : `${locations.length} car park${locations.length === 1 ? '' : 's'} found`}
            </p>
            {loading && !data ? (
              <div className="space-y-3">{[0, 1, 2].map((i) => <div key={i} className="h-40 animate-pulse rounded-2xl bg-white" />)}</div>
            ) : locations.length === 0 ? (
              <EmptyState icon={ParkingSquare} title="No car park matches" description="Try another search or remove the “Available only” filter." />
            ) : (
              <div className="space-y-3 lg:max-h-[calc(100vh-17rem)] lg:overflow-y-auto lg:pr-1">
                {locations.map((l) => (
                  <LocationCard key={l.id} location={l} selected={l.id === selectedId} onHover={setSelectedId} />
                ))}
              </div>
            )}
          </section>
          <section className={`${mobileView === 'map' ? '' : 'hidden'} lg:block`} aria-label="Map">
            <div className="lg:sticky lg:top-24">
              <ParkingMap
                locations={locations}
                selectedId={selectedId}
                onSelect={setSelectedId}
                userPosition={position}
                className="h-[60vh] lg:h-[calc(100vh-14rem)]"
              />
            </div>
          </section>
        </div>
      )}
    </>
  )
}
