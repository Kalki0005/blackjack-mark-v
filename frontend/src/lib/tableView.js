import { variantInfo } from './variants'

/** What the server sends in place of a card nobody may see yet. */
export const HIDDEN_CARD = '?'

// Everything the table screen shows that is worked out from the server's state.

/** Seconds between cards in the initial deal. */
export const dealStepFor = (speed) => ({ fast: 0.09, normal: 0.16, slow: 0.28 }[speed] || 0.16)

/** How long the dealer's drawn cards take to land, before a result may show. */
export function dealerRevealMs(dealer, dealt = 2) {
  const draws = Math.max(0, (dealer?.cards?.length || 0) - dealt)
  return draws > 0 ? (0.2 + (draws - 1) * 0.45 + 0.6) * 1000 : 250
}

/** A seat's main stake: every hand once dealt (splits and doubles add to it), else the bet placed. */
export const seatStake = (seat) => (seat.hands?.length ? seat.hands.reduce((s, h) => s + (h.bet || 0), 0) : seat.bet)

/** Cards the dealer takes in the deal. In Pontoon the second comes after everyone has played. */
export const dealerCardsDealt = (tableState) => (tableState?.settings?.variant === 'pontoon' ? 1 : 2)

// Round result for the centre popup — derived entirely from hand payouts.
function roundResult(mySeats) {
  let roundReturn = 0, anyWin = false, anyPush = false
  const hands = mySeats.flatMap(s => s.hands || [])
  mySeats.forEach(s => (s.hands || []).forEach(h => {
    roundReturn += h.payout || 0
    if (h.outcome === 'win' || h.outcome === 'blackjack') anyWin = true
    if (h.outcome === 'push') anyPush = true
  }))
  if (anyWin) return { kind: 'win', headline: 'You Win', amount: roundReturn, detail: hands.filter(h => h.note && h.payout > h.bet).map(h => h.note).join(' · ') }
  if (anyPush) return { kind: 'push', headline: 'Push', amount: roundReturn }
  if (mySeats.length > 0) {
    const gaveUp = hands.length === 1 && hands[0].payout > 0 && hands[0].note
    return { kind: 'loss', headline: gaveUp || 'Dealer Wins', amount: roundReturn }
  }
  return { kind: 'push', headline: 'Round Over', amount: 0 }
}

export function tableView(tableState, profile) {
  const username = profile?.username
  const seats = tableState?.seats || []
  const dealer = tableState?.dealerHand || { cards: [], total: 0 }
  const gameState = tableState?.gameState || 'betting'
  const activeHandIndex = tableState?.activeHandIndex ?? 0
  const me = tableState?.players?.find(p => p.name === username)
  const mySeats = seats.filter(s => s.playerName === username)
  const activeSeat = seats.find(s => s.isActiveTurn)

  return {
    variant: variantInfo(tableState?.settings?.variant),
    dealerDealt: dealerCardsDealt(tableState),
    seats, dealer, gameState, activeHandIndex, mySeats, activeSeat,
    logs: tableState?.logs || [],
    counting: tableState?.cardCounting || { runningCount: 0, trueCount: 0, remainingCards: 312 },
    learner: tableState?.learnerPanel,
    activeSeatNumbers: tableState?.activeSeatNumbers || [],
    botNames: tableState?.botNames || [],
    awayPlayers: tableState?.awayPlayers || [],
    shoePendingShuffle: !!tableState?.shoePendingShuffle,
    myBalance: me?.balance ?? profile?.balance ?? 0,
    iSatDown: !!me,
    isMyTurn: activeSeat?.playerName === username,
    activeHand: activeSeat?.hands?.[activeHandIndex],
    myInsuranceSeat: mySeats.find(s => s.isOccupied && !s.insuranceDecisionMade),
    hideDealer: gameState === 'playing' || gameState === 'insurance',
    betOnTable: mySeats.reduce((sum, s) => sum + seatStake(s) + (s.ppBet || 0) + (s.t3Bet || 0), 0),
    result: gameState === 'game_over' ? roundResult(mySeats) : null,
  }
}
