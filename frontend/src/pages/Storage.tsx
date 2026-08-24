import { AlertTriangle, FolderOpen, HardDrive } from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import { ProgressBar } from '../components/feedback'
import { EmptyState } from '../components/feedback'

export default function Storage() {
  const { data, loading, error, refetch } = useApi(() => api.storage(), [])
  const settings = useApi(() => api.settings(), [])

  if (loading) return <div className="skeleton h-64 !rounded-2xl" />
  if (error || !data) {
    return <EmptyState icon={<HardDrive className="h-6 w-6" />} title="Could not read storage" hint={error ?? undefined} />
  }

  const usedPct = (data.used_bytes / data.total_bytes) * 100
  const dlPct = data.total_bytes ? ((data.downloaded_bytes ?? 0) / data.total_bytes) * 100 : 0

  return (
    <div className="max-w-3xl">
      <h1 className="text-2xl font-black tracking-tight">Storage</h1>
      <p className="text-sm text-zinc-500">Disk space for your download directory</p>

      {data.free_warning && (
        <div className="card !border-amber-500/40 !bg-amber-500/5 p-4 mt-5 flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-amber-400 shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-semibold text-amber-300">Low disk space</p>
            <p className="text-xs text-amber-200/70 mt-0.5">
              Fewer than 5 GB remain — clear old downloads or point the download directory
              at a bigger drive in Settings.
            </p>
          </div>
        </div>
      )}

      <div className="card p-6 mt-5">
        <div className="flex items-center gap-3">
          <FolderOpen className="h-5 w-5 text-kiwi-400" />
          <code className="text-xs font-mono text-zinc-300 break-all">{data.path}</code>
        </div>

        <div className="grid grid-cols-3 gap-4 mt-6 text-center">
          <Metric label="Used" value={data.used_human} />
          <Metric label="Free" value={data.free_human} highlight />
          <Metric label="Total" value={data.total_human} />
        </div>

        <div className="mt-6 space-y-4">
          <div>
            <div className="flex justify-between text-[11px] text-zinc-500 mb-1.5">
              <span>drive usage</span><span>{usedPct.toFixed(1)}%</span>
            </div>
            <ProgressBar value={usedPct} />
          </div>
          <div>
            <div className="flex justify-between text-[11px] text-zinc-500 mb-1.5">
              <span>KiwiHub downloads</span><span>{data.downloaded_human ?? '—'}</span>
            </div>
            <ProgressBar value={dlPct} />
          </div>
        </div>

        <div className="grid sm:grid-cols-2 gap-3 mt-6 text-xs text-zinc-400">
          <div className="rounded-xl bg-zinc-800/30 px-4 py-3">
            <p className="text-zinc-500 text-[10px] uppercase tracking-wider font-bold">Download directory</p>
            <p className="font-mono break-all mt-1 text-zinc-300">{settings.data?.download_dir ?? data.path}</p>
          </div>
          <div className="rounded-xl bg-zinc-800/30 px-4 py-3">
            <p className="text-zinc-500 text-[10px] uppercase tracking-wider font-bold">Size limit per file</p>
            <p className="font-mono mt-1 text-zinc-300">
              {data.max_file_size_gb && data.max_file_size_gb > 0 ? `${data.max_file_size_gb} GB` : 'unlimited'}
            </p>
          </div>
        </div>

        <p className="text-[11px] text-zinc-600 mt-5">
          Before every download KiwiHub checks that the expected size (plus a safety margin)
          fits on the drive — if not, the download refuses to start with a clear message.
        </p>
      </div>
    </div>
  )
}

function Metric({ label, value, highlight }: { label: string; value: string; highlight?: boolean }) {
  return (
    <div>
      <p className="text-[10px] uppercase tracking-widest text-zinc-500 font-bold">{label}</p>
      <p className={`text-xl font-black mt-1 ${highlight ? 'text-kiwi-300' : 'text-zinc-100'}`}>{value}</p>
    </div>
  )
}
