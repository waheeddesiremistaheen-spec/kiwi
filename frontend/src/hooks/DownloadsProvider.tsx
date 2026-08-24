import {
  createContext, useCallback, useContext, useEffect, useMemo, useRef, useState,
} from 'react'
import type { DownloadItem } from '../types'
import { api } from '../services/api'

interface DownloadsState {
  items: Record<string, DownloadItem>
  order: string[]
  connected: boolean
  refresh: () => Promise<void>
}

const DownloadsCtx = createContext<DownloadsState | null>(null)

export function DownloadsProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<Record<string, DownloadItem>>({})
  const [order, setOrder] = useState<string[]>([])
  const [connected, setConnected] = useState(false)
  const wsRef = useRef<WebSocket | null>(null)
  const retryRef = useRef(0)
  const timerRef = useRef<number | null>(null)

  const applySnapshot = useCallback((list: DownloadItem[]) => {
    setItems((prev) => {
      const next: Record<string, DownloadItem> = { ...prev }
      for (const d of list) next[d.download_id] = d
      return next
    })
    setOrder(list.map((d) => d.download_id))
  }, [])

  const refresh = useCallback(async () => {
    try {
      const data = await api.downloads()
      applySnapshot(data.downloads)
    } catch {
      /* offline — ws/poll will recover */
    }
  }, [applySnapshot])

  useEffect(() => {
    let closed = false

    const connect = () => {
      const proto = location.protocol === 'https:' ? 'wss' : 'ws'
      const ws = new WebSocket(`${proto}://${location.host}/ws/downloads`)
      wsRef.current = ws

      ws.onopen = () => {
        if (closed) return
        setConnected(true)
        retryRef.current = 0
      }
      ws.onmessage = (ev) => {
        try {
          const payload = JSON.parse(ev.data)
          if (payload.type === 'snapshot' && Array.isArray(payload.data)) {
            applySnapshot(payload.data)
          } else if (payload.type === 'update' && payload.data?.download_id) {
            const d: DownloadItem = payload.data
            setItems((prev) => {
              if (!prev[d.download_id]) setOrder((o) => [d.download_id, ...o])
              return { ...prev, [d.download_id]: d }
            })
          }
        } catch {
          /* ignore malformed frames */
        }
      }
      ws.onclose = () => {
        if (closed) return
        setConnected(false)
        const delay = Math.min(15000, 1000 * 2 ** retryRef.current)
        retryRef.current += 1
        timerRef.current = window.setTimeout(connect, delay)
        // fall back to polling while disconnected
        void refresh()
      }
      ws.onerror = () => ws.close()
    }

    connect()
    void refresh()
    const poll = window.setInterval(() => {
      if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) void refresh()
    }, 4000)

    return () => {
      closed = true
      if (timerRef.current) window.clearTimeout(timerRef.current)
      window.clearInterval(poll)
      wsRef.current?.close()
    }
  }, [applySnapshot, refresh])

  const value = useMemo<DownloadsState>(
    () => ({ items, order, connected, refresh }),
    [items, order, connected, refresh],
  )

  return <DownloadsCtx.Provider value={value}>{children}</DownloadsCtx.Provider>
}

export function useDownloads(): DownloadsState {
  const ctx = useContext(DownloadsCtx)
  if (!ctx) throw new Error('useDownloads must be used inside DownloadsProvider')
  return ctx
}

export function useDownloadList(): DownloadItem[] {
  const { items, order } = useDownloads()
  return order.map((id) => items[id]).filter(Boolean)
}
