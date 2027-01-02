/**
 * What each check is about, and what is wrong when it fails. The scanner's own titles say how a setting
 * should be ("SSH Root Login Disabled"), which reads like good news in a list of problems.
 * Scans of a newer scanner may hold checks that are missing here. They keep the scanner's title.
 */
const CHECKS = {
  'WIN-ACC-001': ['Minimum password length', 'Short passwords are allowed'],
  'WIN-ACC-002': ['Maximum password age', 'Passwords can stay the same for over a year'],
  'WIN-ACC-003': ['Lockout after wrong passwords', 'Accounts do not lock soon enough after wrong passwords'],
  'WIN-ACC-004': ['Lockout duration', 'Locked accounts open again too soon'],
  'WIN-USR-001': ['Guest account', 'The Guest account is on'],
  'WIN-USR-002': ['Built-in Administrator name', 'The built-in Administrator account has its default name'],
  'WIN-USR-003': ['Number of local administrators', 'Too many local administrators'],
  'WIN-FW-001': ['Firewall on domain networks', 'The firewall is off on domain networks'],
  'WIN-FW-002': ['Firewall on private networks', 'The firewall is off on private networks'],
  'WIN-FW-003': ['Firewall on public networks', 'The firewall is off on public networks'],
  'WIN-RDP-001': ['Remote Desktop identity check', 'Remote Desktop opens a session before checking who connects'],
  'WIN-RDP-002': ['Remote Desktop', 'Remote Desktop is on'],
  'WIN-UPD-001': ['Automatic updates', 'Automatic updates are off'],
  'WIN-AV-001': ['Defender real-time protection', 'Defender real-time protection is off'],
  'WIN-AV-002': ['Defender signatures', 'Defender signatures are out of date'],
  'WIN-AUD-001': ['Logging of sign-ins', 'Sign-ins are not fully logged'],
  'WIN-AUD-002': ['Logging of password checks', 'Password checks are not fully logged'],
  'WIN-AUD-003': ['Logging of PowerShell scripts', 'PowerShell scripts are not logged'],
  'WIN-SVC-001': ['Telnet service', 'Telnet can run'],
  'WIN-SVC-002': ['Remote Registry service', 'Remote Registry can run'],
  'WIN-SVC-003': ['SNMP service', 'SNMP can run'],
  'WIN-SEC-001': ['BitLocker drive encryption', 'The system drive is not encrypted'],
  'WIN-SEC-002': ['User Account Control', 'User Account Control is off'],
  'WIN-SEC-003': ['SMBv1 file sharing', 'The outdated SMBv1 protocol is on'],
  'WIN-SEC-004': ['Screen lock after inactivity', 'The screen does not lock within 15 minutes'],
  'LNX-SSH-001': ['Root sign-in over SSH', 'Root can sign in over SSH'],
  'LNX-SSH-002': ['Sign-in attempts per SSH connection', 'SSH allows too many sign-in attempts'],
  'LNX-SSH-003': ['Empty passwords over SSH', 'SSH accepts empty passwords'],
  'LNX-SSH-004': ['SSH protocol version', 'SSH accepts the broken protocol version 1'],
  'LNX-SSH-005': ['Timeout of idle SSH sessions', 'Idle SSH sessions stay open'],
  'LNX-FW-001': ['Firewall', 'The firewall is off'],
  'LNX-FW-002': ['Incoming traffic', 'Incoming traffic is allowed by default'],
  'LNX-PWD-001': ['Maximum password age', 'Passwords can stay the same for over a year'],
  'LNX-PWD-002': ['Minimum password length', 'Short passwords are allowed'],
  'LNX-PWD-003': ['Minimum password age', 'Passwords can be changed back the same day'],
  'LNX-SYS-001': ['Boot menu password', 'The boot menu has no password'],
  'LNX-SYS-002': ['AppArmor or SELinux', 'AppArmor and SELinux are off'],
  'LNX-SYS-003': ['Core dumps', 'Core dumps are allowed'],
  'LNX-SYS-004': ['System files that anyone can change', 'Anyone can change some system files'],
  'LNX-CRON-001': ['Permissions of /etc/crontab', 'Others can read or change /etc/crontab'],
  'LNX-SVC-001': ['Telnet service', 'Telnet is running'],
  'LNX-SVC-002': ['Remote shell service', 'Remote shell is running'],
  'LNX-SVC-003': ['FTP service', 'FTP is running'],
  'LNX-SVC-004': ['NFS file sharing', 'NFS file sharing is running'],
}

/** Neutral name of a check, for any result. */
export const checkName = (id, title) => CHECKS[id]?.[0] || title || id

/** The problem, but only for a failed check. A warning can also mean that the setting could not be read. */
export const problemName = (id, title, failed) => (failed && CHECKS[id]?.[1]) || checkName(id, title)

/** Check IDs look like WIN-ACC-001. The middle part is the area it belongs to. Areas in the order of the sheet. */
export const AREAS = [
  ['Passwords', ['ACC', 'PWD']],
  ['Accounts', ['USR']],
  ['Firewall', ['FW']],
  ['Remote access', ['RDP', 'SSH']],
  ['Updates', ['UPD']],
  ['Antivirus', ['AV']],
  ['Logging', ['AUD']],
  ['Services', ['SVC']],
  ['System', ['SEC', 'SYS', 'CRON']],
]
export const areaOf = id => AREAS.find(([, codes]) => codes.includes(id?.split('-')[1]))?.[0] || 'Other'

/** Checks grouped by area, in the order of the sheet. Areas without checks are left out. */
export function byArea(checks) {
  return [...AREAS.map(([name]) => name), 'Other']
    .map(name => [name, checks.filter(check => areaOf(check.check_id) === name)])
    .filter(([, list]) => list.length)
}
