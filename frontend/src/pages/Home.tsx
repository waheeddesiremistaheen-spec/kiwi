import { Link } from 'react-router-dom'
import { ArrowRight, Download, Sparkles, Clock, TrendingUp } from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import { formatBytes, timeAgo } from '../services/format'
import { SkeletonCard, EmptyState, ProgressBar } from '../components/feedback'
import GameCard from '../components/GameCard'
import { useDownloads } from '../hooks/DownloadsProvider'
import type { Game } from '../types'

function Row({
  title, icon, games, moreTo, empty,
}: { title: string; icon: React.ReactNode; games: Game[]; moreTo: string; empty: string }) {
  return (
    <section className="mt-10">
      <div className="flex items-center justify-between mb-4">
        <h2 className="section-title">{icon}{title}</h2>
        <Link to={moreTo} className="text-xs text-zinc-400 hover:text-kiwi-300 flex items-center gap-1 transition-colors">
          view all <ArrowRight className="h-3 w-3" />
        </Link>
      </div>
      {games.length === 0 ? (
        <p className="text-sm text-zinc-600">{empty}</p>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-4">
          {games.map((g) => <GameCard key={g.id} game={g} />)}
        </div>
      )}
    </section>
  )
}

export default function Home() {
  const { data, loading, error } = useApi(() => api.games({ sort: 'popularity', page_size: 30 }), [])
  const { items } = useDownloads()
  const games = data?.games ?? []

  const featured = games[0]
  const active = Object.values(items).filter((d) =>
    ['downloading', 'queued', 'connecting', 'retrying', 'waiting_network', 'verifying', 'paused'].includes(d.status),
  ).slice(0, 3)

  if (loading) {
    return (
      <div>
        <div className="skeleton h-64 !rounded-2xl" />
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-4 mt-10">
          {Array.from({ length: 10 }).map((_, i) => <SkeletonCard key={i} />)}
        </div>
      </div>
    )
  }
  if (error) return <EmptyState icon={<Sparkles className="h-6 w-6" />} title="Could not load the catalog" hint={error} />
  if (!featured) {
    return (
      <EmptyState
        icon={<Sparkles className="h-6 w-6" />}
        title="Your library is empty"
        hint="Run the scraper on an authorized source — or re-seed the built-in demo catalog from the Scraper page."
      />
    )
  }

  return (
    <div>
      {/* hero */}
      <section className="relative overflow-hidden rounded-2xl border border-zinc-800">
        <img
          src={featured.cover_image || undefined}
          alt=""
          className="absolute inset-0 h-full w-full object-cover opacity-40"
        />
        <div className="absolute inset-0 bg-gradient-to-r from-zinc-950 via-zinc-950/85 to-zinc-950/30" />
        <div className="relative p-6 sm:p-10 max-w-2xl">
          <p className="text-kiwi-300 text-xs font-bold uppercase tracking-widest flex items-center gap-1.5">
            <Sparkles className="h-3.5 w-3.5" /> featured
          </p>
          <h1 className="text-3xl sm:text-4xl font-black tracking-tight mt-2">{featured.title}</h1>
          <p className="text-sm text-zinc-400 mt-3 line-clamp-3 max-w-xl">{featured.description}</p>
          <div className="flex items-center gap-3 mt-5 flex-wrap">
            <Link to={`/games/${encodeURIComponent(featured.id)}`} className="btn-primary">
              <Download className="h-4 w-4" /> Download · {formatBytes(featured.size_bytes)}
            </Link>
            <div className="flex gap-1.5">
              {featured.genres.slice(0, 3).map((g) => <span key={g} className="chip">{g}</span>)}
            </div>
          </div>
        </div>
      </section>

      {/* active downloads strip */}
      {active.length > 0 && (
        <section className="mt-6 card p-4">
          <div className="flex items-center justify-between mb-3">
            <h2 className="section-title !text-base"><TrendingUp className="h-4 w-4 text-kiwi-400" /> Active downloads</h2>
            <Link to="/downloads" className="text-xs text-zinc-400 hover:text-kiwi-300">open downloads →</Link>
          </div>
          <div className="grid sm:grid-cols-3 gap-3">
            {active.map((d) => (
              <Link to="/downloads" key={d.download_id} className="rounded-xl bg-zinc-800/40 p-3 hover:bg-zinc-800/70 transition-colors">
                <p className="text-xs font-semibold text-zinc-200 truncate">{d.title}</p>
                <ProgressBar value={d.progress} animated={d.status === 'downloading'} className="mt-2 h-1.5" />
                <p className="text-[11px] text-zinc-500 mt-1.5 font-mono">
                  {d.progress.toFixed(0)}% · {formatBytes(d.downloaded_bytes)}{d.total_bytes ? ` / ${formatBytes(d.total_bytes)}` : ''}
                </p>
              </Link>
            ))}
          </div>
        </section>
      )}

      <Row title="Popular" icon={<TrendingUp className="h-5 w-5 text-kiwi-400" />}
           games={games.slice(0, 5)} moreTo="/games?sort=popularity" empty="No games yet." />

      <Row title="Recently added" icon={<Clock className="h-5 w-5 text-kiwi-400" />}
           games={[...games].sort((a, b) => (b.created_at ?? '').localeCompare(a.created_at ?? '')).slice(0, 5)}
           moreTo="/games?sort=newest" empty="No games yet." />

      <Row title="Recently updated" icon={<ArrowRight className="h-5 w-5 text-kiwi-400" />}
           games={[...games].sort((a, b) => (b.updated_at ?? '').localeCompare(a.updated_at ?? '')).slice(0, 5)}
           moreTo="/games?sort=updated" empty="No games yet." />

      <p className="text-[11px] text-zinc-600 mt-10">
        Catalog refreshed {timeAgo(data?.games?.[0]?.updated_at ?? null)}
      </p>
    </div>
  )
}
