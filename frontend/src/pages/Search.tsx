import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Search as SearchIcon } from 'lucide-react'
import { api } from '../services/api'
import type { Game } from '../types'
import GameCard from '../components/GameCard'
import { SkeletonCard, EmptyState } from '../components/feedback'

export default function Search() {
  const [params] = useSearchParams()
  const q = params.get('q') ?? ''
  const [results, setResults] = useState<Game[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    if (!q.trim()) {
      setResults([])
      setError(null)
      return
    }
    setLoading(true)
    setError(null)
    const t = window.setTimeout(async () => {
      try {
        const data = await api.search(q.trim())
        if (alive) setResults(data.results)
      } catch (e) {
        if (alive) setError(e instanceof Error ? e.message : 'Search failed')
      } finally {
        if (alive) setLoading(false)
      }
    }, 250)
    return () => {
      alive = false
      window.clearTimeout(t)
    }
  }, [q])

  return (
    <div>
      <h1 className="text-2xl font-black tracking-tight">Search</h1>
      <p className="text-sm text-zinc-500">
        {q ? <>results for <span className="text-zinc-300 font-semibold">“{q}”</span></> : 'search across titles, developers, publishers, genres, platforms and tags'}
      </p>

      <div className="mt-6">
        {loading ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-4">
            {Array.from({ length: 8 }).map((_, i) => <SkeletonCard key={i} />)}
          </div>
        ) : !q ? (
          <EmptyState icon={<SearchIcon className="h-6 w-6" />} title="Type something to search"
                      hint="Use the search bar above, e.g. a genre like “roguelike” or a studio name." />
        ) : error ? (
          <EmptyState icon={<SearchIcon className="h-6 w-6" />} title="Search failed" hint={error} />
        ) : results.length === 0 ? (
          <EmptyState icon={<SearchIcon className="h-6 w-6" />} title={`Nothing found for “${q}”`}
                      hint="Try a shorter query, or scrape more sources to grow your catalog." />
        ) : (
          <>
            <p className="text-xs text-zinc-500 mb-4">{results.length} match{results.length === 1 ? '' : 'es'}</p>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-4">
              {results.map((g) => <GameCard key={g.id} game={g} />)}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
