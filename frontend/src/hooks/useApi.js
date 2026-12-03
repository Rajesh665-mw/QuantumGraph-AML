import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../services/api'

// Fetches `path` whenever it or `params` change. `enabled=false` skips the request.
export function useApi(path, params, enabled = true) {
  const [state, setState] = useState({ data: null, error: null, loading: enabled })
  const key = JSON.stringify([path, params, enabled])
  const tick = useRef(0)
  const [nonce, setNonce] = useState(0)
  useEffect(() => {
    if (!enabled || !path) { setState({ data: null, error: null, loading: false }); return }
    const id = ++tick.current
    setState((s) => ({ ...s, loading: true, error: null }))
    api.get(path, params)
      .then((data) => { if (id === tick.current) setState({ data, error: null, loading: false }) })
      .catch((error) => { if (id === tick.current) setState({ data: null, error, loading: false }) })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, nonce])
  const reload = useCallback(() => setNonce((n) => n + 1), [])
  return { ...state, reload }
}

export function useDebounced(value, ms = 300) {
  const [v, setV] = useState(value)
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t) }, [value, ms])
  return v
}
