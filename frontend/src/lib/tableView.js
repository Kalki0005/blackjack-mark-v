// Everything the table screen shows that is worked out from the server's state.

/** Seconds between cards in the initial deal. */
export const dealStepFor = (speed) => ({ fast: 0.09, normal: 0.16, slow: 0.28 }[speed] || 0.16)

/** How long the dealer's drawn cards take to land, before a result may show. */
export function dealerRevealMs(dealer) {
  const draws = Math.max(0, (dealer?.cards?.length || 0) - 2)
  return draws > 0 ? (0.2 + (draws - 1) * 0.45 + 0.6) * 1000 : 250
}

/** A seat's main stake: every hand once dealt (splits and doubles add to it), else the bet placed. */
export const seatStake = (seat) => (seat.hands?.length ? seat.hands.reduce((s, h) => s + (h.bet || 0), 0) : seat.bet)

// Round result for the centre popup — derived entirely from hand payouts.
function roundResult(mySeats) {
  let roundReturn = 0, anyWin = false, anyPush = false
  mySeats.forEach(s => (s.hands || []).forEach(h => {
    roundReturn += h.payout || 0
    if (h.outcome === 'win' || h.outcome === 'blackjack') anyWin = true
    if (h.outcome === 'push') anyPush = true
  }))
  if (anyWin) return { kind: 'win', headline: 'You Win', amount: roundReturn }
  if (anyPush) return { kind: 'push', headline: 'Push', amount: roundReturn }
  if (mySeats.length > 0) return { kind: 'loss', headline: 'Dealer Wins', amount: 0 }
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
