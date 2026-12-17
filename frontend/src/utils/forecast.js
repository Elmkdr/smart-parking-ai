/** Names of the car parks with real recorded history (the forecaster's series). */
export const SERIES_NAMES = {
  'cnr-ext': 'CNR-EXT (Pisa, Italy)',
  'pklot-pucpr': 'PKLot PUCPR (Curitiba, Brazil)',
  'pklot-ufpr04': 'PKLot UFPR04 (Curitiba, Brazil)',
  'pklot-ufpr05': 'PKLot UFPR05 (Curitiba, Brazil)',
}

export const seriesName = (s) => SERIES_NAMES[s] ?? s

/** Minutes since midnight -> "HH:MM". */
export const hhmm = (m) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`

/** Model keys look like "B1 car park × day type × slot": short code + description. */
export function modelLabel(key) {
  const m = /^(B\d)\s+(.*)$/.exec(key ?? '')
  if (m) return { code: m[1], description: `average per ${m[2]}` }
  if (/weather/.test(key ?? '')) return { code: key, description: 'gradient-boosted trees + observed weather (analysis only)' }
  return { code: key, description: 'gradient-boosted trees (car park, day of week, time of day)' }
}
