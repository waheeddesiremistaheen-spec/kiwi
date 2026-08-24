import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, FolderOpen, Link2 } from 'lucide-react'
import { useDownloads } from '../hooks/DownloadsProvider'
import DownloadRow from '../components/DownloadRow'
import { EmptyState } from '../components/feedback'

export default function DownloadDetail() {
  const { id } = useParams<{ id: string }>()
  const { items } = useDownloads()
  const dl = id ? items[id] : undefined

  if (!dl) {
    return (
      <EmptyState
        icon={<FolderOpen className="h-6 w-6" />}
        title="Download not found"
        hint="It may have been removed from the history."
        action={<Link to="/downloads" className="btn-ghost"><ArrowLeft className="h-4 w-4" /> Back to downloads</Link>}
      />
    )
  }

  const rows: [string, string][] = [
    ['Status', dl.status.replace('_', ' ')],
    ['File', dl.filename],
    ['Saved to', dl.file_path],
    ['Source URL', dl.url],
    ['Downloaded', `${dl.downloaded_bytes.toLocaleString()} bytes`],
    ['Total size', dl.total_bytes !== null ? `${dl.total_bytes.toLocaleString()} bytes` : 'unknown'],
    ['Progress', `${dl.progress.toFixed(2)}%`],
    ['Resume support', dl.accept_ranges === null || dl.accept_ranges === undefined ? 'checking…' : dl.accept_ranges ? 'server supports Range requests' : 'server does NOT support resume'],
    ['Expected SHA-256', dl.expected_sha256 ?? 'not provided'],
    ['Attempts', String(dl.attempt)],
    ['Created', dl.created_at ?? '—'],
    ['Finished', dl.completed_at ?? '—'],
  ]

  return (
    <div>
      <Link to="/downloads" className="text-xs text-zinc-500 hover:text-kiwi-300 inline-flex items-center gap-1 mb-4 transition-colors">
        <ArrowLeft className="h-3 w-3" /> downloads
      </Link>

      <div className="space-y-6 max-w-3xl">
        <DownloadRow dl={dl} showActions />

        <div className="card p-5">
          <h2 className="section-title !text-base mb-4"><Link2 className="h-4 w-4 text-kiwi-400" /> Details</h2>
          <dl className="grid sm:grid-cols-2 gap-x-6 gap-y-3">
            {rows.map(([k, v]) => (
              <div key={k} className="border-b border-zinc-800/60 pb-2">
                <dt className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">{k}</dt>
                <dd className="text-xs text-zinc-300 font-mono break-all mt-0.5">{v || '—'}</dd>
              </div>
            ))}
          </dl>
          {dl.error && (
            <div className="mt-4 rounded-xl bg-red-500/10 border border-red-500/30 p-3 text-xs text-red-300">
              {dl.error}
            </div>
          )}
          {dl.message && !dl.error && (
            <div className="mt-4 rounded-xl bg-zinc-800/40 border border-zinc-700/40 p-3 text-xs text-zinc-300">
              {dl.message}
            </div>
          )}
        </div>

        {dl.game && (
          <div className="card p-5">
            <h2 className="section-title !text-base mb-3">Catalog entry</h2>
            <Link to={`/games/${encodeURIComponent(dl.game.id)}`} className="text-sm text-kiwi-300 hover:underline">
              {dl.game.title}
            </Link>
            <p className="text-xs text-zinc-500 mt-1">
              {dl.game.developer} · v{dl.game.version ?? '?'} · license: {dl.game.license}
            </p>
          </div>
        )}
      </div>
    </div>
  )
}
