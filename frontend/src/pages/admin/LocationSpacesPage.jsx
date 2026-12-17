import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Layers, Pencil, Plus, Trash2 } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Button from '../../components/ui/Button'
import Card, { CardHeader } from '../../components/ui/Card'
import { Input, Select } from '../../components/ui/Field'
import Modal, { ConfirmDialog } from '../../components/ui/Modal'
import { EmptyState, ErrorState, InlineError } from '../../components/ui/States'
import { PageLoader } from '../../components/ui/Spinner'
import AvailabilityBar from '../../components/parking/AvailabilityBar'
import LocationFormDialog from '../../components/admin/LocationFormDialog'
import { adminApi, locationsApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'
import { useToast } from '../../context/ToastContext'
import { formatMoney, openingHours, SPACE_TYPE_LABELS } from '../../utils/format'

const STATUS_LABEL = { FREE: 'Free', OCCUPIED: 'Occupied', OUT_OF_SERVICE: 'Out of service' }
const CODE_RE = /^[A-Za-z0-9_-]+$/

function BulkCreate({ locationId, onDone }) {
  const toast = useToast()
  const [f, setF] = useState({ prefix: 'A', count: 10, start_number: 1, level: 0, space_type: 'STANDARD' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const preview = useMemo(() => {
    const n = Number(f.count), s = Number(f.start_number)
    const w = Math.max(2, String(s + n - 1).length)
    return n >= 1 ? `${f.prefix}-${String(s).padStart(w, '0')} … ${f.prefix}-${String(s + n - 1).padStart(w, '0')}` : ''
  }, [f])

  const submit = async (e) => {
    e.preventDefault()
    if (!CODE_RE.test(f.prefix) || f.prefix.length > 10) return setError('Prefix: up to 10 letters, digits, - or _')
    if (!(Number(f.count) >= 1 && Number(f.count) <= 500)) return setError('Between 1 and 500 spaces at a time')
    setBusy(true)
    setError(null)
    try {
      const created = await adminApi.createSpacesBulk(locationId, {
        prefix: f.prefix, count: Number(f.count), start_number: Number(f.start_number), level: Number(f.level), space_type: f.space_type,
      })
      toast.success(`${created.length} spaces created.`)
      onDone()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <form onSubmit={submit} className="grid gap-3 px-5 py-4 sm:grid-cols-6">
      <Input label="Prefix" value={f.prefix} onChange={set('prefix')} />
      <Input label="How many" type="number" min={1} max={500} value={f.count} onChange={set('count')} />
      <Input label="First number" type="number" min={0} value={f.start_number} onChange={set('start_number')} />
      <Input label="Level" type="number" min={-10} max={50} value={f.level} onChange={set('level')} />
      <Select label="Type" value={f.space_type} onChange={set('space_type')}>
        {Object.entries(SPACE_TYPE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </Select>
      <div className="flex items-end"><Button type="submit" icon={Plus} loading={busy} className="w-full">Add</Button></div>
      <p className="text-xs text-navy-500 sm:col-span-6">Creates {preview}</p>
      {error && <div className="sm:col-span-6"><InlineError>{error}</InlineError></div>}
    </form>
  )
}

function SpaceDialog({ space, onClose, onSaved }) {
  const toast = useToast()
  const [f, setF] = useState(space)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const save = async () => {
    if (!CODE_RE.test(f.code)) return setError('Code: letters, digits, - or _')
    setBusy(true)
    setError(null)
    try {
      await adminApi.updateSpace(space.id, { code: f.code, level: Number(f.level), space_type: f.space_type, status: f.status })
      toast.success(`Space ${f.code} updated.`)
      onSaved()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal open onClose={onClose} title={`Edit space ${space.code}`} size="sm"
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save} loading={busy}>Save</Button></>}>
      <div className="grid gap-3">
        <Input label="Code" value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} />
        <Input label="Level" type="number" value={f.level} onChange={(e) => setF({ ...f, level: e.target.value })} />
        <Select label="Type" value={f.space_type} onChange={(e) => setF({ ...f, space_type: e.target.value })}>
          {Object.entries(SPACE_TYPE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
        <Select label="Status" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>
          {Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
        <InlineError>{error}</InlineError>
      </div>
    </Modal>
  )
}

export default function LocationSpacesPage() {
  const { id } = useParams()
  const toast = useToast()
  const loc = useAsync(() => locationsApi.get(id), [id])
  const spaces = useAsync(() => locationsApi.spaces(id), [id])
  const [filter, setFilter] = useState('ALL')
  const [editingLoc, setEditingLoc] = useState(false)
  const [editing, setEditing] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const [busy, setBusy] = useState(false)
  const [savingId, setSavingId] = useState(null)

  const refresh = () => {
    loc.reload({ silent: true })
    spaces.reload({ silent: true })
  }

  const quickStatus = async (space, status) => {
    setSavingId(space.id)
    try {
      await adminApi.updateSpace(space.id, { status })
      refresh()
    } catch (err) {
      toast.error(err.message)
    } finally {
      setSavingId(null)
    }
  }

  const remove = async () => {
    setBusy(true)
    try {
      await adminApi.deleteSpace(deleting.id)
      toast.success(`Space ${deleting.code} deleted.`)
      setDeleting(null)
      refresh()
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(false)
    }
  }

  if (loc.loading && !loc.data) return <PageLoader />
  if (loc.error) return <ErrorState error={loc.error} onRetry={loc.reload} />
  const l = loc.data
  const rows = (spaces.data ?? []).filter((s) => filter === 'ALL' || s.status === filter)

  return (
    <>
      <Link to="/admin/locations" className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-navy-600 hover:text-navy-950">
        <ArrowLeft className="size-4" /> All locations
      </Link>
      <PageHeader
        title={l.name}
        subtitle={`${l.address}, ${l.city} · ${openingHours(l)} · ${formatMoney(l.hourly_rate)}/h${l.is_active ? '' : ' · INACTIVE'}`}
        actions={<Button variant="secondary" icon={Pencil} onClick={() => setEditingLoc(true)}>Edit location</Button>}
      />
      <Card className="mb-6 p-5">
        <p className="mb-2 text-sm text-navy-600">
          Right now: <b className="text-navy-950">{l.availability.free_spaces}</b> free, {l.availability.reserved_spaces} reserved,{' '}
          {l.availability.occupied_spaces} occupied, {l.availability.out_of_service} out of service
        </p>
        <AvailabilityBar availability={l.availability} showLegend />
      </Card>

      <Card className="mb-6">
        <CardHeader title="Add spaces" icon={Layers} subtitle="Create a numbered series of spaces in one step." />
        <BulkCreate locationId={l.id} onDone={refresh} />
      </Card>

      <Card className="overflow-hidden">
        <CardHeader
          title={`Spaces (${spaces.data?.length ?? '…'})`}
          subtitle="Change a status directly in the list. Physically occupied spaces can also be set by the AI module."
          action={
            <Select aria-label="Filter by status" value={filter} onChange={(e) => setFilter(e.target.value)} className="w-40">
              <option value="ALL">All statuses</option>
              {Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </Select>
          }
        />
        {spaces.error ? (
          <ErrorState error={spaces.error} onRetry={spaces.reload} />
        ) : !spaces.data ? (
          <div className="h-40 animate-pulse bg-navy-50" />
        ) : rows.length === 0 ? (
          <EmptyState icon={Layers} title="No space" description="Use “Add spaces” above to create them." />
        ) : (
          <div className="max-h-[32rem] overflow-auto">
            <table className="w-full min-w-[40rem] text-left text-sm">
              <thead className="sticky top-0 z-10 bg-navy-50 text-xs uppercase tracking-wider text-navy-500">
                <tr>
                  <th scope="col" className="px-5 py-2.5 font-semibold">Code</th>
                  <th scope="col" className="px-3 py-2.5 font-semibold">Level</th>
                  <th scope="col" className="px-3 py-2.5 font-semibold">Type</th>
                  <th scope="col" className="px-3 py-2.5 font-semibold">Status</th>
                  <th scope="col" className="px-3 py-2.5 font-semibold">Reserved now</th>
                  <th scope="col" className="px-5 py-2.5 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-navy-100">
                {rows.map((s) => (
                  <tr key={s.id}>
                    <td className="px-5 py-2 font-semibold text-navy-950">{s.code}</td>
                    <td className="px-3 py-2 tabular-nums">{s.level}</td>
                    <td className="px-3 py-2">{SPACE_TYPE_LABELS[s.space_type]}</td>
                    <td className="px-3 py-2">
                      <select
                        aria-label={`Status of ${s.code}`}
                        value={s.status}
                        disabled={savingId === s.id}
                        onChange={(e) => quickStatus(s, e.target.value)}
                        className="rounded-md border-0 bg-white py-1 pl-2 pr-7 text-sm ring-1 ring-inset ring-navy-200 focus:ring-2 focus:ring-brand"
                      >
                        {Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                      </select>
                    </td>
                    <td className="px-3 py-2">{s.is_reserved_now ? <span className="font-medium text-reserved">Yes</span> : <span className="text-navy-400">No</span>}</td>
                    <td className="px-5 py-2">
                      <div className="flex justify-end gap-1">
                        <button onClick={() => setEditing(s)} className="rounded-md p-1.5 text-navy-500 hover:bg-navy-100 hover:text-navy-900" aria-label={`Edit ${s.code}`}><Pencil className="size-4" /></button>
                        <button onClick={() => setDeleting(s)} className="rounded-md p-1.5 text-red-600 hover:bg-red-50" aria-label={`Delete ${s.code}`}><Trash2 className="size-4" /></button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <LocationFormDialog
        open={editingLoc}
        location={l}
        onClose={() => setEditingLoc(false)}
        onSave={async (payload) => {
          await adminApi.updateLocation(l.id, payload)
          toast.success('Location updated.')
          setEditingLoc(false)
          refresh()
        }}
      />
      {editing && <SpaceDialog space={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); refresh() }} />}
      <ConfirmDialog
        open={!!deleting}
        onClose={() => !busy && setDeleting(null)}
        onConfirm={remove}
        loading={busy}
        danger
        title={`Delete space ${deleting?.code ?? ''}?`}
        confirmLabel="Delete"
        message="A space that has reservations cannot be deleted — set it “Out of service” instead."
      />
    </>
  )
}
