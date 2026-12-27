// The one place that knows the server's address and the signed-in session.

export const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:5000'

const SESSION_KEY = 'bj_session' // { username, balance, token }
const ROOM_KEY = 'bj_room'       // table to return to after a page reload

const read = (store, key) => { try { return JSON.parse(store.getItem(key)) } catch { return null } }

/** The saved session, or null. One without a token predates real sign-ins. */
export function loadSession() {
  const s = read(localStorage, SESSION_KEY)
  return s?.token && s?.username ? s : null
}
export const saveSession = (s) => localStorage.setItem(SESSION_KEY, JSON.stringify(s))
export const clearSession = () => localStorage.removeItem(SESSION_KEY)

export const loadRoom = () => read(sessionStorage, ROOM_KEY)
export const saveRoom = (code) => sessionStorage.setItem(ROOM_KEY, JSON.stringify(code))
export const clearRoom = () => sessionStorage.removeItem(ROOM_KEY)

export const SIGNED_OUT_EVENT = 'bj-signed-out'

/** fetch() against the server, as the signed-in user. `body` is sent as JSON. */
export async function apiFetch(path, { method = 'GET', body } = {}) {
  const token = loadSession()?.token
  const headers = {}
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const res = await fetch(`${API_BASE}${path}`, {
    method, headers, body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (res.status === 401 && token) window.dispatchEvent(new Event(SIGNED_OUT_EVENT))
  return res
}
