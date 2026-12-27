import { useCallback, useRef, useState } from 'react'

const emptyReview = () => ({ hands: 0, wins: 0, losses: 0, pushes: 0, blackjacks: 0, net: 0, mistakes: [] })

/**
 * Chess.com-style session review: outcomes and mistakes add up round by round,
 * and are shown when the player leaves the table or the shoe hits the cut card.
 */
export function useSessionReview() {
  const tally = useRef(emptyReview())
  const [assessment, setAssessment] = useState(null) // { mode: 'shoe'|'exit', review }

  const recordRound = useCallback((state, username) => {
    const r = tally.current
    ;(state.seats || []).filter(s => s.playerName === username).forEach(s => {
      (s.hands || []).forEach(h => {
        if (!h.outcome) return
        r.hands += 1
        if (h.outcome === 'blackjack') { r.wins += 1; r.blackjacks += 1 }
        else if (h.outcome === 'win') r.wins += 1
        else if (h.outcome === 'push') r.pushes += 1
        else r.losses += 1
        r.net += (h.payout || 0) - (h.bet || 0)
      })
    })
    ;(state.roundMistakes || []).forEach(m => { if (m.username === username) r.mistakes.push(m) })

    // Cut card reached → the shoe is done: show the review automatically.
    if (state.shoePendingShuffle && r.hands > 0) {
      tally.current = emptyReview()
      setTimeout(() => setAssessment({ mode: 'shoe', review: r }), 1600)
    }
  }, [])

  const reset = () => { tally.current = emptyReview(); setAssessment(null) }

  /** Leaving the table: show the review if any hands were played. */
  const finish = () => {
    const r = tally.current
    tally.current = emptyReview()
    if (r.hands > 0) setAssessment({ mode: 'exit', review: r })
  }

  return { assessment, close: () => setAssessment(null), recordRound, reset, finish }
}
