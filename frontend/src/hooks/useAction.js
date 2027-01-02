import { useCallback, useState } from 'react'
import { errorMessage } from '../api'

/** Run a request from a button or form, and keep track of whether it is busy or has failed. */
export function useAction(action) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const run = useCallback(async (...args) => {
    setBusy(true)
    setError('')
    try {
      return await action(...args)
    } catch (failure) {
      setError(errorMessage(failure))
      return undefined
    } finally {
      setBusy(false)
    }
  }, [action])

  return { run, busy, error, setError }
}
