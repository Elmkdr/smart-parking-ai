import { useId } from 'react'

const base =
  'block w-full rounded-lg border-0 bg-white px-3 py-2.5 text-sm text-navy-950 ring-1 ring-inset placeholder:text-navy-300 focus:ring-2 focus:ring-inset focus:ring-brand disabled:bg-navy-50 disabled:text-navy-400'

/** Label + control + hint/error, accessible (label `for`, aria-invalid, aria-describedby). */
export function Field({ label, error, hint, children, className = '' }) {
  const id = useId()
  const describedBy = error || hint ? `${id}-desc` : undefined
  return (
    <div className={className}>
      {label && (
        <label htmlFor={id} className="mb-1.5 block text-sm font-medium text-navy-800">
          {label}
        </label>
      )}
      {children({ id, 'aria-invalid': !!error || undefined, 'aria-describedby': describedBy })}
      {(error || hint) && (
        <p id={describedBy} className={`mt-1.5 text-xs ${error ? 'text-red-600' : 'text-navy-500'}`}>
          {error || hint}
        </p>
      )}
    </div>
  )
}

export function Input({ label, error, hint, className, icon: Icon, ...props }) {
  return (
    <Field label={label} error={error} hint={hint} className={className}>
      {(a11y) => (
        <div className="relative">
          {Icon && <Icon className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-navy-400" aria-hidden />}
          <input {...a11y} {...props} className={`${base} ${Icon ? 'pl-9' : ''} ${error ? 'ring-red-400' : 'ring-navy-200'}`} />
        </div>
      )}
    </Field>
  )
}

export function Select({ label, error, hint, className, children, ...props }) {
  return (
    <Field label={label} error={error} hint={hint} className={className}>
      {(a11y) => (
        <select {...a11y} {...props} className={`${base} pr-8 ${error ? 'ring-red-400' : 'ring-navy-200'}`}>
          {children}
        </select>
      )}
    </Field>
  )
}
