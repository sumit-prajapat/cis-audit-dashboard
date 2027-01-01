import { Navigate } from 'react-router-dom'
import { useSession } from '../hooks/useSession'

/** Kept for old links. A new account now starts on the overview, which leads to the first scan. */
export default function Onboarding() {
  const { canScan } = useSession()
  return <Navigate to={canScan ? '/quick-scan' : '/dashboard'} replace />
}
