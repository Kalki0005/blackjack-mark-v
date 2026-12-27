import { useState } from 'react'

/** Cut-the-deck ritual — fresh shoe, the player chooses where to cut. */
export function CutDeckModal({ onCut, onClose }) {
  const [cutPos, setCutPos] = useState(0.5)
  return (
    <div className="table-modal-backdrop" onClick={onClose}>
      <div className="table-modal text-center" onClick={e => e.stopPropagation()}>
        <div className="panel-section-title">Fresh Shoe</div>
        <div className="text-white font-display text-xl mt-1 mb-1">Cut the Deck</div>
        <p className="text-[11px] text-white/45 mb-1">Click anywhere on the deck to place the cut card.</p>
        <div className="cut-deck"
          onClick={(e) => {
            const r = e.currentTarget.getBoundingClientRect()
            setCutPos(Math.min(0.95, Math.max(0.05, (e.clientX - r.left) / r.width)))
          }}>
          {Array.from({ length: 40 }).map((_, i) => (
            <div key={i} className="cut-deck-card" style={{ left: `${2 + i * 8.35}px` }} />
          ))}
          <div className="cut-marker" style={{ left: `${cutPos * 100}%` }} />
        </div>
        <div className="text-[10px] text-white/40 mb-3">cutting at {(cutPos * 100).toFixed(0)}%</div>
        <button onClick={() => onCut(cutPos)}
          className="action-btn action-btn--deal w-full py-3.5">Cut &amp; Deal</button>
      </div>
    </div>
  )
}
