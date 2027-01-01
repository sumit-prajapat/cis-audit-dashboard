import { useCallback, useEffect, useRef, useState } from 'react'
import { get } from '../api'
import { readCache, writeCache } from '../api/cache'

const STALE_AFTER = 15_000

/**
 * Load data from the API. A cached answer shows at once while a fresh one is fetched, and data is
 * fetched again when the user returns to the tab, for example after running a scan.
 */
export function useApi(url) {
  const [state, setState] = useState({ url: null })
  const request = useRef(0)

  const reload = useCallback(async () => {
    if (!url) return
    const id = ++request.current
    try {
      const data = await get(url)
      writeCache(url, data)
      if (id === request.current) setState({ url, data })
    } catch (error) {
      if (id === request.current) setState({ url, data: readCache(url)?.data, error })
    }
  }, [url])

  useEffect(() => {
    reload()
    const onFocus = () => {
      if (Date.now() - (readCache(url)?.at ?? 0) > STALE_AFTER) reload()
    }
    window.addEventListener('focus', onFocus)
    return () => {
      request.current++ // ignore an answer that arrives after the page has changed
      window.removeEventListener('focus', onFocus)
    }
  }, [reload, url])

  const current = state.url === url ? state : { data: readCache(url)?.data }
  return { data: current.data, error: current.error, loading: !current.data && !current.error, reload }
}
