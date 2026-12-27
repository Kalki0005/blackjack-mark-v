import { useEffect, useRef } from 'react'
import { ChipStack } from '../casino/CasinoChip'
import { CardRow } from '../casino/PlayingCard'
import { SeatSpot } from '../casino/SeatSpot'
import { Table2D, SEAT_ANCHORS, DEALER_CARD_ANCHOR, SHOE_ANCHOR } from '../casino/Table2D'
import { sumChips } from '../../hooks/useBets'
import { HIDDEN_CARD, seatStake } from '../../lib/tableView'

/** The felt, the seats with their cards and chips, and the dealer's hand. */
export function TableStage({ view, theme, shoeSize, username, bets, queued, dealStep, onToggleSeat, onQuickAction }) {
  const { seats, dealer, gameState, activeHandIndex, counting, activeSeatNumbers, botNames, iSatDown, hideDealer, variant, dealerDealt } = view

  // Keep table overlays (chips/cards/zones) glued to the printed felt at every
  // window size: expose the stage's scale vs its 1600px design width as a CSS
  // var that the overlay transforms multiply by.
  const stageRef = useRef(null)
  useEffect(() => {
    const el = stageRef.current
    const apply = () => el.style.setProperty('--tscale', (el.clientWidth / 1600).toFixed(4))
    apply()
    const ro = new ResizeObserver(apply)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  return (
    <div className="table-stage">
      <div className="table-stage-inner" ref={stageRef}>
        <Table2D theme={theme} variant={variant} className="table-svg"
          shoeFill={Math.max(0.06, (counting.remainingCards || shoeSize) / shoeSize)}
          discardFill={Math.min(1, 1 - (counting.remainingCards || shoeSize) / shoeSize)} />
        {SEAT_ANCHORS.map(anchor => {
          const num = anchor.seat
          const seat = seats.find(s => s.number === num) || { number: num, isOccupied: false, hands: [], bet: 0, ppBet: 0, t3Bet: 0, isActiveTurn: false }
          const takenByOther = seat.isOccupied && seat.playerName !== username
          const seatIsMine = seat.playerName === username
          const seatResolved = (seat.hands?.length || 0) > 0 && seat.hands.every(h => h.outcome != null)
          // Only show the physical chip trail while it matches the live bet
          // (doubles/splits/rejoins fall back to a clean decomposition).
          const liveBet = seatStake(seat, variant)
          const trailOk = seatIsMine && sumChips(bets.chips.main) === liveBet
          // Two hands per seat do not fit between neighbours at full size.
          const tight = variant.startHands > 1 && seats.some(s => Math.abs(s.number - num) === 1 && s.hands?.length > 0)
          // vector from this seat back to the shoe — cards fly in along it
          const ddx = `${(SHOE_ANCHOR.xPct - anchor.xPct).toFixed(1)}vw`
          const ddy = `${((SHOE_ANCHOR.yPct - anchor.yPct) * 0.5625).toFixed(1)}vw`
          return (
            <div key={num}>
              <div className="seat-anchor" style={{ left: `${anchor.xPct}%`, top: `${anchor.yPct}%`, '--ddx': ddx, '--ddy': ddy }}>
                <SeatSpot
                  seat={seat}
                  variant={variant}
                  tight={tight}
                  isMe={seatIsMine}
                  activeHandIndex={activeHandIndex}
                  isSelected={bets.selectedSeats.includes(num)}
                  selectable={gameState === 'betting' && !iSatDown && !takenByOther}
                  onSelect={() => onToggleSeat(num)}
                  gameState={gameState}
                  pendingAction={queued[num] || null}
                  onQuickAction={onQuickAction}
                  betTrail={trailOk ? bets.chips.main : null}
                  dealOrder={Math.max(0, activeSeatNumbers.indexOf(num))}
                  dealCount={activeSeatNumbers.length}
                  dealStep={dealStep}
                  isBot={botNames.includes(seat.playerName)}
                />
              </div>
              {seat.ppDisplay > 0 && (
                <div className="side-anchor" style={{ left: `${anchor.pp.xPct}%`, top: `${anchor.pp.yPct}%` }}>
                  <ChipStack amount={seat.ppDisplay} maxChips={2}
                    chips={seatIsMine && !seatResolved && sumChips(bets.chips.pp) === seat.ppBet ? bets.chips.pp : null}
                    result={seatResolved ? 'sidebet' : null} originalBet={seat.ppBet} />
                </div>
              )}
              {seat.t3Display > 0 && (
                <div className="side-anchor" style={{ left: `${anchor.t3.xPct}%`, top: `${anchor.t3.yPct}%` }}>
                  <ChipStack amount={seat.t3Display} maxChips={2}
                    chips={seatIsMine && !seatResolved && sumChips(bets.chips.t3) === seat.t3Bet ? bets.chips.t3 : null}
                    result={seatResolved ? 'sidebet' : null} originalBet={seat.t3Bet} />
                </div>
              )}
            </div>
          )
        })}

        {/* Dealer's cards — just under the flat edge */}
        <div className="dealer-cards-anchor"
          style={{ left: `${DEALER_CARD_ANCHOR.xPct}%`, top: `${DEALER_CARD_ANCHOR.yPct}%`,
            '--ddx': `${(SHOE_ANCHOR.xPct - DEALER_CARD_ANCHOR.xPct).toFixed(1)}vw`,
            '--ddy': `${((SHOE_ANCHOR.yPct - DEALER_CARD_ANCHOR.yPct) * 0.5625).toFixed(1)}vw` }}>
          {dealer.cards?.length > 0 && (
            <>
              <CardRow cards={dealer.cards} hideSecond={hideDealer} size="md" dealAnim
                isDealer dealt={dealerDealt} dealCount={activeSeatNumbers.length} dealStep={dealStep} />
              <div className="dealer-total-badge">
                {hideDealer ? (
                  <span className="text-white/70">{dealer.cards[0] === HIDDEN_CARD ? 'Hidden' : dealer.cards[0]}</span>
                ) : (
                  <span className={dealer.total > 21 ? 'text-red-400' : 'text-white'}>
                    {dealer.total === 22 && variant.push22 ? '22 pushes' : dealer.total > 21 ? `Bust ${dealer.total}` : dealer.total}
                  </span>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
