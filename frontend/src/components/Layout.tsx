import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  HardDrive, Home, Library, ListMusic, Moon, ScrollText, Search as SearchIcon,
  Settings as SettingsIcon, Shuffle, Wifi, WifiOff, Boxes,
} from 'lucide-react'
import { useDownloads } from '../hooks/DownloadsProvider'

const NAV = [
  { to: '/', label: 'Home', icon: Home },
  { to: '/games', label: 'Games', icon: Library },
  { to: '/downloads', label: 'Downloads', icon: ListMusic, badge: 'downloads' },
  { to: '/search', label: 'Search', icon: SearchIcon },
  { to: '/categories', label: 'Categories', icon: Boxes },
  { to: '/scraper', label: 'Scraper', icon: Shuffle, admin: true },
  { to: '/sources', label: 'Sources', icon: Shuffle },
  { to: '/storage', label: 'Storage', icon: HardDrive },
  { to: '/logs', label: 'Logs', icon: ScrollText },
  { to: '/settings', label: 'Settings', icon: SettingsIcon },
]

export default function Layout({ dark, onToggleDark }: { dark: boolean; onToggleDark: () => void }) {
  const { items, connected } = useDownloads()
  const navigate = useNavigate()
  const location = useLocation()
  const [q, setQ] = useState('')
  const activeCount = Object.values(items).filter((d) =>
    ['queued', 'connecting', 'downloading', 'retrying', 'waiting_network', 'verifying'].includes(d.status),
  ).length

  useEffect(() => setQ(''), [location.pathname])

  return (
    <div className="min-h-screen flex">
      {/* -------- sidebar -------- */}
      <aside className="hidden md:flex w-60 shrink-0 flex-col border-r border-zinc-800/80 bg-zinc-950/80 backdrop-blur sticky top-0 h-screen">
        <div className="flex items-center gap-3 px-5 h-16 border-b border-zinc-800/80">
          <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-kiwi-300 to-kiwi-600 grid place-items-center shadow-lg shadow-kiwi-500/20">
            <span className="text-zinc-950 font-black text-lg">K</span>
          </div>
          <div>
            <p className="font-extrabold tracking-tight leading-none">KiwiHub</p>
            <p className="text-[11px] text-zinc-500">game library & downloader</p>
          </div>
        </div>
        <nav className="flex-1 overflow-y-auto py-4 px-3 space-y-1">
          {NAV.map(({ to, label, icon: Icon, badge }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-colors ${
                  isActive
                    ? 'bg-kiwi-400/10 text-kiwi-300 border border-kiwi-400/20 font-semibold'
                    : 'text-zinc-400 hover:text-zinc-100 hover:bg-zinc-800/50 border border-transparent'
                }`
              }
            >
              <Icon className="h-[18px] w-[18px]" />
              <span className="flex-1">{label}</span>
              {badge === 'downloads' && activeCount > 0 && (
                <span className="rounded-full bg-kiwi-400 text-zinc-950 text-[11px] font-bold px-2 py-0.5 min-w-[22px] text-center animate-pulseSoft">
                  {activeCount}
                </span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="px-5 py-4 border-t border-zinc-800/80 text-[11px] text-zinc-600">
          <div className="flex items-center gap-2">
            {connected ? (
              <>
                <Wifi className="h-3.5 w-3.5 text-kiwi-400" /> live updates on
              </>
            ) : (
              <>
                <WifiOff className="h-3.5 w-3.5 text-amber-400" /> reconnecting…
              </>
            )}
          </div>
          <p className="mt-1">local · authorized sources only</p>
        </div>
      </aside>

      {/* -------- main column -------- */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 sticky top-0 z-40 flex items-center gap-3 px-4 sm:px-6 border-b border-zinc-800/80 bg-zinc-950/85 backdrop-blur">
          <div className="md:hidden h-9 w-9 rounded-xl bg-gradient-to-br from-kiwi-300 to-kiwi-600 grid place-items-center">
            <span className="text-zinc-950 font-black">K</span>
          </div>
          <form
            className="flex-1 max-w-xl relative"
            onSubmit={(e) => {
              e.preventDefault()
              if (q.trim()) navigate(`/search?q=${encodeURIComponent(q.trim())}`)
            }}
          >
            <SearchIcon className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-zinc-500" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search games, developers, tags…"
              className="input pl-9"
            />
          </form>
          <button
            onClick={onToggleDark}
            className="btn-ghost !px-3"
            title={dark ? 'Switch to light mode' : 'Switch to dark mode'}
            aria-label="Toggle theme"
          >
            <Moon className="h-4 w-4" />
          </button>
        </header>

        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-6 max-w-[1400px] w-full mx-auto">
          <Outlet />
        </main>

        <footer className="px-6 py-4 text-[11px] text-zinc-600 border-t border-zinc-800/60">
          KiwiHub — personal local catalog · downloads run in the backend and survive
          refreshes &amp; restarts
        </footer>
      </div>
    </div>
  )
}
