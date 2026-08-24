import { Link } from 'react-router-dom'
import { Pause, Play, X, RotateCcw, Trash2 } from 'lucide-react'
import type { DownloadItem } from '../types'
import StatusBadge from './StatusBadge'
import { ProgressBar } from './feedback'
import { api } from '../services/api'
import { formatBytes, formatEta, formatSpeed } from '../services/format'
import { useToast } from '../hooks/useToast'
import { useDownloads } from '../hooks/DownloadsProvider'

const ACTIVE = ['queued', 'connecting', 'downloading', 'retrying', 'waiting_network', 'verifying']
const PAUSABLE = ['queued', 'connecting', 'downloading', 'retrying', 'waiting_network']
const RESUMABLE = ['paused', 'cancelled', 'failed']
const RETRYABLE = ['failed', 'cancelled', 'verification_failed']

export default function DownloadRow({ dl, showActions = true }: { dl: DownloadItem; showActions?: boolean }) {
  const { push } = useToast()
  const { refresh } = useDownloads()
  const isActive = ACTIVE.includes(dl.status)

  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn()
      push('success', ok)
      void refresh()
    } catch (e) {
      push('error', e instanceof Error ? e.message : 'Action failed')
    }
  }

  return (
    <div className="card p-4 hover:border-zinc-700 transition-colors">
      <div className="flex items-start gap-4">
        {dl.cover_image ? (
          <img
            src={dl.cover_image}
            alt=""
            className="h-16 w-28 rounded-lg object-cover bg-zinc-800 shrink-0"
          />
        ) : (
          <div className="h-16 w-28 rounded-lg bg-zinc-800 shrink-0" />
        )}

        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <Link
              to={`/downloads/${dl.download_id}`}
              className="font-semibold text-sm text-zinc-100 hover:text-kiwi-300 transition-colors truncate"
            >
              {dl.title}
            </Link>
            <StatusBadge status={dl.status} pulse={isActive} />
            {dl.attempt > 1 && dl.status !== 'completed' && (
              <span className="text-[11px] text-zinc-500">attempt #{dl.attempt}</span>
            )}
          </div>

          {dl.message && (
            <p className={`text-xs mt-1 truncate ${dl.error ? 'text-red-300' : 'text-zinc-500'}`}
               title={dl.error || dl.message}>
              {dl.error ? `${dl.message || ''} ${dl.error}`.trim() : dl.message}
            </p>
          )}

          {(isActive || dl.status === 'paused') && (
            <div className="mt-2.5">
              <ProgressBar
                value={dl.progress}
                animated={dl.status === 'downloading'}
                danger={dl.status === 'verification_failed' || dl.status === 'failed'}
              />
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-2 text-xs text-zinc-400">
                <span className="font-mono">
                  {formatBytes(dl.downloaded_bytes)}{dl.total_bytes ? ` / ${formatBytes(dl.total_bytes)}` : ''}
                  <span className="text-zinc-600 ml-1.5">{dl.progress.toFixed(1)}%</span>
                </span>
                {dl.status === 'downloading' && (
                  <>
                    <span>{formatSpeed(dl.speed_bytes_per_second)}</span>
                    <span>ETA {formatEta(dl.eta_seconds)}</span>
                  </>
                )}
              </div>
            </div>
          )}

          {dl.status === 'completed' && (
            <p className="text-xs text-zinc-500 mt-1.5">
              {formatBytes(dl.total_bytes ?? dl.downloaded_bytes)} · <span className="text-kiwi-400">✓ {dl.message || 'Completed'}</span>
            </p>
          )}
        </div>

        {showActions && (
          <div className="flex items-center gap-1.5 shrink-0">
            {PAUSABLE.includes(dl.status) && (
              <button className="btn-ghost !px-3" title="Pause"
                      onClick={() => act(() => api.pause(dl.download_id), 'Paused')}>
                <Pause className="h-4 w-4" />
              </button>
            )}
            {RESUMABLE.includes(dl.status) && (
              <button className="btn-ghost !px-3" title="Resume"
                      onClick={() => act(() => api.resume(dl.download_id), 'Resumed')}>
                <Play className="h-4 w-4" />
              </button>
            )}
            {RETRYABLE.includes(dl.status) && (
              <button className="btn-ghost !px-3" title="Retry"
                      onClick={() => act(() => api.retry(dl.download_id), 'Retrying')}>
                <RotateCcw className="h-4 w-4" />
              </button>
            )}
            {isActive && dl.status !== 'verifying' && (
              <button className="btn-ghost !px-3" title="Cancel"
                      onClick={() => act(() => api.cancel(dl.download_id), 'Cancelled')}>
                <X className="h-4 w-4" />
              </button>
            )}
            <button className="btn-danger !px-3" title="Delete from history"
                    onClick={() => act(() => api.deleteDownload(dl.download_id, false), 'Removed from history')}>
              <Trash2 className="h-4 w-4" />
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
