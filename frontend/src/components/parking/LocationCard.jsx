import { Link } from 'react-router-dom'
import { Clock, MapPin, Navigation } from 'lucide-react'
import Badge from '../ui/Badge'
import AvailabilityBar from './AvailabilityBar'
import { availabilityLevel, formatDistance, formatMoney, openingHours } from '../../utils/format'

export default function LocationCard({ location, selected, onHover }) {
  const { availability: a } = location
  const level = availabilityLevel(a)
  return (
    <Link
      to={`/parkings/${location.id}`}
      onMouseEnter={() => onHover?.(location.id)}
      onFocus={() => onHover?.(location.id)}
      className={`block rounded-2xl border bg-white p-4 shadow-card transition hover:-translate-y-0.5 hover:border-navy-300 ${
        selected ? 'border-brand ring-2 ring-brand/20' : 'border-navy-100'
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="truncate font-semibold text-navy-950">{location.name}</h3>
          <p className="mt-0.5 flex items-center gap-1 truncate text-sm text-navy-500">
            <MapPin className="size-3.5 shrink-0" aria-hidden /> {location.address}, {location.city}
          </p>
        </div>
        <div className="text-right">
          <p className="text-lg font-bold text-navy-950">{formatMoney(location.hourly_rate)}</p>
          <p className="text-xs text-navy-500">per hour</p>
        </div>
      </div>

      <div className="mt-4 flex items-end justify-between gap-3">
        <p className="text-sm">
          <span className={`text-2xl font-bold ${level === 'full' ? 'text-occupied' : level === 'low' ? 'text-amber-700' : 'text-free'}`}>
            {a.free_spaces}
          </span>
          <span className="text-navy-500"> / {a.total_spaces} spaces free</span>
        </p>
        {location.distance_km != null && (
          <span className="flex items-center gap-1 text-sm text-navy-600">
            <Navigation className="size-3.5" aria-hidden /> {formatDistance(location.distance_km)}
          </span>
        )}
      </div>
      <div className="mt-2">
        <AvailabilityBar availability={a} />
      </div>
      <div className="mt-3 flex items-center gap-2 text-xs">
        <Badge tone={location.is_open_now ? 'green' : 'slate'} icon={Clock}>
          {location.is_open_now ? 'Open' : 'Closed'} · {openingHours(location)}
        </Badge>
      </div>
    </Link>
  )
}
