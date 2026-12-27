import { useState } from 'react'
import { useToast } from '../hooks/useToast'

const roomLink = (code) => `${window.location.origin}/?room=${code}`

/** Set up a shareable table, then hand out its code. Starts from the account's settings. */
export function CreateRoomScreen({ settings, visibility, setVisibility, createdRoom, onCreate, onEnterTable, onBack }) {
  const [name, setName] = useState('')
  const [variant, setVariant] = useState('classic')
  const pontoon = variant === 'pontoon'
  const [theme, setTheme] = useState(settings.tableTheme || 'green')
  const [decks, setDecks] = useState(settings.numDecks || 6)
  const [hitsSoft17, setHitsSoft17] = useState(!!settings.dealerHitsSoft17)
  const [peekTen, setPeekTen] = useState(!!settings.peekOnTen)
  const [bots, setBots] = useState(0)
  const { toast, copyText } = useToast()

  const create = () => onCreate({
    settings: { ...settings, variant, tableTheme: theme, numDecks: decks, dealerHitsSoft17: hitsSoft17, peekOnTen: peekTen },
    isPublic: visibility === 'public',
    name,
    bots,
  })

  const nativeShare = async (code) => {
    const url = roomLink(code)
    const text = `Join my Blackjack table — room ${code}`
    if (navigator.share) {
      try { await navigator.share({ title: 'Blackjack Mark V', text, url }) } catch { /* cancelled */ }
    } else {
      copyText(url, 'Link copied — paste to share')
    }
  }

  return (
    <div className="pg-screen">
      <div className="casino-bg" aria-hidden="true" />
      <div className="pg-shell pg-shell--narrow">
        <div className="pg-head">
          <button onClick={onBack} className="lh-back">← Menu</button>
          <div className="text-right">
            <h2 className="pg-title font-display gold-text">{createdRoom ? 'Room Ready' : 'Create a Table'}</h2>
            <p className="pg-sub">{createdRoom ? 'Invite your friends' : 'Your table, your rules'}</p>
          </div>
        </div>

        {!createdRoom ? (
          <>
            <div className="lh-card">
              <div className="lh-kicker">Game</div>
              <div className="grid grid-cols-2 gap-2">
                {[
                  { id: 'classic', label: 'Blackjack', desc: 'The classic game, with the rules you set below.' },
                  { id: 'pontoon', label: 'Pontoon', desc: 'Genting rules: no 10s, every 21 wins, bonus 21s. No side bets.' },
                ].map(v => (
                  <button key={v.id} onClick={() => setVariant(v.id)} aria-pressed={variant === v.id}
                    className={`py-3.5 px-4 rounded-xl border text-left transition-all ${variant === v.id ? 'border-[#c9a227] bg-[#c9a227]/12' : 'border-white/10 hover:border-white/25'}`}>
                    <div className="text-white font-bold text-sm">{v.label}</div>
                    <div className="text-[11px] text-white/40 mt-0.5 leading-snug">{v.desc}</div>
                  </button>
                ))}
              </div>
            </div>

            <div className="lh-card">
              <div className="lh-kicker">Visibility</div>
              <div className="grid grid-cols-2 gap-2 mb-4">
                {[
                  { id: 'private', label: 'Private', desc: 'Joinable only with the room code — perfect for friends.' },
                  { id: 'public', label: 'Public', desc: 'Listed in Join Room for anyone to sit down.' },
                ].map(v => (
                  <button key={v.id} onClick={() => setVisibility(v.id)}
                    className={`py-3.5 px-4 rounded-xl border text-left transition-all ${visibility === v.id ? 'border-[#c9a227] bg-[#c9a227]/12' : 'border-white/10 hover:border-white/25'}`}>
                    <div className="text-white font-bold text-sm">{v.label}</div>
                    <div className="text-[11px] text-white/40 mt-0.5 leading-snug">{v.desc}</div>
                  </button>
                ))}
              </div>
              <input type="text" value={name} onChange={e => setName(e.target.value)} maxLength={28}
                placeholder="Table name (optional — e.g. Friday Night Salon)"
                className="w-full bg-[#080c12] border border-slate-700 rounded-xl px-4 py-3 text-sm text-white outline-none focus:border-[#c9a227] transition-colors placeholder-slate-600" />
            </div>

            <div className="lh-card">
              <div className="lh-kicker">Table setup</div>
              <div className="pg-row">
                <div className="pg-row-text">
                  <div className="text-white font-bold text-[13.5px]">Felt theme</div>
                  <div className="lh-dim text-[11.5px] mt-0.5">Everyone at this table sees the theme you pick.</div>
                </div>
                <div className="pg-themes">
                  {[['green', 'Emerald'], ['blue', 'Midnight']].map(([id, label]) => (
                    <button key={id} onClick={() => setTheme(id)}
                      className={`pg-theme pg-theme--${id} ${theme === id ? 'pg-theme--on' : ''}`}>
                      <span className="pg-theme-swatch" />{label}
                    </button>
                  ))}
                </div>
              </div>
              {pontoon && (
                <p className="lh-dim text-[11.5px] mt-3">Pontoon always uses 8 decks without 10s, and the dealer hits soft 17.</p>
              )}
              {!pontoon && <><div className="pg-row">
                <div className="pg-row-text">
                  <div className="text-white font-bold text-[13.5px]">Decks in the shoe</div>
                  <div className="lh-dim text-[11.5px] mt-0.5">Fewer decks favour the players (and the counters).</div>
                </div>
                <div className="pg-seg">
                  {[1, 2, 4, 6, 8].map(n => (
                    <button key={n} onClick={() => setDecks(n)}
                      className={`pg-seg-opt ${decks === n ? 'pg-seg-opt--on' : ''}`}>{n}</button>
                  ))}
                </div>
              </div>
              <div className="pg-row">
                <div className="pg-row-text">
                  <div className="text-white font-bold text-[13.5px]">Dealer hits soft 17</div>
                  <div className="lh-dim text-[11.5px] mt-0.5">The meaner Vegas rule — adds ~0.2% house edge.</div>
                </div>
                <button onClick={() => setHitsSoft17(v => !v)} className={`pg-toggle ${hitsSoft17 ? 'pg-toggle--on' : ''}`} role="switch" aria-checked={hitsSoft17}>
                  <span className="pg-toggle-knob" />
                </button>
              </div>
              <div className="pg-row">
                <div className="pg-row-text">
                  <div className="text-white font-bold text-[13.5px]">Dealer checks for blackjack under a 10</div>
                  <div className="lh-dim text-[11.5px] mt-0.5">On: always split 8s, double 11 vs 10. Off: a late dealer blackjack takes split and doubled bets too.</div>
                </div>
                <button onClick={() => setPeekTen(v => !v)} className={`pg-toggle ${peekTen ? 'pg-toggle--on' : ''}`} role="switch" aria-checked={peekTen} aria-label="Dealer checks for blackjack under a 10">
                  <span className="pg-toggle-knob" />
                </button>
              </div></>}
            </div>

            <div className="lh-card">
              <div className="lh-kicker">Computer players</div>
              <div className="pg-row">
                <div className="pg-row-text">
                  <div className="text-white font-bold text-[13.5px]">Seat bots at the table</div>
                  <div className="lh-dim text-[11.5px] mt-0.5 leading-relaxed">
                    Bots bet every round, play flawless basic strategy and never dawdle —
                    the multiplayer feel even before your friends arrive.
                  </div>
                </div>
                <div className="pg-seg">
                  {[0, 1, 2, 3].map(n => (
                    <button key={n} onClick={() => setBots(n)}
                      className={`pg-seg-opt ${bots === n ? 'pg-seg-opt--on' : ''}`}>{n === 0 ? 'None' : n}</button>
                  ))}
                </div>
              </div>
            </div>

            <button onClick={create} className="action-btn action-btn--deal w-full py-4">Create Table</button>
          </>
        ) : (
          <div className="lh-card">
            <div className="flex flex-col gap-4">
              <div className="text-center">
                <div className="text-[10px] text-white/40 uppercase tracking-widest mb-1">Room Code</div>
                <div className="room-code">{createdRoom.code}</div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <button onClick={() => copyText(createdRoom.code, 'Code copied')} className="share-btn">Copy Code</button>
                <button onClick={() => copyText(roomLink(createdRoom.code), 'Link copied')} className="share-btn">Copy Link</button>
              </div>
              <button onClick={() => nativeShare(createdRoom.code)} className="action-btn action-btn--split w-full py-3">Share Invite</button>
              <div className="flex justify-center gap-2 flex-wrap">
                {[
                  { label: 'WhatsApp', href: `https://wa.me/?text=${encodeURIComponent('Join my Blackjack table: ' + roomLink(createdRoom.code))}` },
                  { label: 'Telegram', href: `https://t.me/share/url?url=${encodeURIComponent(roomLink(createdRoom.code))}&text=${encodeURIComponent('Join my Blackjack table')}` },
                  { label: 'X', href: `https://twitter.com/intent/tweet?text=${encodeURIComponent('Join my Blackjack table: ' + roomLink(createdRoom.code))}` },
                  { label: 'Email', href: `mailto:?subject=${encodeURIComponent('Blackjack invite')}&body=${encodeURIComponent('Join my table: ' + roomLink(createdRoom.code))}` },
                ].map(s => (
                  <a key={s.label} href={s.href} target="_blank" rel="noreferrer" className="share-chip">{s.label}</a>
                ))}
              </div>
              <button onClick={onEnterTable} className="action-btn action-btn--deal w-full py-3.5">Enter Table</button>
              {toast && <div className="text-center text-[11px] text-emerald-400">{toast}</div>}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
