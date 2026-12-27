import { useState } from 'react'
import { LessonRules } from './LessonRules'
import { PlayingCard } from './casino/PlayingCard'
import { switchTotals } from '../lib/tableView'
import { DEALER_KEYS, switchChart, switchWorth } from '../lib/strategy'

const SUITS = ['♠', '♥', '♦', '♣']
const RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']
const any = (list) => list[Math.floor(Math.random() * list.length)]
const value = (card) => { const r = card.slice(0, -1); return r === 'A' ? 11 : Number(r) || 10 }

const RULES = [
  ['Two hands', 'Equal bets', 'Every seat plays two hands, so a $25 bet puts $50 on the table.'],
  ['The switch', 'Swap the second cards', 'Before you play, you may swap the second card of each hand. All or nothing, once a round.'],
  ['Blackjack', 'Pays 1:1', 'This pays for the switch. An ace and a ten you make by switching is an ordinary 21.'],
  ['Dealer 22', 'Pushes', 'When the dealer busts with exactly 22, every hand still in play is a tie. A dealt blackjack still wins.'],
  ['Doubling', 'Any first two cards', 'Also after a split.'],
  ['Splitting', 'Up to four hands each', 'Each of your two hands may be split. Split aces get one card each and cannot be split again.'],
  ['The dealer', 'Checks under an ace or ten', 'A dealer blackjack ends the round before you can switch. Soft 17 follows your table settings.'],
]

const TABS = {
  hard: { label: 'Hard totals', rows: [17, 16, 15, 14, 13, 12, 11, 10, 9, 8].map(t => [t === 17 ? '17+' : t === 8 ? '8 or less' : String(t), String(t)]) },
  soft: { label: 'Soft totals', rows: [19, 18, 17, 16, 15, 14, 13].map(t => [t === 19 ? 'A,8 or more' : `A,${t - 11}`, String(t)]) },
  pairs: { label: 'Pairs', rows: ['A', '10', '9', '8', '7', '6', '5', '4', '3', '2'].map(r => [`${r},${r}`, r]) },
}
const MOVES = {
  H: { code: 'H', label: 'Hit', color: '#5be39a', bg: 'rgba(30,160,90,0.55)' },
  S: { code: 'S', label: 'Stand', color: '#ff8585', bg: 'rgba(180,35,35,0.55)' },
  D: { code: 'D', label: 'Double', color: '#f5b042', bg: 'rgba(200,120,10,0.55)' },
  P: { code: 'P', label: 'Split', color: '#7fb2ff', bg: 'rgba(45,100,220,0.5)' },
}

function PlayChart({ chart }) {
  const [tab, setTab] = useState('hard')
  return (
    <div className="lh-card">
      <div className="flex items-center justify-between flex-wrap gap-2 mb-3">
        <div className="lh-kicker">After the switch: how to play each hand</div>
        <div className="lh-chart-tabs">
          {Object.entries(TABS).map(([k, t]) => (
            <button key={k} onClick={() => setTab(k)} className={`lh-chart-tab ${tab === k ? 'lh-chart-tab--on' : ''}`}>{t.label}</button>
          ))}
        </div>
      </div>
      <div className="lh-legend">
        {Object.values(MOVES).map(m => (
          <span key={m.code} className="lh-legend-item"><span className="lh-legend-swatch" style={{ background: m.bg, color: m.color }}>{m.code}</span>{m.label}</span>
        ))}
      </div>
      <div className="lh-chart-scroll">
        <table className="lh-chart">
          <thead>
            <tr><th className="lh-chart-corner">You ↓ · Dealer →</th>{DEALER_KEYS.map(d => <th key={d}>{d === 11 ? 'A' : d}</th>)}</tr>
          </thead>
          <tbody>
            {TABS[tab].rows.map(([label, row]) => (
              <tr key={label}>
                <td className="lh-chart-rowlbl">{label}</td>
                {DEALER_KEYS.map(d => {
                  const m = MOVES[chart[tab][row][d - 2].toUpperCase()]
                  return <td key={d}><div className="lh-cell flex items-center justify-center" style={{ background: m.bg, color: '#fff' }}>{m.code}</div></td>
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="lh-p mt-3">You double and split less than usual, because a dealer 22 no longer loses. With three or more cards you can’t double: hit instead, but stand on a soft 18.</p>
    </div>
  )
}

const POINT_ROWS = [
  ['Strong', [['20', 'H20'], ['A,A', 'PA'], ['19', 'H19'], ['11', 'H11'], ['10', 'H10'], ['9', 'H9'], ['18', 'H18'], ['9,9', 'P9']]],
  ['Pairs', [['8,8', 'P8'], ['7,7', 'P7'], ['6,6', 'P6'], ['4,4', 'P4'], ['3,3', 'P3'], ['2,2', 'P2']]],
  ['Poor', [['17', 'H17'], ['16', 'H16'], ['15', 'H15'], ['14', 'H14'], ['13', 'H13'], ['12', 'H12'], ['8', 'H8'], ['7', 'H7'], ['6', 'H6'], ['5', 'H5']]],
  ['With an ace', [['21', 'S21'], ['A,9', 'S20'], ['A,8', 'S19'], ['A,7', 'S18'], ['A,6', 'S17'], ['A,5', 'S16'], ['A,4', 'S15'], ['A,3', 'S14'], ['A,2', 'S13']]],
]
// A pair of tens is a 20 and a pair of fives is a 10, so those rows cover them.
const rowPoints = (chart, row) => chart.points[row === 'H20' ? 'P10' : row].split(' ').map(Number)
const signed = (n) => (n > 0 ? `+${n}` : n < 0 ? `−${-n}` : '0')
const shade = (n) => (n >= 0 ? `rgba(30,160,90,${0.12 + n * 0.07})` : `rgba(180,35,35,${0.12 - n * 0.09})`)

function Points({ chart }) {
  return (
    <div className="lh-card">
      <div className="lh-kicker">What a hand is worth</div>
      <p className="lh-p">Add up the points of your two hands as dealt, then as they would be after switching. Take the higher sum. A dealt blackjack is always <b className="text-white">+10</b>.</p>
      <div className="grid gap-4 sm:grid-cols-2">
        {POINT_ROWS.map(([title, rows]) => (
          <table key={title} className="lh-chart">
            <thead><tr><th className="lh-chart-corner">{title}</th>{['2–6', '7–8', '9–A'].map(h => <th key={h}>{h}</th>)}</tr></thead>
            <tbody>
              {rows.map(([label, row]) => (
                <tr key={row}>
                  <td className="lh-chart-rowlbl">{label}</td>
                  {rowPoints(chart, row).map((n, i) => (
                    <td key={i}><div className="lh-cell flex items-center justify-center" style={{ background: shade(n), color: '#fff' }}>{signed(n)}</div></td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        ))}
      </div>
      <p className="lh-p mt-3">Ten points are one bet. Switching by this table instead of perfectly costs only {(chart.pointsEdgePct - chart.houseEdgePct).toFixed(2)}% of your bets. Never switching at all would cost over {Math.floor(chart.neverSwitchEdgePct - chart.houseEdgePct)}%.</p>
    </div>
  )
}

function drawQuiz(chart) {
  for (;;) {
    const card = () => any(RANKS) + any(SUITS)
    const [a, b, c, d, up] = [card(), card(), card(), card(), card()]
    if (value(a) === value(c) || value(b) === value(d)) continue
    const worth = (hands, dealt) => hands.reduce((sum, h) => sum + switchWorth(chart, h, value(up), dealt), 0)
    const keep = worth([[a, b], [c, d]], true)
    const swap = worth([[a, d], [c, b]], false)
    if (Math.abs(keep - swap) < 0.04) continue          // too close to be a fair question
    return { hands: [[a, b], [c, d]], up, keep, switch: swap, best: swap > keep ? 'switch' : 'keep' }
  }
}

const percent = (x) => `${x >= 0 ? '+' : '−'}${Math.abs(100 * x).toFixed(0)}%`

function Trainer({ chart }) {
  const [q, setQ] = useState(() => drawQuiz(chart))
  const [picked, setPicked] = useState(null)
  const [streak, setStreak] = useState(0)
  const totals = switchTotals(q.hands.map(cards => ({ cards })))
  const right = picked === q.best
  const pick = (choice) => {
    if (picked) return
    setPicked(choice)
    setStreak(s => (choice === q.best ? s + 1 : 0))
  }
  return (
    <div className="lh-card">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div className="lh-kicker">Trainer: switch or keep?</div>
        <div className="lh-streak">Streak <b className="gold-text">{streak}</b></div>
      </div>
      <div className="lh-scene-row justify-center my-4">
        {q.hands.map((cards, n) => (
          <div key={n}>
            <div className="lh-scene-lbl">Hand {n + 1}</div>
            <div className="flex">{cards.map((c, i) => <PlayingCard key={`${c}-${i}`} cardStr={c} size="md" dealAnim style={{ marginLeft: i ? '-16px' : 0, zIndex: i }} />)}</div>
          </div>
        ))}
        <span className="lh-vs">vs</span>
        <div>
          <div className="lh-scene-lbl">Dealer shows</div>
          <PlayingCard cardStr={q.up} size="md" dealAnim />
        </div>
      </div>
      <div className="lh-quiz-btns">
        {[['switch', 'Switch', '#f5b042'], ['keep', 'Keep', '#5be39a']].map(([id, label, color]) => (
          <button key={id} onClick={() => pick(id)} style={{ '--qc': color }}
            className={`lh-quiz-btn ${picked && id === q.best ? 'lh-quiz-btn--right' : ''} ${picked === id && !right ? 'lh-quiz-btn--wrong' : ''}`}>
            {label}: {totals[id]}
          </button>
        ))}
      </div>
      {picked && (
        <div className={`lh-quiz-result lh-fade-in ${right ? 'lh-quiz-result--right' : 'lh-quiz-result--wrong'}`}>
          <b>{right ? 'Correct.' : `Better to ${q.best}.`}</b> On average, switching makes {percent(q.switch)} of a bet and keeping makes {percent(q.keep)}.
        </div>
      )}
      <button className="lh-btn lh-btn--gold w-full mt-3" onClick={() => { setQ(drawQuiz(chart)); setPicked(null) }}>
        {picked ? 'Next hands →' : 'Skip'}
      </button>
    </div>
  )
}

export function SwitchSection({ settings }) {
  const chart = switchChart(settings)
  return (
    <>
      <h2 className="lh-h2 font-display">Blackjack Switch</h2>
      <p className="lh-lead">You play two hands and may swap their second cards, a move that would be cheating anywhere else. Played well, the house edge is <b className="text-white">{chart.houseEdgePct.toFixed(2)}%</b> at your table settings.</p>
      <LessonRules rules={RULES} />
      <Points chart={chart} />
      <Trainer chart={chart} />
      <PlayChart chart={chart} />
    </>
  )
}
