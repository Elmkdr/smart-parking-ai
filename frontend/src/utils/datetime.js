/**
 * Date helpers. Opening hours and bookings are expressed in the parking's time
 * zone (Africa/Tunis, same as the backend APP_TIMEZONE), whatever the browser's
 * own time zone is. All values sent to the API are UTC ISO strings.
 */
export const APP_TZ = 'Africa/Tunis'

/** Offset in minutes between `tz` and UTC at instant `date` (e.g. +60 for UTC+1). */
export function tzOffsetMinutes(date, tz = APP_TZ) {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-US', {
      timeZone: tz,
      hourCycle: 'h23',
      year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', second: '2-digit',
    })
      .formatToParts(date)
      .map((p) => [p.type, p.value]),
  )
  const asUtc = Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute, parts.second)
  return Math.round((asUtc - date.getTime()) / 60000)
}

/** Wall-clock date "YYYY-MM-DD" + time "HH:MM" in `tz` -> Date (UTC instant). */
export function zonedToDate(dateStr, timeStr, tz = APP_TZ) {
  const [y, m, d] = dateStr.split('-').map(Number)
  const [hh, mm] = timeStr.split(':').map(Number)
  const guess = Date.UTC(y, m - 1, d, hh, mm)
  // two passes handle a DST change between the guess and the real instant
  let ts = guess - tzOffsetMinutes(new Date(guess), tz) * 60000
  ts = guess - tzOffsetMinutes(new Date(ts), tz) * 60000
  return new Date(ts)
}

/** Date -> { date: "YYYY-MM-DD", time: "HH:MM" } in `tz`. */
export function dateToZoned(date, tz = APP_TZ) {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-CA', {
      timeZone: tz, hourCycle: 'h23',
      year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
    })
      .formatToParts(date)
      .map((p) => [p.type, p.value]),
  )
  return { date: `${parts.year}-${parts.month}-${parts.day}`, time: `${parts.hour}:${parts.minute}` }
}

/** Next quarter hour from now, in the parking time zone. */
export function nextQuarterHour(now = new Date()) {
  const ms = 15 * 60000
  return new Date(Math.ceil((now.getTime() + 60000) / ms) * ms)
}

/** "HH:MM" options every `step` minutes. */
export function timeOptions(step = 15) {
  const out = []
  for (let m = 0; m < 24 * 60; m += step) {
    out.push(`${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`)
  }
  return out
}

const fmt = (opts) => new Intl.DateTimeFormat('en-GB', { timeZone: APP_TZ, ...opts })
export const formatDateTime = (iso) => fmt({ dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso))
export const formatDate = (iso) => fmt({ weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' }).format(new Date(iso))
export const formatTime = (iso) => fmt({ hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(new Date(iso))

/** "08:00:00" -> "08:00" */
export const shortTime = (t) => (t ? t.slice(0, 5) : '')

/** Human duration: 5400000 -> "1 h 30 min" */
export function formatDuration(ms) {
  if (ms <= 0) return '0 min'
  const totalMin = Math.round(ms / 60000)
  const d = Math.floor(totalMin / 1440)
  const h = Math.floor((totalMin % 1440) / 60)
  const m = totalMin % 60
  return [d && `${d} d`, h && `${h} h`, m && `${m} min`].filter(Boolean).join(' ') || '0 min'
}

/** "Thu 17 Dec" */
export const formatDayLabel = (iso) => fmt({ weekday: 'short', day: 'numeric', month: 'short' }).format(new Date(iso))
