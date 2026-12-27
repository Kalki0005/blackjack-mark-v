export function OptionsModal({ settings, saveSetting, myBalance, onReload, onLobby, onClose }) {
  return (
    <div className="table-modal-backdrop" onClick={onClose}>
      <div className="table-modal" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <div>
            <div className="panel-section-title">Options</div>
            <div className="text-white font-display text-lg mt-1">Table Controls</div>
          </div>
          <button onClick={onClose} className="text-white/50 hover:text-white text-xl leading-none">x</button>
        </div>
        {/* Table theme */}
        <div className="grid grid-cols-2 gap-2 mb-4">
          {[['green', 'Emerald Green'], ['blue', 'Midnight Blue']].map(([id, label]) => (
            <button key={id} onClick={() => saveSetting('tableTheme', id)}
              className={`py-3 rounded-lg border text-xs font-black uppercase tracking-widest transition-all ${
                (settings.tableTheme || 'green') === id
                  ? id === 'green' ? 'border-emerald-500 bg-emerald-900/40 text-emerald-200' : 'border-sky-500 bg-sky-900/40 text-sky-200'
                  : 'border-white/10 text-white/45 hover:text-white'}`}>
              {label}
            </button>
          ))}
        </div>
        <div className="flex flex-col text-sm">
          {[
            ['showStrategyHints', 'Strategy hints'],
            ['showBustProb', 'Bust probability'],
            ['showWinProb', 'Win probability'],
            ['audioEnabled', 'Audio effects'],
          ].map(([key, label]) => (
            <button key={key} onClick={() => saveSetting(key, settings[key] === false)}
              className="flex items-center justify-between py-3 border-t border-white/10 text-left">
              <span className="text-white/75">{label}</span>
              <span className={`w-11 h-6 rounded-full p-1 transition-colors ${settings[key] !== false ? 'bg-emerald-600' : 'bg-slate-700'}`}>
                <span className={`block w-4 h-4 rounded-full bg-white transition-transform ${settings[key] !== false ? 'translate-x-5' : ''}`} />
              </span>
            </button>
          ))}
        </div>
        <div className="flex gap-2 mt-4">
          <button onClick={onReload}
            disabled={myBalance >= 5000}
            className={`action-btn action-btn--deal flex-1 py-3 text-[10px] ${myBalance >= 5000 ? 'opacity-40 cursor-not-allowed' : ''}`}>
            {myBalance >= 5000 ? 'Balance ≥ $5,000' : 'Reload to $5,000'}
          </button>
          <button onClick={onLobby}
            className="action-btn action-btn--stand flex-1 py-3 text-[10px]">Lobby</button>
        </div>
      </div>
    </div>
  )
}
