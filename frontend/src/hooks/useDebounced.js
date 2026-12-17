import { useEffect, useState } from 'react'

export function useDebounced(value, delay = 300) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(t)
  }, [value, delay])
  return debounced
}

/** Call `fn` every `ms` while the tab is visible. */
export function useInterval(fn, ms) {
  useEffect(() => {
    if (!ms) return
    const id = setInterval(() => document.visibilityState === 'visible' && fn(), ms)
    return () => clearInterval(id)
  }, [fn, ms])
}
