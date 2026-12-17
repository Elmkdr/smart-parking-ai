import { useState } from 'react'
import { ConfirmDialog } from '../../components/ui/Modal'
import { reservationsApi } from '../../api/endpoints'
import { useToast } from '../../context/ToastContext'
import { formatDateTime } from '../../utils/datetime'

/** Confirmation dialog + API call to cancel a reservation. */
export function useCancelReservation(onDone) {
  const toast = useToast()
  const [target, setTarget] = useState(null)
  const [loading, setLoading] = useState(false)

  const confirm = async () => {
    setLoading(true)
    try {
      await reservationsApi.cancel(target.id)
      toast.success(`Booking #${target.id} cancelled.`)
      setTarget(null)
      onDone?.()
    } catch (err) {
      toast.error(err.message)
    } finally {
      setLoading(false)
    }
  }

  const dialog = (
    <ConfirmDialog
      open={!!target}
      onClose={() => !loading && setTarget(null)}
      onConfirm={confirm}
      loading={loading}
      danger
      title="Cancel this booking?"
      confirmLabel="Cancel booking"
      message={
        target &&
        `Space ${target.space.code} at ${target.location.name}, ${formatDateTime(target.start_time)}. The space will be released immediately. This cannot be undone.`
      }
    />
  )
  return { askCancel: setTarget, dialog }
}
