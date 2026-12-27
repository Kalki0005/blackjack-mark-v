import { useEffect, useRef } from 'react'

let gisPromise = null
function loadGoogleScript() {
  if (gisPromise) return gisPromise
  gisPromise = new Promise((resolve, reject) => {
    if (window.google?.accounts?.id) return resolve()
    const s = document.createElement('script')
    s.src = 'https://accounts.google.com/gsi/client'
    s.async = true
    s.defer = true
    s.onload = () => resolve()
    s.onerror = () => reject(new Error('Failed to load Google script'))
    document.head.appendChild(s)
  })
  return gisPromise
}

// A Google button that MATCHES our Discord button exactly. The visible pill is
// our own markup (identical .social-btn styling); Google's real widget is
// rendered invisibly on top so it still drives the secure ID-token flow —
// clicking the pill actually clicks the transparent Google widget over it.
export function GoogleButton({ clientId, onCredential }) {
  const ref = useRef(null)
  useEffect(() => {
    if (!clientId) return
    let cancelled = false
    loadGoogleScript().then(() => {
      if (cancelled || !window.google?.accounts?.id || !ref.current) return
      window.google.accounts.id.initialize({
        client_id: clientId,
        callback: (resp) => onCredential(resp.credential),
      })
      ref.current.innerHTML = ''
      window.google.accounts.id.renderButton(ref.current, {
        type: 'standard', theme: 'filled_black', size: 'large', shape: 'pill',
        text: 'continue_with', width: 330, logo_alignment: 'center',
      })
    }).catch(() => {})
    return () => { cancelled = true }
  }, [clientId, onCredential])
  return (
    <div className="social-google">
      <button type="button" tabIndex={-1} className="social-btn social-btn--google">
        <span className="social-ico">
          <svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true">
            <path fill="#4285F4" d="M23.5 12.3c0-.8-.1-1.6-.2-2.3H12v4.5h6.5c-.3 1.5-1.1 2.7-2.4 3.6v3h3.9c2.3-2.1 3.5-5.2 3.5-8.8z"/>
            <path fill="#34A853" d="M12 24c3.2 0 5.9-1.1 7.9-2.9l-3.9-3c-1.1.7-2.4 1.1-4 1.1-3.1 0-5.7-2.1-6.6-4.9H1.4v3.1C3.4 21.3 7.4 24 12 24z"/>
            <path fill="#FBBC05" d="M5.4 14.3c-.2-.7-.4-1.5-.4-2.3s.1-1.6.4-2.3V6.6H1.4C.5 8.2 0 10 0 12s.5 3.8 1.4 5.4l4-3.1z"/>
            <path fill="#EA4335" d="M12 4.8c1.8 0 3.3.6 4.6 1.8l3.4-3.4C17.9 1.2 15.2 0 12 0 7.4 0 3.4 2.7 1.4 6.6l4 3.1C6.3 6.9 8.9 4.8 12 4.8z"/>
          </svg>
        </span> Continue with Google
      </button>
      <div ref={ref} className="social-google-gsi" aria-hidden="true" />
    </div>
  )
}
