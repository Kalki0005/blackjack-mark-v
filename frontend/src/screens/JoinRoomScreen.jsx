import { useCallback, useEffect, useState } from 'react'
import { apiFetch } from '../lib/api'
import { variantInfo } from '../lib/variants'

const PHASE_LABEL = { betting: 'Taking bets', insurance: 'Insurance', playing: 'In play', dealer_turn: 'In play', game_over: 'Between rounds' }

async function fetchPublicRooms() {
  try {
    const res = await apiFetch('/api/rooms/public')
    return (await res.json()).rooms || []
  } catch { return [] }
}

/** Join by code, or pick from the live list of public tables. */
export function JoinRoomScreen({ code, setCode, onJoin, onCreate, onBack }) {
  const [search, setSearch] = useState('')
  const [phase, setPhase] = useState('all') // all | betting | playing
  const [rooms, setRooms] = useState([])
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(() => {
    setLoading(true)
    fetchPublicRooms().then(found => { setRooms(found); setLoading(false) })
  }, [])

  // Keep the public list live while this screen is open.
  useEffect(() => {
    fetchPublicRooms().then(found => { setRooms(found); setLoading(false) })
    const t = setInterval(refresh, 5000)
    return () => clearInterval(t)
  }, [refresh])

  const filtered = rooms.filter(r => {
    if (search && !(`${r.name} ${r.host || ''}`.toLowerCase().includes(search.toLowerCase()))) return false
    if (phase === 'betting' && r.gameState !== 'betting' && r.gameState !== 'game_over') return false
    if (phase === 'playing' && !['playing', 'insurance', 'dealer_turn'].includes(r.gameState)) return false
    return true
  })

  return (
    <div className="pg-screen">
      <div className="casino-bg" aria-hidden="true" />
      <div className="pg-shell">
        <div className="pg-head">
          <button onClick={onBack} className="lh-back">← Menu</button>
          <div className="text-right">
            <h2 className="pg-title font-display gold-text">Join a Table</h2>
            <p className="pg-sub">{loading ? 'Scanning the floor…' : `${rooms.length} public table${rooms.length === 1 ? '' : 's'} live`}</p>
          </div>
        </div>

        <div className="lh-card">
          <div className="lh-kicker">Have a code? Jump straight in</div>
          <div className="flex gap-2 flex-wrap">
            <input type="text" value={code} onChange={e => setCode(e.target.value.toUpperCase())}
              onKeyDown={e => e.key === 'Enter' && onJoin(code)}
              placeholder="ROOM CODE"
              className="flex-1 min-w-[180px] bg-[#080c12] border border-slate-700 rounded-xl px-4 py-3 text-sm text-white font-mono uppercase tracking-[0.3em] text-center outline-none focus:border-[#c9a227] transition-colors placeholder-slate-600" />
            <button onClick={() => onJoin(code)} className="action-btn action-btn--deal px-8">Join</button>
          </div>
        </div>

        <div className="lh-card">
          <div className="flex items-center justify-between flex-wrap gap-3 mb-4">
            <div className="lh-kicker" style={{ marginBottom: 0 }}>Public tables</div>
            <button onClick={refresh} className="lh-btn">↻ Refresh</button>
          </div>
          <div className="flex gap-2 flex-wrap mb-4">
            <input type="text" value={search} onChange={e => setSearch(e.target.value)}
              placeholder="Search table or host…"
              className="flex-1 min-w-[200px] bg-[#080c12] border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white outline-none focus:border-[#c9a227] transition-colors placeholder-slate-600" />
            <div className="pg-seg">
              {[['all', 'All'], ['betting', 'Open to bet'], ['playing', 'Mid-hand']].map(([id, label]) => (
                <button key={id} onClick={() => setPhase(id)}
                  className={`pg-seg-opt ${phase === id ? 'pg-seg-opt--on' : ''}`}>{label}</button>
              ))}
            </div>
          </div>

          {loading && rooms.length === 0 && (
            <div className="text-white/40 text-sm text-center py-10 animate-pulse">Finding tables…</div>
          )}
          {!loading && filtered.length === 0 && (
            <div className="text-center py-10">
              <div className="text-white/45 text-sm mb-4">
                {rooms.length === 0 ? 'No public tables right now — be the first to open one.' : 'Nothing matches those filters.'}
              </div>
              {rooms.length === 0 && (
                <button onClick={onCreate} className="lh-btn lh-btn--gold">＋ Create a table</button>
              )}
            </div>
          )}
          <div className="join-grid">
            {filtered.map(r => (
              <div key={r.id} className="join-card">
                <div className="flex items-center gap-2.5 mb-1.5">
                  <span className={`pg-theme-swatch join-swatch ${r.theme === 'blue' ? 'join-swatch--blue' : 'join-swatch--green'}`} />
                  <div className="text-white font-bold text-sm flex-1 truncate">{r.name}</div>
                  <span className={`join-state ${['playing', 'insurance', 'dealer_turn'].includes(r.gameState) ? 'join-state--live' : ''}`}>
                    {PHASE_LABEL[r.gameState] || 'Open'}
                  </span>
                </div>
                <div className="text-[11px] text-white/45 mb-3">
                  {variantInfo(r.variant).id !== 'classic' && <b className="text-[#c9a227]">{variantInfo(r.variant).name} · </b>}{r.host ? `Hosted by ${r.host} · ` : ''}{r.playerCount} player{r.playerCount === 1 ? '' : 's'}
                  {r.botCount > 0 ? ` · ${r.botCount} bot${r.botCount === 1 ? '' : 's'}` : ''} · {r.seatsTaken}/7 seats · {r.decks} decks
                </div>
                <button onClick={() => onJoin(r.id)} className="share-btn w-full">Take a Seat</button>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
