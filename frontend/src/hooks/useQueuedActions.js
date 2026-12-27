import { useEffect, useState } from 'react'

const without = (queue, num) => { const next = { ...queue }; delete next[num]; return next }

/**
 * Moves picked before a seat's turn: { [seatNumber]: 'hit'|'stand'|'double'|'split' }.
 * They play the instant that seat's turn arrives, if they are still legal.
 */
export function useQueuedActions({ gameState, isMyTurn, activeSeat, activeHand }, submitAction) {
  const [queued, setQueued] = useState({})

  // Play live if it's this seat's active turn, else queue it (or unqueue it).
  const quickAction = (seatNum, action) => {
    if (isMyTurn && activeSeat?.number === seatNum) {
      setQueued(q => without(q, seatNum))
      submitAction(action)
    } else {
      setQueued(q => (q[seatNum] === action ? without(q, seatNum) : { ...q, [seatNum]: action }))
    }
  }

  useEffect(() => {
    if (gameState !== 'playing' || !isMyTurn || !activeSeat) return
    const num = activeSeat.number
    const action = queued[num]
    if (!action) return
    const legal = (action === 'stand' && activeHand?.canStand !== false)
      || (action === 'hit' && activeHand?.canHit !== false)
      || (action === 'double' && !!activeHand?.canDouble)
      || (action === 'split' && !!activeHand?.canSplit)
    // eslint-disable-next-line react-hooks/set-state-in-effect -- using up the queued move is the point
    setQueued(q => without(q, num))
    if (legal) submitAction(action)
    // submitAction only emits; a new copy of it is no reason to run again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gameState, isMyTurn, activeSeat, activeHand, queued])

  // Clear queued actions between rounds.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reset when the server ends the round
    if (gameState === 'betting' || gameState === 'game_over') setQueued({})
  }, [gameState])

  return { queued, quickAction }
}
