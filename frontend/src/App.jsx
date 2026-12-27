import { useCallback, useEffect, useState } from 'react'
import { AssessmentOverlay } from './components/Assessment'
import { EngineSettings } from './components/EngineSettings'
import { LearningHub } from './components/LearningHub'
import { PlayerStats } from './components/PlayerStats'
import { useAudio } from './hooks/useAudio'
import { useBets } from './hooks/useBets'
import { useRoom } from './hooks/useRoom'
import { useRoundEffects } from './hooks/useRoundEffects'
import { useSession } from './hooks/useSession'
import { useSessionReview } from './hooks/useSessionReview'
import { useSettings } from './hooks/useSettings'
import { SIGNED_OUT_EVENT, apiFetch } from './lib/api'
import { AuthScreen } from './screens/AuthScreen'
import { CreateRoomScreen } from './screens/CreateRoomScreen'
import { JoinRoomScreen } from './screens/JoinRoomScreen'
import { MenuScreen } from './screens/MenuScreen'
import { TableScreen } from './screens/TableScreen'

const SOCIAL_ERRORS = {
  discord_not_configured: 'Discord sign-in isn’t configured yet.',
  discord_denied: 'Discord sign-in was cancelled.',
  discord_failed: 'Discord sign-in failed. Try again.',
}

// Themed backdrop art. Only the teal set exists so far — every theme maps to
// it until the other rooms are regenerated with the same camera framing.
const THEME_BG = { green: '/art/bg_teal.png', blue: '/art/bg_teal.png' }

/**
 * Decides which screen shows, and holds what has to survive moving between
 * them: the session, settings, the table connection, bets and session review.
 */
export default function App() {
  const session = useSession()
  const { profile, start, end, rename, setBalance, syncBalance } = session
  const [screen, setScreen] = useState(profile ? 'MENU' : 'AUTH')
  const [authNotice, setAuthNotice] = useState('')
  const [authError, setAuthError] = useState('')
  const clearNotice = useCallback(() => setAuthNotice(''), [])

  const { settings, saveSetting, reloadSettings } = useSettings(profile?.username)
  const room = useRoom({ token: profile?.token, username: profile?.username, setBalance, syncBalance, setScreen })
  const { tableState, joinWhenReady, forget } = room
  const bets = useBets()
  const review = useSessionReview()
  const audio = useAudio(settings.audioEnabled !== false)
  useRoundEffects({
    tableState, audio, dealSpeed: settings.dealSpeed, username: profile?.username, onRoundOver: review.recordRound,
  })

  const [gameMode, setGameMode] = useState('STANDARD') // STANDARD | LEARNER
  const [createVisibility, setCreateVisibility] = useState('private')
  const [joinCode, setJoinCode] = useState('')

  // Menu / auth / sub-screens use a blurred version of the ACTIVE theme's
  // backdrop (the .casino-bg overlay applies the blur + dark wash).
  const backdropUrl = THEME_BG[settings.tableTheme] || THEME_BG.green
  useEffect(() => {
    document.documentElement.style.setProperty('--theme-bg', `url('${backdropUrl}')`)
  }, [backdropUrl])

  // ── Signing in and out ────────────────────────────────────────────

  const signIn = useCallback((next) => { start(next); setScreen('MENU') }, [start])

  const signOut = useCallback((notice = '') => {
    end(); forget()
    setScreen('AUTH'); setAuthNotice(notice)
  }, [end, forget])

  // The server no longer accepts our session (expired, or its key changed).
  useEffect(() => {
    const onSignedOut = () => signOut('Please sign in again.')
    window.addEventListener(SIGNED_OUT_EVENT, onSignedOut)
    return () => window.removeEventListener(SIGNED_OUT_EVENT, onSignedOut)
  }, [signOut])

  // Handle deep links: ?room=CODE (share link), social-auth callbacks, errors.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const roomParam = params.get('room')
    const loginCode = params.get('login_code')
    const authErr = params.get('auth_error')

    if (roomParam) joinWhenReady(roomParam.toUpperCase().trim())
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read once from the URL, which is then cleared
    if (authErr) setAuthNotice(SOCIAL_ERRORS[authErr] || 'Sign-in failed.')

    if (loginCode) {
      apiFetch('/api/auth/exchange', { method: 'POST', body: { code: loginCode } })
        .then(async res => {
          const data = await res.json()
          if (res.ok) signIn(data)
          else setAuthError(data.error)
        })
        .catch(() => setAuthError('Cannot reach server.'))
    }

    if (roomParam || loginCode || authErr) {
      window.history.replaceState({}, '', window.location.pathname)
    }
  }, [signIn, joinWhenReady])

  // ── Tables ────────────────────────────────────────────────────────

  // Solo "Play" — a private, unlisted table that isn't a shareable room.
  const playSolo = (variant) => {
    setGameMode('STANDARD')
    review.reset()
    room.createSolo({ ...settings, variant })
  }

  const openCreateScreen = () => { room.clearCreatedRoom(); setScreen('CREATE') }

  // A shareable multiplayer room, public or private.
  const createRoom = (options) => {
    setGameMode('STANDARD')
    review.reset()
    room.createShared(options)
  }

  const joinRoom = (code) => {
    const c = code.toUpperCase().trim()
    if (!c) { alert('Enter a room code.'); return }
    review.reset()
    room.join(c)
  }

  // Leaving the table shows the session review on top of the menu.
  const exitToLobby = () => {
    const midHand = ['playing', 'insurance'].includes(tableState?.gameState)
      && tableState.seats.some(s => s.playerName === profile.username)
    if (midHand && !window.confirm('Leave now? Your unfinished hands will stand.')) return
    room.leave()
    setScreen('MENU')
    review.finish()
  }

  // ── Screens ───────────────────────────────────────────────────────

  const toMenu = () => setScreen('MENU')

  switch (screen) {
    case 'AUTH':
      return <AuthScreen notice={authNotice} clearNotice={clearNotice} error={authError} setError={setAuthError} onSignedIn={signIn} />
    case 'THEORY':
      return <LearningHub settings={settings} onBack={toMenu} />
    case 'STATS':
      return <PlayerStats userProfile={profile} onBack={toMenu} />
    case 'SETTINGS':
      return <EngineSettings userProfile={profile} onBack={() => { reloadSettings(); toMenu() }} />
    case 'CREATE':
      return (
        <CreateRoomScreen settings={settings} visibility={createVisibility} setVisibility={setCreateVisibility}
          createdRoom={room.createdRoom} onCreate={createRoom} onEnterTable={() => setScreen('TABLE')} onBack={toMenu} />
      )
    case 'JOIN':
      return <JoinRoomScreen code={joinCode} setCode={setJoinCode} onJoin={joinRoom} onCreate={openCreateScreen} onBack={toMenu} />
    case 'MENU':
      return (
        <MenuScreen profile={profile} connected={room.connected} onPlaySolo={playSolo} onCreateRoom={openCreateScreen}
          goTo={setScreen} onRename={rename} onSignOut={() => signOut()}
          review={review.assessment && (
            <AssessmentOverlay review={review.assessment.review} mode={review.assessment.mode} onClose={review.close} closeLabel="Done" />
          )} />
      )
    default:
      return (
        <TableScreen room={room} profile={profile} settings={settings} saveSetting={saveSetting} audio={audio} bets={bets}
          backdropUrl={backdropUrl} gameMode={gameMode} setGameMode={setGameMode}
          assessment={review.assessment} onCloseAssessment={review.close} onLobby={exitToLobby} />
      )
  }
}
