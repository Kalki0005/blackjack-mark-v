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
export const seatStake = (seat, { startHands = 1 } = {}) => (seat.hands?.length ? seat.hands.reduce((s, h) => s + (h.bet || 0), 0) : seat.bet * startHands)

/** Whether the server will accept this play for a hand right now. */
export function canPlay(hand, action) {
  if (!hand) return false
  if (action === 'switch' || action === 'keep') return !!hand.canSwitch
  if (action === 'hit') return hand.canHit !== false
  if (action === 'stand') return hand.canStand !== false
  return action === 'double' ? !!hand.canDouble : action === 'split' && !!hand.canSplit
}

function cardsTotal(cards) {
  const ranks = cards.map(c => c.slice(0, -1))
  const low = ranks.reduce((s, r) => s + (r === 'A' ? 1 : Number(r) || 10), 0)
  return ranks.includes('A') && low <= 11 ? low + 10 : low
}

/** Blackjack Switch: both hands' totals, each way, as '16 & 11'. */
export function switchTotals([first, second]) {
  const [a, b] = first.cards
  const [c, d] = second.cards
  const both = (x, y) => `${cardsTotal(x)} & ${cardsTotal(y)}`
  return { keep: both([a, b], [c, d]), switch: both([a, d], [c, b]) }
}

/** Cards the dealer takes in the deal. In Pontoon the second comes after everyone has played. */
export const dealerCardsDealt = (tableState) => (tableState?.settings?.variant === 'pontoon' ? 1 : 2)

// Round result for the centre popup — derived entirely from hand payouts.
function roundResult(mySeats, { startHands = 1 }) {
  let roundReturn = 0, anyWin = false, anyPush = false
  const hands = mySeats.flatMap(s => s.hands || [])
  mySeats.forEach(s => (s.hands || []).forEach(h => {
    roundReturn += h.payout || 0
    if (h.outcome === 'win' || h.outcome === 'blackjack') anyWin = true
    if (h.outcome === 'push') anyPush = true
  }))
  // With two hands a seat, winning one often only pays for the other.
  const net = roundReturn - hands.reduce((s, h) => s + (h.bet || 0), 0)
  if (startHands > 1 && hands.length > 0 && net <= 0) {
    return net === 0 ? { kind: 'push', headline: 'Even', amount: roundReturn } : { kind: 'loss', headline: 'Dealer Wins', amount: roundReturn }
  }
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
  const variant = variantInfo(tableState?.settings?.variant)

  return {
    variant,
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
    betOnTable: mySeats.reduce((sum, s) => sum + seatStake(s, variant) + (s.ppBet || 0) + (s.t3Bet || 0), 0),
    result: gameState === 'game_over' ? roundResult(mySeats, variant) : null,
  }
}
