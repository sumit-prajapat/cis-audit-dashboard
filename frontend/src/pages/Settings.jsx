import { useState } from 'react'
import { Link } from 'react-router-dom'
import CopyField from '../components/CopyField'
import NewPassword from '../components/NewPassword'
import TwoFactor from '../components/TwoFactor'
import { Button, ConfirmDialog, Field, Load, Notice, PageHeader, SettingsGroup } from '../components/ui'
import * as api from '../api'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'
import { useSession } from '../hooks/useSession'
import { ROLES, count, formatAgo, formatDate, roleLabel } from '../lib/format'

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
    <SettingsGroup title="Organization" about="The name is shown to members and in invitations.">
      <form onSubmit={save.run} className="flex flex-wrap items-end gap-3">
        <Field className="min-w-60 flex-1" label="Name" required maxLength={120} value={name}
          onChange={event => { setName(event.target.value); setSaved(false) }} />
        <Button type="submit" busy={save.busy} disabled={!name.trim() || name.trim() === org.name}>Save name</Button>
      </form>
      <Notice kind="error">{save.error}</Notice>
      <Notice kind="success">{saved && 'Name saved.'}</Notice>
    </SettingsGroup>
  )
}

function Members({ org, reload, ask }) {
  const { user, canManage } = useSession()
  const isOwner = user.role === 'owner'
  const changeRole = useAction(async (id, role) => { await api.changeMemberRole(id, role); await reload() })
  return (
    <SettingsGroup title="Members" about="Owners and admins manage the organization, auditors run scans, viewers see results.">
      {changeRole.error && <Notice kind="error">{changeRole.error}</Notice>}
      <ul>
        {org.members.map(member => (
          <li key={member.user_id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line py-3 first:pt-0 last:border-0 last:pb-0">
            <div className="min-w-0">
              <div className="truncate font-medium">{member.full_name || member.email}{member.is_current && <span className="font-normal text-soft"> (you)</span>}</div>
              <div className="break-words text-sm text-soft">{member.email}, joined {formatDate(member.joined_at)}{canManage && `, two-factor ${member.two_factor ? 'on' : 'off'}`}</div>
            </div>
            <div className="flex items-center gap-2">
              {isOwner && member.role !== 'owner' ? (
                <select className="input w-auto" aria-label={`Role of ${member.email}`} value={member.role} disabled={changeRole.busy}
                  onChange={event => changeRole.run(member.user_id, event.target.value)}>
                  {ASSIGNABLE.map(role => <option key={role} value={role}>{roleLabel(role)}</option>)}
                </select>
              ) : <span className="text-sm text-soft">{roleLabel(member.role)}</span>}
              {member.two_factor && !member.is_current && (isOwner || !['owner', 'admin'].includes(member.role)) && (
                <Button variant="quiet" aria-label={`Reset two-factor of ${member.email}`} onClick={() => ask({
                  title: `Reset two-factor of ${member.full_name || member.email}?`, confirm: 'Reset two-factor',
                  body: 'Do this only if they lost their phone and their recovery codes, and you are sure it is them asking. They are signed out, and can then sign in with only their password.',
                  action: () => api.resetMemberTwoFactor(member.user_id),
                })}>Reset two-factor</Button>
              )}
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
    </SettingsGroup>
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
    <SettingsGroup title="Invite someone" about={org.can_send_email ? 'They get an email with a link that works for 3 days.' : 'You get a link to send them. It works for 3 days.'}>
      {org.plan === 'free' ? (
        <p className="text-soft">The Free plan is for one person. <Link className="link" to="/billing">Upgrade</Link> to invite your team.</p>
      ) : (
        <form onSubmit={invite.run} className="grid items-start gap-4 sm:grid-cols-[1fr_11rem_auto]">
          <Field label="Email" type="email" required value={email} onChange={event => setEmail(event.target.value)} />
          <Field label="Role" as="select" value={role} hint={`${ROLES[role].can}.`} onChange={event => setRole(event.target.value)}>
            {ASSIGNABLE.map(key => <option key={key} value={key}>{roleLabel(key)}</option>)}
          </Field>
          <Button type="submit" className="sm:mt-7" busy={invite.busy}>{org.can_send_email ? 'Send invite' : 'Create invite'}</Button>
        </form>
      )}
      <Notice kind="error" className="mt-4">{invite.error}</Notice>
      {invited && (
        <div className="mt-4 space-y-2">
          <p>{org.can_send_email ? `${invited.address} will get an email. You can also send them this link yourself:` : `Send this link to ${invited.address}:`}</p>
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
    </SettingsGroup>
  )
}

/** Only the owner sees this. It can keep other members out until they have set up two-factor. */
function SignInRule({ org, ask }) {
  const me = org.members.find(member => member.is_current)
  const without = org.members.filter(member => !member.two_factor).length
  return (
    <SettingsGroup title="Sign-in rule" about="Applies to every member, including admins.">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <p className="max-w-prose">{org.require_two_factor
          ? `Everyone needs two-factor sign-in. ${without ? `${count(without, 'member has', 'members have')} not set it up yet and cannot see anything until they do.` : 'All members have set it up.'}`
          : me.two_factor ? 'Two-factor sign-in is optional.' : 'Two-factor sign-in is optional. To require it, turn it on for your own account first, further down this page.'}</p>
        {org.require_two_factor
          ? <Button variant="quiet" onClick={() => ask({
            title: 'Make two-factor sign-in optional?', body: 'Members can then turn it off, and sign in with only a password.', confirm: 'Make optional',
            action: () => api.requireTwoFactor(false),
          })}>Make optional</Button>
          : <Button disabled={!me.two_factor} onClick={() => ask({
            title: 'Require two-factor sign-in?', confirm: 'Require it', variant: 'primary',
            body: without ? `${count(without, 'member does', 'members do')} not use it yet. They have to set it up before they can go on.` : 'All members use it already. New members will have to set it up when they join.',
            action: () => api.requireTwoFactor(true),
          })}>Require it</Button>}
      </div>
    </SettingsGroup>
  )
}

function Alerts({ org, reload }) {
  const save = useAction(async enabled => { await api.setEmailAlerts(enabled); await reload() })
  return (
    <SettingsGroup title="Alerts" about="Sent when a check fails that passed in the scan before.">
      <label className="flex w-fit items-center gap-2.5">
        <input type="checkbox" className="h-4 w-4 accent-accent" checked={org.email_alerts} disabled={save.busy} onChange={event => save.run(event.target.checked)} />
        Email the owner and all admins
      </label>
      {org.email_alerts && !org.can_send_email && <Notice kind="warning">This server is not set up to send email yet, so no alerts go out. Whoever runs it has to add an email key.</Notice>}
      <Notice kind="error">{save.error}</Notice>
    </SettingsGroup>
  )
}

function Slack({ org, reload }) {
  const [url, setUrl] = useState('')
  const save = useAction(async value => { await api.saveSlackWebhook(value); setUrl(''); await reload() })
  return (
    <SettingsGroup title="Slack" about="Posts the result of every scan to a channel.">
      {org.slack_connected ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p>Connected to your Slack channel</p>
          <Button variant="quiet" busy={save.busy} onClick={() => save.run(null)}>Disconnect</Button>
        </div>
      ) : (
        <form onSubmit={event => { event.preventDefault(); save.run(url.trim()) }} className="flex flex-wrap items-start gap-3">
          <Field className="min-w-60 flex-1" label="Incoming webhook URL" type="url" required autoComplete="off" value={url} placeholder="https://hooks.slack.com/services/"
            hint="Create one in Slack under Apps, Incoming Webhooks. Connecting sends a test message." onChange={event => setUrl(event.target.value)} />
          <Button type="submit" className="sm:mt-7" busy={save.busy}>Connect</Button>
        </form>
      )}
      <Notice kind="error" className="mt-3">{save.error}</Notice>
    </SettingsGroup>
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
    <SettingsGroup title="Your account" about="Changing your password signs out your other devices.">
      <p>Signed in as {user.email}.{!user.email_verified && !verification && <> This address is not confirmed. <button className="link" disabled={verify.busy} onClick={verify.run}>Send a confirmation email</button></>}</p>
      <Notice kind="error" className="mt-3">{verify.error}</Notice>
      {verification && (
        <Notice kind="success" className="mt-3">{verification.message}.
          {verification.verification_url && <> <a className="link" href={verification.verification_url}>Open the link (development only)</a></>}
        </Notice>
      )}
      <form onSubmit={change.run} className="max-w-md space-y-4">
        <h3>Change password</h3>
        <input type="text" autoComplete="username" value={user.email} readOnly hidden />
        <Field label="Current password" type="password" autoComplete="current-password" required value={form.current} onChange={event => setForm({ ...form, current: event.target.value })} />
        <NewPassword label="New password" value={form.next} onChange={next => setForm({ ...form, next })} />
        <Notice kind="error">{change.error}</Notice>
        <Notice kind="success">{done && 'Password changed. Your other devices have been signed out.'}</Notice>
        <Button type="submit" busy={change.busy}>Change password</Button>
      </form>
    </SettingsGroup>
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
        <SettingsGroup title="Where you are signed in" about="Sign out a device that you do not recognize, then change your password.">
          {revoke.error && <Notice kind="error">{revoke.error}</Notice>}
          <ul>
            {list.map(session => (
              <li key={session.session_id} className="flex flex-wrap items-center justify-between gap-3 border-b border-line py-3 first:pt-0 last:border-0 last:pb-0">
                <div>
                  <div className="font-medium">{deviceName(session.user_agent)}</div>
                  <div className="text-sm text-soft">{session.current ? 'This device' : `Last used ${formatAgo(session.last_used_at)}`}{session.ip_address && `, ${session.ip_address}`}</div>
                </div>
                {!session.current && <Button variant="quiet" disabled={revoke.busy} onClick={() => revoke.run(session.session_id)}>Sign out</Button>}
              </li>
            ))}
          </ul>
        </SettingsGroup>
      )}
    </Load>
  )
}

export default function Settings() {
  const { user, canManage } = useSession()
  const org = useApi('/orgs/me')
  const [request, setRequest] = useState(null)
  const [signIns, setSignIns] = useState(0) // a new number loads the list of sessions again
  const confirm = useAction(async () => {
    await request.action()
    setRequest(null)
    await org.reload()
  })
  const ask = next => { confirm.setError(''); setRequest(next) }

  return (
    <>
      <PageHeader title="Settings" />
      <div>
        <Load from={org}>
          {data => (
            <div>
              {canManage && <Organization org={data} reload={org.reload} />}
              <Members org={data} reload={org.reload} ask={ask} />
              {canManage && <Invites org={data} reload={org.reload} ask={ask} />}
              {user.role === 'owner' && <SignInRule org={data} reload={org.reload} ask={ask} />}
              {canManage && <Alerts org={data} reload={org.reload} />}
              {canManage && <Slack org={data} reload={org.reload} />}
            </div>
          )}
        </Load>
        <Account />
        <TwoFactor key={`rule-${org.data?.require_two_factor}`} onTurnedOn={() => { setSignIns(signIns + 1); org.reload() }} />
        <Sessions key={signIns} />
      </div>
      <ConfirmDialog request={request && { ...request, run: confirm.run }} onClose={() => setRequest(null)} busy={confirm.busy} error={confirm.error} />
    </>
  )
}
