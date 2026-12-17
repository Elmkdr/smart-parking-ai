import { Accessibility, Bike, Zap } from 'lucide-react'
import { SPACE_TYPE_LABELS } from '../../utils/format'
import { Legend } from './AvailabilityBar'

const TYPE_ICON = { PMR: Accessibility, EV: Zap, MOTO: Bike }

/** State of a space for the chosen window. */
export function spaceState(space) {
  if (space.status === 'OUT_OF_SERVICE') return 'offline'
  if (space.is_available) return 'free'
  if (space.status === 'OCCUPIED') return 'occupied'
  return 'reserved'
}

const STATE_STYLE = {
  free: 'border-free/40 bg-green-50 text-green-900 hover:border-free hover:bg-green-100 cursor-pointer',
  reserved: 'border-reserved/30 bg-blue-50 text-blue-900/70 cursor-not-allowed',
  occupied: 'border-occupied/30 bg-red-50 text-red-800/70 cursor-not-allowed',
  offline: 'border-navy-200 bg-[repeating-linear-gradient(45deg,#f1f5f9,#f1f5f9_4px,#e2e8f0_4px,#e2e8f0_8px)] text-navy-400 cursor-not-allowed',
}
const STATE_LABEL = { free: 'available', reserved: 'reserved for this period', occupied: 'occupied', offline: 'out of service' }

/** Clickable grid of spaces grouped by level. */
export default function SpaceGrid({ spaces, selectedId, onSelect }) {
  const levels = [...new Set(spaces.map((s) => s.level))].sort((a, b) => a - b)
  return (
    <div>
      <div className="mb-4 flex flex-wrap gap-x-4 gap-y-1 text-xs text-navy-600">
        <Legend color="bg-free" label="Available" />
        <Legend color="bg-reserved" label="Reserved" />
        <Legend color="bg-occupied" label="Occupied" />
        <Legend color="bg-offline" label="Out of service" />
        <span className="inline-flex items-center gap-1"><Accessibility className="size-3.5" /> PMR</span>
        <span className="inline-flex items-center gap-1"><Zap className="size-3.5" /> EV</span>
        <span className="inline-flex items-center gap-1"><Bike className="size-3.5" /> Moto</span>
      </div>
      {levels.map((level) => (
        <section key={level} className="mb-4 last:mb-0">
          {levels.length > 1 && (
            <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-navy-500">
              {level === 0 ? 'Ground level' : level > 0 ? `Level ${level}` : `Basement ${-level}`}
            </h4>
          )}
          <div className="grid grid-cols-[repeat(auto-fill,minmax(4.25rem,1fr))] gap-2" role="listbox" aria-label="Parking spaces">
            {spaces
              .filter((s) => s.level === level)
              .map((space) => {
                const state = spaceState(space)
                const Icon = TYPE_ICON[space.space_type]
                const isSelected = space.id === selectedId
                return (
                  <button
                    key={space.id}
                    type="button"
                    role="option"
                    aria-selected={isSelected}
                    aria-disabled={state !== 'free'}
                    disabled={state !== 'free'}
                    onClick={() => onSelect(space)}
                    title={`${space.code} · ${SPACE_TYPE_LABELS[space.space_type]} · ${STATE_LABEL[state]}`}
                    aria-label={`Space ${space.code}, ${SPACE_TYPE_LABELS[space.space_type]}, ${STATE_LABEL[state]}`}
                    className={`relative flex h-14 flex-col items-center justify-center rounded-lg border-2 text-xs font-semibold transition ${
                      isSelected ? 'border-navy-900 bg-navy-900 text-white shadow-md ring-2 ring-accent' : STATE_STYLE[state]
                    }`}
                  >
                    {Icon && <Icon className="mb-0.5 size-3.5" aria-hidden />}
                    {space.code}
                  </button>
                )
              })}
          </div>
        </section>
      ))}
    </div>
  )
}
