import { useCallback, useEffect, useRef, useState } from 'react'

/**
 * Run an async loader and expose { data, error, loading, reload }.
 * Re-runs when `deps` change; ignores results of outdated calls (no race
 * between a slow old request and a fast new one).
 */
export function useAsync(loader, deps = [], { enabled = true } = {}) {
  const [state, setState] = useState({ data: undefined, error: null, loading: enabled })
  const callId = useRef(0)

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(loader, deps)

  const reload = useCallback(
    async ({ silent = false } = {}) => {
      const id = ++callId.current
      if (!silent) setState((s) => ({ ...s, loading: true, error: null }))
      try {
        const data = await run()
        if (id === callId.current) setState({ data, error: null, loading: false })
        return data
      } catch (error) {
        if (id === callId.current) setState((s) => ({ ...s, error, loading: false }))
        return undefined
      }
    },
    [run],
  )

  useEffect(() => {
    if (enabled) reload()
  }, [reload, enabled])

  return { ...state, reload, setData: (data) => setState((s) => ({ ...s, data })) }
}
