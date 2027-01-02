import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Empty, Load, Notice, PageHeader, Segments } from '../components/ui'
import { get } from '../api'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'
import { roleLabel, toDate } from '../lib/format'

const WHO = entry => entry.actor || 'A former member'

/** One sentence per action. The server only stores what happened and to whom. */
const SENTENCES = {
  'auth.login': e => `${WHO(e)} signed in`,
  'auth.login_failed': e => `Wrong ${/code/i.test(e.reason) ? 'two-factor code' : 'password'} for ${WHO(e)}`,
  'auth.logout': e => `${WHO(e)} signed out`,
  'auth.register': e => `${WHO(e)} created the organization`,
  'auth.password_changed': e => `${WHO(e)} changed their password`,
  'auth.password_reset_requested': e => `Someone asked for a link to reset the password of ${WHO(e)}`,
  'auth.password_reset_completed': e => `${WHO(e)} chose a new password with an emailed link`,
  'auth.recovery_code_used': e => `${WHO(e)} used a recovery code`,
  'auth.recovery_codes_replaced': e => `${WHO(e)} created new recovery codes`,
  'auth.scanner_token_created': e => `${WHO(e)} created a scanner token`,
  'auth.session_revoked': e => `${WHO(e)} was signed out on one device, because an outdated sign-in was used there`,
  'auth.two_factor_enabled': e => `${WHO(e)} turned on two-factor sign-in`,
  'auth.two_factor_disabled': e => `${WHO(e)} turned off two-factor sign-in`,
  'auth.two_factor_reset': e => `${WHO(e)} reset two-factor sign-in of ${e.target || 'a former member'}`,
  'org.renamed': e => `${WHO(e)} renamed the organization to ${e.target}`,
  'org.two_factor_required': e => `${WHO(e)} made two-factor sign-in a requirement`,
  'org.two_factor_optional': e => `${WHO(e)} made two-factor sign-in optional`,
  'org.alerts_on': e => `${WHO(e)} switched on email alerts`,
  'org.alerts_off': e => `${WHO(e)} switched off email alerts`,
  'org.slack_connected': e => `${WHO(e)} connected Slack`,
  'org.slack_disconnected': e => `${WHO(e)} disconnected Slack`,
  'org.slack_updated': e => `${WHO(e)} changed the Slack connection`,
  'org.member_invited': e => `${WHO(e)} invited ${e.target || 'someone'}${e.role ? ` as ${roleLabel(e.role).toLowerCase()}` : ''}`,
  'org.invite_revoked': e => `${WHO(e)} cancelled the invite for ${e.target || 'someone'}`,
  'org.invite_accepted': e => `${WHO(e)} joined the organization`,
  'org.member_removed': e => `${WHO(e)} removed ${e.target || 'a member'}`,
  'org.role_changed': e => `${WHO(e)} changed the role of ${e.target || 'a former member'}${e.role ? ` to ${roleLabel(e.role).toLowerCase()}` : ''}`,
  'billing.plan_changed': e => `The plan changed to ${e.target}`,
  'scan.submitted': e => `${WHO(e)} uploaded a scan${e.target ? ` of ${e.target}` : ''}`,
  'device.removed': e => `${WHO(e)} removed the device${e.target ? ` ${e.target}` : ''}`,
  'report.created': e => `${WHO(e)} created the report${e.target ? ` "${e.target}"` : ''}`,
}
const sentence = entry => SENTENCES[entry.action]?.(entry) || `${WHO(entry)}: ${entry.action.replace(/[._]/g, ' ')}`

const KINDS = [['', 'Everything'], ['sign-in', 'Sign-in'], ['organization', 'Organization'], ['scans', 'Scans']]
const DAY = new Intl.DateTimeFormat(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
const TIME = new Intl.DateTimeFormat(undefined, { timeStyle: 'short' })

/** [[day, entries]], newest day first. */
function byDay(entries) {
  const days = new Map()
  for (const entry of entries) {
    const day = DAY.format(toDate(entry.created_at))
    days.set(day, [...(days.get(day) || []), entry])
  }
  return [...days]
}

function Log({ kind }) {
  const url = `/orgs/activity${kind && `?kind=${kind}`}`
  const newest = useApi(url)
  const [older, setOlder] = useState({ entries: [], has_more: null })
  const more = useAction(async last => {
    const page = await get(`${url}${kind ? '&' : '?'}before=${last}`)
    setOlder(current => ({ entries: [...current.entries, ...page.entries], has_more: page.has_more }))
  })

  return (
    <Load from={newest}>
      {data => {
        // Entries that arrive meanwhile push others into the older pages, so drop what is there twice
        const entries = [...new Map([...data.entries, ...older.entries].map(entry => [entry.id, entry])).values()]
        if (!entries.length) return <Empty title="Nothing recorded yet">What people do from now on appears here.</Empty>
        return (
          <>
            <div className="max-w-4xl space-y-9">
              {byDay(entries).map(([day, list]) => (
                <section key={day}>
                  <h2 className="border-b border-ink/25 pb-2">{day}</h2>
                  <ul>
                    {list.map(entry => (
                      <li key={entry.id} className="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-x-3 border-b border-line py-2.5 sm:grid-cols-[4.5rem_minmax(0,1fr)_auto]">
                        <time className="num text-soft" dateTime={toDate(entry.created_at).toISOString()}>{TIME.format(toDate(entry.created_at))}</time>
                        <span className={`min-w-0 break-words ${entry.failed ? 'text-fail' : ''}`}>
                          {entry.scan_id ? <Link className="name font-normal" to={`/scans/${entry.scan_id}`}>{sentence(entry)}</Link> : sentence(entry)}
                        </span>
                        {entry.ip_address && <span className="num col-start-2 text-sm leading-[1.4rem] text-soft sm:col-start-3">{entry.ip_address}</span>}
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>
            <Notice kind="error" className="mt-5">{more.error}</Notice>
            {(older.has_more ?? data.has_more) && (
              <div className="mt-5"><Button variant="quiet" busy={more.busy} onClick={() => more.run(entries[entries.length - 1].id)}>Show older</Button></div>
            )}
          </>
        )
      }}
    </Load>
  )
}

export default function Activity() {
  const [kind, setKind] = useState('')
  return (
    <>
      <PageHeader title="Activity log">Who signed in, changed settings and uploaded scans, and from which address. Owners and admins can see this.</PageHeader>
      <div className="mb-8 overflow-x-auto"><Segments label="Show" options={KINDS} value={kind} onChange={setKind} /></div>
      <Log key={kind} kind={kind} />
    </>
  )
}
