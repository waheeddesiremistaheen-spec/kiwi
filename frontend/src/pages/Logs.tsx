import { useEffect, useState } from 'react'
import { RefreshCw, ScrollText } from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import { EmptyState } from '../components/feedback'

export default function Logs() {
  const files = useApi(() => api.logs(), [])
  const [active, setActive] = useState('application.log')
  const [lines, setLines] = useState<Record<string, unknown>[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = async (name: string) => {
    setLoading(true)
    setError(null)
    try {
      const res = await api.logTail(name, 300)
      setLines(res.lines)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not read log')
      setLines([])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load(active)
    const interval = window.setInterval(() => void load(active), 4000)
    return () => window.clearInterval(interval)
  }, [active])

  return (
    <div>
      <div className="flex items-end justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-black tracking-tight">Logs</h1>
          <p className="text-sm text-zinc-500 font-mono">{files.data?.dir}</p>
        </div>
        <button className="btn-ghost" onClick={() => void load(active)}>
          <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      <div className="flex gap-2 mt-5 flex-wrap">
        {(files.data?.files ?? []).map((f) => (
          <button
            key={f.name}
            onClick={() => setActive(f.name)}
            className={`chip !text-xs !px-3 !py-1.5 ${active === f.name ? '!bg-kiwi-400/15 !text-kiwi-300 !border-kiwi-400/40' : 'hover:!bg-zinc-700/60'}`}
          >
            {f.name} <span className="opacity-50">{(f.size_bytes / 1024).toFixed(0)} KB</span>
          </button>
        ))}
      </div>

      <div className="card mt-5 overflow-hidden">
        <div className="h-[60vh] overflow-auto px-4 py-3 font-mono text-[11.5px] leading-relaxed bg-zinc-950/60">
          {error ? (
            <p className="text-red-400">{error}</p>
          ) : lines.length === 0 ? (
            <EmptyState icon={<ScrollText className="h-6 w-6" />} title="Log is empty" hint="New entries appear here automatically (auto-refresh every 4s)." />
          ) : (
            lines.map((l, i) => {
              const entry = l as { ts?: string; level?: string; logger?: string; message?: string; [k: string]: unknown }
              const isErr = (entry.level ?? '').startsWith('ERROR') || (entry.level ?? '').startsWith('WARNING')
              return (
                <p key={i} className={isErr ? 'text-red-300/90' : 'text-zinc-300'}>
                  {entry.ts && <span className="text-zinc-600">{entry.ts} </span>}
                  {entry.level && <span className={isErr ? 'text-red-400' : 'text-kiwi-400/80'}>{entry.level.padEnd(7)}</span>}
                  {entry.logger && <span className="text-zinc-600"> {entry.logger} </span>}
                  {entry.message ?? JSON.stringify(entry)}
                </p>
              )
            })
          )}
        </div>
      </div>
    </div>
  )
}
