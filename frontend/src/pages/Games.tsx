import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Library, ChevronLeft, ChevronRight } from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import GameCard from '../components/GameCard'
import { SkeletonCard, EmptyState, ErrorState } from '../components/feedback'

const SORTS = [
  { value: 'popularity', label: 'Popular' },
  { value: 'title', label: 'A → Z' },
  { value: 'newest', label: 'Newest' },
  { value: 'updated', label: 'Recently updated' },
  { value: 'size', label: 'Largest' },
  { value: 'release_date', label: 'Release date' },
]
const SIZES = [
  { value: '', label: 'Any size' },
  { value: 'small', label: '< 1 GB' },
  { value: 'mid', label: '1 – 10 GB' },
  { value: 'big', label: '10 – 50 GB' },
  { value: 'huge', label: '50 GB +' },
]

export default function Games() {
  const [params, setParams] = useSearchParams()
  const [genre, setGenre] = useState(params.get('genre') ?? '')
  const [platform, setPlatform] = useState(params.get('platform') ?? '')
  const [sort, setSort] = useState(params.get('sort') ?? 'popularity')
  const [size, setSize] = useState('')
  const [year, setYear] = useState('')
  const page = Math.max(1, Number(params.get('page') ?? 1))

  const sizeBounds = useMemo(() => {
    switch (size) {
      case 'small': return { size_max: 1024 ** 3 }
      case 'mid': return { size_min: 1024 ** 3, size_max: 10 * 1024 ** 3 }
      case 'big': return { size_min: 10 * 1024 ** 3, size_max: 50 * 1024 ** 3 }
      case 'huge': return { size_min: 50 * 1024 ** 3 }
      default: return {}
    }
  }, [size])

  const { data, loading, error, refetch } = useApi(
    () => api.games({ page, page_size: 24, sort, genre, platform, year, ...sizeBounds }),
    [page, sort, genre, platform, year, size],
  )
  const cats = useApi(() => api.categories(), [])

  const total = data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / (data?.page_size ?? 24)))

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    next.delete('page')
    setParams(next)
  }

  return (
    <div>
      <div className="flex items-end justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-black tracking-tight">Games</h1>
          <p className="text-sm text-zinc-500">{total} titles in your library</p>
        </div>
      </div>

      {/* filters */}
      <div className="card p-4 mt-5 grid grid-cols-2 md:grid-cols-5 gap-3">
        <div>
          <label className="label">Genre</label>
          <select className="input" value={genre} onChange={(e) => setParam('genre', e.target.value)}>
            <option value="">All genres</option>
            {cats.data?.genres.map(([g]) => <option key={g} value={g}>{g}</option>)}
          </select>
        </div>
        <div>
          <label className="label">Platform</label>
          <select className="input" value={platform} onChange={(e) => setParam('platform', e.target.value)}>
            <option value="">All platforms</option>
            {cats.data?.platforms.map(([p]) => <option key={p} value={p}>{p}</option>)}
          </select>
        </div>
        <div>
          <label className="label">Size</label>
          <select className="input" value={size} onChange={(e) => setSize(e.target.value)}>
            {SIZES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
        </div>
        <div>
          <label className="label">Release year</label>
          <input className="input" placeholder="e.g. 2026" value={year}
                 onChange={(e) => setYear(e.target.value.replace(/\D/g, '').slice(0, 4))}
                 onBlur={() => setParam('year', year)} onKeyDown={(e) => e.key === 'Enter' && setParam('year', year)} />
        </div>
        <div>
          <label className="label">Sort</label>
          <select className="input" value={sort} onChange={(e) => setParam('sort', e.target.value)}>
            {SORTS.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
        </div>
      </div>

      <div className="mt-6">
        {loading ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-4">
            {Array.from({ length: 12 }).map((_, i) => <SkeletonCard key={i} />)}
          </div>
        ) : error ? (
          <ErrorState message={error} onRetry={refetch} />
        ) : total === 0 ? (
          <EmptyState icon={<Library className="h-6 w-6" />} title="No games match these filters"
                      hint="Try clearing a filter, or scrape an authorized source from the Scraper page." />
        ) : (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-4">
              {data!.games.map((g) => <GameCard key={g.id} game={g} />)}
            </div>
            {pages > 1 && (
              <div className="flex items-center justify-center gap-3 mt-8">
                <button className="btn-ghost" disabled={page <= 1}
                        onClick={() => setParam('page', String(page - 1))}>
                  <ChevronLeft className="h-4 w-4" /> Prev
                </button>
                <span className="text-sm text-zinc-500">Page {page} of {pages}</span>
                <button className="btn-ghost" disabled={page >= pages}
                        onClick={() => setParam('page', String(page + 1))}>
                  Next <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}
