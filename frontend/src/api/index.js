/** The only module that talks to the backend: the session, and one function per endpoint. */
import axios from 'axios'
import { clearCache } from './cache'

const BASE_URL = import.meta.env.VITE_API_URL || ''

// A free Render server sleeps when idle and can take about a minute to answer the first request.
const http = axios.create({ baseURL: BASE_URL, timeout: 90_000 })

// ── Session ───────────────────────────────────────────────
// The refresh token lives in a cookie that scripts cannot read, and the access token only in this
// variable, so a malicious script finds nothing to steal and use elsewhere. The cookie has to belong
// to the website itself, because browsers block cookies of other sites. Requests to these paths
// therefore go to the website's own address, which passes them on (vercel.json, nginx.conf, vite.config.js).
const OWN_ADDRESS = /^\/(auth|orgs)\//
const COOKIE_SESSION = { 'X-Session-Cookie': '1' } // asks the server to leave the refresh token out of its answers

let accessToken = null

// Tells other tabs, and the next visit, that someone is signed in. Holds no secret.
const FLAG = 'signed_in'
const OLD_KEYS = ['access_token', 'csrf_token', 'token', 'user']
const OLD_REFRESH_TOKEN = 'refresh_token' // earlier versions kept it here. It is moved to the cookie once.
OLD_KEYS.forEach(key => localStorage.removeItem(key))

let handlers = { onEnd: () => {}, onForbidden: () => {} }
export const setSessionHandlers = next => { handlers = next }

export const hasSession = () => Boolean(localStorage.getItem(FLAG) || localStorage.getItem(OLD_REFRESH_TOKEN))

export function startSession({ access_token }) {
  clearCache()
  accessToken = access_token
  localStorage.removeItem(OLD_REFRESH_TOKEN)
  localStorage.setItem(FLAG, String(Date.now())) // a new value, so that other tabs notice a change of account
}

export function clearSession() {
  forgetAccessToken()
  localStorage.removeItem(FLAG)
  localStorage.removeItem(OLD_REFRESH_TOKEN)
}

/** Another tab signed in or out, so what this tab knows may belong to someone else. */
export function forgetAccessToken() {
  accessToken = null
  clearCache()
}

export function onSessionChangeElsewhere(callback) {
  const onStorage = event => { if (event.key === FLAG) callback(Boolean(event.newValue)) }
  window.addEventListener('storage', onStorage)
  return () => window.removeEventListener('storage', onStorage)
}

// One refresh runs at a time, also across tabs, and everyone else waits for it. Each one replaces the cookie.
let refreshing = null
const acrossTabs = task => (navigator.locks ? navigator.locks.request('cis-refresh', task) : task())

function refreshTokens() {
  refreshing ??= acrossTabs(async () => {
    const old = localStorage.getItem(OLD_REFRESH_TOKEN)
    const { data } = await axios.post('/auth/refresh', old ? { refresh_token: old } : {}, { timeout: 90_000, headers: COOKIE_SESSION })
    if (!data.access_token) throw new Error('The server gave an unexpected answer. Try again.')
    accessToken = data.access_token
    if (old) startSession(data)
  }).catch(error => {
    // Only the server can end a session. A lost connection must not sign anyone out.
    if ([401, 403].includes(error.response?.status)) {
      clearSession()
      handlers.onEnd()
    }
    throw error
  }).finally(() => { refreshing = null })
  return refreshing
}

// `anonymous` marks requests that work without a session. For them a 401 means "wrong password".
http.interceptors.request.use(async config => {
  if (OWN_ADDRESS.test(config.url)) {
    config.baseURL = ''
    Object.assign(config.headers, COOKIE_SESSION)
  }
  if (!config.anonymous && !accessToken && hasSession()) await refreshTokens()
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`
  return config
})

http.interceptors.response.use(undefined, async error => {
  const { config, response } = error
  if (!config || config.anonymous) throw error
  if (response?.status === 403 && config.url !== '/auth/me') handlers.onForbidden()
  if (response?.status !== 401 || config.retried || !hasSession()) throw error
  const rejected = config.headers.Authorization
  if (!accessToken || rejected === `Bearer ${accessToken}`) {
    accessToken = null
    await refreshTokens()
  }
  return http({ ...config, retried: true })
})

// ── Errors ────────────────────────────────────────────────
const FIELD_LABELS = { username: 'Email', org_name: 'Organization name', full_name: 'Full name', new_password: 'New password' }

function describeField({ loc = [], msg = '', type }) {
  const key = loc[loc.length - 1]
  const label = FIELD_LABELS[key] || String(key ?? 'This field').replace(/_/g, ' ').replace(/^./, c => c.toUpperCase())
  if (type === 'missing') return `${label} is required.`
  if (/valid email/i.test(msg)) return 'Enter a valid email address.'
  return `${label}: ${msg.replace(/^Value error, /, '')}.`
}

/** Turn any failed request into one sentence that says what went wrong. */
export function errorMessage(error) {
  if (!error?.response) {
    if (error?.code === 'ECONNABORTED') return 'The server took too long to answer. Try again in a minute.'
    if (error?.isAxiosError) return 'Cannot reach the server. Check your connection and try again.'
    return error?.message || 'Something went wrong. Try again.'
  }
  const { data, status } = error.response
  const detail = data?.detail ?? data?.error?.message
  if (Array.isArray(detail)) return detail.map(describeField).join(' ')
  if (typeof detail === 'string') return detail
  if (detail?.message) return detail.message
  if (status === 429) return 'Too many attempts. Wait a few minutes and try again.'
  return `The server could not complete the request (error ${status}). Try again.`
}

// ── Requests ──────────────────────────────────────────────
const body = promise => promise.then(response => response.data)

export const get = url => body(http.get(url))

/** Every change clears the cache, so no page shows data from before it. */
const change = promise => body(promise).then(data => { clearCache(); return data })
const anonymous = { anonymous: true }

export const login = ({ email, password, remember }) =>
  body(http.post('/auth/login', new URLSearchParams({ username: email, password, remember_me: remember }), anonymous))
/** login() answers {two_factor_required, challenge} instead of tokens when a code is needed too. */
export const loginTwoFactor = (challenge, code) => body(http.post('/auth/login/two-factor', { challenge, code }, anonymous))
export const register = form => body(http.post('/auth/register', form, anonymous))
export const logout = () =>
  body(http.post('/auth/logout', {}, anonymous))
export const requestPasswordReset = email => body(http.post('/auth/password-reset/request', { email }, anonymous))
export const confirmPasswordReset = (token, password) =>
  body(http.post('/auth/password-reset/confirm', { token, password }, anonymous))
export const verifyEmail = token => body(http.post('/auth/verify-email', { token }, anonymous))
export const requestVerification = () => body(http.post('/auth/verify-email/request'))
export const changePassword = (current_password, new_password) =>
  body(http.post('/auth/change-password', { current_password, new_password })).then(data => { accessToken = data.access_token; return data })
export const revokeSession = id => change(http.post(`/auth/sessions/${id}/revoke`))
export const setUpTwoFactor = password => body(http.post('/auth/two-factor/setup', { password }))
export const enableTwoFactor = code => change(http.post('/auth/two-factor/enable', { code }))
export const replaceRecoveryCodes = form => change(http.post('/auth/two-factor/recovery-codes', form))
export const disableTwoFactor = form => change(http.post('/auth/two-factor/disable', form))
export const createScannerToken = () => body(http.post('/auth/scanner-token'))

export const updateOrg = name => change(http.put('/orgs/me', { name }))
export const saveSlackWebhook = webhook_url => change(http.put('/orgs/me/slack', { webhook_url }))
export const requireTwoFactor = enabled => change(http.put('/orgs/me/two-factor', { enabled }))
export const setEmailAlerts = enabled => change(http.put('/orgs/me/alerts', { enabled }))
export const inviteMember = (email, role) => change(http.post('/orgs/invite', { email, role }))
export const revokeInvite = id => change(http.delete(`/orgs/invite/${id}`))
export const removeMember = id => change(http.delete(`/orgs/members/${id}`))
export const resetMemberTwoFactor = id => change(http.delete(`/orgs/members/${id}/two-factor`))
export const changeMemberRole = (id, role) => change(http.put(`/orgs/members/${id}/role`, { role }))
export const acceptInvite = (token, form) => body(http.post(`/orgs/invite/${token}/accept`, form, anonymous))

export const removeDevice = id => change(http.delete(`/api/devices/${id}`))
export const createReport = (title, scan_id) =>
  change(http.post('/api/reports', { title, report_type: 'compliance', format: 'pdf', scan_id }))

export const startCheckout = plan => body(http.post('/billing/checkout', null, { params: { plan } }))
export const openBillingPortal = () => body(http.post('/billing/portal'))

/** Public files, such as the scanner. */
export const publicUrl = path => `${BASE_URL}${path}`
/** The address a scanner on another computer should upload to. */
export const apiOrigin = () => BASE_URL || window.location.origin

/** Download a file that needs a signed-in user. A plain link cannot send the access token. */
export async function download(url, fallbackName) {
  let response
  try {
    response = await http.get(url, { responseType: 'blob' })
  } catch (error) {
    // The error body arrives as a blob too. Read it, so that errorMessage() can show the reason.
    if (error.response?.data instanceof Blob) {
      error.response.data = await error.response.data.text().then(JSON.parse).catch(() => null)
    }
    throw error
  }
  const name = /filename="?([^";]+)"?/.exec(response.headers['content-disposition'] || '')?.[1] || fallbackName
  const link = Object.assign(document.createElement('a'), { href: URL.createObjectURL(response.data), download: name })
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000)
}
