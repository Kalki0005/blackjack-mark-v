import { useCallback, useEffect, useState } from 'react'
import { apiFetch } from '../lib/api'

const KEY = 'bj_settings'

const DEFAULT_SETTINGS = {
  numDecks: 6,
  dealerHitsSoft17: false,
  peekOnTen: false,
  countVisibility: 'always',
  showStrategyHints: true,
  showBustProb: true,
  showWinProb: true,
  dealSpeed: 'normal',
  audioEnabled: false,
  tableTheme: 'green',
}

const stored = () => {
  try { return JSON.parse(localStorage.getItem(KEY)) || DEFAULT_SETTINGS } catch { return DEFAULT_SETTINGS }
}

/** The account's settings: cached in localStorage, owned by the server. */
export function useSettings(username) {
  const [settings, setSettings] = useState(stored)

  const keep = useCallback((next) => {
    setSettings(next)
    localStorage.setItem(KEY, JSON.stringify(next))
  }, [])

  useEffect(() => {
    if (!username) return
    let cancelled = false
    const load = async () => {
      try {
        const res = await apiFetch('/api/me/settings')
        if (!res.ok) return
        const data = await res.json()
        if (!cancelled) keep(data)
      } catch { /* offline: keep the cached copy */ }
    }
    load()
    return () => { cancelled = true }
  }, [username, keep])

  const saveSetting = async (key, value) => {
    const next = { ...settings, [key]: value }
    keep(next)
    if (!username) return
    try {
      const res = await apiFetch('/api/me/settings', { method: 'PUT', body: next })
      if (res.ok) keep(await res.json())
    } catch { /* offline: keep the local change */ }
  }

  /** The Engine Settings screen saves on its own; pick its changes up here. */
  const reloadSettings = () => setSettings(stored())

  return { settings, saveSetting, reloadSettings }
}
