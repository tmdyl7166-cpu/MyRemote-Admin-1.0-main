import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { checkBackend, type BackendState } from '../services/api'

interface BackendContextValue {
  state: BackendState
  checking: boolean
  refresh: () => Promise<BackendState>
}

const initialState: BackendState = {
  connected: false,
  demoMode: true,
  message: '正在检测后端 API 连接…',
  checkedAt: '',
  endpoint: '/api/v1/health',
  database: null,
}

const BackendContext = createContext<BackendContextValue | null>(null)

export function BackendProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<BackendState>(initialState)
  const [checking, setChecking] = useState(false)

  const refresh = useCallback(async () => {
    setChecking(true)
    try {
      const next = await checkBackend()
      setState(next)
      return next
    } finally {
      setChecking(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
  }, [refresh])

  const value = useMemo(() => ({ state, checking, refresh }), [state, checking, refresh])

  return <BackendContext.Provider value={value}>{children}</BackendContext.Provider>
}

export function useBackend(): BackendContextValue {
  const ctx = useContext(BackendContext)
  if (!ctx) throw new Error('useBackend must be used within BackendProvider')
  return ctx
}
