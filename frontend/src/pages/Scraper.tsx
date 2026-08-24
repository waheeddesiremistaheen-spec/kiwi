import { useEffect, useRef, useState } from 'react'
import { Play, Shuffle, Square, Terminal } from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import type { ScrapeStatus } from '../types'
import { EmptyState } from '../components/feedback'
import { useToast } from '../hooks/useToast'

const SEED_DEMO = { id: '', name: '— choose a source —' }

export default function Scraper() {
  const sources = useApi(() => api.sources(), [])
  const { push } = useToast()
  const [status, setStatus] = useState<ScrapeStatus | null>(null)
  const [sourceId, setSourceId] = useState('')
  const [url, setUrl] = useState('')
  const [pages, setPages] = useState(100)
  const [delay, setDelay] = useState(2)
  const [concurrency, setConcurrency] = useState(2)
  const [starting, setStarting] = useState(false)
  const logRef = useRef<HTMLDivElement>(null)

  // poll live status while a run is active
  useEffect(() => {
    let alive = true
    const tick = async () => {
      try {
        const s = await api.scraperStatus()
        if (alive) setStatus(s)
      } catch { /* ignore */ }
    }
    void tick()
    const interval = window.setInterval(tick, 1000)
    return () => {
      alive = false
      window.clearInterval(interval)
    }
  }, [])

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight })
  }, [status?.log?.length])

  const start = async () => {
    if (!sourceId) {
      push('error', 'Pick a source first')
      return
    }
    setStarting(true)
    try {
      const s = await api.scraperStart({
        source_id: sourceId,
        url: url || undefined,
        max_pages: pages,
        delay_seconds: delay,
        concurrency,
      })
      setStatus({ ...s, log: s.log ?? [] })
      push('success', 'Scrape started')
    } catch (e) {
      push('error', e instanceof Error ? e.message : 'Could not start')
    } finally {
      setStarting(false)
    }
  }

  const enabledSources = sources.data?.sources ?? []
  const selected = enabledSources.find((s) => s.id === sourceId)
  const running = !!status?.running

  return (
    <div className="max-w-4xl">
      <h1 className="text-2xl font-black tracking-tight">Scraper</h1>
      <p className="text-sm text-zinc-500">
        Import catalog entries from sources you are <span className="text-kiwi-300">authorized</span> to use.
        robots.txt and per-request delays are honoured; the scraper never leaves each source's allowed domains.
      </p>

      <div className="card p-5 mt-6 space-y-4">
        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="label">Source</label>
            <select className="input" value={sourceId} onChange={(e) => {
              setSourceId(e.target.value)
              const src = enabledSources.find((s) => s.id === e.target.value)
              setUrl(src?.base_url?.startsWith('http') ? src.base_url : '')
            }}>
              <option value={SEED_DEMO.id}>{SEED_DEMO.name}</option>
              {enabledSources.filter((s) => s.enabled).map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            {selected?.kind === 'local' && (
              <p className="text-[11px] text-kiwi-300/80 mt-1.5">
                Local source — refreshes the built-in catalog without any web requests.
              </p>
            )}
          </div>
          <div>
            <label className="label">Source URL (start page)</label>
            <input className="input font-mono !text-xs" value={url} onChange={(e) => setUrl(e.target.value)}
                   placeholder="https://authorized-source.example/games" disabled={selected?.kind === 'local'} />
          </div>
        </div>

        <div className="grid grid-cols-3 gap-4">
          <div>
            <label className="label">Pages</label>
            <input className="input" type="number" min={1} max={1000} value={pages}
                   onChange={(e) => setPages(Number(e.target.value))} />
          </div>
          <div>
            <label className="label">Delay (seconds)</label>
            <input className="input" type="number" min={0} step={0.5} value={delay}
                   onChange={(e) => setDelay(Number(e.target.value))} />
          </div>
          <div>
            <label className="label">Concurrency</label>
            <input className="input" type="number" min={1} max={8} value={concurrency}
                   onChange={(e) => setConcurrency(Number(e.target.value))} />
          </div>
        </div>

        <div className="flex gap-2 justify-end pt-1">
          {running ? (
            <button className="btn-danger" onClick={async () => {
              await api.scraperCancel()
              push('info', 'Cancelling…')
            }}>
              <Square className="h-4 w-4" /> Cancel run
            </button>
          ) : (
            <button className="btn-primary" onClick={start} disabled={starting}>
              <Play className="h-4 w-4" /> {starting ? 'Starting…' : 'Start scrape'}
            </button>
          )}
        </div>
      </div>

      {/* stats */}
      {status && (
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 mt-6">
          <Stat label="Pages scanned" value={status.pages_scanned ?? 0} />
          <Stat label="Items found" value={status.items_found ?? 0} />
          <Stat label="New items" value={status.new_items ?? 0} accent />
          <Stat label="Updated" value={status.updated_items ?? 0} />
          <Stat label="Errors" value={status.errors ?? 0} danger={!!status.errors} />
        </div>
      )}

      {/* live log */}
      <div className="card mt-6 overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3 border-b border-zinc-800">
          <h2 className="section-title !text-base"><Terminal className="h-4 w-4 text-kiwi-400" /> Live log</h2>
          {status && (
            <span className={`chip ${running ? '!text-kiwi-300 !border-kiwi-400/40' : ''}`}>
              {running ? 'running' : status.status}
            </span>
          )}
        </div>
        <div ref={logRef} className="h-72 overflow-y-auto px-4 py-3 font-mono text-[11.5px] leading-relaxed bg-zinc-950/60">
          {status?.error_message && (
            <p className="text-red-400 mb-2">ERROR: {status.error_message}</p>
          )}
          {(status?.log ?? []).length === 0 ? (
            <p className="text-zinc-600">No output yet — configure a source and press “Start scrape”.</p>
          ) : (
            status!.log.map((line, i) => (
              <p key={i} className="text-zinc-300">
                <span className="text-zinc-600">[{line.t}]</span> {line.msg}
              </p>
            ))
          )}
        </div>
      </div>

      {enabledSources.length === 0 && (
        <div className="mt-6">
          <EmptyState icon={<Shuffle className="h-6 w-6" />} title="No sources registered"
                      hint="Add an authorized source on the Sources page first." />
        </div>
      )}
    </div>
  )
}

function Stat({ label, value, accent, danger }: {
  label: string; value: number; accent?: boolean; danger?: boolean
}) {
  return (
    <div className="card p-4">
      <p className="text-[10px] uppercase tracking-widest text-zinc-500 font-bold">{label}</p>
      <p className={`text-2xl font-black mt-1 ${accent ? 'text-kiwi-300' : danger ? 'text-red-400' : 'text-zinc-100'}`}>
        {value.toLocaleString()}
      </p>
    </div>
  )
}
