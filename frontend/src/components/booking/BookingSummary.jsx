import { Link } from 'react-router-dom'
import { Car, CheckCircle2, Plus, Receipt } from 'lucide-react'
import Button from '../ui/Button'
import Card, { CardHeader } from '../ui/Card'
import { Select } from '../ui/Field'
import { InlineError } from '../ui/States'
import { formatDate, formatTime } from '../../utils/datetime'
import { formatMoney, SPACE_TYPE_LABELS } from '../../utils/format'

/** Right-hand booking panel: chosen space, vehicle, price, confirm. */
export default function BookingSummary({
  space,
  start,
  end,
  quote,
  quoteLoading,
  vehicles,
  vehicleId,
  onVehicleChange,
  onConfirm,
  submitting,
  error,
  isAuthenticated,
  returnTo,
}) {
  const ready = space && start && end
  return (
    <Card>
      <CardHeader title="Your booking" icon={Receipt} subtitle="Pay on site — cancellation is free before arrival" />
      <div className="space-y-4 px-5 py-4">
        <dl className="space-y-2 text-sm">
          <Row label="Space" value={space ? `${space.code} · ${SPACE_TYPE_LABELS[space.space_type]}` : 'Choose a free space on the plan'} muted={!space} />
          <Row label="Date" value={start ? formatDate(start.toISOString()) : '—'} />
          <Row label="Time" value={start && end ? `${formatTime(start.toISOString())} → ${formatTime(end.toISOString())}` : '—'} />
          <Row
            label="Billed"
            value={quote ? `${quote.billed_hours} h × ${formatMoney(quote.hourly_rate)}` : quoteLoading ? '…' : '—'}
          />
        </dl>

        {isAuthenticated && (
          <div>
            <Select label="Vehicle (optional)" value={vehicleId ?? ''} onChange={(e) => onVehicleChange(e.target.value ? Number(e.target.value) : null)}>
              <option value="">No vehicle specified</option>
              {vehicles.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.plate_number}{v.brand ? ` · ${v.brand} ${v.model ?? ''}` : ''}
                </option>
              ))}
            </Select>
            <Link to="/profile#vehicles" className="mt-1.5 inline-flex items-center gap-1 text-xs font-medium text-brand hover:underline">
              <Plus className="size-3" /> Add a vehicle
            </Link>
          </div>
        )}

        <div className="flex items-end justify-between border-t border-navy-100 pt-4">
          <span className="text-sm text-navy-600">Total</span>
          <span className="text-2xl font-bold text-navy-950">{quote ? formatMoney(quote.total_price) : '—'}</span>
        </div>

        <InlineError>{error}</InlineError>

        {isAuthenticated ? (
          <Button className="w-full" size="lg" icon={CheckCircle2} disabled={!ready} loading={submitting} onClick={onConfirm}>
            Confirm reservation
          </Button>
        ) : (
          <Button className="w-full" size="lg" icon={Car} to="/login" state={{ from: { pathname: returnTo } }}>
            Log in to book
          </Button>
        )}
      </div>
    </Card>
  )
}

function Row({ label, value, muted }) {
  return (
    <div className="flex justify-between gap-4">
      <dt className="text-navy-500">{label}</dt>
      <dd className={`text-right font-medium ${muted ? 'text-navy-400' : 'text-navy-900'}`}>{value}</dd>
    </div>
  )
}
