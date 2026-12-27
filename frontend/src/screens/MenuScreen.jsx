import { useState } from 'react'
import { RenameModal } from '../components/RenameModal'

/** The lobby. `goTo` opens another screen; `review` is the last table's session review, if any. */
export function MenuScreen({ profile, connected, review, onPlaySolo, onCreateRoom, goTo, onRename, onSignOut }) {
  const [profileOpen, setProfileOpen] = useState(false)
  const [renameOpen, setRenameOpen] = useState(false)

  const menuItems = [
    { key: 'PLAY', label: 'Play Blackjack', onClick: () => onPlaySolo('classic'), icon: '♠' },
    { key: 'PONTOON', label: 'Play Pontoon', sub: 'Genting rules: no 10s, and every 21 wins', onClick: () => onPlaySolo('pontoon'), icon: '♦' },
    { key: 'CREATE', label: 'Create Room', onClick: onCreateRoom, icon: '＋' },
    { key: 'JOIN', label: 'Join Room', onClick: () => goTo('JOIN'), icon: '⇲' },
    { key: 'LEARN', label: 'Learning Hub', onClick: () => goTo('THEORY'), icon: '◆' },
  ]

  return (
    <div className="menu-screen min-h-screen font-sans relative overflow-hidden">
      <div className="casino-bg" aria-hidden="true" />

      <div className="relative z-10 min-h-screen flex flex-col max-w-5xl mx-auto px-6 py-6">
        {/* Header */}
        <div className="flex justify-between items-start">
          <div>
            <h1 className="text-3xl font-display font-bold gold-text tracking-[0.15em] uppercase leading-none">Blackjack</h1>
            <p className="text-[11px] text-[#c9a227]/60 font-display mt-1.5 tracking-[0.3em] uppercase">
              Salon Privé · Mark V
              <span className="ml-3">{connected ? <span className="text-emerald-400">● Online</span> : <span className="text-red-400">● Offline</span>}</span>
            </p>
          </div>

          <div className="flex items-center gap-2">
            <div className="relative">
              <button onClick={() => setProfileOpen(o => !o)} className="profile-btn">
                <span className="profile-avatar">{(profile?.username || '?').slice(0, 1).toUpperCase()}</span>
                <span className="text-left">
                  <span className="block text-xs text-white font-bold leading-tight max-w-[120px] truncate">{profile?.username}</span>
                  <span className="block text-[11px] text-emerald-400 font-mono font-black leading-tight">${(profile?.balance || 0).toLocaleString()}</span>
                </span>
                <span className="text-white/40 text-xs">▾</span>
              </button>
              {profileOpen && (
                <div className="profile-menu" onMouseLeave={() => setProfileOpen(false)}>
                  <div className="px-4 py-3 border-b border-white/10">
                    <div className="text-[10px] text-white/40 uppercase tracking-widest">Balance</div>
                    <div className="text-emerald-400 font-mono font-black text-lg">${(profile?.balance || 0).toLocaleString()}</div>
                  </div>
                  <button onClick={() => { setProfileOpen(false); setRenameOpen(true) }} className="profile-menu-item">Change Username</button>
                  <button onClick={() => { setProfileOpen(false); goTo('STATS') }} className="profile-menu-item">Player Statistics</button>
                  <button onClick={() => { setProfileOpen(false); goTo('SETTINGS') }} className="profile-menu-item">Engine Settings</button>
                  <button onClick={() => { setProfileOpen(false); onSignOut() }} className="profile-menu-item profile-menu-item--danger">Log Out</button>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Center option list */}
        <div className="flex-1 flex flex-col items-center justify-center">
          <div className="w-full max-w-md flex flex-col gap-3">
            {menuItems.map(item => (
              <button key={item.key} onClick={item.onClick} className="menu-row">
                <span className="menu-row-icon">{item.icon}</span>
                <span className="flex-1 text-left text-white font-bold text-base tracking-wide">
                  {item.label}
                  {item.sub && <span className="block text-[11px] font-normal text-white/45 tracking-normal mt-0.5">{item.sub}</span>}
                </span>
                <span className="text-white/25 text-lg">›</span>
              </button>
            ))}
          </div>
        </div>

      </div>

      {/* Post-game review shown after leaving a table */}
      {review}

      {renameOpen && <RenameModal username={profile?.username} onRename={onRename} onClose={() => setRenameOpen(false)} />}
    </div>
  )
}
