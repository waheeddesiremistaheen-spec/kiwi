import { useEffect, useState } from 'react'
import { Save, Settings as SettingsIcon, ShieldAlert } from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import { EmptyState } from '../components/feedback'
import { useToast } from '../hooks/useToast'
import type { Settings as SettingsT } from '../types'

export default function Settings() {
  const { data, loading, error, refetch } = useApi(() => api.settings(), [])
  const { push } = useToast()
  const [form, setForm] = useState<Partial<SettingsT>>({})
  const [token, setToken] = useState(localStorage.getItem('kh_admin_token') ?? '')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (data) {
      setForm({
        download_dir: data.download_dir,
        max_concurrent_downloads: data.max_concurrent_downloads,
        max_file_size_gb: data.max_file_size_gb,
        allow_local_hosts: data.allow_local_hosts,
        extra_allowed_hosts: data.extra_allowed_hosts,
        verify_checksums: data.verify_checksums,
        scraper_default_delay_seconds: data.scraper_default_delay_seconds,
        scraper_default_concurrency: data.scraper_default_concurrency,
      })
    }
  }, [data])

  if (loading) return <div className="skeleton h-96 !rounded-2xl" />
  if (error || !data) {
    return <EmptyState icon={<SettingsIcon className="h-6 w-6" />} title="Could not load settings" hint={error ?? undefined} />
  }

  const set = <K extends keyof SettingsT>(key: K, value: SettingsT[K]) =>
    setForm((f) => ({ ...f, [key]: value }))

  const save = async () => {
    setSaving(true)
    try {
      await api.updateSettings(form)
      localStorage.setItem('kh_admin_token', token)
      push('success', 'Settings saved')
      await refetch()
    } catch (e) {
      push('error', e instanceof Error ? e.message : 'Save failed')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="max-w-3xl">
      <h1 className="text-2xl font-black tracking-tight">Settings</h1>
      <p className="text-sm text-zinc-500">Downloader behaviour, security and scraping defaults</p>

      <div className="card p-5 mt-6 space-y-6">
        <h2 className="section-title !text-base">Downloader</h2>

        <div>
          <label className="label">Download directory</label>
          <input className="input font-mono !text-xs" value={form.download_dir ?? ''}
                 onChange={(e) => set('download_dir', e.target.value)}
                 placeholder="C:\Games\Downloads" />
          <p className="text-[11px] text-zinc-600 mt-1.5">
            New downloads land here. Already-running downloads keep their original path.
          </p>
        </div>

        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="label">Maximum simultaneous downloads</label>
            <div className="flex gap-2">
              {[1, 2, 3, 4, 5].map((n) => (
                <button key={n}
                        onClick={() => set('max_concurrent_downloads', n)}
                        className={`btn !px-4 flex-1 ${form.max_concurrent_downloads === n ? 'btn-primary' : 'btn-ghost'}`}>
                  {n}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className="label">Maximum file size (GB, 0 = unlimited)</label>
            <input className="input" type="number" min={0} step={0.5}
                   value={form.max_file_size_gb ?? 0}
                   onChange={(e) => set('max_file_size_gb', Number(e.target.value))} />
          </div>
        </div>

        <Toggle label="Verify SHA-256 checksums"
                 hint="Strongly recommended — a file is only marked complete after its checksum matches."
                 checked={!!form.verify_checksums}
                 onChange={(v) => set('verify_checksums', v)} />
        <h2 className="section-title !text-base pt-2 border-t border-zinc-800">Security</h2>
        <Toggle label="Allow localhost / private-network sources"
                 hint="Needed for the built-in demo catalog. Turn off when all your sources are remote."
                 checked={!!form.allow_local_hosts}
                 onChange={(v) => set('allow_local_hosts', v)} />

        <div>
          <label className="label">Extra allowed download hosts</label>
          <input className="input font-mono !text-xs" value={form.extra_allowed_hosts ?? ''}
                 onChange={(e) => set('extra_allowed_hosts', e.target.value)}
                 placeholder="cdn.mydomain.com, *.files.example.org" />
          <p className="text-[11px] text-zinc-600 mt-1.5">
            Comma-separated. Downloads are only allowed from registered source domains, this backend and these hosts.
          </p>
        </div>

        <div>
          <label className="label">Admin token (for this browser)</label>
          <input className="input font-mono !text-xs" value={token}
                 onChange={(e) => setToken(e.target.value)}
                 placeholder="only needed if KH_ADMIN_TOKEN is set on the backend" />
          <p className="text-[11px] text-zinc-600 mt-1.5 flex items-center gap-1.5">
            <ShieldAlert className="h-3.5 w-3.5 text-amber-400" />
            {data.admin_auth_enabled
              ? 'The backend requires a token for admin actions — paste it here.'
              : 'Auth is disabled (single-user local mode). Set KH_ADMIN_TOKEN in backend/.env to enable.'}
          </p>
        </div>

        <h2 className="section-title !text-base pt-2 border-t border-zinc-800">Scraper defaults</h2>
        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="label">Default delay between requests (s)</label>
            <input className="input" type="number" min={0} step={0.5}
                   value={form.scraper_default_delay_seconds ?? 2}
                   onChange={(e) => set('scraper_default_delay_seconds', Number(e.target.value))} />
          </div>
          <div>
            <label className="label">Default concurrency</label>
            <input className="input" type="number" min={1} max={8}
                   value={form.scraper_default_concurrency ?? 2}
                   onChange={(e) => set('scraper_default_concurrency', Number(e.target.value))} />
          </div>
        </div>

        <div className="pt-2 border-t border-zinc-800 flex justify-end">
          <button onClick={save} disabled={saving} className="btn-primary">
            <Save className="h-4 w-4" /> {saving ? 'Saving…' : 'Save settings'}
          </button>
        </div>
      </div>
    </div>
  )
}

function Toggle({ label, hint, checked, onChange }: {
  label: string; hint: string; checked: boolean; onChange: (v: boolean) => void
}) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div>
        <p className="text-sm font-medium text-zinc-200">{label}</p>
        <p className="text-[11px] text-zinc-500 mt-0.5 max-w-md">{hint}</p>
      </div>
      <button
        role="switch"
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        className={`h-6 w-11 rounded-full transition-colors relative shrink-0 ${checked ? 'bg-kiwi-400' : 'bg-zinc-700'}`}
      >
        <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-zinc-950 transition-all ${checked ? 'left-[22px]' : 'left-0.5'}`} />
      </button>
    </div>
  )
}
