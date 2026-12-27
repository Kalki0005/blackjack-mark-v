import { useState } from 'react'
import { decomposeAmount } from '../components/casino/CasinoChip'

export const MAX_SEATS = 3 // per-player cap in multiplayer rooms (mirrors backend); solo play is uncapped

export const sumChips = (arr) => arr.reduce((s, v) => s + v, 0)

/** The betting panel: seats picked and chips placed, kept between tables. */
export function useBets() {
  const [selectedSeats, setSelectedSeats] = useState([])
  // The bet is the exact SEQUENCE of chips the player placed (never merged).
  const [chips, setChips] = useState({ main: [25], pp: [], t3: [] })
  const [activeTab, setActiveTab] = useState('main')

  /** Returns false when the seat cap stopped it. */
  const toggleSeat = (num, uncapped) => {
    const picked = selectedSeats.includes(num)
    if (!picked && !uncapped && selectedSeats.length >= MAX_SEATS) return false
    setSelectedSeats(prev => (picked ? prev.filter(s => s !== num) : [...prev, num]))
    return true
  }

  /** Returns false when a side bet would exceed the main bet. */
  const addChip = (val) => {
    if (activeTab !== 'main' && sumChips(chips[activeTab]) + val > sumChips(chips.main)) return false
    setChips(prev => ({ ...prev, [activeTab]: [...prev[activeTab], val] }))
    return true
  }

  // Undo removes the LAST chip placed on the active bet — like a real table.
  const popChip = () => setChips(prev => {
    const next = { ...prev, [activeTab]: prev[activeTab].slice(0, -1) }
    if (activeTab === 'main') {
      // shrinking the main bet may invalidate side bets
      const m = sumChips(next.main)
      while (sumChips(next.pp) > m) next.pp = next.pp.slice(0, -1)
      while (sumChips(next.t3) > m) next.t3 = next.t3.slice(0, -1)
    }
    return next
  })

  const clearBet = () => {
    if (activeTab === 'main') setChips({ main: [], pp: [], t3: [] })
    else setChips(prev => ({ ...prev, [activeTab]: [] }))
  }

  /** Put the bets already on the table back in the panel, to change them. */
  const loadFromSeats = (seats) => {
    if (!seats.length) return
    setSelectedSeats(seats.map(s => s.number))
    setChips({
      main: decomposeAmount(seats[0].bet || 25, 8),
      pp: decomposeAmount(seats[0].ppBet || 0, 8),
      t3: decomposeAmount(seats[0].t3Bet || 0, 8),
    })
  }

  return {
    selectedSeats, chips, activeTab, setActiveTab,
    main: sumChips(chips.main), pp: sumChips(chips.pp), t3: sumChips(chips.t3),
    toggleSeat, clearSeats: () => setSelectedSeats([]), addChip, popChip, clearBet, loadFromSeats,
  }
}
