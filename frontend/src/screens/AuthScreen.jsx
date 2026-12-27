import { useCallback, useEffect, useState } from 'react'
import { API_BASE, apiFetch } from '../lib/api'
import { GoogleButton } from '../components/GoogleButton'

/**
 * Sign in or register. `notice` is news from outside this form (signed out, a
 * failed Discord sign-in); `error` is shared because a social sign-in can also
 * fail before this screen appears.
 */
export function AuthScreen({ notice, error, setError, clearNotice, onSignedIn }) {
  const [isLogin, setIsLogin] = useState(true)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [socialConfig, setSocialConfig] = useState({})

  // Which social providers are enabled (and the Google client id).
  useEffect(() => {
    fetch(`${API_BASE}/api/auth/config`)
      .then(r => r.ok ? r.json() : null)
      .then(cfg => cfg && setSocialConfig(cfg))
      .catch(() => {})
  }, [])

  const handleAuth = async (e) => {
    e.preventDefault()
    if (!username || !password) { setError('Fill in both fields.'); return }
    setLoading(true); setError('')
    try {
      const res = await apiFetch(isLogin ? '/api/login' : '/api/register', {
        method: 'POST', body: { username, password },
      })
      const data = await res.json()
      if (!res.ok) { setError(data.error); return }
      if (isLogin) {
        onSignedIn(data)
      } else {
        setIsLogin(true); setUsername('')
        alert('Account created! Please log in.')
      }
    } catch { setError('Cannot reach server — is Flask running?') }
    finally { setLoading(false); setPassword('') }
  }

  const handleGoogleCredential = useCallback(async (credential) => {
    setError(''); clearNotice()
    try {
      const res = await apiFetch('/api/auth/google', { method: 'POST', body: { credential } })
      const data = await res.json()
      if (!res.ok) { setError(data.error || 'Google sign-in failed.'); return }
      onSignedIn(data)
    } catch { setError('Cannot reach server.') }
  }, [onSignedIn, setError, clearNotice])

  return (
    <div className="auth-screen min-h-screen flex items-center justify-center font-sans p-4">
      <div className="casino-bg" aria-hidden="true" />
      <div className="w-full max-w-sm relative z-10">
        <div className="text-center mb-7">
          <h1 className="text-4xl font-display font-bold gold-text tracking-[0.18em] uppercase">Blackjack</h1>
          <p className="text-xs text-[#c9a227]/70 font-display mt-1.5 tracking-[0.3em] uppercase">Salon Privé · Mark V</p>
        </div>
        <div className="premium-card rounded-2xl p-7 flex flex-col gap-4">
          <div className="flex rounded-xl overflow-hidden border border-slate-800">
            <button type="button" onClick={() => { setIsLogin(true); setError('') }}
              className={`flex-1 py-2.5 text-xs font-black uppercase tracking-widest transition-colors ${isLogin ? 'bg-emerald-600 text-white' : 'bg-transparent text-slate-500 hover:text-slate-300'}`}>Login</button>
            <button type="button" onClick={() => { setIsLogin(false); setError('') }}
              className={`flex-1 py-2.5 text-xs font-black uppercase tracking-widest transition-colors ${!isLogin ? 'bg-emerald-600 text-white' : 'bg-transparent text-slate-500 hover:text-slate-300'}`}>Register</button>
          </div>

          {/* Social sign-in */}
          <div className="flex flex-col gap-2.5">
            {socialConfig.google && socialConfig.googleClientId
              ? <GoogleButton clientId={socialConfig.googleClientId} onCredential={handleGoogleCredential} />
              : <button type="button" disabled className="social-btn social-btn--google opacity-50 cursor-not-allowed">
                  <span className="social-ico">G</span> Continue with Google
                </button>}
            <button type="button" onClick={() => { window.location.href = `${API_BASE}/api/auth/discord/login` }}
              className="social-btn social-btn--discord">
              <span className="social-ico">◈</span> Continue with Discord
            </button>
          </div>

          <div className="flex items-center gap-3 my-1">
            <div className="flex-1 h-px bg-slate-800" />
            <span className="text-[10px] text-slate-500 uppercase tracking-widest">or</span>
            <div className="flex-1 h-px bg-slate-800" />
          </div>

          <form onSubmit={handleAuth} className="flex flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <label className="text-[10px] font-mono text-slate-500 uppercase tracking-widest font-bold">Username</label>
              <input type="text" value={username} onChange={e => setUsername(e.target.value)} placeholder="CardShark99"
                className="bg-[#080c12] border border-slate-700 rounded-xl p-3 text-sm text-white outline-none focus:border-emerald-500 transition-colors placeholder-slate-700" />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-[10px] font-mono text-slate-500 uppercase tracking-widest font-bold">Password</label>
              <input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="••••••••"
                className="bg-[#080c12] border border-slate-700 rounded-xl p-3 text-sm text-white outline-none focus:border-emerald-500 transition-colors placeholder-slate-700" />
            </div>
            {(error || notice) && <p className="text-red-400 text-xs font-mono bg-red-950/30 border border-red-900/50 rounded-lg p-3">{error || notice}</p>}
            <button type="submit" disabled={loading}
              className="py-3.5 bg-emerald-600 hover:bg-emerald-500 text-white font-black text-sm uppercase tracking-widest rounded-xl transition-all active:scale-95 shadow-lg disabled:opacity-60">
              {loading ? 'Connecting...' : isLogin ? 'Enter Casino' : 'Create Account'}
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
