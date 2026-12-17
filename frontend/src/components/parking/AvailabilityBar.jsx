/** Stacked bar: free / reserved / occupied, with an accessible text summary. */
export default function AvailabilityBar({ availability, showLegend = false }) {
  const { total_spaces: total, free_spaces: free, reserved_spaces: reserved, occupied_spaces: occupied } = availability
  const pct = (n) => (total ? (n / total) * 100 : 0)
  return (
    <div>
      <div
        className="flex h-2 overflow-hidden rounded-full bg-navy-100"
        role="img"
        aria-label={`${free} free, ${reserved} reserved, ${occupied} occupied out of ${total} spaces`}
      >
        <div className="bg-free" style={{ width: `${pct(free)}%` }} />
        <div className="bg-reserved" style={{ width: `${pct(reserved)}%` }} />
        <div className="bg-occupied" style={{ width: `${pct(occupied)}%` }} />
      </div>
      {showLegend && (
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-navy-600">
          <Legend color="bg-free" label="Free" value={free} />
          <Legend color="bg-reserved" label="Reserved" value={reserved} />
          <Legend color="bg-occupied" label="Occupied" value={occupied} />
        </div>
      )}
    </div>
  )
}

export function Legend({ color, label, value }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={`size-2.5 rounded-sm ${color}`} aria-hidden />
      {label}
      {value != null && <b className="font-semibold text-navy-900">{value}</b>}
    </span>
  )
}
