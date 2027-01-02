import { useState } from 'react'
import { Link } from 'react-router-dom'
import CopyField from '../components/CopyField'
import NewPassword from '../components/NewPassword'
import { Button, ConfirmDialog, Field, Load, Notice, PageHeader, Panel } from '../components/ui'
import * as api from '../api'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'
import { useSession } from '../hooks/useSession'
import { ROLES, formatAgo, formatDate, roleLabel } from '../lib/format'

const ASSIGNABLE = ['admin', 'auditor', 'read_only']

function Organization({ org, reload }) {
  const { refresh } = useSession()
  const [name, setName] = useState(org.name)
  const [saved, setSaved] = useState(false)
  const save = useAction(async event => {
    event.preventDefault()
    await api.updateOrg(name.trim())
    setSaved(true)
    await Promise.all([reload(), refresh()])
  })
  return (
    <Panel title="Organization">
      <form onSubmit={save.run} className="flex flex-wrap items-end gap-3">
        <Field className="min-w-60 flex-1" label="Name" required maxLength={120} value={name} hint="Shown to members and in invitations."
          onChange={event => { setName(event.target.value); setSaved(false) }} />
        <Button type="submit" className="sm:mb-7" busy={save.busy} disabled={!name.trim() || name.trim() === org.name}>Save name</Button>
      </form>
      <Notice kind="error">{save.error}</Notice>
      <Notice kind="success">{saved && 'Name saved.'}</Notice>
    </Panel>
  )
}

function Members({ org, reload, ask }) {
  const { user, canManage } = useSession()
  const isOwner = user.role === 'owner'
  const changeRole = useAction(async (id, role) => { await api.changeMemberRole(id, role); await reload() })
  return (
    <Panel title="Members" flush>
      {changeRole.error && <Notice kind="error" className="m-5">{changeRole.error}</Notice>}
      <ul>
        {org.members.map(member => (
          <li key={member.user_id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line px-5 py-3 last:border-0">
            <div className="min-w-0">
              <div className="truncate font-medium">{member.full_name || member.email}{member.is_current && <span className="font-normal text-soft"> (you)</span>}</div>
              <div className="truncate text-sm text-soft">{member.email}, joined {formatDate(member.joined_at)}</div>
            </div>
            <div className="flex items-center gap-2">
              {isOwner && member.role !== 'owner' ? (
                <select className="input w-auto" aria-label={`Role of ${member.email}`} value={member.role} disabled={changeRole.busy}
                  onChange={event => changeRole.run(member.user_id, event.target.value)}>
                  {ASSIGNABLE.map(role => <option key={role} value={role}>{roleLabel(role)}</option>)}
                </select>
              ) : <span className="text-sm text-soft">{roleLabel(member.role)}</span>}
              {canManage && !member.is_current && member.role !== 'owner' && (
                <Button variant="quiet" aria-label={`Remove ${member.email}`} onClick={() => ask({
                  title: `Remove ${member.full_name || member.email}?`, confirm: 'Remove member',
                  body: 'They are signed out at once and lose access to your organization. The scans they uploaded stay.',
                  action: () => api.removeMember(member.user_id),
                })}>Remove</Button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </Panel>
  )
}

function Invites({ org, reload, ask }) {
  const [email, setEmail] = useState('')
  const [role, setRole] = useState('auditor')
  const [invited, setInvited] = useState(null)
  const invite = useAction(async event => {
    event.preventDefault()
    setInvited(null)
    const address = email.trim()
    const { invite_url } = await api.inviteMember(address, role)
    setInvited({ address, invite_url })
    setEmail('')
    await reload()
  })

  return (
    <Panel title="Invite someone">
      {org.plan === 'free' ? (
        <p className="text-soft">The Free plan is for one person. <Link className="link" to="/billing">Upgrade</Link> to invite your team.</p>
      ) : (
        <form onSubmit={invite.run} className="grid items-start gap-4 sm:grid-cols-[1fr_11rem_auto]">
          <Field label="Email" type="email" required value={email} onChange={event => setEmail(event.target.value)} />
          <Field label="Role" as="select" value={role} hint={`${ROLES[role].can}.`} onChange={event => setRole(event.target.value)}>
            {ASSIGNABLE.map(key => <option key={key} value={key}>{roleLabel(key)}</option>)}
          </Field>
          <Button type="submit" className="sm:mt-7" busy={invite.busy}>Send invite</Button>
        </form>
      )}
      <Notice kind="error" className="mt-4">{invite.error}</Notice>
      {invited && (
        <div className="mt-4 space-y-2">
          <p>{invited.address} will get an email. You can also send them this link yourself:</p>
          <CopyField label="Invitation link" value={invited.invite_url} />
        </div>
      )}
      {org.pending_invites.length > 0 && (
        <>
          <h3 className="mb-1 mt-6 text-sm">Waiting for an answer</h3>
          <ul>
            {org.pending_invites.map(item => (
              <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 border-b border-line py-2.5 last:border-0">
                <span className="min-w-0 truncate">{item.email} <span className="text-sm text-soft">{roleLabel(item.role)}, expires {formatDate(item.expires_at)}</span></span>
                <Button variant="quiet" aria-label={`Cancel the invite for ${item.email}`} onClick={() => ask({
                  title: `Cancel the invite for ${item.email}?`, body: 'The link they received stops working.', confirm: 'Cancel invite',
                  action: () => api.revokeInvite(item.id),
                })}>Cancel invite</Button>
              </li>
            ))}
          </ul>
        </>
      )}
    </Panel>
  )
}

function Slack({ org, reload }) {
  const [url, setUrl] = useState('')
  const save = useAction(async value => { await api.saveSlackWebhook(value); setUrl(''); await reload() })
  return (
    <Panel title="Slack notifications">
      {org.slack_connected ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p>Connected. Scan results are posted to your Slack channel.</p>
          <Button variant="quiet" busy={save.busy} onClick={() => save.run(null)}>Disconnect</Button>
        </div>
      ) : (
        <form onSubmit={event => { event.preventDefault(); save.run(url.trim()) }} className="flex flex-wrap items-end gap-3">
          <Field className="min-w-60 flex-1" label="Incoming webhook URL" type="url" required autoComplete="off" value={url} placeholder="https://hooks.slack.com/services/"
            hint="Create one in Slack under Apps, Incoming Webhooks. Connecting sends a test message." onChange={event => setUrl(event.target.value)} />
          <Button type="submit" className="sm:mb-7" busy={save.busy}>Connect</Button>
        </form>
      )}
      <Notice kind="error" className="mt-3">{save.error}</Notice>
    </Panel>
  )
}

function Account() {
  const { user } = useSession()
  const [form, setForm] = useState({ current: '', next: '' })
  const [done, setDone] = useState(false)
  const [verification, setVerification] = useState(null)
  const change = useAction(async event => {
    event.preventDefault()
    setDone(false)
    await api.changePassword(form.current, form.next)
    setForm({ current: '', next: '' })
    setDone(true)
  })
  const verify = useAction(async () => setVerification(await api.requestVerification()))
  return (
    <Panel title="Your account">
      <p>Signed in as {user.email}.{!user.email_verified && !verification && <> This address is not confirmed. <button className="link" disabled={verify.busy} onClick={verify.run}>Send a confirmation email</button></>}</p>
      <Notice kind="error" className="mt-3">{verify.error}</Notice>
      {verification && (
        <Notice kind="success" className="mt-3">{verification.message}.
          {verification.verification_url && <> <a className="link" href={verification.verification_url}>Open the link (development only)</a></>}
        </Notice>
      )}
      <form onSubmit={change.run} className="mt-6 max-w-md space-y-4">
        <h3>Change password</h3>
        <input type="text" autoComplete="username" value={user.email} readOnly hidden />
        <Field label="Current password" type="password" autoComplete="current-password" required value={form.current} onChange={event => setForm({ ...form, current: event.target.value })} />
        <NewPassword label="New password" value={form.next} onChange={next => setForm({ ...form, next })} />
        <Notice kind="error">{change.error}</Notice>
        <Notice kind="success">{done && 'Password changed. Your other devices have been signed out.'}</Notice>
        <Button type="submit" busy={change.busy}>Change password</Button>
      </form>
    </Panel>
  )
}

/** "Chrome on Windows" from a user agent string. */
function deviceName(agent = '') {
  const browser = [['Edg/', 'Edge'], ['OPR/', 'Opera'], ['Firefox/', 'Firefox'], ['Chrome/', 'Chrome'], ['Safari/', 'Safari']].find(([key]) => agent?.includes(key))?.[1]
  const system = [['Windows', 'Windows'], ['Android', 'Android'], ['iPhone', 'iPhone'], ['iPad', 'iPad'], ['Mac OS', 'macOS'], ['Linux', 'Linux']].find(([key]) => agent?.includes(key))?.[1]
  return browser ? `${browser}${system ? ` on ${system}` : ''}` : 'Unknown device'
}

function Sessions() {
  const sessions = useApi('/auth/sessions')
  const revoke = useAction(async id => { await api.revokeSession(id); await sessions.reload() })
  return (
    <Load from={sessions}>
      {list => (
        <Panel title="Where you are signed in" flush>
          {revoke.error && <Notice kind="error" className="m-5">{revoke.error}</Notice>}
          <ul>
            {list.map(session => (
              <li key={session.session_id} className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3 last:border-0">
                <div>
                  <div className="font-medium">{deviceName(session.user_agent)}</div>
                  <div className="text-sm text-soft">{session.current ? 'This device' : `Last used ${formatAgo(session.last_used_at)}`}{session.ip_address && `, ${session.ip_address}`}</div>
                </div>
                {!session.current && <Button variant="quiet" disabled={revoke.busy} onClick={() => revoke.run(session.session_id)}>Sign out</Button>}
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </Load>
  )
}

export default function Settings() {
  const { canManage } = useSession()
  const org = useApi('/orgs/me')
  const [request, setRequest] = useState(null)
  const confirm = useAction(async () => {
    await request.action()
    setRequest(null)
    await org.reload()
  })
  const ask = next => { confirm.setError(''); setRequest(next) }

  return (
    <div className="max-w-3xl">
      <PageHeader title="Settings" />
      <div className="space-y-6">
        <Load from={org}>
          {data => (
            <div className="space-y-6">
              {canManage && <Organization org={data} reload={org.reload} />}
              <Members org={data} reload={org.reload} ask={ask} />
              {canManage && <Invites org={data} reload={org.reload} ask={ask} />}
              {canManage && <Slack org={data} reload={org.reload} />}
            </div>
          )}
        </Load>
        <Account />
        <Sessions />
      </div>
      <ConfirmDialog request={request && { ...request, run: confirm.run }} onClose={() => setRequest(null)} busy={confirm.busy} error={confirm.error} />
    </div>
  )
}
