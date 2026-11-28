// All backend calls go through this file.
// Paths start with /api; Vite forwards them to the FastAPI backend (see vite.config.js).

const TOKEN_KEY = 'recruitment_token'

export function getToken() {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

export class ApiError extends Error {
  constructor(status, code, message, details) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

// Generic request. `body` is sent as JSON; `form` (FormData) is sent as multipart (file uploads).
export async function api(path, { method = 'GET', body, form } = {}) {
  const headers = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  const response = await fetch(`/api${path}`, {
    method,
    headers,
    body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
  })

  if (response.status === 204) return null
  const data = await response.json().catch(() => null)

  if (!response.ok) {
    // Our backend's standard error format: { "error": { "code", "message", "details" } }
    const error = data?.error
    if (response.status === 401 && token) window.dispatchEvent(new Event('auth:expired'))
    throw new ApiError(response.status, error?.code || 'ERROR',
      error?.message || `Request failed (${response.status})`, error?.details || {})
  }
  return data
}

// Build a query string, skipping empty values: query({a: 1, b: ''}) -> "?a=1"
export function query(params) {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '')
  return entries.length ? `?${new URLSearchParams(entries)}` : ''
}

// Download a protected file (e.g. a resume) with the login token, then save it in the browser.
export async function downloadFile(path, fallbackName) {
  const response = await fetch(`/api${path}`, { headers: { Authorization: `Bearer ${getToken()}` } })
  if (!response.ok) throw new ApiError(response.status, 'DOWNLOAD_FAILED', 'The file could not be downloaded.')
  const disposition = response.headers.get('Content-Disposition') || ''
  const match = disposition.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i)
  const name = match ? decodeURIComponent(match[1]) : fallbackName
  const url = URL.createObjectURL(await response.blob())
  const link = Object.assign(document.createElement('a'), { href: url, download: name })
  link.click()
  URL.revokeObjectURL(url)
}
