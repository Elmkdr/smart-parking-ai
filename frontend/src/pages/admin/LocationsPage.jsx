import { useState } from 'react'
import { Link } from 'react-router-dom'
import { MapPinned, Pencil, Plus, Trash2 } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Button from '../../components/ui/Button'
import Badge from '../../components/ui/Badge'
import Card from '../../components/ui/Card'
import { ConfirmDialog } from '../../components/ui/Modal'
import { EmptyState, ErrorState } from '../../components/ui/States'
import AvailabilityBar from '../../components/parking/AvailabilityBar'
import LocationFormDialog from '../../components/admin/LocationFormDialog'
import { adminApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'
import { useToast } from '../../context/ToastContext'
import { formatMoney, openingHours } from '../../utils/format'

export default function LocationsPage() {
  const toast = useToast()
  const { data, error, loading, reload } = useAsync(() => adminApi.locations(), [])
  const [editing, setEditing] = useState(undefined) // undefined closed · null new · object edit
  const [deleting, setDeleting] = useState(null)
  const [busy, setBusy] = useState(false)

  const save = async (payload) => {
    if (editing) await adminApi.updateLocation(editing.id, payload)
    else await adminApi.createLocation(payload)
    toast.success(editing ? 'Location updated.' : 'Location created. Now add its spaces.')
    setEditing(undefined)
    reload({ silent: true })
  }

  const remove = async () => {
    setBusy(true)
    try {
      await adminApi.deleteLocation(deleting.id)
      toast.success(`${deleting.name} deleted.`)
      setDeleting(null)
      reload({ silent: true })
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader eyebrow="Administration" title="Locations & spaces" subtitle="Car parks, prices, opening hours and their spaces."
        actions={<Button icon={Plus} onClick={() => setEditing(null)}>New location</Button>} />
      {error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : loading && !data ? (
        <div className="h-64 animate-pulse rounded-2xl bg-white" />
      ) : data.length === 0 ? (
        <Card><EmptyState icon={MapPinned} title="No parking location yet" action={<Button icon={Plus} onClick={() => setEditing(null)}>Create the first one</Button>} /></Card>
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[52rem] text-left text-sm">
              <thead className="bg-navy-50 text-xs uppercase tracking-wider text-navy-500">
                <tr>
                  <th scope="col" className="px-5 py-3 font-semibold">Location</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Hours</th>
                  <th scope="col" className="px-3 py-3 text-right font-semibold">Rate</th>
                  <th scope="col" className="w-56 px-3 py-3 font-semibold">Spaces now</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Status</th>
                  <th scope="col" className="px-5 py-3 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-navy-100">
                {data.map((l) => (
                  <tr key={l.id} className="hover:bg-navy-50/50">
                    <td className="px-5 py-3">
                      <Link to={`/admin/locations/${l.id}`} className="font-semibold text-navy-950 hover:text-brand">{l.name}</Link>
                      <p className="text-xs text-navy-500">{l.address}, {l.city}</p>
                    </td>
                    <td className="px-3 py-3 text-navy-700">{openingHours(l)}</td>
                    <td className="px-3 py-3 text-right font-medium tabular-nums">{formatMoney(l.hourly_rate)}</td>
                    <td className="px-3 py-3">
                      <p className="mb-1 text-xs text-navy-600"><b className="text-navy-900">{l.availability.free_spaces}</b> free / {l.availability.total_spaces}{l.availability.out_of_service ? ` · ${l.availability.out_of_service} out of service` : ''}</p>
                      <AvailabilityBar availability={l.availability} />
                    </td>
                    <td className="px-3 py-3"><Badge tone={l.is_active ? 'green' : 'slate'}>{l.is_active ? 'Active' : 'Inactive'}</Badge></td>
                    <td className="px-5 py-3">
                      <div className="flex justify-end gap-1">
                        <Button size="sm" variant="secondary" to={`/admin/locations/${l.id}`}>Spaces</Button>
                        <button onClick={() => setEditing(l)} className="rounded-md p-2 text-navy-500 hover:bg-navy-100 hover:text-navy-900" aria-label={`Edit ${l.name}`}><Pencil className="size-4" /></button>
                        <button onClick={() => setDeleting(l)} className="rounded-md p-2 text-red-600 hover:bg-red-50" aria-label={`Delete ${l.name}`}><Trash2 className="size-4" /></button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
      <LocationFormDialog open={editing !== undefined} location={editing} onClose={() => setEditing(undefined)} onSave={save} />
      <ConfirmDialog
        open={!!deleting}
        onClose={() => !busy && setDeleting(null)}
        onConfirm={remove}
        loading={busy}
        danger
        title="Delete this location?"
        confirmLabel="Delete"
        message={deleting && `${deleting.name} and all its spaces will be deleted. A location that has reservations cannot be deleted — deactivate it instead.`}
      />
    </>
  )
}
