import { useEffect, useState } from 'react'

/**
 * Load an authenticated image as a Blob and expose an object URL for <img>
 * (an <img src> cannot send the bearer token). The URL is revoked on change/unmount.
 */
export function useBlobUrl(loader, deps = []) {
  const [state, setState] = useState({ url: null, error: null, loading: false })
  useEffect(() => {
    let url = null
    let cancelled = false
    if (!loader) {
      setState({ url: null, error: null, loading: false })
      return undefined
    }
    setState((s) => ({ ...s, loading: true, error: null }))
    loader()
      .then((b) => {
        if (cancelled) return
        url = URL.createObjectURL(b)
        setState({ url, error: null, loading: false })
      })
      .catch((error) => !cancelled && setState({ url: null, error, loading: false }))
    return () => {
      cancelled = true
      if (url) URL.revokeObjectURL(url)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  return state
}
