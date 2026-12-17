export default function Card({ as: Tag = 'div', className = '', children, ...props }) {
  return (
    <Tag className={`rounded-2xl border border-navy-100 bg-white shadow-card ${className}`} {...props}>
      {children}
    </Tag>
  )
}

export function CardHeader({ title, subtitle, action, icon: Icon }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-navy-100 px-5 py-4">
      <div className="flex items-start gap-3">
        {Icon && (
          <span className="mt-0.5 grid size-9 place-items-center rounded-lg bg-navy-50 text-navy-700">
            <Icon className="size-5" aria-hidden />
          </span>
        )}
        <div>
          <h2 className="font-semibold text-navy-950">{title}</h2>
          {subtitle && <p className="mt-0.5 text-sm text-navy-500">{subtitle}</p>}
        </div>
      </div>
      {action}
    </div>
  )
}
