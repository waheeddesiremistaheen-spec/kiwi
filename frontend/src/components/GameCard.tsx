import { Link } from 'react-router-dom'
import { Download, CheckCircle2 } from 'lucide-react'
import type { Game } from '../types'
import { formatBytes } from '../services/format'
import { useDownloads } from '../hooks/DownloadsProvider'

export function Cover({ game, className = '' }: { game: Game; className?: string }) {
  if (game.cover_image) {
    return (
      <img
        src={game.cover_image}
        alt={game.title}
        loading="lazy"
        className={`object-cover ${className}`}
        onError={(e) => {
          (e.target as HTMLImageElement).style.display = 'none'
        }}
      />
    )
  }
  return (
    <div
      className={`grid place-items-center bg-gradient-to-br from-zinc-800 to-zinc-900 ${className}`}
    >
      <span className="text-3xl font-black text-zinc-600">
        {game.title.slice(0, 2).toUpperCase()}
      </span>
    </div>
  )
}

export default function GameCard({ game }: { game: Game }) {
  const { items } = useDownloads()
  const downloaded = Object.values(items).some(
    (d) => d.game_id === game.id && d.status === 'completed',
  )
  const activeDl = Object.values(items).find(
    (d) => d.game_id === game.id && !['completed', 'cancelled', 'failed', 'verification_failed'].includes(d.status),
  )

  return (
    <Link
      to={`/games/${encodeURIComponent(game.id)}`}
      className="card group overflow-hidden hover:border-kiwi-400/40 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-xl hover:shadow-kiwi-500/5"
    >
      <div className="relative aspect-[2.14/1] overflow-hidden bg-zinc-800">
        <Cover game={game} className="h-full w-full transition-transform duration-300 group-hover:scale-105" />
        {downloaded && (
          <span className="absolute top-2 right-2 rounded-full bg-kiwi-400 text-zinc-950 p-1.5 shadow-lg" title="Downloaded">
            <CheckCircle2 className="h-4 w-4" />
          </span>
        )}
        {activeDl && (
          <span className="absolute top-2 left-2 rounded-full bg-zinc-950/80 border border-kiwi-400/40 text-kiwi-300 text-[11px] font-bold px-2 py-1">
            {activeDl.progress.toFixed(0)}%
          </span>
        )}
      </div>
      <div className="p-3.5">
        <h3 className="font-bold text-sm text-zinc-100 truncate group-hover:text-kiwi-300 transition-colors">
          {game.title}
        </h3>
        <p className="text-[11px] text-zinc-500 truncate mt-0.5">
          {[game.developer, game.release_date?.slice(0, 4)].filter(Boolean).join(' · ')}
        </p>
        <div className="flex items-center gap-1.5 mt-2 flex-wrap">
          {game.genres.slice(0, 2).map((g) => (
            <span key={g} className="chip">{g}</span>
          ))}
          {game.platforms.slice(0, 1).map((p) => (
            <span key={p} className="chip !bg-zinc-900">{p}</span>
          ))}
        </div>
        <div className="flex items-center justify-between mt-3 text-[11px] text-zinc-500">
          <span className="flex items-center gap-1">
            <Download className="h-3 w-3" /> {formatBytes(game.size_bytes, 0)}
          </span>
          <span className="truncate max-w-[45%]" title={game.source}>{game.source}</span>
        </div>
      </div>
    </Link>
  )
}
