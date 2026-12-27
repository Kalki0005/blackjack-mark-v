import { useEffect, useState } from 'react'
import { AssessmentOverlay } from '../components/Assessment'
import { ChipPicker } from '../components/table/ChipPicker'
import { CutDeckModal } from '../components/table/CutDeckModal'
import { DecisionDock } from '../components/table/DecisionDock'
import { LearnerPanel } from '../components/table/LearnerPanel'
import { OptionsModal } from '../components/table/OptionsModal'
import { PhaseControls } from '../components/table/PhaseControls'
import { ResultPopup } from '../components/table/ResultPopup'
import { TableStage } from '../components/table/TableStage'
import { TopBar } from '../components/table/TopBar'
import { useQueuedActions } from '../hooks/useQueuedActions'
import { useToast } from '../hooks/useToast'
import { MAX_SEATS } from '../hooks/useBets'
import { dealStepFor, dealerRevealMs, tableView } from '../lib/tableView'

/** The live table: full-bleed felt, with all controls as transparent overlays. */
export function TableScreen({
  room, profile, settings, saveSetting, audio, bets, backdropUrl,
  gameMode, setGameMode, assessment, onCloseAssessment, onLobby,
}) {
  const { tableState, soloMode, roomCode, send } = room
  const view = tableView(tableState, profile)
  const { gameState, isMyTurn, activeHand, learner, myBalance, variant } = view
  const sideBets = !!variant.sideBets

  const [optionsOpen, setOptionsOpen] = useState(false)
  const [chipPickerOpen, setChipPickerOpen] = useState(false)
  const [cutOpen, setCutOpen] = useState(false)
  const { toast, showToast, copyText } = useToast()

  // Only the classic game has side bets, so chips can only go on the main bet.
  const { setActiveTab } = bets
  useEffect(() => { if (!sideBets) setActiveTab('main') }, [sideBets, setActiveTab])
  const pp = sideBets ? bets.pp : 0
  const t3 = sideBets ? bets.t3 : 0

  // ── What the player can do ────────────────────────────────────────

  const toggleSeat = (num) => {
    if (!bets.toggleSeat(num, soloMode)) showToast(`Max ${MAX_SEATS} seats per player in rooms`)
  }

  const addChip = (val) => {
    audio.playChip()
    if (!bets.addChip(val)) showToast('Side bet can’t exceed main bet')
  }

  const undoChip = () => { audio.playChip(); bets.popChip() }

  const lockBets = () => {
    if (bets.selectedSeats.length === 0) { alert('Select at least one seat.'); return }
    if (bets.main <= 0) { alert('Main bet must be > 0.'); return }
    send('sit_player', { seats: bets.selectedSeats, main_bet: bets.main, pp_bet: pp, t3_bet: t3 })
    bets.clearSeats()
  }

  const adjustBet = () => { bets.loadFromSeats(view.mySeats); send('leave_table') }
  const deal = () => { audio.playDeal(); send('execute_deal') }
  const cutAndDeal = (cut) => { setCutOpen(false); audio.playShuffle(); send('execute_deal', { cut }) }
  const insure = (seatNum, wants) => send('buy_insurance', { seat_number: seatNum, wants_insurance: wants })
  const reload = () => send('reload_bankroll')

  const submitAction = (action) => {
    if (action === 'hit' || action === 'switch') audio.playDeal()
    if (['stand', 'surrender', 'rescue', 'keep'].includes(action)) audio.playStand()
    if (action === 'double' || action === 'split') audio.playChip()
    send('submit_action', { action })
  }
  const { queued, quickAction } = useQueuedActions(view, submitAction)

  // ── What it looks like ────────────────────────────────────────────

  // A room renders ITS theme (set at creation) so every player sees the same felt.
  const theme = tableState?.settings?.tableTheme || settings.tableTheme || 'green'
  const learning = gameMode === 'LEARNER'
  const playEv = learning && settings.showStrategyHints !== false ? learner?.evPct : null
  const totalBet = view.betOnTable || (bets.selectedSeats.length * (bets.main * (variant.startHands || 1) + pp + t3))

  return (
    <div className="h-screen w-screen relative overflow-hidden font-sans table-room" data-theme={theme}>
      {/* themed studio backdrop — sharp behind the table, dark toward the felt */}
      <div className="table-bg" style={{ backgroundImage: `url('${backdropUrl}')` }} />

      <TableStage view={view} theme={theme} shoeSize={(tableState?.settings?.numDecks || 6) * (variant.noTens ? 48 : 52)} username={profile?.username}
        bets={bets} queued={queued} dealStep={dealStepFor(settings.dealSpeed)}
        onToggleSeat={toggleSeat} onQuickAction={quickAction} />

      {optionsOpen && (
        <OptionsModal settings={settings} saveSetting={saveSetting} myBalance={myBalance}
          onReload={reload} onLobby={onLobby} onClose={() => setOptionsOpen(false)} />
      )}
      {chipPickerOpen && (
        <ChipPicker bets={bets} sideBets={sideBets} onAddChip={addChip} onUndoChip={undoChip}
          onLock={lockBets} onClose={() => setChipPickerOpen(false)} />
      )}

      {/* Shoe-complete review (cut card reached) */}
      {assessment && (
        <AssessmentOverlay review={assessment.review} mode={assessment.mode} onClose={onCloseAssessment} />
      )}

      {cutOpen && <CutDeckModal onCut={cutAndDeal} onClose={() => setCutOpen(false)} />}

      {toast && (
        <div className="absolute top-14 left-1/2 -translate-x-1/2 z-40 bg-emerald-900/90 border border-emerald-500/50 text-emerald-100 text-[11px] font-bold px-4 py-2 rounded-full">
          {toast}
        </div>
      )}

      {view.result && <ResultPopup result={view.result} delayMs={dealerRevealMs(view.dealer, view.dealerDealt)} />}

      {gameState === 'playing' && isMyTurn && (
        <DecisionDock variant={variant} tableState={tableState} hands={view.activeSeat.hands} activeHand={activeHand} playEv={playEv} onAction={submitAction} />
      )}

      <TopBar title={`Salon Privé ${variant.name}`} roomCode={soloMode ? null : roomCode} gameMode={gameMode} setGameMode={setGameMode}
        onCopyCode={() => copyText(roomCode, 'Room code copied')}
        onOptions={() => setOptionsOpen(true)} onLobby={onLobby} />

      {/* ── BOTTOM-LEFT: balance / bet as plain text ── */}
      <div className="hud-bl">
        <div className="hud-line"><span className="hud-lbl">Balance</span><span className="hud-val">${myBalance.toLocaleString()}</span></div>
        <div className="hud-line"><span className="hud-lbl">Total bet</span><span className="hud-val">${totalBet.toLocaleString()}</span></div>
        {gameState === 'betting' && myBalance < 5000 && (
          <button onClick={reload} className="hud-reload">↻ Reload to $5,000</button>
        )}
      </div>

      <PhaseControls tableState={tableState} view={view} bets={bets} soloMode={soloMode}
        onOpenChips={() => setChipPickerOpen(true)} onLock={lockBets} onAdjust={adjustBet}
        onOpenCut={() => setCutOpen(true)} onDeal={deal} onInsurance={insure}
        onNextHand={() => send('clear_round')} />

      {learning && (
        <LearnerPanel variant={variant} settings={settings} counting={view.counting} learner={learner} logs={view.logs} />
      )}
    </div>
  )
}
