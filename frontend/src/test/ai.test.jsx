import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

vi.mock('../api/endpoints', () => ({
  aiApi: {
    samples: vi.fn(),
    sampleImage: vi.fn(() => Promise.resolve(new Blob(['x'], { type: 'image/jpeg' }))),
    detectionImage: vi.fn(() => Promise.resolve(new Blob(['x'], { type: 'image/jpeg' }))),
    run: vi.fn(),
  },
}))

import { aiApi } from '../api/endpoints'
import ServiceStatusCard from '../components/ai/ServiceStatusCard'
import DetectionResult from '../components/ai/DetectionResult'
import DetectionForm from '../components/ai/DetectionForm'

globalThis.URL.createObjectURL = vi.fn(() => 'blob:test')
globalThis.URL.revokeObjectURL = vi.fn()

const INFO = {
  classifier: { version: 'phase5-ep9', card: { test_metrics_patches: { combined: { f1: 0.99834, n: 71819 } } } },
  yolo: { weights: 'yolo11n.pt', imgsz: 1280, conf: 0.2, min_coverage: 0.3, available: true },
  end_to_end_evaluation: {
    test_images: 450,
    classifier: { f1: 0.995, images_exact_count: 0.8, count_mae: 0.25 },
    yolo: { f1: 0.9, images_exact_count: 0.2, count_mae: 2.1 },
  },
}

describe('ServiceStatusCard', () => {
  it('says plainly when the service is offline and shows no metric', () => {
    render(<ServiceStatusCard status={{ available: false, error: 'The AI service is not reachable' }} onRetry={() => {}} />)
    expect(screen.getByText(/AI service offline/)).toBeInTheDocument()
    expect(screen.getByText('The AI service is not reachable')).toBeInTheDocument()
    expect(screen.queryByText(/Test F1/)).not.toBeInTheDocument()
  })
  it('shows the measured metrics and labels YOLO as not trained by us', () => {
    render(<ServiceStatusCard status={{ available: true, info: INFO }} />)
    expect(screen.getByText('99.83 %')).toBeInTheDocument()            // patch-level test F1
    expect(screen.getByText('99.50 %')).toBeInTheDocument()            // whole-image F1
    expect(screen.getByText('not trained by us')).toBeInTheDocument()
    expect(screen.getAllByText('450 PKLot test images')).toHaveLength(2)
  })
})

const RUN = {
  id: 7, location_name: 'PKLot camera — UFPR05', created_at: '2026-12-16T20:00:00Z', source_kind: 'sample',
  method: 'classifier', model_name: 'mobilenet_v3_small', model_version: 'phase5-ep9', total_spaces: 3,
  occupied_count: 1, free_count: 2, occupancy_rate: 0.3333, inference_ms: 120.4, applied_to_spaces: false,
  agreement: { agree: 2, labelled: 2, reference: 'official PKLot annotation' },
  results: {
    source: { kind: 'sample', taken_at: '2013-03-13 07:25:01', weather: 'sunny' },
    model: { trained_by_us: true },
    spaces: [
      { space_id: 1, code: 'S001', occupied: true, score: 0.98 },
      { space_id: 2, code: 'S002', occupied: false, score: 0.02 },
      { space_id: 3, code: 'S003', occupied: false, score: 0.1 },
    ],
  },
}

describe('DetectionResult', () => {
  it('shows counts, the agreement with the official labels and every space', async () => {
    render(<DetectionResult run={RUN} />)
    expect(screen.getByText('33.3 %')).toBeInTheDocument()
    expect(screen.getByText('2/2')).toBeInTheDocument()
    expect(screen.getByText(/1 spaces have no official label/)).toBeInTheDocument()
    const chips = screen.getByRole('list', { name: 'State of each space' })
    expect(chips.textContent).toContain('S001 · occupied')
    expect(chips.textContent).toContain('S002 · free')
    expect(await screen.findByRole('img', { name: /1 of 3 spaces occupied/ })).toHaveAttribute('src', 'blob:test')
  })
})

describe('DetectionForm', () => {
  const locations = [{ id: 5, name: 'PKLot camera — UFPR05', camera_id: 'pklot-ufpr05' }, { id: 6, name: 'No camera', camera_id: null }]
  beforeEach(() => {
    aiApi.samples.mockResolvedValue([{ id: 'pklot-ufpr05/a', file: 'pklot-ufpr05/a.jpg', weather: 'sunny', taken_at: '2013-03-13 07:25:01' }])
    aiApi.run.mockReset()
  })

  it('only offers locations linked to a camera, and requires an image', async () => {
    const user = userEvent.setup()
    render(<DetectionForm locations={locations} onDone={() => {}} />)
    const select = screen.getByLabelText('Parking location (camera)')
    expect([...select.options].map((o) => o.textContent)).toEqual(['PKLot camera — UFPR05'])
    await user.click(screen.getByRole('button', { name: 'Run detection' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Choose a sample image.')
    expect(aiApi.run).not.toHaveBeenCalled()
  })

  it('sends the chosen sample, method and apply flag', async () => {
    const user = userEvent.setup()
    const onDone = vi.fn()
    aiApi.run.mockResolvedValue({ id: 9 })
    render(<DetectionForm locations={locations} onDone={onDone} />)
    await user.click(await screen.findByRole('radio', { name: /sunny/ }))
    await user.click(screen.getByRole('radio', { name: /YOLO/ }))
    await user.click(screen.getByRole('checkbox'))
    await user.click(screen.getByRole('button', { name: 'Run detection' }))
    await waitFor(() => expect(onDone).toHaveBeenCalledWith({ id: 9 }))
    const fd = aiApi.run.mock.calls[0][0]
    expect(Object.fromEntries(fd.entries())).toEqual({
      location_id: '5', method: 'yolo', apply_to_spaces: 'true', sample_id: 'pklot-ufpr05/a',
    })
  })
})
