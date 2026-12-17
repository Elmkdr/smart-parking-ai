import { useState } from 'react'
import { CalendarRange, Search, X } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import { Input, Select } from '../../components/ui/Field'
import { ConfirmDialog } from '../../components/ui/Modal'
import Pagination from '../../components/ui/Pagination'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { StatusBadge } from '../../components/reservations/ReservationCard'
import { adminApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'
import { useDebounced } from '../../hooks/useDebounced'
import { useToast } from '../../context/ToastContext'
import { formatDateTime, formatTime } from '../../utils/datetime'
import { formatMoney, RESERVATION_STATUS } from '../../utils/format'

/** Mirrors ALLOWED_TRANSITIONS in backend/app/services/reservations.py (the API re-checks). */
export const TRANSITIONS = {
  PENDING: ['CONFIRMED', 'CANCELLED'],
  CONFIRMED: ['ACTIVE', 'COMPLETED', 'CANCELLED'],
  ACTIVE: ['COMPLETED', 'CANCELLED'],
  COMPLETED: [],
  CANCELLED: [],
}
const LIMIT = 20
const NO_FILTERS = { status: '', location_id: '', q: '', date_from: '', date_to: '' }

export default function ReservationsAdminPage() {
  const toast = useToast()
  const [filters, setFilters] = useState(NO_FILTERS)
  const [offset, setOffset] = useState(0)
  const [pending, setPending] = useState(null) // { reservation, status }
  const [busy, setBusy] = useState(false)
  const q = useDebounced(filters.q.trim(), 350)
  const locations = useAsync(() => adminApi.locations(), [])

  const params = Object.fromEntries(
    Object.entries({ ...filters, q, limit: LIMIT, offset }).filter(([, v]) => v !== '' && v != null),
  )
  const key = JSON.stringify(params)
  const { data, error, loading, reload } = useAsync(() => adminApi.reservations(JSON.parse(key)), [key])

  const setFilter = (k) => (e) => {
    setFilters((f) => ({ ...f, [k]: e.target.value }))
    setOffset(0)
  }
  const hasFilters = Object.values(filters).some(Boolean)

  const apply = async () => {
    setBusy(true)
    try {
      await adminApi.setReservationStatus(pending.reservation.id, pending.status)
      toast.success(`Reservation #${pending.reservation.id} → ${RESERVATION_STATUS[pending.status].label}.`)
      setPending(null)
      reload({ silent: true })
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader eyebrow="Administration" title="Reservations" subtitle="Every booking, with search and status management." />
      <Card className="mb-4 p-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1.4fr_1fr_1fr_auto] lg:items-end">
          <Input label="Client" icon={Search} placeholder="Name or email" value={filters.q} onChange={setFilter('q')} />
          <Select label="Status" value={filters.status} onChange={setFilter('status')}>
            <option value="">All</option>
            {Object.entries(RESERVATION_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          </Select>
          <Select label="Location" value={filters.location_id} onChange={setFilter('location_id')}>
            <option value="">All locations</option>
            {(locations.data ?? []).map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </Select>
          <Input label="Starts from" type="date" value={filters.date_from} onChange={setFilter('date_from')} />
          <Input label="Starts until" type="date" value={filters.date_to} onChange={setFilter('date_to')} />
          <Button variant="ghost" icon={X} disabled={!hasFilters} onClick={() => { setFilters(NO_FILTERS); setOffset(0) }}>Clear</Button>
        </div>
      </Card>

      {error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[60rem] text-left text-sm">
              <thead className="bg-navy-50 text-xs uppercase tracking-wider text-navy-500">
                <tr>
                  <th scope="col" className="px-5 py-3 font-semibold">#</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Client</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Location · space</th>
                  <th scope="col" className="px-3 py-3 font-semibold">When</th>
                  <th scope="col" className="px-3 py-3 text-right font-semibold">Price</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Status</th>
                  <th scope="col" className="px-5 py-3 font-semibold">Change status</th>
                </tr>
              </thead>
              <tbody className={`divide-y divide-navy-100 ${loading ? 'opacity-60' : ''}`}>
                {(data?.items ?? []).map((r) => (
                  <tr key={r.id}>
                    <td className="px-5 py-2.5 tabular-nums text-navy-500">{r.id}</td>
                    <td className="px-3 py-2.5">
                      <p className="font-medium text-navy-950">{r.user_name}</p>
                      <p className="text-xs text-navy-500">{r.user_email}{r.vehicle_plate ? ` · ${r.vehicle_plate}` : ''}</p>
                    </td>
                    <td className="px-3 py-2.5">
                      <p className="text-navy-900">{r.location.name}</p>
                      <p className="text-xs text-navy-500">Space {r.space.code}</p>
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      {formatDateTime(r.start_time)} – {formatTime(r.end_time)}
                    </td>
                    <td className="px-3 py-2.5 text-right font-medium tabular-nums">{formatMoney(r.total_price)}</td>
                    <td className="px-3 py-2.5"><StatusBadge status={r.status} /></td>
                    <td className="px-5 py-2.5">
                      {TRANSITIONS[r.status].length ? (
                        <select
                          aria-label={`Change status of reservation ${r.id}`}
                          value=""
                          onChange={(e) => e.target.value && setPending({ reservation: r, status: e.target.value })}
                          className="rounded-md border-0 bg-white py-1 pl-2 pr-7 text-sm ring-1 ring-inset ring-navy-200 focus:ring-2 focus:ring-brand"
                        >
                          <option value="">Set to…</option>
                          {TRANSITIONS[r.status].map((s) => <option key={s} value={s}>{RESERVATION_STATUS[s].label}</option>)}
                        </select>
                      ) : (
                        <span className="text-xs text-navy-400">Final</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {loading && !data && <div className="h-48 animate-pulse bg-navy-50" />}
          {data && data.items.length === 0 && (
            <EmptyState icon={CalendarRange} title="No reservation found" description={hasFilters ? 'Try other filters.' : undefined} />
          )}
          {data && <div className="border-t border-navy-100 px-4"><Pagination total={data.total} limit={LIMIT} offset={offset} onChange={setOffset} /></div>}
        </Card>
      )}

      <ConfirmDialog
        open={!!pending}
        onClose={() => !busy && setPending(null)}
        onConfirm={apply}
        loading={busy}
        danger={pending?.status === 'CANCELLED'}
        title={pending ? `Set reservation #${pending.reservation.id} to “${RESERVATION_STATUS[pending.status].label}”?` : ''}
        confirmLabel="Apply"
        message={
          pending &&
          `${pending.reservation.user_name} · ${pending.reservation.location.name}, space ${pending.reservation.space.code} · ${formatDateTime(pending.reservation.start_time)}.` +
            (pending.status === 'CANCELLED' ? ' The space will be released.' : '') +
            ' Completed and cancelled reservations cannot be changed afterwards.'
        }
      />
    </>
  )
}
