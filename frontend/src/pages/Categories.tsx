import { Link } from 'react-router-dom'
import { Boxes, Gamepad2, Server, Tag } from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import { EmptyState, SkeletonCard } from '../components/feedback'

export default function Categories() {
  const { data, loading, error, refetch } = useApi(() => api.categories(), [])

  if (loading) {
    return (
      <div className="grid sm:grid-cols-2 gap-6">
        {Array.from({ length: 4 }).map((_, i) => <SkeletonCard key={i} />)}
      </div>
    )
  }
  if (error || !data) {
    return <EmptyState icon={<Boxes className="h-6 w-6" />} title="Could not load categories" hint={error ?? undefined} />
  }

  return (
    <div>
      <h1 className="text-2xl font-black tracking-tight">Categories</h1>
      <p className="text-sm text-zinc-500">{data.total_games} titles across your sources</p>

      <div className="space-y-8 mt-6">
        <Section icon={<Tag className="h-4 w-4 text-kiwi-400" />} title="Genres" items={data.genres} to="genre" />
        <Section icon={<Gamepad2 className="h-4 w-4 text-kiwi-400" />} title="Platforms" items={data.platforms} to="platform" />
        <Section icon={<Server className="h-4 w-4 text-kiwi-400" />} title="Sources" items={data.sources} to="source" />
      </div>

      {data.total_games === 0 && (
        <div className="mt-6">
          <EmptyState icon={<Boxes className="h-6 w-6" />} title="Nothing catalogued yet"
                      hint="Scrape an authorized source or re-seed the demo catalog." />
        </div>
      )}
    </div>
  )
}

function Section({
  icon, title, items, to,
}: { icon: React.ReactNode; title: string; items: [string, number][]; to: string }) {
  if (items.length === 0) return null
  return (
    <section>
      <h2 className="text-xs font-bold uppercase tracking-widest text-zinc-500 border-b border-zinc-800 pb-2 mb-4 flex items-center gap-2">
        {icon}{title}
      </h2>
      <div className="flex flex-wrap gap-2">
        {items.map(([name, count]) => (
          <Link
            key={name}
            to={`/games?${to}=${encodeURIComponent(name)}`}
            className="chip !text-xs !px-3 !py-1.5 hover:!bg-kiwi-400/10 hover:!text-kiwi-300 hover:!border-kiwi-400/40 transition-colors"
          >
            {name} <span className="opacity-50 ml-1">{count}</span>
          </Link>
        ))}
      </div>
    </section>
  )
}
