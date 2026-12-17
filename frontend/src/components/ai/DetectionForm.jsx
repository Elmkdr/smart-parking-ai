import { useState } from 'react'
import { ImageIcon, Play, Upload } from 'lucide-react'
import Card, { CardHeader } from '../ui/Card'
import Button from '../ui/Button'
import { Select } from '../ui/Field'
import { InlineError } from '../ui/States'
import { aiApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'
import { useBlobUrl } from '../../hooks/useBlobUrl'

const ACCEPT = 'image/jpeg,image/png,image/webp,image/bmp,video/mp4,video/x-msvideo,video/quicktime,video/webm'
export const METHODS = {
  classifier: { label: 'Trained classifier', hint: 'MobileNetV3-Small, trained by us — recommended' },
  yolo: { label: 'YOLO (pretrained)', hint: 'COCO vehicle detector, not trained by us' },
}

/** Choose a location, an image (real sample or upload) and a method, then run the AI service. */
export default function DetectionForm({ locations, disabled, onDone }) {
  const cameraLocations = (locations ?? []).filter((l) => l.camera_id)
  const [locationId, setLocationId] = useState('')
  const [source, setSource] = useState('sample')
  const [sampleId, setSampleId] = useState(null)
  const [file, setFile] = useState(null)
  const [method, setMethod] = useState('classifier')
  const [apply, setApply] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const locId = locationId || cameraLocations[0]?.id || ''
  const samples = useAsync(() => (locId ? aiApi.samples(locId) : Promise.resolve([])), [locId])

  const submit = async (e) => {
    e.preventDefault()
    setError(null)
    const fd = new FormData()
    fd.append('location_id', locId)
    fd.append('method', method)
    fd.append('apply_to_spaces', apply ? 'true' : 'false')
    if (source === 'sample') {
      if (!sampleId) return setError('Choose a sample image.')
      fd.append('sample_id', sampleId)
    } else {
      if (!file) return setError('Choose an image or video file.')
      fd.append('file', file)
    }
    setBusy(true)
    try {
      onDone(await aiApi.run(fd))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="mb-6">
      <CardHeader icon={Play} title="Run a detection" subtitle="Each space outline is analysed in the image; the result is measured, never simulated." />
      <form onSubmit={submit} className="space-y-5 p-5" aria-busy={busy || undefined}>
        {cameraLocations.length === 0 ? (
          <p className="text-sm text-navy-600">Create a parking location from a camera above to run detections.</p>
        ) : (
          <>
            <div className="grid gap-4 md:grid-cols-2">
              <Select label="Parking location (camera)" value={locId}
                      onChange={(e) => { setLocationId(e.target.value); setSampleId(null) }}>
                {cameraLocations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
              </Select>
              <fieldset>
                <legend className="mb-1.5 block text-sm font-medium text-navy-800">Method</legend>
                <div className="grid gap-2 sm:grid-cols-2">
                  {Object.entries(METHODS).map(([k, m]) => (
                    <label key={k} className={`flex cursor-pointer items-start gap-2 rounded-lg p-2.5 text-sm ring-1 ring-inset ${method === k ? 'bg-navy-50 ring-brand' : 'ring-navy-200'}`}>
                      <input type="radio" name="method" value={k} checked={method === k} onChange={() => setMethod(k)} className="mt-0.5" />
                      <span><span className="font-semibold text-navy-950">{m.label}</span><span className="block text-xs text-navy-500">{m.hint}</span></span>
                    </label>
                  ))}
                </div>
              </fieldset>
            </div>

            <fieldset>
              <legend className="mb-1.5 block text-sm font-medium text-navy-800">Image</legend>
              <div className="mb-3 inline-flex rounded-lg bg-navy-50 p-1 text-sm" role="radiogroup" aria-label="Image source">
                {[['sample', 'Sample (real test day)', ImageIcon], ['upload', 'Upload image or video', Upload]].map(([k, label, Icon]) => (
                  <button key={k} type="button" role="radio" aria-checked={source === k} onClick={() => setSource(k)}
                          className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium ${source === k ? 'bg-white text-navy-950 shadow-sm' : 'text-navy-600'}`}>
                    <Icon className="size-4" aria-hidden />{label}
                  </button>
                ))}
              </div>
              {source === 'sample' ? (
                <SamplePicker samples={samples} value={sampleId} onChange={setSampleId} />
              ) : (
                <div>
                  <input type="file" accept={ACCEPT} aria-label="Image or video file"
                         onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                         className="block w-full text-sm text-navy-700 file:mr-3 file:rounded-lg file:border-0 file:bg-navy-900 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-white" />
                  <p className="mt-1.5 text-xs text-navy-500">
                    JPEG, PNG, WebP or BMP image, or MP4/AVI/MOV/WebM video (6 evenly spaced frames are analysed). It must be taken from this camera’s viewpoint: the space outlines are fixed.
                  </p>
                </div>
              )}
            </fieldset>

            <label className="flex items-start gap-2 text-sm text-navy-800">
              <input type="checkbox" checked={apply} onChange={(e) => setApply(e.target.checked)} className="mt-0.5" />
              <span>Apply the result to the live status of the spaces <span className="block text-xs text-navy-500">Updates free/occupied in Live monitor and records an occupancy snapshot. Out-of-service spaces are never changed.</span></span>
            </label>

            <InlineError>{error}</InlineError>
            <Button type="submit" icon={Play} loading={busy} disabled={disabled}>
              {busy ? 'Analysing…' : 'Run detection'}
            </Button>
            {disabled && <p className="text-xs text-navy-500">The AI service is offline.</p>}
          </>
        )}
      </form>
    </Card>
  )
}

function SamplePicker({ samples, value, onChange }) {
  if (samples.error) return <InlineError>{samples.error.message}</InlineError>
  if (samples.loading && !samples.data) return <div className="h-24 animate-pulse rounded-lg bg-navy-50" />
  if (!samples.data?.length) return <p className="text-sm text-navy-500">No sample image for this location (it is not linked to a dataset camera).</p>
  return (
    <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6" role="radiogroup" aria-label="Sample images">
      {samples.data.map((s) => (
        <li key={s.id}>
          <SampleThumb sample={s} selected={value === s.id} onSelect={() => onChange(s.id)} />
        </li>
      ))}
    </ul>
  )
}

function SampleThumb({ sample, selected, onSelect }) {
  const img = useBlobUrl(() => aiApi.sampleImage(sample.file), [sample.file])
  return (
    <button type="button" role="radio" aria-checked={selected} onClick={onSelect}
            className={`w-full overflow-hidden rounded-lg text-left ring-2 transition ${selected ? 'ring-brand' : 'ring-transparent hover:ring-navy-200'}`}>
      <div className="aspect-video bg-navy-50">
        {img.url && <img src={img.url} alt={`PKLot ${sample.weather} ${sample.taken_at}`} className="size-full object-cover" />}
      </div>
      <p className="px-1 py-1 text-xs text-navy-600"><span className="font-medium capitalize text-navy-900">{sample.weather}</span> · {sample.taken_at.slice(0, 16)}</p>
    </button>
  )
}
