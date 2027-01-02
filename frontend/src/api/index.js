/** The only module that talks to the backend: session storage, token refresh, and one function per endpoint. */
import axios from 'axios'
import { clearCache } from './cache'

const BASE_URL = import.meta.env.VITE_API_URL || ''

// A free Render server sleeps when idle and can take about a minute to answer the first request.
const http = axios.create({ baseURL: BASE_URL, withCredentials: true, timeout: 90_000 })

// ── Session storage ───────────────────────────────────────
const STORAGE_KEYS = ['access_token', 'refresh_token', 'csrf_token', 'token', 'user'] // the last two are from older versions
const stored = key => localStorage.getItem(key)

let onSessionEnd = () => {}
export const setSessionEndHandler = handler => { onSessionEnd = handler }

export const hasSession = () => Boolean(stored('access_token') || stored('refresh_token'))

export function saveTokens(data) {
  for (const key of ['access_token', 'refresh_token', 'csrf_token']) {
    if (data[key]) localStorage.setItem(key, data[key])
  }
}

export function clearSession() {
  STORAGE_KEYS.forEach(key => localStorage.removeItem(key))
  clearCache()
}

// ── Token refresh ─────────────────────────────────────────
// A refresh token works once. Parallel requests, or a second tab, that each tried to use it
// would sign the user out, so one refresh runs at a time and everyone else waits for it.
let refreshing = null

const acrossTabs = task => (navigator.locks ? navigator.locks.request('cis-refresh', task) : task())

function refreshTokens(rejectedToken) {
  refreshing ??= acrossTabs(async () => {
    if (stored('access_token') && stored('access_token') !== rejectedToken) return // another tab was faster
    const { data } = await axios.post(
      `${BASE_URL}/auth/refresh`,
      stored('refresh_token') ? { refresh_token: stored('refresh_token') } : {},
      { withCredentials: true, timeout: 90_000, headers: stored('csrf_token') ? { 'X-CSRF-Token': stored('csrf_token') } : {} },
    )
    saveTokens(data)
  }).finally(() => { refreshing = null })
  return refreshing
}

http.interceptors.request.use(config => {
  if (stored('access_token')) config.headers.Authorization = `Bearer ${stored('access_token')}`
  if (config.method !== 'get' && stored('csrf_token')) config.headers['X-CSRF-Token'] = stored('csrf_token')
  return config
})

http.interceptors.response.use(undefined, async error => {
  const { config, response } = error
  // `anonymous` marks requests where a 401 means "wrong password", not "expired session"
  if (response?.status !== 401 || !config || config.anonymous || config.retried) throw error
  const rejectedToken = config.headers.Authorization?.replace('Bearer ', '')
  try {
    await refreshTokens(rejectedToken)
  } catch (refreshError) {
    // Only the server can end a session. A lost connection must not sign anyone out.
    if (refreshError.response && refreshError.response.status < 500 && refreshError.response.status !== 429) {
      clearSession()
      onSessionEnd()
    }
    throw refreshError.response ? error : refreshError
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
export const register = form => body(http.post('/auth/register', form, anonymous))
export const logout = () =>
  body(http.post('/auth/logout', stored('refresh_token') ? { refresh_token: stored('refresh_token') } : {}, anonymous))
export const requestPasswordReset = email => body(http.post('/auth/password-reset/request', { email }, anonymous))
export const confirmPasswordReset = (token, password) =>
  body(http.post('/auth/password-reset/confirm', { token, password }, anonymous))
export const verifyEmail = token => body(http.post('/auth/verify-email', { token }, anonymous))
export const requestVerification = () => body(http.post('/auth/verify-email/request'))
export const changePassword = (current_password, new_password) =>
  body(http.post('/auth/change-password', { current_password, new_password })).then(data => { saveTokens(data); return data })
export const revokeSession = id => change(http.post(`/auth/sessions/${id}/revoke`))
export const createScannerToken = () => body(http.post('/auth/scanner-token'))

export const updateOrg = name => change(http.put('/orgs/me', { name }))
export const saveSlackWebhook = webhook_url => change(http.put('/orgs/me/slack', { webhook_url }))
export const inviteMember = (email, role) => change(http.post('/orgs/invite', { email, role }))
export const revokeInvite = id => change(http.delete(`/orgs/invite/${id}`))
export const removeMember = id => change(http.delete(`/orgs/members/${id}`))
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
