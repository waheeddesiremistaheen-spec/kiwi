export interface Game {
  id: string
  title: string
  description: string | null
  developer: string | null
  publisher: string | null
  release_date: string | null
  genres: string[]
  platforms: string[]
  tags: string[]
  cover_image: string | null
  size_bytes: number | null
  version: string | null
  download_url: string
  filename: string | null
  sha256: string | null
  source: string
  license: string
  popularity: number
  download_count: number
  scraped_at: string | null
  created_at: string | null
  updated_at: string | null
}

export type DownloadStatus =
  | 'queued'
  | 'connecting'
  | 'downloading'
  | 'paused'
  | 'waiting_network'
  | 'retrying'
  | 'verifying'
  | 'completed'
  | 'failed'
  | 'cancelled'
  | 'verification_failed'

export interface DownloadItem {
  download_id: string
  game_id: string | null
  title: string
  url: string
  filename: string
  file_path: string
  part_path: string
  status: DownloadStatus
  progress: number
  downloaded_bytes: number
  total_bytes: number | null
  expected_sha256: string | null
  speed_bytes_per_second: number
  eta_seconds: number | null
  attempt: number
  priority: number
  accept_ranges: boolean | null
  error: string | null
  message: string | null
  created_at: string | null
  updated_at: string | null
  completed_at: string | null
  cover_image?: string | null
  active?: boolean
  game?: Game
}

export interface DiskInfo {
  path: string
  used_bytes: number
  free_bytes: number
  total_bytes: number
  used_human: string
  free_human: string
  total_human: string
  downloaded_bytes?: number
  downloaded_human?: string
  free_warning?: boolean
  max_file_size_gb?: number
}

export interface Settings {
  download_dir: string
  max_concurrent_downloads: number
  max_file_size_gb: number
  allow_local_hosts: boolean
  extra_allowed_hosts: string
  verify_checksums: boolean
  scraper_default_delay_seconds: number
  scraper_default_concurrency: number
  admin_auth_enabled: boolean
  cors_origins: string
  server_base_url: string
  [key: string]: unknown
}

export interface Source {
  id: string
  name: string
  kind: string
  base_url: string | null
  allowed_domains: string[]
  license_status: string
  requires_js: boolean
  enabled: boolean
  notes: string | null
  last_scraped_at: string | null
  adapter_available?: boolean
}

export interface ScrapeStatus {
  run_id?: string
  source?: string
  source_name?: string
  source_url?: string | null
  status: 'idle' | 'running' | 'completed' | 'failed' | 'cancelled'
  running: boolean
  pages_scanned: number
  items_found: number
  new_items: number
  updated_items: number
  errors: number
  error_message: string | null
  log: { t: string; msg: string }[]
  params?: Record<string, unknown>
  started_at?: string | null
  finished_at?: string | null
}

export interface CategoryInfo {
  genres: [string, number][]
  platforms: [string, number][]
  sources: [string, number][]
  total_games: number
}
