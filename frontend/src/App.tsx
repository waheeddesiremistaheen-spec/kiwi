import { useEffect, useState } from 'react'
import { HashRouter, Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { DownloadsProvider } from './hooks/DownloadsProvider'
import { ToastProvider } from './hooks/useToast'
import Home from './pages/Home'
import Games from './pages/Games'
import GameDetail from './pages/GameDetail'
import Downloads from './pages/Downloads'
import DownloadDetail from './pages/DownloadDetail'
import Search from './pages/Search'
import Categories from './pages/Categories'
import Settings from './pages/Settings'
import Scraper from './pages/Scraper'
import Sources from './pages/Sources'
import Storage from './pages/Storage'
import Logs from './pages/Logs'

export default function App() {
  const [dark, setDark] = useState(() => localStorage.getItem('kh_theme') !== 'light')

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
    localStorage.setItem('kh_theme', dark ? 'dark' : 'light')
  }, [dark])

  return (
    <ToastProvider>
      <DownloadsProvider>
        <HashRouter>
          <Routes>
            <Route element={<Layout dark={dark} onToggleDark={() => setDark((d) => !d)} />}>
              <Route path="/" element={<Home />} />
              <Route path="/games" element={<Games />} />
              <Route path="/games/:id" element={<GameDetail />} />
              <Route path="/downloads" element={<Downloads />} />
              <Route path="/downloads/:id" element={<DownloadDetail />} />
              <Route path="/search" element={<Search />} />
              <Route path="/categories" element={<Categories />} />
              <Route path="/settings" element={<Settings />} />
              <Route path="/scraper" element={<Scraper />} />
              <Route path="/sources" element={<Sources />} />
              <Route path="/storage" element={<Storage />} />
              <Route path="/logs" element={<Logs />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </HashRouter>
      </DownloadsProvider>
    </ToastProvider>
  )
}
