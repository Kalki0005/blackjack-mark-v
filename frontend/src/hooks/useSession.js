import { useCallback, useRef, useState } from 'react'
import { clearSession, loadSession, saveSession } from '../lib/api'

/** The signed-in player ({ username, balance, token }), mirrored to localStorage. */
export function useSession() {
  const [profile, setProfile] = useState(loadSession)
  // Socket handlers outlive renders, so they read the latest profile from here.
  const latest = useRef(profile)

  const start = useCallback((next) => {
    latest.current = next
    saveSession(next)
    setProfile(next)
  }, [])

  const end = useCallback(() => {
    latest.current = null
    clearSession()
    setProfile(null)
  }, [])

  const rename = useCallback((username) => start({ ...latest.current, username }), [start])

  const setBalance = useCallback((username, balance) => {
    const me = latest.current
    if (!me || me.username !== username || me.balance === balance) return
    start({ ...me, balance })
  }, [start])

  /** Pick our own balance out of a table state. */
  const syncBalance = useCallback((state) => {
    const me = state?.players?.find(p => p.name === latest.current?.username)
    if (me) setBalance(me.name, me.balance)
  }, [setBalance])

  return { profile, start, end, rename, setBalance, syncBalance }
}
