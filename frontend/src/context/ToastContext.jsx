/** Lightweight toast notifications (success / error / info). */
import { createContext, useCallback, useContext, useMemo, useState } from 'react'
import { CheckCircle2, Info, X, XCircle } from 'lucide-react'

const ToastContext = createContext(null)
let nextId = 1

const STYLES = {
  success: { icon: CheckCircle2, cls: 'border-emerald-200 bg-white text-emerald-800', iconCls: 'text-emerald-600' },
  error: { icon: XCircle, cls: 'border-red-200 bg-white text-red-800', iconCls: 'text-red-600' },
  info: { icon: Info, cls: 'border-navy-200 bg-white text-navy-900', iconCls: 'text-brand' },
}

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])

  const dismiss = useCallback((id) => setToasts((t) => t.filter((x) => x.id !== id)), [])

  const push = useCallback(
    (type, message) => {
      const id = nextId++
      setToasts((t) => [...t.slice(-3), { id, type, message }])
      setTimeout(() => dismiss(id), type === 'error' ? 6000 : 4000)
    },
    [dismiss],
  )

  const api = useMemo(
    () => ({
      success: (m) => push('success', m),
      error: (m) => push('error', m),
      info: (m) => push('info', m),
    }),
    [push],
  )

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="pointer-events-none fixed inset-x-0 bottom-4 z-[2000] flex flex-col items-center gap-2 px-4 sm:items-end sm:pr-6" aria-live="polite">
        {toasts.map(({ id, type, message }) => {
          const { icon: Icon, cls, iconCls } = STYLES[type]
          return (
            <div key={id} role="status" className={`pointer-events-auto flex w-full max-w-sm animate-fade-in items-start gap-3 rounded-xl border px-4 py-3 shadow-card ${cls}`}>
              <Icon className={`mt-0.5 size-5 shrink-0 ${iconCls}`} aria-hidden />
              <p className="flex-1 text-sm font-medium">{message}</p>
              <button onClick={() => dismiss(id)} className="text-navy-400 hover:text-navy-700" aria-label="Dismiss">
                <X className="size-4" />
              </button>
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used inside <ToastProvider>')
  return ctx
}
