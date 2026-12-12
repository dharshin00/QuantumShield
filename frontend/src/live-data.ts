import { useEffect, useState } from 'react'
import { api, ApiError } from './api'

const REFRESH_MS = 3_000

type Snapshot<T> = {
  path: string
  data: T | null
  error: string
  updatedAt: number | null
}

export function useData<T>(path: string, live = false) {
  const [snapshot, setSnapshot] = useState<Snapshot<T> | null>(null)
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    let pending = false

    async function load() {
      if (pending) return
      clearTimeout(timer)
      pending = true
      try {
        const data = await api<T>(path, { signal: controller.signal })
        if (!controller.signal.aborted) {
          setSnapshot({ path, data, error: '', updatedAt: Date.now() })
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          const error = err instanceof Error ? err.message : 'The request failed.'
          const canShowPrevious = !(err instanceof ApiError) || err.status >= 500
          setSnapshot(previous => canShowPrevious && previous?.path === path
            ? { ...previous, error }
            : { path, data: null, error, updatedAt: null })
        }
      } finally {
        pending = false
        if (live && !document.hidden && !controller.signal.aborted) {
          timer = setTimeout(load, REFRESH_MS)
        }
      }
    }

    function onVisibilityChange() {
      clearTimeout(timer)
      if (!document.hidden) void load()
    }

    if (live) document.addEventListener('visibilitychange', onVisibilityChange)
    if (!live || !document.hidden) void load()
    return () => {
      controller.abort()
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  }, [path, revision, live])

  const current = snapshot?.path === path ? snapshot : null
  return {
    data: current?.data ?? null,
    error: current?.error ?? '',
    updatedAt: current?.updatedAt ?? null,
    refresh: () => setRevision(value => value + 1),
  }
}
