import { ActionBtn } from '../casino/ActionBtn'
import { CasinoChip } from '../casino/CasinoChip'
import { MAX_SEATS } from '../../hooks/useBets'
import { TurnClock } from './TurnClock'

/** Bottom centre: whatever the current phase of the round needs from the player. */
export function PhaseControls({
  tableState, view, bets, soloMode,
  onOpenChips, onLock, onAdjust, onOpenCut, onDeal, onInsurance, onNextHand,
}) {
  const { gameState, iSatDown, isMyTurn, activeSeat, mySeats, myInsuranceSeat, betOnTable, awayPlayers, variant, shoePendingShuffle } = view
  return (
    <div className="hud-bc">
      {gameState === 'betting' && !iSatDown && (
        <div className="bet-bar">
          <span className="hud-text text-[10px] uppercase tracking-[0.2em] text-white/50 mr-1">
            Tap seats · {bets.selectedSeats.length} selected{!soloMode ? ` (max ${MAX_SEATS})` : ''}
          </span>
          {[['main', variant.startHands > 1 ? 'Each hand' : 'Main', bets.main], ['pp', 'PP', bets.pp], ['t3', '21+3', bets.t3]].slice(0, variant.sideBets ? 3 : 1).map(([id, label, val]) => (
            <button key={id} onClick={() => bets.setActiveTab(id)}
              className={`bet-tab ${bets.activeTab === id ? 'bet-tab--on' : ''}`}>
              {label} <b>${val}</b>
            </button>
          ))}
          <button onClick={onOpenChips} className="bet-tab" title="Choose chips">
            <CasinoChip value={bets.activeTab === 'main' ? Math.max(10, bets.main || 10) : bets.activeTab === 'pp' ? Math.max(10, bets.pp || 10) : Math.max(10, bets.t3 || 10)} size="sm" />
          </button>
          <button onClick={onLock} className="action-btn action-btn--deal px-6 py-2.5 text-[11px]">Lock Bets</button>
        </div>
      )}
      {gameState === 'betting' && iSatDown && (
        <div className="bet-bar">
          <span className="hud-text text-[11px] text-white/70">
            ${betOnTable.toLocaleString()} on {mySeats.length} seat{mySeats.length === 1 ? '' : 's'}
          </span>
          <button onClick={onAdjust} className="bet-tab">✎ Adjust</button>
          {shoePendingShuffle ? (
            <button onClick={onOpenCut}
              className="action-btn action-btn--deal px-8 py-3 text-xs">Shuffle &amp; Cut</button>
          ) : (
            <button onClick={onDeal}
              className="action-btn action-btn--deal px-8 py-3 text-xs">Deal Now</button>
          )}
        </div>
      )}
      {gameState === 'playing' && !isMyTurn && (
        <div className="hud-text text-xs uppercase tracking-[0.2em] text-white/50">
          Waiting for <span className="text-[#c9a227] font-bold">{activeSeat?.playerName || '...'}</span>
          {awayPlayers.includes(activeSeat?.playerName) && <span className="text-white/35"> (disconnected)</span>}
          <span className="text-white/35 ml-2">· queue your move below your seat</span>
        </div>
      )}
      {gameState === 'insurance' && myInsuranceSeat && (
        <div className="bet-bar">
          <span className="hud-text text-[10px] text-[#c9a227] uppercase tracking-widest">Dealer shows Ace · <TurnClock tableState={tableState} />s</span>
          <ActionBtn label={`Insurance $${myInsuranceSeat.insuranceCost}`} variant="insurance" onClick={() => onInsurance(myInsuranceSeat.number, true)} />
          <ActionBtn label="No Thanks" variant="decline" onClick={() => onInsurance(myInsuranceSeat.number, false)} />
        </div>
      )}
      {gameState === 'insurance' && !myInsuranceSeat && (
        <div className="hud-text text-xs uppercase tracking-[0.2em] text-white/40 animate-pulse">Insurance decisions...</div>
      )}
      {gameState === 'dealer_turn' && (
        <div className="hud-text text-xs uppercase tracking-[0.2em] text-white/50 animate-pulse font-display">Dealer draws...</div>
      )}
      {gameState === 'game_over' && (
        <ActionBtn label="Next Hand" variant="clear" onClick={onNextHand} />
      )}
    </div>
  )
}
