export function ProgressBar({
  value, animated = false, danger = false, className = '',
}: { value: number; animated?: boolean; danger?: boolean; className?: string }) {
  const pct = Math.min(100, Math.max(0, value))
  return (
    <div className={`h-2 rounded-full bg-zinc-800 overflow-hidden ${className}`}>
      <div
        className={`h-full rounded-full transition-[width] duration-300 ease-out ${
          danger ? 'bg-gradient-to-r from-red-500 to-red-400' : 'bg-gradient-to-r from-kiwi-500 to-kiwi-300'
        } ${animated ? 'relative overflow-hidden' : ''}`}
        style={{ width: `${pct}%` }}
      >
        {animated && pct > 0 && pct < 100 && (
          <div className="absolute inset-0 bg-[linear-gradient(90deg,transparent,rgba(255,255,255,0.25),transparent)] bg-[length:400px_100%] animate-shimmer" />
        )}
      </div>
    </div>
  )
}

export function SkeletonCard() {
  return (
    <div className="card overflow-hidden">
      <div className="skeleton aspect-[2.14/1] !rounded-none" />
      <div className="p-3.5 space-y-2">
        <div className="skeleton h-4 w-3/4" />
        <div className="skeleton h-3 w-1/2" />
        <div className="flex gap-2">
          <div className="skeleton h-5 w-16 !rounded-full" />
          <div className="skeleton h-5 w-12 !rounded-full" />
        </div>
      </div>
    </div>
  )
}

export function EmptyState({
  icon, title, hint, action,
}: { icon: React.ReactNode; title: string; hint?: string; action?: React.ReactNode }) {
  return (
    <div className="card grid place-items-center py-16 px-6 text-center">
      <div className="h-14 w-14 rounded-2xl bg-zinc-800/70 grid place-items-center text-zinc-500 mb-4">
        {icon}
      </div>
      <h3 className="font-bold text-zinc-200">{title}</h3>
      {hint && <p className="text-sm text-zinc-500 mt-1 max-w-md">{hint}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="card border-red-500/30 bg-red-500/5 p-6 flex items-start gap-4">
      <div className="h-10 w-10 rounded-xl bg-red-500/15 grid place-items-center text-red-400 font-bold">!</div>
      <div className="flex-1">
        <h3 className="font-bold text-red-300">Something went wrong</h3>
        <p className="text-sm text-red-200/70 mt-1 break-words">{message}</p>
        {onRetry && (
          <button onClick={onRetry} className="btn-ghost mt-4">Try again</button>
        )}
      </div>
    </div>
  )
}
