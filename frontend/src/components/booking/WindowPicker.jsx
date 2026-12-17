import { CalendarDays, Clock, Timer } from 'lucide-react'
import { Input, Select } from '../ui/Field'
import { dateToZoned, formatDuration, timeOptions } from '../../utils/datetime'
import { shortTime } from '../../utils/datetime'

export const DURATIONS = [30, 60, 90, 120, 180, 240, 360, 480, 720, 1440] // minutes

const toMinutes = (hhmm) => {
  const [h, m] = hhmm.split(':').map(Number)
  return h * 60 + m
}

/** Start options for a location on a date: within opening hours, not in the past. */
export function startOptions(location, date, now = new Date()) {
  const today = dateToZoned(now)
  const nowMin = today.date === date ? toMinutes(today.time) : -1
  return timeOptions(15).filter((t) => {
    const m = toMinutes(t)
    if (m <= nowMin) return false
    if (location.is_24h) return true
    return m >= toMinutes(shortTime(location.opening_time)) && m < toMinutes(shortTime(location.closing_time))
  })
}

/** Durations that end before closing time (all of them for a 24/7 location). */
export function durationOptions(location, startTime) {
  if (location.is_24h || !startTime) return DURATIONS
  const left = toMinutes(shortTime(location.closing_time)) - toMinutes(startTime)
  return DURATIONS.filter((d) => d <= left)
}

/** Date + start time + duration, in the parking's time zone. */
export default function WindowPicker({ location, value, onChange, maxDate }) {
  const today = dateToZoned(new Date()).date
  const starts = startOptions(location, value.date)
  const durations = durationOptions(location, value.time)
  const set = (patch) => onChange({ ...value, ...patch })

  return (
    <div className="grid gap-3 sm:grid-cols-3">
      <Input
        label={<span className="inline-flex items-center gap-1.5"><CalendarDays className="size-4" /> Date</span>}
        type="date"
        min={today}
        max={maxDate}
        value={value.date}
        onChange={(e) => e.target.value && set({ date: e.target.value })}
      />
      <Select
        label={<span className="inline-flex items-center gap-1.5"><Clock className="size-4" /> Arrival</span>}
        value={starts.includes(value.time) ? value.time : ''}
        onChange={(e) => set({ time: e.target.value })}
        hint={starts.length === 0 ? 'No time left on this day — choose another date.' : undefined}
      >
        {!starts.includes(value.time) && <option value="">Select…</option>}
        {starts.map((t) => (
          <option key={t} value={t}>{t}</option>
        ))}
      </Select>
      <Select
        label={<span className="inline-flex items-center gap-1.5"><Timer className="size-4" /> Duration</span>}
        value={durations.includes(value.duration) ? value.duration : ''}
        onChange={(e) => set({ duration: Number(e.target.value) })}
      >
        {!durations.includes(value.duration) && <option value="">Select…</option>}
        {durations.map((d) => (
          <option key={d} value={d}>{formatDuration(d * 60000)}</option>
        ))}
      </Select>
    </div>
  )
}
