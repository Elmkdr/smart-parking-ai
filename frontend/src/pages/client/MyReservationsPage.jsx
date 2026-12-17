import { useState } from 'react'
import { CalendarX2, Map } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Button from '../../components/ui/Button'
import Pagination from '../../components/ui/Pagination'
import { EmptyState, ErrorState } from '../../components/ui/States'
import ReservationCard from '../../components/reservations/ReservationCard'
import { reservationsApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'
import { useCancelReservation } from './useCancelReservation'

const FILTERS = [
  { value: '', label: 'All' },
  { value: 'CONFIRMED', label: 'Upcoming' },
  { value: 'ACTIVE', label: 'In progress' },
  { value: 'COMPLETED', label: 'Completed' },
  { value: 'CANCELLED', label: 'Cancelled' },
]
const LIMIT = 10

export default function MyReservationsPage() {
  const [status, setStatus] = useState('')
  const [offset, setOffset] = useState(0)
  const { data, error, loading, reload } = useAsync(
    () => reservationsApi.mine({ status: status || undefined, limit: LIMIT, offset }),
    [status, offset],
  )
  const { askCancel, dialog } = useCancelReservation(() => reload({ silent: true }))

  return (
    <>
      <PageHeader
        eyebrow="My reservations"
        title="Booking history"
        subtitle="All your past, current and upcoming reservations."
        actions={<Button to="/parkings" icon={Map}>New booking</Button>}
      />
      <div className="mb-5 flex gap-1 overflow-x-auto rounded-lg bg-navy-100 p-1" role="tablist" aria-label="Filter by status">
        {FILTERS.map((f) => (
          <button
            key={f.value}
            role="tab"
            aria-selected={status === f.value}
            onClick={() => {
              setStatus(f.value)
              setOffset(0)
            }}
            className={`whitespace-nowrap rounded-md px-4 py-2 text-sm font-semibold transition ${
              status === f.value ? 'bg-white text-navy-950 shadow-sm' : 'text-navy-600 hover:text-navy-900'
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

      {error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : loading && !data ? (
        <div className="space-y-3">{[0, 1, 2].map((i) => <div key={i} className="h-28 animate-pulse rounded-2xl bg-white" />)}</div>
      ) : data.items.length === 0 ? (
        <EmptyState
          icon={CalendarX2}
          title={status ? 'No reservation with this status' : 'No reservation yet'}
          description="Find a car park and book your first space in a few clicks."
          action={<Button to="/parkings" icon={Map}>Find parking</Button>}
        />
      ) : (
        <div className={`space-y-3 ${loading ? 'opacity-60' : ''}`} aria-busy={loading}>
          {data.items.map((r) => (
            <ReservationCard key={r.id} reservation={r} onCancel={askCancel} />
          ))}
          <Pagination total={data.total} limit={LIMIT} offset={offset} onChange={setOffset} />
        </div>
      )}
      {dialog}
    </>
  )
}
