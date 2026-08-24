import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Building2, Calendar, CheckCircle2, Download, Fingerprint, Layers, ShieldCheck, Tag, User } from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import { formatBytes } from '../services/format'
import { Cover } from '../components/GameCard'
import { ProgressBar, SkeletonCard, EmptyState } from '../components/feedback'
import { useToast } from '../hooks/useToast'
import { useDownloads } from '../hooks/DownloadsProvider'

export default function GameDetail() {
  const { id } = useParams<{ id: string }>()
  const { data: game, loading, error, refetch } = useApi(
    () => api.game(id!),
    [id],
  )
  const { push } = useToast()
  const { items, refresh } = useDownloads()

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="skeleton h-52 !rounded-2xl" />
        <SkeletonCard />
      </div>
    )
  }
  if (error || !game) {
    return (
      <EmptyState
        icon={<Layers className="h-6 w-6" />}
        title="Game not found"
        hint={error ?? undefined}
        action={<Link to="/games" className="btn-ghost"><ArrowLeft className="h-4 w-4" /> Back to library</Link>}
      />
    )
  }

  const related = Object.values(items).filter((d) => d.game_id === game.id)
  const activeDl = related.find((d) => !['completed', 'cancelled', 'failed', 'verification_failed'].includes(d.status))
  const doneDl = related.find((d) => d.status === 'completed')

  const start = async () => {
    try {
      const res = await api.createDownload({ game_id: game.id })
      push('success', res.already_existed ? 'Already in the download list' : `Downloading “${game.title}”`)
      void refresh()
    } catch (e) {
      push('error', e instanceof Error ? e.message : 'Could not start download')
    }
  }

  return (
    <div>
      <Link to="/games" className="text-xs text-zinc-500 hover:text-kiwi-300 inline-flex items-center gap-1 mb-4 transition-colors">
        <ArrowLeft className="h-3 w-3" /> library
      </Link>

      <div className="card overflow-hidden">
        <div className="relative h-44 sm:h-56">
          <Cover game={game} className="absolute inset-0 h-full w-full" />
          <div className="absolute inset-0 bg-gradient-to-t from-zinc-950 via-zinc-950/60 to-transparent" />
          <div className="absolute bottom-0 p-5 sm:p-6">
            <h1 className="text-2xl sm:text-3xl font-black tracking-tight drop-shadow">{game.title}</h1>
            <div className="flex gap-1.5 mt-2 flex-wrap">
              {game.genres.map((g) => <span key={g} className="chip">{g}</span>)}
              {game.platforms.map((p) => <span key={p} className="chip !bg-zinc-900">{p}</span>)}
            </div>
          </div>
        </div>

        <div className="p-5 sm:p-6 grid lg:grid-cols-[1fr_320px] gap-6">
          <div>
            <h2 className="text-sm font-bold uppercase tracking-wider text-zinc-400 mb-2">About</h2>
            <p className="text-sm text-zinc-300 leading-relaxed whitespace-pre-line">
              {game.description || 'No description provided by the source.'}
            </p>

            <div className="grid sm:grid-cols-2 gap-3 mt-6">
              <Meta icon={<User className="h-4 w-4" />} label="Developer" value={game.developer} />
              <Meta icon={<Building2 className="h-4 w-4" />} label="Publisher" value={game.publisher} />
              <Meta icon={<Calendar className="h-4 w-4" />} label="Release date" value={game.release_date} />
              <Meta icon={<Tag className="h-4 w-4" />} label="Version" value={game.version} />
            </div>

            {game.sha256 && (
              <div className="mt-6">
                <h2 className="text-sm font-bold uppercase tracking-wider text-zinc-400 mb-2 flex items-center gap-1.5">
                  <Fingerprint className="h-4 w-4" /> SHA-256 checksum
                </h2>
                <code className="block text-[11px] font-mono bg-zinc-950 border border-zinc-800 rounded-xl p-3 break-all text-kiwi-300/80">
                  {game.sha256}
                </code>
              </div>
            )}
          </div>

          {/* action panel */}
          <aside className="card !bg-zinc-950/60 h-fit p-5 space-y-4">
            <Meta icon={<Layers className="h-4 w-4" />} label="Download size" value={formatBytes(game.size_bytes)} />
            <Meta icon={<ShieldCheck className="h-4 w-4" />} label="Source" value={`${game.source} · ${game.license}`} />

            {activeDl ? (
              <div className="space-y-2">
                <ProgressBar value={activeDl.progress} animated={activeDl.status === 'downloading'} />
                <p className="text-xs text-zinc-400 font-mono">
                  {activeDl.progress.toFixed(1)}% · {formatBytes(activeDl.downloaded_bytes)}
                  {activeDl.total_bytes ? ` / ${formatBytes(activeDl.total_bytes)}` : ''}
                </p>
                <Link to="/downloads" className="btn-ghost w-full">Open in Downloads</Link>
              </div>
            ) : doneDl ? (
              <div className="rounded-xl bg-kiwi-400/10 border border-kiwi-400/30 p-3 text-sm text-kiwi-300 flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4" /> Downloaded &amp; verified
              </div>
            ) : null}

            {(!activeDl && !doneDl) && (
              <button onClick={start} className="btn-primary w-full !py-3 text-base">
                <Download className="h-5 w-5" />
                {game.size_bytes ? `DOWNLOAD · ${formatBytes(game.size_bytes, 0)}` : 'DOWNLOAD'}
              </button>
            )}
            {doneDl && !activeDl && (
              <button onClick={start} className="btn-ghost w-full">Download again</button>
            )}

            {game.download_count > 0 && (
              <p className="text-[11px] text-zinc-600 text-center">
                downloaded {game.download_count}× with KiwiHub
              </p>
            )}
          </aside>
        </div>
      </div>
    </div>
  )
}

function Meta({ icon, label, value }: { icon: React.ReactNode; label: string; value: string | null | undefined }) {
  return (
    <div className="flex items-center gap-3 rounded-xl bg-zinc-800/30 px-3.5 py-2.5">
      <span className="text-kiwi-400">{icon}</span>
      <div className="min-w-0">
        <p className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">{label}</p>
        <p className="text-sm text-zinc-200 truncate" title={value ?? undefined}>{value || '—'}</p>
      </div>
    </div>
  )
}
