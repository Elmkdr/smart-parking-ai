import { describe, expect, it } from 'vitest'
import { dateToZoned, formatDuration, nextQuarterHour, tzOffsetMinutes, zonedToDate } from '../utils/datetime'
import { availabilityLevel, formatPercent, openingHours } from '../utils/format'
import { durationOptions, startOptions } from '../components/booking/WindowPicker'
import { defaultWindow } from '../pages/client/LocationDetailPage'
import { passwordProblem } from '../pages/public/AuthPages'

const dayLot = { is_24h: false, opening_time: '08:00:00', closing_time: '18:00:00' }
const lot24 = { is_24h: true, opening_time: null, closing_time: null }

describe('time zone helpers (Africa/Tunis, UTC+1, no DST)', () => {
  it('computes the offset', () => {
    expect(tzOffsetMinutes(new Date('2026-07-01T12:00:00Z'))).toBe(60)
    expect(tzOffsetMinutes(new Date('2026-01-01T12:00:00Z'))).toBe(60)
  })
  it('converts wall-clock time to UTC and back', () => {
    const d = zonedToDate('2026-12-17', '09:00')
    expect(d.toISOString()).toBe('2026-12-17T08:00:00.000Z')
    expect(dateToZoned(d)).toEqual({ date: '2026-12-17', time: '09:00' })
  })
  it('handles the date change around midnight', () => {
    // 23:30 UTC on the 16th is 00:30 local on the 17th
    expect(dateToZoned(new Date('2026-12-16T23:30:00Z'))).toEqual({ date: '2026-12-17', time: '00:30' })
    expect(zonedToDate('2026-12-17', '00:30').toISOString()).toBe('2026-12-16T23:30:00.000Z')
  })
  it('works for a zone with daylight saving time too', () => {
    // Paris: UTC+2 in July, UTC+1 in January
    expect(zonedToDate('2026-07-01', '10:00', 'Europe/Paris').toISOString()).toBe('2026-07-01T08:00:00.000Z')
    expect(zonedToDate('2026-01-15', '10:00', 'Europe/Paris').toISOString()).toBe('2026-01-15T09:00:00.000Z')
  })
  it('rounds up to the next quarter hour', () => {
    expect(nextQuarterHour(new Date('2026-12-17T08:07:00Z')).toISOString()).toBe('2026-12-17T08:15:00.000Z')
    expect(nextQuarterHour(new Date('2026-12-17T08:14:30Z')).toISOString()).toBe('2026-12-17T08:30:00.000Z')
  })
  it('formats durations', () => {
    expect(formatDuration(90 * 60000)).toBe('1 h 30 min')
    expect(formatDuration(26 * 3600000)).toBe('1 d 2 h')
    expect(formatDuration(-5)).toBe('0 min')
  })
})

describe('booking window rules (mirror of the API rules)', () => {
  const now = new Date('2026-12-17T09:05:00Z') // 10:05 local
  it('offers start times inside opening hours and not in the past', () => {
    const today = startOptions(dayLot, '2026-12-17', now)
    expect(today[0]).toBe('10:15')
    expect(today.at(-1)).toBe('17:45')
    const tomorrow = startOptions(dayLot, '2026-12-18', now)
    expect(tomorrow[0]).toBe('08:00')
    expect(startOptions(lot24, '2026-12-18', now)).toHaveLength(96)
  })
  it('limits durations so the booking ends by closing time', () => {
    expect(durationOptions(dayLot, '16:00')).toEqual([30, 60, 90, 120])
    expect(durationOptions(dayLot, '17:45')).toEqual([])
    expect(durationOptions(lot24, '23:00')).toContain(1440)
  })
  it('picks the next bookable window, skipping to the next day after closing', () => {
    expect(defaultWindow(dayLot, now)).toEqual({ date: '2026-12-17', time: '10:15', duration: 60 })
    const evening = new Date('2026-12-17T17:30:00Z') // 18:30 local, closed
    expect(defaultWindow(dayLot, evening)).toEqual({ date: '2026-12-18', time: '08:00', duration: 60 })
  })
})

describe('validation and formatting', () => {
  it('applies the API password policy', () => {
    expect(passwordProblem('short1')).toMatch(/8 characters/)
    expect(passwordProblem('onlyletters')).toMatch(/letter and one digit/)
    expect(passwordProblem('a1' + 'é'.repeat(40))).toMatch(/72 bytes/)
    expect(passwordProblem('Passw0rd')).toBeNull()
  })
  it('classifies availability levels', () => {
    expect(availabilityLevel({ total_spaces: 40, free_spaces: 0 })).toBe('full')
    expect(availabilityLevel({ total_spaces: 40, free_spaces: 4 })).toBe('low')
    expect(availabilityLevel({ total_spaces: 40, free_spaces: 20 })).toBe('good')
    expect(availabilityLevel({ total_spaces: 0, free_spaces: 0 })).toBe('full')
  })
  it('formats hours and percentages', () => {
    expect(openingHours(dayLot)).toBe('08:00 – 18:00')
    expect(openingHours(lot24)).toBe('Open 24/7')
    expect(formatPercent(0.6667)).toBe('67%')
  })
})
