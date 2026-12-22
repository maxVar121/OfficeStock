import { useCallback, useEffect, useRef, useState } from 'react'
import { api, listAll } from './api'

export type Resource<T> = { data?: T; loading: boolean; error?: Error; retry: () => void }

export function useResource<T>(load: (signal: AbortSignal) => Promise<T>, enabled = true): Resource<T> {
  const [version, setVersion] = useState(0)
  const [state, setState] = useState<{ load: typeof load; version: number; data?: T; error?: Error }>()
  const retry = useCallback(() => setVersion(value => value + 1), [])
  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    load(controller.signal).then(data => {
      if (!controller.signal.aborted) setState({ load, version, data })
    }, (error: Error) => {
      if (!controller.signal.aborted) setState({ load, version, error })
    })
    return () => controller.abort()
  }, [load, enabled, version])
  if (!enabled) return { loading: false, retry }
  if (state?.load !== load || state.version !== version) return { loading: true, retry }
  return { loading: false, data: state.data, error: state.error, retry }
}

export function useApi<T>(path: string, token: string, enabled = true) {
  return useResource(useCallback((signal) => api<T>(path, { token, signal }), [path, token]), enabled)
}

export function useLookup<T>(path: string, token: string, enabled = true) {
  return useResource(useCallback((signal) => listAll<T>(path, token, signal), [path, token]), enabled)
}

export function useMutation() {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<Error>()
  const locked = useRef(false)
  const run = async (operation: () => Promise<void>) => {
    if (locked.current) return false
    locked.current = true
    setPending(true)
    setError(undefined)
    try {
      await operation()
      return true
    } catch (error) {
      setError(error instanceof Error ? error : new Error('Не удалось выполнить операцию.'))
      return false
    } finally {
      locked.current = false
      setPending(false)
    }
  }
  return { pending, error, run }
}
