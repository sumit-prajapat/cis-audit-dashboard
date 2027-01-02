import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { clearSession, forgetAccessToken, get, hasSession, logout, onSessionChangeElsewhere, setSessionHandlers, startSession } from '../api'

const SessionContext = createContext(null)

/** Who is signed in. `status` is "checking", "anonymous", "ready" or "unreachable". */
export function SessionProvider({ children }) {
  const [session, setSession] = useState(() => ({ status: hasSession() ? 'checking' : 'anonymous', user: null }))

  const refresh = useCallback(async () => {
    try {
      const user = await get('/auth/me')
      setSession({ status: 'ready', user })
    } catch (error) {
      // A refused refresh has already ended the session. Anything else is a connection problem.
      setSession(current => (hasSession()
        ? { status: current.user ? 'ready' : 'unreachable', user: current.user, error }
        : { status: 'anonymous', user: null }))
    }
  }, [])

  useEffect(() => {
    setSessionHandlers({
      // Someone who just opened the browser does not need to hear that yesterday's session is over
      onEnd: () => setSession(current => ({ status: 'anonymous', user: null, expired: Boolean(current.user) })),
      // A role or a rule of the organization has changed since this page was opened
      onForbidden: refresh,
    })
    if (hasSession()) refresh()
    return onSessionChangeElsewhere(signedIn => {
      forgetAccessToken()
      if (signedIn) refresh()
      else setSession({ status: 'anonymous', user: null })
    })
  }, [refresh])

  const value = useMemo(() => ({
    ...session,
    refresh,
    retry: () => { setSession({ status: 'checking', user: null }); return refresh() },
    signIn: async tokens => {
      startSession(tokens)
      await refresh()
    },
    signOut: async () => {
      await logout() // only the server can delete the cookie, so a failure must be shown and not hidden
      clearSession()
      setSession({ status: 'anonymous', user: null, left: true })
    },
    canManage: ['owner', 'admin'].includes(session.user?.role),
    canScan: Boolean(session.user) && session.user.role !== 'read_only',
  }), [session, refresh])

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}

export const useSession = () => useContext(SessionContext)
