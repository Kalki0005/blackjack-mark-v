export function TopBar({ roomCode, gameMode, setGameMode, onCopyCode, onOptions, onLobby }) {
  return (
    <div className="top-overlay">
      <button onClick={onLobby} className="top-overlay-btn">← Lobby</button>
      <div className="text-center">
        <div className="font-display text-sm tracking-[0.15em] text-[#c9a227]/90 uppercase hud-text">Salon Privé Blackjack</div>
        <div className="text-[9px] text-white/40 tracking-widest mt-0.5 hud-text">
          $10 – $500
          {roomCode && (
            <>
              <span className="mx-2">·</span>
              <button onClick={onCopyCode} title="Copy room code"
                className="text-[#c9a227]/70 hover:text-[#c9a227]">{roomCode} ⧉</button>
            </>
          )}
        </div>
      </div>
      <div className="flex items-center gap-2">
        <div className="mode-toggle">
          <button onClick={() => setGameMode('STANDARD')}
            className={`mode-toggle-opt ${gameMode === 'STANDARD' ? 'mode-toggle-opt--on' : ''}`}>Classic</button>
          <button onClick={() => setGameMode('LEARNER')}
            className={`mode-toggle-opt ${gameMode === 'LEARNER' ? 'mode-toggle-opt--on' : ''}`}>Learner</button>
        </div>
        <button onClick={onOptions} className="top-overlay-btn">Options</button>
      </div>
    </div>
  )
}
