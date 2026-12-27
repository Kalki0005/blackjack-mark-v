import { useEffect, useState } from 'react'

const wholeSeconds = (s) => Math.max(0, Math.ceil(s))

/**
 * Seconds left to act. The server owns the clock and stands for you when it
 * runs out; this only counts down what it told us. (Seconds, not a time:
 * clocks can disagree.) Its own component so that ticking redraws only itself.
 */
export function TurnClock({ tableState }) {
  const left = tableState?.turnSecondsLeft
  const [seconds, setSeconds] = useState(() => wholeSeconds(left ?? 30))
  useEffect(() => {
    if (left == null) return
    const end = Date.now() + left * 1000
    const tick = () => setSeconds(wholeSeconds((end - Date.now()) / 1000))
    tick()
    const t = setInterval(tick, 250)
    return () => clearInterval(t)
  }, [tableState, left]) // every update restarts the countdown, even with the same number
  return seconds
}
