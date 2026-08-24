import type { DownloadStatus } from '../types'

const MAP: Record<DownloadStatus, { label: string; cls: string; dot: string }> = {
  queued: { label: 'Queued', cls: 'bg-zinc-700/30 text-zinc-300 border-zinc-600/40', dot: 'bg-zinc-400' },
  connecting: { label: 'Connecting', cls: 'bg-sky-500/10 text-sky-300 border-sky-500/30', dot: 'bg-sky-400' },
  downloading: { label: 'Downloading', cls: 'bg-kiwi-400/10 text-kiwi-300 border-kiwi-400/30', dot: 'bg-kiwi-400' },
  paused: { label: 'Paused', cls: 'bg-amber-500/10 text-amber-300 border-amber-500/30', dot: 'bg-amber-400' },
  waiting_network: { label: 'Waiting for network', cls: 'bg-orange-500/10 text-orange-300 border-orange-500/30', dot: 'bg-orange-400' },
  retrying: { label: 'Retrying', cls: 'bg-violet-500/10 text-violet-300 border-violet-500/30', dot: 'bg-violet-400' },
  verifying: { label: 'Verifying', cls: 'bg-cyan-500/10 text-cyan-300 border-cyan-500/30', dot: 'bg-cyan-400' },
  completed: { label: 'Completed', cls: 'bg-kiwi-400/15 text-kiwi-300 border-kiwi-400/40', dot: 'bg-kiwi-400' },
  failed: { label: 'Failed', cls: 'bg-red-500/10 text-red-300 border-red-500/30', dot: 'bg-red-400' },
  cancelled: { label: 'Cancelled', cls: 'bg-zinc-600/20 text-zinc-400 border-zinc-600/40', dot: 'bg-zinc-500' },
  verification_failed: { label: 'Verification failed', cls: 'bg-red-500/15 text-red-300 border-red-500/40', dot: 'bg-red-400' },
}

export default function StatusBadge({ status, pulse = false }: { status: DownloadStatus; pulse?: boolean }) {
  const s = MAP[status] ?? MAP.failed
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${s.cls}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${s.dot} ${pulse ? 'animate-pulseSoft' : ''}`} />
      {s.label}
    </span>
  )
}
