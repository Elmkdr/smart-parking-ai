import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Camera, Plus } from 'lucide-react'
import Card, { CardHeader } from '../ui/Card'
import Button from '../ui/Button'
import { ErrorState } from '../ui/States'
import { aiApi } from '../../api/endpoints'
import { useToast } from '../../context/ToastContext'

/** Camera layouts known to the AI service, and the parking location linked to each. */
export default function CamerasCard({ cameras, onChanged }) {
  const toast = useToast()
  const [busy, setBusy] = useState(null)
  const create = async (cam) => {
    setBusy(cam.camera_id)
    try {
      const loc = await aiApi.createCameraLocation(cam.camera_id)
      toast.success(`Location “${loc.name}” created with ${cam.spaces} outlined spaces.`)
      onChanged?.(loc)
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(null)
    }
  }
  return (
    <Card className="mb-6">
      <CardHeader icon={Camera} title="Cameras" subtitle="Real camera views of the public PKLot dataset, with the official outline of every space." />
      {cameras.error ? (
        <ErrorState error={cameras.error} onRetry={cameras.reload} title="Could not load the cameras" />
      ) : (
        <ul className="divide-y divide-navy-100">
          {(cameras.data ?? []).map((c) => (
            <li key={c.camera_id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
              <div>
                <p className="font-medium text-navy-950">{c.name}</p>
                <p className="text-sm text-navy-500">{c.site} · {c.spaces} spaces</p>
              </div>
              {c.location_id ? (
                <Link to={`/admin/locations/${c.location_id}`} className="text-sm font-semibold text-brand hover:underline">
                  {c.location_name}
                </Link>
              ) : (
                <Button size="sm" variant="secondary" icon={Plus} loading={busy === c.camera_id} onClick={() => create(c)}>
                  Create parking location
                </Button>
              )}
            </li>
          ))}
          {cameras.loading && !cameras.data && <li className="h-16 animate-pulse bg-navy-50/50" />}
        </ul>
      )}
    </Card>
  )
}
