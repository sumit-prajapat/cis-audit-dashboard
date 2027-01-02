/** The API sends UTC times without a time zone, which the browser would read as local time. */
export function toDate(value) {
  if (!value) return null
  return new Date(/(Z|[+-]\d\d:?\d\d)$/.test(value) || value.length <= 10 ? value : `${value}Z`)
}

const DATE = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })
const DATE_TIME = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const RELATIVE = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' })

export const formatDate = value => (value ? DATE.format(toDate(value)) : 'Never')
export const formatDateTime = value => (value ? DATE_TIME.format(toDate(value)) : 'Never')

export function formatAgo(value) {
  if (!value) return 'Never'
  const minutes = Math.round((toDate(value) - Date.now()) / 60_000)
  if (Math.abs(minutes) < 60) return RELATIVE.format(minutes, 'minute')
  if (Math.abs(minutes) < 60 * 24) return RELATIVE.format(Math.round(minutes / 60), 'hour')
  if (Math.abs(minutes) < 60 * 24 * 30) return RELATIVE.format(Math.round(minutes / 1440), 'day')
  return formatDate(value)
}

export const formatScore = score => (score == null ? 'Not scored' : `${Math.round(score)}%`)
export const count = (n, one, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`

export const osName = os => ({ windows: 'Windows', linux: 'Linux', macos: 'macOS' })[os?.toLowerCase()] || os || 'Unknown'

/** "Windows 11 (10.0.26100)" or "Ubuntu 24.04 LTS". Older Linux scans hold a kernel build string instead of a name. */
export const systemName = (os, version) =>
  (!version || version.startsWith('#') ? osName(os) : os === 'windows' ? `Windows ${version}` : version)

export const ROLES = {
  owner: { label: 'Owner', can: 'Full access, including billing' },
  admin: { label: 'Admin', can: 'Manages members, devices and settings' },
  auditor: { label: 'Auditor', can: 'Runs scans and creates reports' },
  read_only: { label: 'Viewer', can: 'Sees results only' },
}
export const roleLabel = role => ROLES[role]?.label || role

/** Check IDs look like WIN-ACC-001. The middle part is the area it belongs to. */
const AREAS = {
  ACC: 'Password and lockout policy', PWD: 'Password and lockout policy', USR: 'User accounts', FW: 'Firewall',
  RDP: 'Remote access', SSH: 'Remote access', UPD: 'Updates', AV: 'Antivirus', AUD: 'Audit logging',
  SVC: 'Unneeded services', SEC: 'System protection', SYS: 'System protection', CRON: 'System protection',
}
export const areaOf = checkId => AREAS[checkId?.split('-')[1]] || 'Other'

export const SEVERITIES = ['critical', 'high', 'medium', 'low']
export const severityRank = severity => {
  const rank = SEVERITIES.indexOf(severity?.toLowerCase())
  return rank === -1 ? SEVERITIES.length : rank
}
