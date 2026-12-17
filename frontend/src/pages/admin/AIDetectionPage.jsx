import { useState } from 'react'
import PageHeader from '../../components/ui/PageHeader'
import ServiceStatusCard from '../../components/ai/ServiceStatusCard'
import CamerasCard from '../../components/ai/CamerasCard'
import DetectionForm from '../../components/ai/DetectionForm'
import DetectionResult from '../../components/ai/DetectionResult'
import DetectionHistory from '../../components/ai/DetectionHistory'
import { ErrorState } from '../../components/ui/States'
import { adminApi, aiApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'

const LIMIT = 10

/**
 * AI detection: the separate AI service analyses a camera image of a parking
 * location (trained classifier, or pretrained YOLO as a second method).
 * Everything shown is a stored, measured result; when the service is offline
 * the page says so and shows nothing simulated.
 */
export default function AIDetectionPage() {
  const status = useAsync(() => aiApi.status(), [])
  const online = !!status.data?.available
  const cameras = useAsync(() => (online ? aiApi.cameras() : Promise.resolve(undefined)), [online])
  const locations = useAsync(() => adminApi.locations(), [])
  const [offset, setOffset] = useState(0)
  const history = useAsync(() => aiApi.detections({ limit: LIMIT, offset }), [offset])
  const [selectedId, setSelectedId] = useState(null)
  const shownId = selectedId ?? history.data?.items[0]?.id ?? null
  const selected = useAsync(() => (shownId ? aiApi.detection(shownId) : Promise.resolve(null)), [shownId])

  const onDone = (run) => {
    selected.setData(run)
    setSelectedId(run.id)
    setOffset(0)
    history.reload({ silent: true })
  }

  return (
    <>
      <PageHeader eyebrow="Administration" title="AI detection"
                  subtitle="Occupancy of each space from a camera image, by the separate AI service." />
      <ServiceStatusCard status={status.data} loading={status.loading} onRetry={() => status.reload()} />
      {online && (
        <CamerasCard cameras={cameras} onChanged={() => { cameras.reload({ silent: true }); locations.reload({ silent: true }) }} />
      )}
      {locations.error ? (
        <ErrorState error={locations.error} onRetry={locations.reload} />
      ) : (
        online && <DetectionForm locations={locations.data} disabled={!online} onDone={onDone} />
      )}
      {selected.data && <DetectionResult run={selected.data} />}
      <DetectionHistory page={history} offset={offset} onOffset={setOffset} selectedId={shownId} onSelect={setSelectedId} />
    </>
  )
}
