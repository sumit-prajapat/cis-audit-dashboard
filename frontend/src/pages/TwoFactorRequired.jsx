import AuthPage from '../components/AuthPage'
import { TwoFactorSetup } from '../components/TwoFactor'
import { Notice } from '../components/ui'
import { useAction } from '../hooks/useAction'
import { useSession } from '../hooks/useSession'

/** Shown instead of the app to members who still have to meet their organization's requirement. */
export default function TwoFactorRequired() {
  const { user, refresh, signOut } = useSession()
  const leave = useAction(signOut)
  return (
    <AuthPage title="Set up two-factor sign-in" intro={`${user.org_name} requires it from every member. It takes about two minutes.`}
      footer={<>Signed in as {user.email}. <button className="link" disabled={leave.busy} onClick={leave.run}>Sign out</button></>}>
      <TwoFactorSetup onDone={refresh} />
      <Notice kind="error" className="mt-4">{leave.error}</Notice>
    </AuthPage>
  )
}
