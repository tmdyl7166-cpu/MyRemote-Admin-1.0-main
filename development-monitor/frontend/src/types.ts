export interface MonitorEvent {
  id: number
  event_id: string
  ts: string
  received_at: string
  category: string
  type: string
  severity: 'debug' | 'info' | 'success' | 'warning' | 'error' | 'critical' | string
  source: string
  title: string
  message: string
  payload: Record<string, any>
  task_id?: string | null
}

export interface AiTask {
  task_id: string
  name: string
  phase: string
  description: string
  status: 'running' | 'blocked' | 'completed' | 'failed' | 'cancelled' | string
  blocked_reason: string
  verification: string
  started_at: string
  updated_at: string
  finished_at?: string | null
}

export interface TestRun {
  run_id: string
  suite: string
  status: string
  passed: number
  failed: number
  skipped: number
  duration_s?: number | null
  command: string
  report_path: string
  failures: { name: string; detail?: string }[]
  finished_at: string
}

export interface GitSnapshot {
  captured_at: string
  is_repo: boolean
  branch: string
  commit_short: string
  commit_subject: string
  commit_time: string
  dirty_count: number
  dirty_files: string[]
  detail: string
}

export interface Subsystem {
  key: string
  name: string
  total: number
  done: number
  partial: number
  not_started: number
  percent: number
  status_counts: Record<string, number>
}

export interface Issue {
  fingerprint: string
  title: string
  category: string
  detail: string
  status: string
  first_seen: string
  last_seen: string
  resolved_at?: string | null
}

export interface Overview {
  project: string
  server_time: string
  uptime_s: number
  ws_clients: number
  development: {
    status: 'RUNNING' | 'IDLE' | 'BLOCKED' | string
    current_task: AiTask | null
    task_stats: Record<string, number>
    last_activity?: string | null
  }
  git: GitSnapshot | null
  progress: {
    overall: number
    totals: { features: number; done: number; partial: number; not_started: number }
    source: string
    exists: boolean
    warnings: string[]
    generated_at?: string
  }
  subsystems: Subsystem[]
  tests: { summary: { suites: number; passed: number; failed: number; skipped: number }; latest: TestRun[] }
  issues: { summary: Record<string, number>; open: Issue[] }
  events: { counts: Record<string, number>; recent: MonitorEvent[] }
}

export interface GapRow {
  id: string
  subsystem: string
  subsystem_name: string
  name: string
  frontend: string
  backend: string
  database: string
  test: string
  acceptance: string
  note: string
  score: number
}

export interface Gaps {
  summary: { total: number; verified: number; partial: number; not_started: number; blocked: number }
  verified: GapRow[]
  partial: GapRow[]
  not_started: GapRow[]
  blocked: GapRow[]
  formula: string
}

export interface AiStatus {
  current: AiTask | null
  stats: Record<string, number>
  recent: AiTask[]
  status: string
  last_activity?: string | null
}
