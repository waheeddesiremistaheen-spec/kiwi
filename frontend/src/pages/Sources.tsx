import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, Server, ShieldCheck, Trash2 } from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import type { Source } from '../types'
import { EmptyState } from '../components/feedback'
import { useToast } from '../hooks/useToast'
import { timeAgo } from '../services/format'

export default function Sources() {
  const { data, loading, error, refetch } = useApi(() => api.sources(), [])
  const { push } = useToast()
  const [adding, setAdding] = useState(false)
  const [name, setName] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [domains, setDomains] = useState('')
  const [license, setLicense] = useState('authorized')
  const [notes, setNotes] = useState('')
  const [saving, setSaving] = useState(false)

  const add = async () => {
    setSaving(true)
    try {
      await api.createSource({
        name,
        base_url: baseUrl,
        allowed_domains: domains.split(',').map((d) => d.trim()).filter(Boolean),
        license_status: license,
        notes: notes || undefined,
      })
      push('success', `Source “${name}” registered`)
      setName(''); setBaseUrl(''); setDomains(''); setNotes('')
      setAdding(false)
      await refetch()
    } catch (e) {
      push('error', e instanceof Error ? e.message : 'Could not add source')
    } finally {
      setSaving(false)
    }
  }

  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn()
      push('success', ok)
      await refetch()
    } catch (e) {
      push('error', e instanceof Error ? e.message : 'Failed')
    }
  }

  return (
    <div className="max-w-4xl">
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-2xl font-black tracking-tight">Sources</h1>
          <p className="text-sm text-zinc-500">
            Authorized content providers. Each source declares the domains the scraper and
            downloader are allowed to touch.
          </p>
        </div>
        <button className="btn-primary" onClick={() => setAdding(!adding)}>
          <Plus className="h-4 w-4" /> Add source
        </button>
      </div>

      {adding && (
        <div className="card p-5 mt-6 space-y-4 animate-slideUp">
          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label className="label">Name</label>
              <input className="input" value={name} onChange={(e) => setName(e.target.value)}
                     placeholder="My studio's official mirror" />
            </div>
            <div>
              <label className="label">Base URL</label>
              <input className="input font-mono !text-xs" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)}
                     placeholder="https://files.mystudio.example" />
            </div>
          </div>
          <div>
            <label className="label">Allowed domains (comma separated)</label>
            <input className="input font-mono !text-xs" value={domains} onChange={(e) => setDomains(e.target.value)}
                   placeholder="files.mystudio.example, cdn.mystudio.example" />
          </div>
          <div className="grid sm:grid-cols-[200px_1fr] gap-4">
            <div>
              <label className="label">License status</label>
              <select className="input" value={license} onChange={(e) => setLicense(e.target.value)}>
                <option value="authorized">authorized</option>
                <option value="owned">owned</option>
                <option value="open-source">open-source</option>
                <option value="public-domain">public-domain</option>
              </select>
            </div>
            <div>
              <label className="label">Notes (optional)</label>
              <input className="input" value={notes} onChange={(e) => setNotes(e.target.value)}
                     placeholder="e.g. permission email from 2026-01" />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button className="btn-ghost" onClick={() => setAdding(false)}>Cancel</button>
            <button className="btn-primary" disabled={!name || !baseUrl || saving} onClick={add}>
              Register source
            </button>
          </div>
          <p className="text-[11px] text-zinc-600">
            Only register sources whose content you own, are licensed to redistribute, or that
            are legally redistributable. The generic scraper adapter reads JSON-LD/OpenGraph
            metadata; for custom page structures add a Python adapter in
            <code className="mx-1 text-kiwi-300/80">backend/app/scraper/sources/</code>.
          </p>
        </div>
      )}

      <div className="mt-6 space-y-3">
        {loading ? (
          Array.from({ length: 3 }).map((_, i) => <div key={i} className="skeleton h-28" />)
        ) : error ? (
          <EmptyState icon={<Server className="h-6 w-6" />} title="Could not load sources" hint={error} />
        ) : (data?.sources ?? []).length === 0 ? (
          <EmptyState icon={<Server className="h-6 w-6" />} title="No sources yet" hint="Add your first authorized source above." />
        ) : (
          data!.sources.map((s) => <SourceRow key={s.id} source={s}
            onToggle={(enabled) => act(() => api.updateSource(s.id, { enabled }), enabled ? 'Enabled' : 'Disabled')}
            onDelete={() => act(() => api.deleteSource(s.id), 'Deleted')} />)
        )}
      </div>
    </div>
  )
}

function SourceRow({ source, onToggle, onDelete }: {
  source: Source; onToggle: (enabled: boolean) => void; onDelete: () => void
}) {
  return (
    <div className="card p-4 flex items-start gap-4">
      <div className={`h-10 w-10 rounded-xl grid place-items-center shrink-0 ${
        source.enabled ? 'bg-kiwi-400/15 text-kiwi-300' : 'bg-zinc-800 text-zinc-500'
      }`}>
        <Server className="h-5 w-5" />
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <h3 className="font-semibold text-sm">{source.name}</h3>
          <span className={`chip ${source.enabled ? '!text-kiwi-300 !border-kiwi-400/40' : 'opacity-60'}`}>
            {source.enabled ? 'enabled' : 'disabled'}
          </span>
          <span className="chip">{source.kind}</span>
          <span className="chip flex items-center gap-1">
            <ShieldCheck className="h-3 w-3" /> {source.license_status}
          </span>
        </div>
        {source.base_url && source.base_url.startsWith('http') && (
          <p className="text-[11px] font-mono text-zinc-500 mt-1 truncate">{source.base_url}</p>
        )}
        <div className="flex flex-wrap gap-1 mt-2">
          {source.allowed_domains.map((d) => <span key={d} className="chip !text-[10px] font-mono">{d}</span>)}
        </div>
        {source.notes && <p className="text-[11px] text-zinc-600 mt-2">{source.notes}</p>}
        <p className="text-[11px] text-zinc-600 mt-2">
          last scraped {timeAgo(source.last_scraped_at)} ·{' '}
          <Link to="/scraper" className="text-kiwi-400/80 hover:underline">run a scrape</Link>
        </p>
      </div>
      <div className="flex flex-col gap-2 shrink-0">
        <button className={source.enabled ? 'btn-ghost' : 'btn-primary'} onClick={() => onToggle(!source.enabled)}>
          {source.enabled ? 'Disable' : 'Enable'}
        </button>
        {source.id !== 'demo-local' && (
          <button className="btn-danger" onClick={onDelete}>
            <Trash2 className="h-4 w-4" />
          </button>
        )}
      </div>
    </div>
  )
}
