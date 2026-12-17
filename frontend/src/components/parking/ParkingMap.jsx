import { useCallback, useEffect, useMemo, useRef } from 'react'
import { CircleMarker, MapContainer, Marker, Popup, TileLayer, useMap } from 'react-leaflet'
import L from 'leaflet'
import { Link } from 'react-router-dom'
import { availabilityLevel, formatMoney, openingHours } from '../../utils/format'

export const DEFAULT_CENTER = [35.7675, 10.8205] // Monastir
const LEVEL_COLOR = { good: '#008a17', low: '#b45309', full: '#ec4647' }

/** Default pin: number of free spaces, coloured by availability. */
const freeSpacesLabel = (loc) => loc.availability.free_spaces
const availabilityColor = (loc) => LEVEL_COLOR[loc.is_open_now ? availabilityLevel(loc.availability) : 'full']

function pinIcon(label, color, selected) {
  const ring = selected ? 'box-shadow:0 0 0 4px rgba(29,78,216,.35);' : ''
  return L.divIcon({
    className: '',
    iconSize: [0, 0], // the HTML sizes itself; anchor computed in CSS below
    iconAnchor: [0, 0],
    popupAnchor: [0, -42],
    html: `<div style="position:absolute;left:0;top:0;transform:translate(-50%,-100%);display:flex;flex-direction:column;align-items:center">
      <div style="min-width:40px;height:32px;padding:0 8px;white-space:nowrap;border-radius:10px;background:${color};color:#fff;font:700 13px Inter Variable,sans-serif;display:grid;place-items:center;border:2px solid #fff;${ring}box-shadow:0 2px 6px rgba(7,19,53,.35)">${label}</div>
      <div style="width:0;height:0;border-left:7px solid transparent;border-right:7px solid transparent;border-top:10px solid ${color};margin-top:-1px"></div>
    </div>`,
  })
}

/**
 * Fit the view to all markers when they change, and keep Leaflet in step with
 * its container size. A map created inside a hidden container (mobile "Map"
 * tab) has a 0x0 size: fitting is postponed until it becomes visible.
 */
function FitBounds({ points }) {
  const map = useMap()
  const key = points.map((p) => p.join(',')).join('|')
  const pending = useRef(true)

  const fit = useCallback(() => {
    const { x, y } = map.getSize()
    if (!x || !y) return // still hidden: try again on the next resize
    if (points.length === 1) map.setView(points[0], 15)
    else if (points.length > 1) map.fitBounds(points, { padding: [40, 40], maxZoom: 16 })
    pending.current = false
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, map])

  useEffect(() => {
    pending.current = true
    fit()
  }, [fit])

  useEffect(() => {
    const observer = new ResizeObserver(() => {
      map.invalidateSize()
      if (pending.current) fit()
    })
    observer.observe(map.getContainer())
    return () => observer.disconnect()
  }, [map, fit])
  return null
}

function FlyTo({ target }) {
  const map = useMap()
  useEffect(() => {
    if (target) map.flyTo(target, Math.max(map.getZoom(), 15), { duration: 0.6 })
  }, [target, map])
  return null
}

export default function ParkingMap({
  locations,
  selectedId,
  onSelect,
  userPosition,
  className = 'h-[420px]',
  interactive = true,
  labelFor = freeSpacesLabel,
  colorFor = availabilityColor,
  popups = true,
}) {
  const points = useMemo(() => locations.map((l) => [l.latitude, l.longitude]), [locations])
  const selected = locations.find((l) => l.id === selectedId)
  return (
    <div className={`overflow-hidden rounded-2xl border border-navy-100 shadow-card ${className}`}>
      <MapContainer center={points[0] || DEFAULT_CENTER} zoom={14} scrollWheelZoom={interactive} className="size-full" aria-label="Map of parking locations">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <FitBounds points={userPosition ? [...points, userPosition] : points} />
        <FlyTo target={selected ? [selected.latitude, selected.longitude] : null} />
        {userPosition && (
          <CircleMarker center={userPosition} radius={8} pathOptions={{ color: '#fff', weight: 3, fillColor: '#1d4ed8', fillOpacity: 1 }}>
            <Popup>You are here</Popup>
          </CircleMarker>
        )}
        {locations.map((loc) => (
          <Marker
            key={loc.id}
            position={[loc.latitude, loc.longitude]}
            icon={pinIcon(String(labelFor(loc)), colorFor(loc), loc.id === selectedId)}
            eventHandlers={{ click: () => onSelect?.(loc.id) }}
            title={loc.name}
          >
            {popups && <Popup>
              <p className="font-semibold text-navy-950">{loc.name}</p>
              <p className="text-xs text-navy-500">{loc.address}</p>
              <p className="mt-1 text-xs">
                <b>{loc.availability.free_spaces}</b> free / {loc.availability.total_spaces} · {formatMoney(loc.hourly_rate)}/h · {openingHours(loc)}
              </p>
              <Link to={`/parkings/${loc.id}`} className="mt-2 inline-block text-xs font-semibold text-brand">
                View & book →
              </Link>
            </Popup>}
          </Marker>
        ))}
      </MapContainer>
    </div>
  )
}
