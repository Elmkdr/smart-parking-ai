import { describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'

vi.mock('../api/endpoints', () => ({
  predictionsApi: { locationForecast: vi.fn(), recommendations: vi.fn() },
}))

import { predictionsApi } from '../api/endpoints'
import ForecastCard from '../components/parking/ForecastCard'
import RecommendationsPanel from '../components/parking/RecommendationsPanel'
import { markSlotFor } from '../components/charts/ForecastChart'
import { hhmm, modelLabel } from '../utils/forecast'

const points = ['08:00', '08:30', '09:00'].map((time, i) => ({ time, predicted_rate: 0.2 * (i + 1), predicted_free: 4 - i }))

describe('forecast helpers', () => {
  it('marks the slot containing a time and never clamps outside the predicted hours', () => {
    expect(markSlotFor(points, '08:45').time).toBe('08:30')
    expect(markSlotFor(points, '09:29').time).toBe('09:00')
    expect(markSlotFor(points, '09:30')).toBeNull()
    expect(markSlotFor(points, '07:59')).toBeNull()
    expect(markSlotFor(points, null)).toBeNull()
  })
  it('formats slots and model names', () => {
    expect(hhmm(1110)).toBe('18:30')
    expect(modelLabel('B1 car park × day type × slot')).toEqual({ code: 'B1', description: 'average per car park × day type × slot' })
    expect(modelLabel('GBM + weather').description).toMatch(/analysis only/)
  })
})

describe('ForecastCard', () => {
  it('explains why a car park without history has no prediction (no invented curve)', async () => {
    predictionsApi.locationForecast.mockResolvedValueOnce({
      location_id: 1, date: '2026-12-17', available: false, points: [],
      reason: 'No occupancy history for this car park: predictions exist only for car parks with real recorded data (dataset cameras).',
    })
    render(<ForecastCard locationId={1} date="2026-12-17" arrival="10:00" />)
    expect(await screen.findByText(/No occupancy history for this car park/)).toBeInTheDocument()
    expect(screen.getByText('Not available for this car park')).toBeInTheDocument()
  })
  it('labels the curve as an AI prediction and says when the arrival is outside the predicted hours', async () => {
    predictionsApi.locationForecast.mockResolvedValueOnce({
      location_id: 14, date: '2026-12-17', available: true, series: 'pklot-ufpr05', day_type: 'weekday',
      model: 'B1 car park × day type × slot', model_version: 'phase7-v1', total_spaces: 40,
      points: points.map((p) => ({ ...p, target_time: '2026-12-17T08:00:00+01:00' })),
    })
    render(<ForecastCard locationId={14} date="2026-12-17" arrival="21:30" />)
    expect(await screen.findByText(/Predicted occupancy — Thursday 17 December/)).toBeInTheDocument()
    expect(screen.getByText(/Typical weekday, learned from the real recordings of PKLot UFPR05/)).toBeInTheDocument()
    expect(screen.getByText(/Your arrival \(21:30\) is outside the predicted hours/)).toBeInTheDocument()
    expect(screen.getByText(/not a live measurement/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Table' }))
    expect(screen.getByRole('cell', { name: '60%' })).toBeInTheDocument()
  })
})

const REC = {
  at: '2026-12-17T09:00:00Z', formula: '…',
  weights_requested: { distance: 0.4, free_now: 0.3, price: 0.15, predicted: 0.15 },
  items: [
    {
      location_id: 14, name: 'PKLot camera — UFPR05', city: 'Curitiba', address: 'x', hourly_rate: '2.00', distance_km: 1.2,
      free_spaces: 36, total_spaces: 40, predicted_rate: 0.9, score: 0.62, rank: 1, missing: [],
      components: {
        distance: { value: 0.625, weight: 0.4, detail: '1.20 km away' },
        free_now: { value: 0.9, weight: 0.3, detail: '36 of 40 spaces free now' },
        price: { value: 0.5, weight: 0.15, detail: '2.00 per hour' },
        predicted: { value: 0.1, weight: 0.15, detail: 'predicted 90 % occupied at 10:00' },
      },
    },
    {
      location_id: 1, name: 'Parking Gare', city: 'Monastir', address: 'y', hourly_rate: '1.00', distance_km: 3,
      free_spaces: 28, total_spaces: 32, predicted_rate: null, score: 0.6, rank: 2, missing: ['predicted'],
      components: {
        distance: { value: 0.4, weight: 0.4706, detail: '3.00 km away' },
        free_now: { value: 0.875, weight: 0.3529, detail: '28 of 32 spaces free now' },
        price: { value: 1, weight: 0.1765, detail: '1.00 per hour' },
        predicted: { value: null, weight: 0, detail: 'no prediction for this car park at that time' },
      },
    },
  ],
}

describe('RecommendationsPanel', () => {
  it('ranks car parks and explains each score: component points and missing parts', async () => {
    predictionsApi.recommendations.mockResolvedValue(REC)
    render(<MemoryRouter><RecommendationsPanel position={[-25.45, -49.23]} /></MemoryRouter>)
    expect(await screen.findByText('PKLot camera — UFPR05')).toBeInTheDocument()
    expect(predictionsApi.recommendations).toHaveBeenLastCalledWith(expect.objectContaining({ lat: -25.45, lng: -49.23, w_distance: 0.4 }))
    expect(screen.getByText('62')).toBeInTheDocument()
    const why = screen.getAllByRole('button', { name: /Why\?/ })
    await userEvent.click(why[1])
    expect(screen.getByText('no prediction for this car park at that time')).toBeInTheDocument()
    expect(screen.getByText('+19')).toBeInTheDocument() // 0.4 × 0.4706 -> 19 points
    expect(screen.getByText(/Not available: predicted availability — the other weights were scaled up/)).toBeInTheDocument()
  })
  it('re-ranks with another priority', async () => {
    predictionsApi.recommendations.mockResolvedValue(REC)
    render(<MemoryRouter><RecommendationsPanel position={null} /></MemoryRouter>)
    await screen.findByText('Parking Gare')
    await userEvent.click(screen.getByRole('button', { name: 'Cheapest' }))
    await waitFor(() => expect(predictionsApi.recommendations).toHaveBeenLastCalledWith(expect.objectContaining({ w_price: 0.5 })))
    expect(screen.getByText(/use “Near me” to include distance/)).toBeInTheDocument()
  })
})
