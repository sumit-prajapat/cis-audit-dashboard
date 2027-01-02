import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { clearSession, get, hasSession, logout, saveTokens, setSessionEndHandler } from '../api'

const SessionContext = createContext(null)

/** Who is signed in. `status` is "checking", "anonymous", "ready" or "unreachable". */
export function SessionProvider({ children }) {
  const [session, setSession] = useState(() => ({ status: hasSession() ? 'checking' : 'anonymous', user: null }))

  const refresh = useCallback(async () => {
    try {
      const user = await get('/auth/me')
      setSession({ status: 'ready', user })
    } catch (error) {
      // A failed refresh has already cleared the tokens. Anything else is a connection problem.
      setSession(current => (hasSession()
        ? { status: current.user ? 'ready' : 'unreachable', user: current.user, error }
        : { status: 'anonymous', user: null }))
    }
  }, [])

  useEffect(() => {
    setSessionEndHandler(() => setSession({ status: 'anonymous', user: null, expired: true }))
    if (hasSession()) refresh()

    // Follow a sign-in or sign-out that happens in another tab
    const onStorage = event => {
      if (event.key === 'access_token' && !event.newValue) setSession({ status: 'anonymous', user: null })
      if (event.key === 'access_token' && !event.oldValue && event.newValue) refresh()
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [refresh])

  const value = useMemo(() => ({
    ...session,
    refresh,
    retry: () => { setSession({ status: 'checking', user: null }); return refresh() },
    signIn: async tokens => {
      clearSession()
      saveTokens(tokens)
      await refresh()
    },
    signOut: async () => {
      await logout().catch(() => {}) // the local session ends even when the server cannot be reached
      clearSession()
      setSession({ status: 'anonymous', user: null })
    },
    canManage: ['owner', 'admin'].includes(session.user?.role),
    canScan: Boolean(session.user) && session.user.role !== 'read_only',
  }), [session, refresh])

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}

export const useSession = () => useContext(SessionContext)
