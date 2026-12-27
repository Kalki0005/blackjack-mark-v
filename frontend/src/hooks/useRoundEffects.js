import { useEffect, useRef } from 'react'
import { dealStepFor, dealerRevealMs } from '../lib/tableView'

/** Sounds, and the end-of-round hook, driven by changes in the table state. */
export function useRoundEffects({ tableState, audio, dealSpeed, username, onRoundOver }) {
  const prevGameState = useRef(null)
  const prevLogCount = useRef(0)

  useEffect(() => {
    if (!tableState) return
    const gs = tableState.gameState
    const logs = tableState.logs || []

    if (gs !== prevGameState.current) {
      if (gs === 'dealer_turn') audio.playStand()
      if (gs === 'game_over') {
        // Let the dealer's draw-out cards land before the result sting.
        const draws = Math.max(0, (tableState.dealerHand?.cards?.length || 0) - 2)
        const revealMs = dealerRevealMs(tableState.dealerHand)
        for (let k = 0; k < draws; k++) setTimeout(() => audio.playDeal(), (0.2 + k * 0.45) * 1000)
        const won = logs.some(l => l.includes('wins') || l.includes('Blackjack!') || l.includes('insurance won'))
        setTimeout(() => (won ? audio.playWin() : audio.playBust()), revealMs)
        onRoundOver(tableState, username)
      }
      // Initial deal: one card-slide per card, in the round-robin order the
      // cards actually fly (seat 1 … seat N, dealer — then the second pass).
      if (prevGameState.current === 'betting' && gs !== 'betting') {
        const n = (tableState.activeSeatNumbers || []).length
        const step = dealStepFor(dealSpeed) * 1000
        for (let k = 0; k < 2 * (n + 1); k++) setTimeout(() => audio.playDeal(), k * step)
      }
      prevGameState.current = gs
    }

    if (logs.length > prevLogCount.current) {
      const newLogs = logs.slice(prevLogCount.current)
      if (newLogs.some(l => l.includes('bust'))) audio.playBust()
      prevLogCount.current = logs.length
    }
  }, [tableState, audio, dealSpeed, username, onRoundOver])
}
