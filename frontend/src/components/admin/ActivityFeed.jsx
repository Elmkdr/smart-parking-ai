import { CalendarPlus, CalendarX2, Inbox } from 'lucide-react'
import { EmptyState } from '../ui/States'
import { formatDateTime } from '../../utils/datetime'

/** Time since an instant, e.g. "5 min ago". */
export function timeAgo(iso, now = Date.now()) {
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000))
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return `${Math.floor(s / 86400)} d ago`
}

export default function ActivityFeed({ events, compact }) {
  if (!events.length) return <EmptyState icon={Inbox} title="No activity yet" description="Bookings and cancellations appear here as they happen." />
  return (
    <ol className="divide-y divide-navy-50">
      {events.map((e) => {
        const cancelled = e.event === 'cancelled'
        const Icon = cancelled ? CalendarX2 : CalendarPlus
        return (
          <li key={`${e.reservation_id}-${e.event}`} className={`flex gap-3 ${compact ? 'py-2.5' : 'py-3'}`}>
            <span className={`mt-0.5 grid size-8 shrink-0 place-items-center rounded-full ${cancelled ? 'bg-red-50 text-occupied' : 'bg-blue-50 text-reserved'}`}>
              <Icon className="size-4" aria-hidden />
            </span>
            <div className="min-w-0 flex-1 text-sm">
              <p className="text-navy-800">
                <b className="font-semibold text-navy-950">{e.user_name}</b> {cancelled ? 'cancelled' : 'booked'} space{' '}
                <b className="font-semibold text-navy-950">{e.space_code}</b> at {e.location_name}
              </p>
              <p className="text-xs text-navy-500" title={formatDateTime(e.at)}>
                {timeAgo(e.at)} · booking #{e.reservation_id}
              </p>
            </div>
          </li>
        )
      })}
    </ol>
  )
}
