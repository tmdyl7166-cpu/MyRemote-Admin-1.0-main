import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useAuth } from './AuthContext'
import { listProjects } from '../services/projects'
import { errorMessage } from '../services/http'
import type { ApiProject } from '../types/api'

/**
 * 全局项目上下文（顶部当前项目选择器）
 *
 * 只复用现有 GET /api/v1/projects（后端按项目成员关系过滤），不建立第二套项目权限。
 * 选中项保存在 localStorage，不因旧路由重定向或页面切换而丢失；查询参数仍由旧路由保留。
 */
export const PROJECT_STORAGE_KEY = 'art_current_project'

interface ProjectContextValue {
  projects: ApiProject[]
  loading: boolean
  error: string | null
  /** 当前选中项目（null 表示“全部可见项目”） */
  project: ApiProject | null
  selectedProjectId: string | null
  selectedCampaignId: string | null
  setSelectedProjectId: (id: string | null) => void
  refresh: () => Promise<void>
}

const ProjectContext = createContext<ProjectContextValue>({
  projects: [],
  loading: false,
  error: null,
  project: null,
  selectedProjectId: null,
  selectedCampaignId: null,
  setSelectedProjectId: () => undefined,
  refresh: async () => undefined,
})

function readStoredProjectId(): string | null {
  try {
    const raw = window.localStorage.getItem(PROJECT_STORAGE_KEY)
    return raw && raw.trim() ? raw : null
  } catch {
    return null
  }
}

function writeStoredProjectId(id: string | null): void {
  try {
    if (id) window.localStorage.setItem(PROJECT_STORAGE_KEY, id)
    else window.localStorage.removeItem(PROJECT_STORAGE_KEY)
  } catch {
    // ignore storage errors
  }
}

export function ProjectProvider({ children }: { children: ReactNode }) {
  const { session } = useAuth()
  const [projects, setProjects] = useState<ApiProject[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loaded, setLoaded] = useState(false)
  const [selectedProjectId, setSelectedProjectIdState] = useState<string | null>(() => readStoredProjectId())

  const setSelectedProjectId = useCallback((id: string | null) => {
    setSelectedProjectIdState(id)
    writeStoredProjectId(id)
  }, [])

  const refresh = useCallback(async () => {
    if (!session) {
      setProjects([])
      setLoaded(false)
      setError(null)
      return
    }
    setLoading(true)
    setError(null)
    try {
      const list = await listProjects()
      setProjects(Array.isArray(list) ? list : [])
      setLoaded(true)
    } catch (err) {
      setProjects([])
      setLoaded(false)
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [session])

  useEffect(() => {
    let cancelled = false
    if (!session) {
      setProjects([])
      setLoaded(false)
      setError(null)
      setLoading(false)
      return
    }
    setLoading(true)
    setError(null)
    void listProjects()
      .then((list) => {
        if (cancelled) return
        setProjects(Array.isArray(list) ? list : [])
        setLoaded(true)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setProjects([])
        setLoaded(false)
        setError(errorMessage(err))
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [session])

  // 项目列表加载成功后，若本地保存的项目已不可见则清除，避免悬空上下文
  useEffect(() => {
    if (!loaded || loading || error) return
    if (!selectedProjectId) return
    const exists = projects.some((p) => p.id === selectedProjectId)
    if (!exists) {
      setSelectedProjectId(null)
    }
  }, [loaded, projects, loading, error, selectedProjectId, setSelectedProjectId])

  const project = useMemo(
    () => projects.find((p) => p.id === selectedProjectId) ?? null,
    [projects, selectedProjectId],
  )

  const value = useMemo<ProjectContextValue>(
    () => ({
      projects,
      loading,
      error,
      project,
      selectedProjectId: project?.id ?? null,
      selectedCampaignId: project?.campaign_id ?? null,
      setSelectedProjectId,
      refresh,
    }),
    [projects, loading, error, project, setSelectedProjectId, refresh],
  )

  return <ProjectContext.Provider value={value}>{children}</ProjectContext.Provider>
}

export function useProjectContext(): ProjectContextValue {
  return useContext(ProjectContext)
}