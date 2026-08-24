import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUp, ListMusic, Pause, RotateCcw } from 'lucide-react'
import { useDownloadList, useDownloads } from '../hooks/DownloadsProvider'
import DownloadRow from '../components/DownloadRow'
import { EmptyState } from '../components/feedback'
import { api } from '../services/api'
import { useToast } from '../hooks/useToast'

const GROUPS: { key: string; title: string; statuses: string[] }[] = [
  { key: 'active', title: 'Active', statuses: ['queued', 'connecting', 'downloading', 'waiting_network', 'retrying', 'verifying', 'paused'] },
  { key: 'completed', title: 'Completed', statuses: ['completed'] },
  { key: 'problems', title: 'Needs attention', statuses: ['failed', 'verification_failed', 'cancelled'] },
]

export default function Downloads() {
  const all = useDownloadList()
  const { refresh } = useDownloads()
  const { push } = useToast()
  const [filter, setFilter] = useState('')

  const items = filter ? all.filter((d) => d.status === filter) : all
  const failedCount = all.filter((d) => ['failed', 'verification_failed', 'cancelled'].includes(d.status)).length

  const moveUp = async (id: string) => {
    const queued = all.filter((d) => d.status === 'queued')
    const idx = queued.findIndex((d) => d.download_id === id)
    if (idx <= 0) return
    const reordered = [queued[idx - 1], queued[idx], ...queued.filter((_, i) => i !== idx && i !== idx - 1)]
    try {
      await api.reorder(reordered.map((d) => d.download_id))
      push('success', 'Moved up in the queue')
      void refresh()
    } catch (e) {
      push('error', e instanceof Error ? e.message : 'Reorder failed')
    }
  }

  return (
    <div>
      <div className="flex items-end justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-black tracking-tight">Downloads</h1>
          <p className="text-sm text-zinc-500">
            Backend-managed — they keep going through refreshes and app restarts
          </p>
        </div>
        <div className="flex gap-2">
          {failedCount > 0 && (
            <button
              className="btn-ghost"
              onClick={async () => {
                const r = await api.retryFailed()
                push('success', `Retrying ${r.retried} download(s)`)
                void refresh()
              }}
            >
              <RotateCcw className="h-4 w-4" /> Retry failed ({failedCount})
            </button>
          )}
          <button
            className="btn-ghost"
            onClick={async () => {
              await api.pauseAll()
              push('info', 'Pausing all downloads')
              void refresh()
            }}
          >
            <Pause className="h-4 w-4" /> Pause all
          </button>
        </div>
      </div>

      <div className="flex gap-2 mt-5 flex-wrap">
        <FilterChip label="All" active={!filter} onClick={() => setFilter('')} count={all.length} />
        {GROUPS.map((g) => {
          const count = all.filter((d) => g.statuses.includes(d.status)).length
          return <FilterChip key={g.key} label={g.title} active={filter === g.key} count={count}
                             onClick={() => setFilter(filter === g.key ? '' : g.key)} />
        })}
      </div>

      {all.length === 0 ? (
        <div className="mt-6">
          <EmptyState
            icon={<ListMusic className="h-6 w-6" />}
            title="No downloads yet"
            hint="Pick something from your library — the download runs in the backend with pause, resume and checksum verification."
            action={<Link to="/games" className="btn-primary">Browse games</Link>}
          />
        </div>
      ) : (
        <div className="mt-6 space-y-8">
          {GROUPS.map((group) => {
            if (filter && filter !== group.key) return null
            const rows = items.filter((d) => group.statuses.includes(d.status))
            if (rows.length === 0 && !filter) return null
            return (
              <section key={group.key}>
                <h2 className="text-xs font-bold uppercase tracking-widest text-zinc-500 border-b border-zinc-800 pb-2 mb-4">
                  {group.title} · {rows.length}
                </h2>
                {rows.length === 0 ? (
                  <p className="text-sm text-zinc-600">Nothing here.</p>
                ) : (
                  <div className="space-y-3">
                    {rows.map((d) => (
                      <div key={d.download_id} className="relative">
                        <DownloadRow dl={d} />
                        {d.status === 'queued' && (
                          <button
                            onClick={() => moveUp(d.download_id)}
                            className="absolute -left-9 top-1/2 -translate-y-1/2 h-7 w-7 rounded-lg bg-zinc-800 hover:bg-zinc-700 border border-zinc-700 grid place-items-center text-zinc-400"
                            title="Move up in queue"
                          >
                            <ArrowUp className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>
            )
          })}
        </div>
      )}
    </div>
  )
}

function FilterChip({ label, active, count, onClick }: {
  label: string; active: boolean; count: number; onClick: () => void
}) {
  return (
    <button
      onClick={onClick}
      className={`chip !text-xs !px-3 !py-1.5 transition-colors ${
        active ? '!bg-kiwi-400/15 !text-kiwi-300 !border-kiwi-400/40' : 'hover:!bg-zinc-700/60'
      }`}
    >
      {label} <span className="opacity-60">{count}</span>
    </button>
  )
}
