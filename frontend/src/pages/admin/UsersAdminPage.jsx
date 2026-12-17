import { useState } from 'react'
import { Search, Trash2, Users } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import { Input, Select } from '../../components/ui/Field'
import { ConfirmDialog } from '../../components/ui/Modal'
import Pagination from '../../components/ui/Pagination'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { adminApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'
import { useDebounced } from '../../hooks/useDebounced'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { formatDate } from '../../utils/datetime'

const LIMIT = 20

export default function UsersAdminPage() {
  const { user: me } = useAuth()
  const toast = useToast()
  const [search, setSearch] = useState('')
  const [role, setRole] = useState('')
  const [active, setActive] = useState('')
  const [offset, setOffset] = useState(0)
  const [confirm, setConfirm] = useState(null) // { user, action: 'delete' | 'deactivate' | 'role' }
  const [busy, setBusy] = useState(false)
  const q = useDebounced(search.trim(), 350)

  const params = Object.fromEntries(Object.entries({ q, role, is_active: active, limit: LIMIT, offset }).filter(([, v]) => v !== ''))
  const key = JSON.stringify(params)
  const { data, error, loading, reload } = useAsync(() => adminApi.users(JSON.parse(key)), [key])

  const reset = (setter) => (e) => {
    setter(e.target.value)
    setOffset(0)
  }

  const run = async () => {
    const { user, action } = confirm
    setBusy(true)
    try {
      if (action === 'delete') {
        await adminApi.deleteUser(user.id)
        toast.success(`${user.email} deleted.`)
      } else if (action === 'role') {
        const next = user.role === 'ADMIN' ? 'CLIENT' : 'ADMIN'
        await adminApi.updateUser(user.id, { role: next })
        toast.success(`${user.email} is now ${next === 'ADMIN' ? 'an administrator' : 'a client'}.`)
      } else {
        await adminApi.updateUser(user.id, { is_active: !user.is_active })
        toast.success(`${user.email} ${user.is_active ? 'deactivated' : 'reactivated'}.`)
      }
      setConfirm(null)
      reload({ silent: true })
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(false)
    }
  }

  const text = confirm && {
    delete: {
      title: `Delete ${confirm.user.email}?`,
      message: 'The account and its vehicles are removed. An account with reservations cannot be deleted — deactivate it instead to keep the booking history.',
      label: 'Delete',
    },
    role: {
      title: confirm.user.role === 'ADMIN' ? `Remove admin rights from ${confirm.user.email}?` : `Make ${confirm.user.email} an administrator?`,
      message: confirm.user.role === 'ADMIN' ? 'They will only have client access.' : 'They will get full access to this administration area.',
      label: 'Confirm',
    },
    deactivate: {
      title: confirm.user.is_active ? `Deactivate ${confirm.user.email}?` : `Reactivate ${confirm.user.email}?`,
      message: confirm.user.is_active ? 'They will no longer be able to log in or use their current session. Their history is kept.' : 'They will be able to log in again.',
      label: confirm.user.is_active ? 'Deactivate' : 'Reactivate',
    },
  }[confirm.action]

  return (
    <>
      <PageHeader eyebrow="Administration" title="Users" subtitle="Client and administrator accounts." />
      <Card className="mb-4 p-4">
        <div className="grid gap-3 sm:grid-cols-[2fr_1fr_1fr]">
          <Input label="Search" icon={Search} placeholder="Name or email" value={search} onChange={reset(setSearch)} />
          <Select label="Role" value={role} onChange={reset(setRole)}>
            <option value="">All roles</option>
            <option value="CLIENT">Clients</option>
            <option value="ADMIN">Administrators</option>
          </Select>
          <Select label="Account" value={active} onChange={reset(setActive)}>
            <option value="">Active and inactive</option>
            <option value="true">Active</option>
            <option value="false">Inactive</option>
          </Select>
        </div>
      </Card>

      {error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[52rem] text-left text-sm">
              <thead className="bg-navy-50 text-xs uppercase tracking-wider text-navy-500">
                <tr>
                  <th scope="col" className="px-5 py-3 font-semibold">User</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Role</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Account</th>
                  <th scope="col" className="px-3 py-3 text-right font-semibold">Reservations</th>
                  <th scope="col" className="px-3 py-3 text-right font-semibold">Vehicles</th>
                  <th scope="col" className="px-3 py-3 font-semibold">Joined</th>
                  <th scope="col" className="px-5 py-3 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody className={`divide-y divide-navy-100 ${loading ? 'opacity-60' : ''}`}>
                {(data?.items ?? []).map((u) => {
                  const self = u.id === me?.id
                  return (
                    <tr key={u.id}>
                      <td className="px-5 py-2.5">
                        <p className="font-medium text-navy-950">{u.full_name}{self && <span className="ml-1.5 text-xs font-normal text-navy-500">(you)</span>}</p>
                        <p className="text-xs text-navy-500">{u.email}</p>
                      </td>
                      <td className="px-3 py-2.5"><Badge tone={u.role === 'ADMIN' ? 'blue' : 'slate'}>{u.role === 'ADMIN' ? 'Admin' : 'Client'}</Badge></td>
                      <td className="px-3 py-2.5"><Badge tone={u.is_active ? 'green' : 'red'}>{u.is_active ? 'Active' : 'Inactive'}</Badge></td>
                      <td className="px-3 py-2.5 text-right tabular-nums">{u.reservations_count}</td>
                      <td className="px-3 py-2.5 text-right tabular-nums">{u.vehicles_count}</td>
                      <td className="px-3 py-2.5 whitespace-nowrap text-navy-600">{formatDate(u.created_at)}</td>
                      <td className="px-5 py-2.5">
                        {self ? (
                          <p className="text-right text-xs text-navy-400">Manage your account in Profile</p>
                        ) : (
                          <div className="flex justify-end gap-1.5">
                            <button onClick={() => setConfirm({ user: u, action: 'role' })} className="rounded-md px-2 py-1 text-xs font-semibold text-navy-700 ring-1 ring-navy-200 hover:bg-navy-50">
                              {u.role === 'ADMIN' ? 'Make client' : 'Make admin'}
                            </button>
                            <button onClick={() => setConfirm({ user: u, action: 'deactivate' })} className="rounded-md px-2 py-1 text-xs font-semibold text-navy-700 ring-1 ring-navy-200 hover:bg-navy-50">
                              {u.is_active ? 'Deactivate' : 'Reactivate'}
                            </button>
                            <button onClick={() => setConfirm({ user: u, action: 'delete' })} className="rounded-md p-1.5 text-red-600 hover:bg-red-50" aria-label={`Delete ${u.email}`}>
                              <Trash2 className="size-4" />
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          {loading && !data && <div className="h-48 animate-pulse bg-navy-50" />}
          {data && data.items.length === 0 && <EmptyState icon={Users} title="No user found" />}
          {data && <div className="border-t border-navy-100 px-4"><Pagination total={data.total} limit={LIMIT} offset={offset} onChange={setOffset} /></div>}
        </Card>
      )}

      <ConfirmDialog
        open={!!confirm}
        onClose={() => !busy && setConfirm(null)}
        onConfirm={run}
        loading={busy}
        danger={confirm?.action === 'delete' || (confirm?.action === 'deactivate' && confirm.user.is_active)}
        title={text?.title ?? ''}
        message={text?.message}
        confirmLabel={text?.label}
      />
    </>
  )
}
