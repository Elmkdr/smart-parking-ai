import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { validateLocation } from '../components/admin/LocationFormDialog'
import { TRANSITIONS } from '../pages/admin/ReservationsAdminPage'
import { liveState } from '../pages/admin/LiveMonitorPage'
import ChartCard, { DataTable } from '../components/charts/ChartCard'
import StatTile from '../components/charts/StatTile'
import { timeAgo } from '../components/admin/ActivityFeed'

const valid = {
  name: 'Parking Test', address: '1 Rue Test', city: 'Monastir', latitude: '35.77', longitude: '10.82',
  hourly_rate: '1.50', is_24h: false, opening_time: '07:00', closing_time: '22:00',
}

describe('validateLocation', () => {
  it('accepts a valid location', () => {
    expect(validateLocation(valid)).toEqual({})
  })
  it('rejects bad coordinates, price and hours', () => {
    const e = validateLocation({ ...valid, name: 'x', latitude: '95', longitude: 'abc', hourly_rate: '1.555', closing_time: '06:00' })
    expect(Object.keys(e).sort()).toEqual(['closing_time', 'hourly_rate', 'latitude', 'longitude', 'name'])
  })
  it('ignores hours for 24h locations', () => {
    expect(validateLocation({ ...valid, is_24h: true, opening_time: '', closing_time: '' })).toEqual({})
  })
})

describe('reservation status transitions', () => {
  it('mirror ALLOWED_TRANSITIONS of the backend service', () => {
    const py = readFileSync(resolve(__dirname, '../../../backend/app/services/reservations.py'), 'utf8')
    const block = py.slice(py.indexOf('ALLOWED_TRANSITIONS'), py.indexOf('}\n', py.indexOf('ALLOWED_TRANSITIONS')))
    const backend = {}
    for (const m of block.matchAll(/ReservationStatus\.(\w+): (?:\{([^}]*)\}|set\(\))/g)) {
      backend[m[1]] = [...(m[2] ?? '').matchAll(/ReservationStatus\.(\w+)/g)].map((x) => x[1]).sort()
    }
    const front = Object.fromEntries(Object.entries(TRANSITIONS).map(([k, v]) => [k, [...v].sort()]))
    expect(Object.keys(backend)).toHaveLength(5)
    expect(front).toEqual(backend)
  })
})

describe('liveState', () => {
  it('derives the displayed state with the same priority as the API view', () => {
    expect(liveState({ status: 'OUT_OF_SERVICE', is_reserved_now: true })).toBe('offline')
    expect(liveState({ status: 'OCCUPIED', is_reserved_now: true })).toBe('occupied')
    expect(liveState({ status: 'FREE', is_reserved_now: true })).toBe('reserved')
    expect(liveState({ status: 'FREE', is_reserved_now: false })).toBe('free')
  })
})

describe('chart components', () => {
  it('ChartCard switches to an accessible table view', async () => {
    render(
      <ChartCard title="Revenue" table={<DataTable caption="Revenue per day" columns={[{ key: 'd', label: 'Day' }, { key: 'v', label: 'TND', align: 'right' }]} rows={[{ d: 'Mon', v: '12.00' }]} />}>
        <div>the chart</div>
      </ChartCard>,
    )
    expect(screen.getByText('the chart')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /table/i }))
    expect(screen.getByRole('table', { name: 'Revenue per day' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: '12.00' })).toBeInTheDocument()
    expect(screen.queryByText('the chart')).not.toBeInTheDocument()
  })
  it('StatTile shows its value', () => {
    render(<StatTile label="Free spaces" value="42" sub="of 186" />)
    expect(screen.getByText('42')).toBeInTheDocument()
    expect(screen.getByText('of 186')).toBeInTheDocument()
  })
})

describe('timeAgo', () => {
  it('formats past instants', () => {
    const now = Date.now()
    expect(timeAgo(new Date(now - 30_000).toISOString(), now)).toBe('just now')
    expect(timeAgo(new Date(now - 5 * 60_000).toISOString(), now)).toBe('5 min ago')
  })
})
