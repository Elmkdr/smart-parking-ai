/** Headline number with label and context line (a stat tile, not a chart). */
export default function StatTile({ icon: Icon, label, value, sub, accent = 'navy', loading }) {
  const accents = {
    navy: 'bg-navy-50 text-navy-700',
    free: 'bg-green-50 text-free',
    reserved: 'bg-blue-50 text-reserved',
    occupied: 'bg-red-50 text-occupied',
    brand: 'bg-blue-50 text-brand',
  }
  return (
    <div className="rounded-2xl border border-navy-100 bg-white p-4 shadow-card">
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm font-medium text-navy-600">{label}</p>
        {Icon && <span className={`grid size-8 place-items-center rounded-lg ${accents[accent]}`}><Icon className="size-4" aria-hidden /></span>}
      </div>
      {loading ? (
        <div className="mt-2 h-8 w-24 animate-pulse rounded bg-navy-50" />
      ) : (
        <p className="mt-1 text-2xl font-bold tabular-nums tracking-tight text-navy-950 sm:text-3xl">{value}</p>
      )}
      {sub && <p className="mt-1 text-xs text-navy-500">{sub}</p>}
    </div>
  )
}
