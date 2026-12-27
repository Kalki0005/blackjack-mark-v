import { CasinoChip } from '../casino/CasinoChip'

export function ChipPicker({ bets, sideBets = true, onAddChip, onUndoChip, onLock, onClose }) {
  return (
    <div className="table-modal-backdrop" onClick={onClose}>
      <div className="table-modal" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <div>
            <div className="panel-section-title">Chips</div>
            <div className="text-white font-display text-lg mt-1">Select Wager</div>
          </div>
          <button onClick={onClose} className="text-white/50 hover:text-white text-xl leading-none">x</button>
        </div>
        <div className={`grid ${sideBets ? 'grid-cols-3' : 'grid-cols-1'} gap-2 mb-4`}>
          {[
            { id: 'main', label: 'Main', val: bets.main },
            { id: 'pp', label: 'Pairs', val: bets.pp },
            { id: 't3', label: '21+3', val: bets.t3 },
          ].filter(b => sideBets || b.id === 'main').map(b => (
            <button key={b.id} onClick={() => bets.setActiveTab(b.id)}
              className={`py-3 rounded-lg border ${bets.activeTab === b.id ? 'border-[#c9a227] bg-[#c9a227]/15' : 'border-white/10'}`}>
              <div className="text-[9px] uppercase tracking-widest text-white/40">{b.label}</div>
              <div className="text-white font-mono font-black">${b.val}</div>
            </button>
          ))}
        </div>
        <div className="flex justify-center gap-3 flex-wrap py-3">
          {[10, 25, 100, 500, 1000].map(v => <CasinoChip key={v} value={v} onClick={() => onAddChip(v)} />)}
        </div>
        <div className="flex gap-2 mt-4">
          <button onClick={onUndoChip} className="action-btn action-btn--stand flex-1 py-3 text-[10px]">↩ Undo Chip</button>
          <button onClick={bets.clearBet} className="action-btn action-btn--stand flex-1 py-3 text-[10px]">Clear</button>
          <button onClick={() => { onLock(); onClose() }} className="action-btn action-btn--deal flex-1 py-3 text-[10px]">Lock Bets</button>
        </div>
      </div>
    </div>
  )
}
