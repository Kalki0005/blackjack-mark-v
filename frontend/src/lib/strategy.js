// Strategy for the Learning Hub, the move trainer and the post-game review.
// The charts are GENERATED from the backend solver (backend/build_charts.py),
// one per rule set, so what we teach always matches the table being played.
import { CHARTS, NO_TENS_CHARTS, FREE_BET_CHARTS, SWITCH_CHARTS } from './strategyCharts.js'
import { variantInfo } from './variants.js'

// Dealer value (A = 11).
export const DEALER_KEYS = [2, 3, 4, 5, 6, 7, 8, 9, 10, 11]

const CHART_DECKS = [1, 2, 4, 6, 8]
const MOVES = { H: 'hit', S: 'stand', P: 'split', D: 'double', d: 'double' }

/** The chart for a table's settings: { hard, soft, pairs, houseEdgePct }. */
export function chartFor(settings = {}) {
  const want = settings.numDecks || 6
  const decks = CHART_DECKS.reduce((a, b) => (Math.abs(b - want) < Math.abs(a - want) ? b : a))
  return CHARTS[`${decks}-${settings.dealerHitsSoft17 ? 'H17' : 'S17'}-${settings.peekOnTen ? 'peek' : 'nopeek'}`]
}

/** One chart cell as a move name. kind: 'hard' | 'soft' | 'pairs'. */
export const chartMove = (chart, kind, row, dealerVal) => MOVES[chart[kind][row][dealerVal - 2]]

/** The chart for Pontoon or Spanish 21. Pontoon's rules are fixed; Spanish 21 follows the settings. */
export const noTensChart = (variant, settings = {}) => NO_TENS_CHARTS[variant === 'pontoon' ? 'pontoon'
  : `spanish21-${settings.numDecks === 8 ? 8 : 6}-${settings.dealerHitsSoft17 ? 'H17' : 'S17'}`]

const shoeKey = (s) => `${s.numDecks === 8 ? 8 : 6}-${s.dealerHitsSoft17 ? 'H17' : 'S17'}`

/** The two Free Bet charts for these settings: { houseEdgePct, real, free }. */
export const freeBetChart = (settings = {}) => FREE_BET_CHARTS[shoeKey(settings)]

/** Blackjack Switch: { hard, soft, pairs, points, values, ...edges } for these settings. */
export const switchChart = (settings = {}) => SWITCH_CHARTS[shoeKey(settings)]

/** What two cards are worth against a dealer card (2..11), in bets.
 *  `dealt`: they came that way, so an ace and a ten are a blackjack. */
export function switchWorth(chart, cards, dealerVal, dealt) {
  const pair = cards.map(c => { const r = cardRank(c); return r === 'A' ? 1 : Number(r) || 10 }).sort((a, b) => a - b).join(',')
  return dealt && pair === '1,10' ? 1 : Number(chart.values[pair].split(' ')[dealerVal - 2]) / 10000
}

/**
 * One cell of such a chart, for a hand of `cards` cards: { code, move, from },
 * where `from` is the number of cards at which the play turns into a hit.
 */
export function noTensMove(chart, kind, row, dealerVal, cards = 2, doubleAnyCount = false) {
  const code = chart[kind][row].split(' ')[dealerVal - 2]
  const from = Number(code.slice(1)) || null
  let move = { ...MOVES, R: 'surrender' }[code[0]]
  if (from && cards >= from) move = 'hit'
  if (cards > 2 && (move === 'surrender' || (move === 'double' && !doubleAnyCount))) move = 'hit'
  return { code, move, from }
}

export function bestMove({ total, isSoft = false, isPair = false, pairRank = null }, dealerVal, settings = {}) {
  const chart = chartFor(settings)
  if (isPair && pairRank) {
    const rank = ['J', 'Q', 'K'].includes(pairRank) ? '10' : pairRank
    return chartMove(chart, 'pairs', rank, dealerVal)
  }
  if (total >= 21) return 'stand'
  return chartMove(chart, isSoft ? 'soft' : 'hard', total, dealerVal)
}

// Card-string helpers ('K♥', '10♠', 'A♦' …)
export const cardRank = (c) => c.slice(0, -1)
export const cardValue = (c) => {
  const r = cardRank(c)
  if (r === 'A') return 11
  if (['K', 'Q', 'J'].includes(r)) return 10
  return parseInt(r, 10)
}
export const upcardValue = (c) => cardValue(c)
export const upcardLabel = (c) => (cardRank(c) === 'A' ? 'Ace' : cardRank(c))

// Chance of busting on the next hit, by CURRENT hard total (uniform-rank approx,
// matches the numbers the engine's learner panel is built on).
export const BUST_IF_HIT = {
  11: 0, 12: 31, 13: 39, 14: 46, 15: 54, 16: 62, 17: 69, 18: 77, 19: 85, 20: 92, 21: 100,
}

// How often the dealer eventually busts, by upcard (standard S17 figures).
export const DEALER_BUST_PCT = {
  2: 35, 3: 37, 4: 40, 5: 42, 6: 42, 7: 26, 8: 24, 9: 23, 10: 21, 11: 17,
}

// ── Severity + explanation for the assessment review ───────────────────────
// m: { player_total, dealer_upcard, user_action, recommended_action,
//      is_soft?, is_pair?, cards?, hand_outcome?,
//      ev_loss?, ev_best?, ev_played?, ev_cost?, peek_on_ten? }

// Severity by expected cost: the share of the bet the play gives away on
// average. Records saved before the solver have no ev_loss and fall back to
// the old rules of thumb below.
const EV_BLUNDER = 0.10
const EV_MISTAKE = 0.02

export function classifyMistake(m) {
  if (typeof m.ev_loss === 'number') {
    return m.ev_loss >= EV_BLUNDER ? 'blunder' : m.ev_loss >= EV_MISTAKE ? 'mistake' : 'inaccuracy'
  }
  const t = m.player_total
  const soft = !!m.is_soft
  const up = upcardValue(m.dealer_upcard)
  const you = m.user_action, best = m.recommended_action

  // Catastrophic, always-wrong plays
  if (you === 'HIT' && !soft && t >= 17) return 'blunder'
  if (you === 'STAND' && t <= 11) return 'blunder'
  if (best === 'SPLIT' && m.cards && ['A', '8'].includes(cardRank(m.cards[0]))) return 'blunder'
  if (you === 'SPLIT' && m.cards && ['10', 'J', 'Q', 'K', '5'].includes(cardRank(m.cards[0]))) return 'blunder'
  if (you === 'DOUBLE' && !soft && t >= 13) return 'blunder'
  if (you === 'DOUBLE' && best === 'STAND') return 'blunder'

  // Known razor-thin spots — barely wrong
  const borderline =
    (!soft && t === 16 && up === 10 && ((you === 'STAND' && best === 'HIT') || (you === 'HIT' && best === 'STAND'))) ||
    (!soft && t === 12 && [2, 3].includes(up)) ||
    (soft && t === 18 && [2, 7, 8].includes(up)) ||
    (best === 'DOUBLE' && you === 'HIT' && (t === 9 || (soft && t <= 18)))
  if (borderline) return 'inaccuracy'

  return 'mistake'
}

export const SEVERITY_META = {
  blunder:    { label: 'Blunder',    icon: '??', color: '#f87171', bg: 'rgba(248,113,113,0.10)', border: 'rgba(248,113,113,0.35)' },
  mistake:    { label: 'Mistake',    icon: '?',  color: '#fbbf24', bg: 'rgba(251,191,36,0.08)',  border: 'rgba(251,191,36,0.32)' },
  inaccuracy: { label: 'Inaccuracy', icon: '?!', color: '#a3e635', bg: 'rgba(163,230,53,0.07)',  border: 'rgba(163,230,53,0.28)' },
}

// Deterministic phrase picker: the same situation always reads the same,
// but different situations pull different phrasings — keeps reviews fresh.
export function pickPhrase(seed, variants) {
  let h = 0
  for (let i = 0; i < seed.length; i++) h = Math.imul(h ^ seed.charCodeAt(i), 2654435761)
  h ^= h >>> 15; h = Math.imul(h, 2246822507); h ^= h >>> 13
  return variants[(h >>> 0) % variants.length]
}

/** Pontoon and Spanish 21 have their own reasons: no 10s, and any 21 wins at once. */
function explainNoTens(m) {
  const { player_total: t, user_action: you, recommended_action: best } = m
  const up = upcardLabel(m.dealer_upcard)
  const n = m.cards?.length || 2
  const hand = `${m.is_soft ? 'soft' : 'hard'} ${t}`
  if (best === 'SURRENDER') return `${hand[0].toUpperCase()}${hand.slice(1)} against ${up} loses more than half a bet on average, so taking half back is cheaper than any way of playing it.`
  if (best === 'RESCUE') return `After doubling, ${t} against ${up} loses more than half the time. Rescue costs one bet for certain, which is less than playing on with two.`
  if (you === 'RESCUE') return `${t} still wins often enough against ${up} that giving up a whole bet costs more than playing on.`
  if (you === 'SURRENDER') return `Surrender gives up half your bet${m.variant === 'pontoon' ? ', and all of it if the dealer has a pontoon' : ''}. Because any 21 you make wins at once, playing on loses less here.`
  if (best === 'SPLIT') return `This pair does better as two hands against ${up} than as ${hand}.`
  if (you === 'SPLIT') return `The second bet isn't earning anything here: against ${up} this pair does better played as ${hand}.`
  if (best === 'DOUBLE') return `${hand[0].toUpperCase()}${hand.slice(1)} is a favourite against ${up}, so put the second bet out. If the card is bad you can still rescue it.`
  if (you === 'DOUBLE' && best === 'HIT' && n >= 3) return `With ${n} cards you are close to a bonus 21, and doubling gives that bonus up. Hitting ${hand} is worth more here.`
  if (you === 'DOUBLE') return `Doubling allows one card only and gives up the bonus for a 5, 6 or 7-card 21. ${hand[0].toUpperCase()}${hand.slice(1)} against ${up} isn't strong enough to pay for that.`
  if (best === 'HIT' && n >= 4) return `With ${n} cards already, a 21 on the next card pays a bonus. That tips ${hand} against ${up} from standing to hitting.`
  if (best === 'HIT') return `There are no 10s in this shoe, so you bust less often than at blackjack, and any 21 wins at once. ${hand[0].toUpperCase()}${hand.slice(1)} against ${up} is worth another card.`
  return `${hand[0].toUpperCase()}${hand.slice(1)} wins more often against ${up} by standing than the next card can add, even counting the instant win for a 21.`
}

/** British Pontoon: the dealer's cards are hidden, so only the hand's total and size matter. */
function explainBritish(m) {
  const { player_total: t, user_action: you, recommended_action: best } = m
  const n = m.cards?.length || 2
  const left = 5 - n
  const hand = `${m.is_soft ? 'soft' : 'hard'} ${t}`
  const Hand = hand[0].toUpperCase() + hand.slice(1)
  const trick = `${left} more card${left === 1 ? '' : 's'} without going bust makes a five-card trick, which pays 2:1`
  if (best === 'SPLIT') return `This pair does better as two hands than as ${hand}, and each one can still make a pontoon.`
  if (you === 'SPLIT') return `Only aces and 8s are worth splitting here. This pair does better played as ${hand}.`
  if (best === 'STAND') return `${Hand} with ${n} cards wins often enough to stop. Another card puts that at risk for a five-card trick that is too far away.`
  if (best === 'DOUBLE') return left === 1 ? `With four cards, ${trick}. That is strong enough to buy instead of just twisting.`
    : `${Hand} is a favourite with ${n} cards, so buy: you can still twist afterwards if the card is small.`
  if (you === 'DOUBLE') return `${Hand} with ${n} cards isn't strong enough for a second bet. Twist and keep the stake where it is.`
  return `${Hand} with ${n} cards should keep drawing: ${trick}, and the dealer wins every tie.`
}

/** Free Bet: what matters is who pays for the play, and that a dealer 22 is a push. */
function explainFreeBet(m) {
  const { player_total: t, user_action: you, recommended_action: best } = m
  const up = upcardLabel(m.dealer_upcard)
  const hand = `${m.is_soft ? 'soft' : 'hard'} ${t}`
  const Hand = hand[0].toUpperCase() + hand.slice(1)
  const isFree = (play) => !!m.free_plays?.includes(play.toLowerCase())
  if (best === 'SPLIT' && isFree(best)) return `This split is free: the house bets on the second hand. If it wins you are paid, and if it loses it costs you nothing.`
  if (best === 'DOUBLE' && isFree(best)) return `The house pays for this double. A win on ${t} pays twice, and a loss still costs only your first bet, so it is always worth taking.`
  if (best === 'DOUBLE') return `${Hand} is a favourite against ${up}, strong enough to double with your own money.`
  if (you === 'DOUBLE' && !isFree(you)) return `Only hard 9, 10 and 11 double for free. ${Hand} against ${up} isn't strong enough to pay for a second bet yourself.`
  if (you === 'SPLIT') return isFree(you) ? `The split was free, but ${hand} against ${up} is worth more as one hand.` : `Tens are the one pair the house won't split for free, and 20 is too good to break up.`
  if (m.free_hand && best === 'HIT') return `This hand was on a free bet. Losing it costs nothing, so only wins count, and ${hand} doesn't win often enough against ${up}. Draw.`
  if (best === 'HIT') return `Standing on ${hand} needs the dealer to bust, and a dealer 22 is only a push here. That makes hitting better than at ordinary blackjack.`
  return `${Hand} does better standing against ${up}. ${m.free_hand ? 'Even on a free bet, busting throws away a hand that could win.' : 'Another card is more likely to hurt it than help.'}`
}

/** Blackjack Switch: the swap itself, then plays where a dealer 22 is a push. */
function explainSwitch(m) {
  const { player_total: t, user_action: you, recommended_action: best } = m
  const up = upcardLabel(m.dealer_upcard)
  if (m.switch_hands) {
    const text = (way) => m.switch_hands[way].map(h => h.map(cardRank).join('-')).join(' and ')
    const better = best.toLowerCase(), worse = you.toLowerCase()
    return `Against ${up}, ${text(better)} is worth more in total than ${text(worse)}. Add up what both hands are worth each way: one strong hand often makes up for a poor one.`
  }
  const hand = `${m.is_soft ? 'soft' : 'hard'} ${t}`
  const Hand = hand[0].toUpperCase() + hand.slice(1)
  if (best === 'SPLIT') return `Two hands starting from one of these cards each do better against ${up} than ${hand} played as one.`
  if (best === 'DOUBLE') return `${Hand} is a clear favourite against ${up}, even with a dealer 22 only a push. Put the second bet out.`
  if (you === 'DOUBLE') return `A dealer 22 is only a push here, so doubles need a bigger advantage than usual. ${Hand} against ${up} doesn't have it.`
  if (you === 'SPLIT') return `Splitting puts out a second bet, and with a dealer 22 only a push it doesn't earn it back against ${up}.`
  if (best === 'HIT') return `Standing on ${hand} needs the dealer to bust, and a dealer 22 is only a push here. That makes hitting better than at ordinary blackjack.`
  return `${Hand} does better standing against ${up}. Another card is more likely to hurt it than help.`
}

export function explainMistake(m) {
  if (m.variant === 'switch') return explainSwitch(m)
  if (m.variant === 'freebet') return explainFreeBet(m)
  if (m.variant === 'british') return explainBritish(m)
  if (variantInfo(m.variant).noTens) return explainNoTens(m)
  const t = m.player_total
  const soft = !!m.is_soft
  const up = upcardValue(m.dealer_upcard)
  const upLbl = upcardLabel(m.dealer_upcard)
  const you = m.user_action, best = m.recommended_action
  const bust = soft ? null : BUST_IF_HIT[t] // one card can't bust a soft hand
  const dBust = DEALER_BUST_PCT[up]
  const handName = `${soft ? 'soft' : 'hard'} ${t}`
  const seed = `${you}|${best}|${t}|${up}|${soft}`
  const P = (variants) => pickPhrase(seed, variants)

  // Without the peek under a 10, extra bets are lost to a late blackjack.
  const lateBlackjack = up === 10 && m.peek_on_ten === false
  if (lateBlackjack && you === 'SPLIT' && m.cards && cardRank(m.cards[0]) === '8') return P([
    `At a table where the dealer checks for blackjack under a 10, you split 8s here. This table doesn't check, so when the dealer turns over an Ace you lose both bets instead of one. That is enough to make ${best.toLowerCase()} the cheaper play.`,
    `"Always split 8s" assumes the dealer peeks. Here a hidden blackjack takes the second bet too, so against a 10 it costs less to ${best.toLowerCase()} the 16.`,
  ])
  if (lateBlackjack && you === 'DOUBLE' && t === 11) return P([
    `11 vs 10 is a double when the dealer peeks. This table doesn't, so a hidden blackjack takes the doubled bet as well. Hitting keeps the same draw with less at risk.`,
  ])

  if (best === 'SPLIT') {
    const r = m.cards ? cardRank(m.cards[0]) : null
    if (r === 'A') return P([
      `A pair of Aces is two chances at 21 — played as a soft 12 it's one of the weakest hands you can hold. Always split Aces, against every upcard.`,
      `Two Aces together are a clumsy 12; apart, each is the best starting card in the game. There is no upcard that makes keeping them right.`,
    ])
    if (r === '8') return P([
      `16 is the worst total in blackjack. Splitting the 8s turns one terrible hand into two playable hands that each start from 8. Against a ${upLbl}, that costs you less.`,
      `Nothing good ever happens to a 16. Two hands from 8 lose less (and win more) than one doomed hand from 16 — so split them against a ${upLbl}.`,
    ])
    return P([
      `This pair plays better as two hands against a dealer ${upLbl}. Keeping it as ${handName} throws away the value the split creates.`,
      `Against a ${upLbl}, the book splits this pair — two fresh starts outperform one ${handName} here.`,
    ])
  }

  if (you === 'SPLIT') {
    const r = m.cards ? cardRank(m.cards[0]) : null
    if (r && ['10', 'J', 'Q', 'K'].includes(r)) return P([
      `A pair of tens is a made 20 — it wins the vast majority of hands outright. Splitting breaks a near-certain winner into two mediocre hands and doubles your money at risk.`,
      `You had 20. That hand wins ~85% of the time as-is. Splitting it is trading a locked-in favourite for two coin-flips at double the stake.`,
    ])
    if (r === '5') return P([
      `Two 5s are a hard 10 — a prime doubling hand. Split them and you start two weak hands from 5 instead. ${best === 'DOUBLE' ? 'Double instead.' : 'Never split 5s.'}`,
      `5-5 isn't a pair, it's a 10 in disguise — one of the best totals in the game. Two hands built from 5s are two of the worst. ${best === 'DOUBLE' ? 'The right move was to double.' : 'Keep them together.'}`,
    ])
    return P([
      `Splitting here puts a second bet on a spot where the pair plays better as a single ${handName}. Best is ${best.toLowerCase()} against a ${upLbl}.`,
      `The extra bet isn't earning anything: vs a ${upLbl} this pair does better played as ${handName}. The book says ${best.toLowerCase()}.`,
    ])
  }

  if (best === 'DOUBLE' && you === 'HIT') return P([
    `Right card, wrong bet. ${soft ? `Soft ${t}` : t} against a dealer ${upLbl} is a clear-favourite spot — the dealer busts about ${dBust}% of the time from a ${upLbl}. Doubling puts maximum money in while the edge is yours; just hitting wins the same hands for half the profit.`,
    `You took the card but left the money behind. ${soft ? `Soft ${t}` : `A ${t}`} vs ${upLbl} is exactly when you press: same draw, double the bet, and the dealer busting ~${dBust}% of the time pays for it.`,
    `Hitting wasn't wrong — under-betting was. This is a paid opportunity: double ${soft ? `soft ${t}` : t} into a ${upLbl} and you win the same hands for twice as much.`,
  ])
  if (best === 'DOUBLE' && you === 'STAND') return P([
    `${soft ? `Soft ${t}` : `${t}`} vs ${upLbl} wants MORE action, not less: draw one strong card while the dealer is likely to bust (~${dBust}% from a ${upLbl}). Standing declines both the extra card and the extra bet.`,
    `Standing here waves off a favourite. The play is one confident card with double the money — the ${upLbl} folds ~${dBust}% of the time and your draw can't ruin a ${handName}.`,
  ])

  if (you === 'DOUBLE') {
    if (best === 'STAND') return P([
      `${handName} vs ${upLbl} wants NO more cards — doubling forces you to draw exactly one with twice the money at stake. ${bust != null ? `That draw busts you ${bust}% of the time.` : ''} Doubling a standing hand turns a winner into a coin-flip at double the price.`,
      `You doubled a hand that was already finished. ${handName} beats a ${upLbl} by standing pat; the forced card ${bust != null ? `busts ${bust}% of the time` : 'risks the whole hand'} — with double the chips riding on it.`,
    ])
    return P([
      `Doubling locks you into exactly one card with double the money on a spot that isn't a favourite. ${handName} vs ${upLbl} sometimes needs a second draw or simply isn't strong enough for 2× the bet — take the free ${best.toLowerCase()} instead.`,
      `The double costs you flexibility you needed: vs a ${upLbl}, ${handName} isn't strong enough to pay double for one card. A plain ${best.toLowerCase()} keeps every option open at the original price.`,
    ])
  }

  if (you === 'HIT' && best === 'STAND') {
    if (up <= 6) return P([
      `The dealer's ${upLbl} is a bust card — from it the dealer busts about ${dBust}% of the time. With ${handName} you ${bust != null ? `bust ${bust}% of the time if you hit` : 'risk busting'}, so the winning line is to stand and let the dealer take the risk.`,
      `Patience pays here: a ${upLbl} up means the dealer self-destructs ~${dBust}% of the time. Hitting your ${handName} ${bust != null ? `(${bust}% bust risk) ` : ''}volunteers to lose first.`,
      `You did the dealer's dirty work. Against a ${upLbl} the plan is simple — stand on ${handName} and let their forced draws (~${dBust}% bust rate) hand you the pot.`,
    ])
    return P([
      `${handName} is strong enough to protect. Hitting ${bust != null ? `busts ${bust}% of the time` : 'risks a bust'} and destroys a hand that already beats most dealer outcomes.`,
      `That hand was already made. ${handName} holds up against most dealer finishes; the hit ${bust != null ? `torches it ${bust}% of the time` : 'gambles it away'} for very little upside.`,
    ])
  }

  if (you === 'STAND' && best === 'HIT') {
    if (t <= 11) return P([
      `You cannot bust a ${t} — every card in the shoe improves it. Standing on ${t} gives the dealer a free pass.`,
      `Standing on ${t} is the one truly free mistake: no card in the shoe can bust you, so there was zero risk in drawing and zero chance of winning without it.`,
    ])
    return P([
      `Standing on ${handName} only wins if the dealer busts, and from a ${upLbl} that happens just ~${dBust}% of the time. Hitting is scary (${bust != null ? `${bust}% bust risk` : 'real bust risk'}) but it loses less in the long run — you must improve against a strong upcard.`,
      `Against a ${upLbl}, your ${handName} standing pat is drawing dead ~${100 - dBust}% of the time. Yes, the hit ${bust != null ? `busts ${bust}% of the time` : 'can bust'} — the book plays it anyway because it loses less money over thousands of hands.`,
      `A ${upLbl} makes a hand too often for ${handName} to sit still. The hit hurts sometimes; standing hurts more often. Math over comfort.`,
    ])
  }

  return P([
    `Basic strategy plays ${best.toLowerCase()} with ${handName} against a dealer ${upLbl}. Every deviation gives edge back to the house over time.`,
    `The book line here is ${best.toLowerCase()} — ${handName} vs ${upLbl} has one right answer, and each detour from it quietly feeds the house edge.`,
  ])
}

// Chess.com-style grade from an accuracy percentage.
export function accuracyGrade(pct) {
  if (pct >= 99.9) return { label: 'Flawless', color: '#e8d48b' }
  if (pct >= 90) return { label: 'Sharp', color: '#5be39a' }
  if (pct >= 75) return { label: 'Solid', color: '#4ade80' }
  if (pct >= 55) return { label: 'Loose', color: '#fbbf24' }
  return { label: 'Reckless', color: '#f87171' }
}
