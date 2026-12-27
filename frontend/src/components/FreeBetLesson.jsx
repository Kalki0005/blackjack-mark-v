import { useState } from 'react'
import { LessonRules } from './LessonRules'
import { PlayingCard } from './casino/PlayingCard'
import { DEALER_KEYS, freeBetChart } from '../lib/strategy'

const SUITS = ['♠', '♥', '♦', '♣']
const RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']
const any = (list) => list[Math.floor(Math.random() * list.length)]
const value = (r) => (r === 'A' ? 1 : ['10', 'J', 'Q', 'K'].includes(r) ? 10 : Number(r))
const dealerLabel = (v) => (v === 11 ? 'A' : String(v))

const HIT = { code: 'H', label: 'Hit', color: '#5be39a', bg: 'rgba(30,160,90,0.55)' }
const STAND = { code: 'S', label: 'Stand', color: '#ff8585', bg: 'rgba(180,35,35,0.55)' }
const DOUBLE = { code: 'D', label: 'Double', color: '#f5b042', bg: 'rgba(200,120,10,0.55)' }
const FREE_DOUBLE = { code: 'FD', label: 'Free double', color: '#e8d48b', bg: 'rgba(201,162,39,0.75)' }
const FREE_SPLIT = { code: 'FS', label: 'Free split', color: '#7fb2ff', bg: 'rgba(45,100,220,0.5)' }

const RULES = [
  ['Free doubles', 'Hard 9, 10 and 11', 'First two cards, also after a split. The house matches your bet: a win pays both, a loss costs only yours.'],
  ['Free splits', 'Every pair except tens', 'The house bets on the new hand. Split again for free, up to four hands.'],
  ['Free hands', 'Win or nothing', 'If a free hand wins you are paid in real chips. If it loses or ties, you lose nothing on it.'],
  ['Dealer 22', 'Pushes', 'This pays for the free bets. When the dealer busts with exactly 22, every hand still in play is a tie. Your blackjack still wins.'],
  ['Paid plays', 'Other doubles, and splitting tens', 'Allowed, but with your own money.'],
  ['Split aces', 'One card each', 'Another ace may be split again.'],
  ['The dealer', 'Checks under an ace or ten', 'A dealer blackjack ends the round before you play. Soft 17 follows your table settings.'],
  ['Blackjack', 'Pays 3:2', 'Two cards only, and not after a split.'],
]

const TABS = {
  hard: { label: 'Hard totals', rows: [18, 17, 16, 15, 14, 13, 12, 11, 10, 9, 8].map(t => [t === 18 ? '18+' : t === 8 ? '8 or less' : String(t), String(t)]) },
  soft: { label: 'Soft totals', rows: [20, 19, 18, 17, 16, 15, 14, 13].map(t => [`A,${t - 11}`, String(t)]) },
  pairs: { label: 'Pairs', rows: ['A', '10', '9', '8', '7', '6', '5', '4', '3', '2'].map(r => [`${r},${r}`, r]) },
}
const STAKES = { real: 'Your own bet', free: 'A free hand' }

/** The play for a chart cell. `cards` over 2 rules out doubling. */
function moveFor(chart, stake, kind, row, dealerVal, cards = 2) {
  const code = chart[stake][kind][row][dealerVal - 2]
  if (code === 'P') return FREE_SPLIT
  if (code === 'H' || (code === 'D' && cards > 2)) return HIT
  if (code === 'S' || (code === 'd' && cards > 2)) return STAND
  return (kind === 'hard' && Number(row) <= 11) || (kind === 'pairs' && row === '5') ? FREE_DOUBLE : DOUBLE
}

const Toggle = ({ options, value: on, onPick }) => (
  <div className="lh-chart-tabs">
    {options.map(([k, label]) => (
      <button key={k} onClick={() => onPick(k)} className={`lh-chart-tab ${on === k ? 'lh-chart-tab--on' : ''}`}>{label}</button>
    ))}
  </div>
)

function Chart({ chart }) {
  const [tab, setTab] = useState('hard')
  const [stake, setStake] = useState('real')
  return (
    <div className="lh-card">
      <div className="flex items-center justify-between flex-wrap gap-2 mb-3">
        <div className="lh-kicker">The Free Bet chart</div>
        <Toggle options={Object.entries(TABS).map(([k, t]) => [k, t.label])} value={tab} onPick={setTab} />
      </div>
      <Toggle options={Object.entries(STAKES)} value={stake} onPick={setStake} />
      <p className="lh-note my-2">{stake === 'real'
        ? 'For a hand with your own chips on it.'
        : 'For a hand the house is betting on. Losing it costs nothing, so you draw a little more.'}</p>
      <div className="lh-legend">
        {[HIT, STAND, DOUBLE, FREE_DOUBLE, FREE_SPLIT].map(m => (
          <span key={m.code} className="lh-legend-item"><span className="lh-legend-swatch" style={{ background: m.bg, color: m.color }}>{m.code}</span>{m.label}</span>
        ))}
      </div>
      <div className="lh-chart-scroll">
        <table className="lh-chart">
          <thead>
            <tr><th className="lh-chart-corner">You ↓ · Dealer →</th>{DEALER_KEYS.map(d => <th key={d}>{dealerLabel(d)}</th>)}</tr>
          </thead>
          <tbody>
            {TABS[tab].rows.filter(([, row]) => chart[stake][tab][row]).map(([label, row]) => (
              <tr key={label}>
                <td className="lh-chart-rowlbl">{label}</td>
                {DEALER_KEYS.map(d => {
                  const m = moveFor(chart, stake, tab, row, d)
                  return <td key={d}><div className="lh-cell flex items-center justify-center" style={{ background: m.bg, color: '#fff' }}>{m.code}</div></td>
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="lh-p mt-3">With three or more cards you can’t double: hit instead, but stand on a soft 18 or higher where the chart says to double.</p>
    </div>
  )
}

function drawQuiz(chart) {
  for (;;) {
    const size = any([2, 2, 2, 3])
    const ranks = Array.from({ length: size }, () => any(RANKS))
    const low = ranks.reduce((s, r) => s + value(r), 0)
    const soft = ranks.includes('A') && low <= 11
    const total = soft ? low + 10 : low
    if (total > 20 || (!soft && total > 18 && size > 2)) continue
    const pair = size === 2 && value(ranks[0]) === value(ranks[1])
    // Tens never split for free, so a free hand is never a pair of them.
    const stake = pair && value(ranks[0]) === 10 ? 'real' : any(['real', 'free'])
    const row = pair ? (ranks[0] === 'A' ? 'A' : String(value(ranks[0]))) : String(total)
    const upRank = any(RANKS)
    return {
      stake, pair, size, total, soft, up: upRank + any(SUITS), cards: ranks.map(r => r + any(SUITS)),
      best: moveFor(chart, stake, pair ? 'pairs' : soft ? 'soft' : 'hard', row, upRank === 'A' ? 11 : value(upRank), size),
    }
  }
}

function why({ best, stake, total }) {
  if (best === FREE_DOUBLE) return 'The house pays for it: twice the win for the same risk.'
  if (best === FREE_SPLIT) return 'The new hand costs you nothing.'
  if (best === DOUBLE) return 'A strong enough favourite to put your own money on.'
  if (best === HIT && stake === 'free' && total >= 12) return 'It is a free hand, so only a win counts and a bust costs nothing.'
  return ''
}

function Trainer({ chart }) {
  const [q, setQ] = useState(() => drawQuiz(chart))
  const [picked, setPicked] = useState(null)
  const [streak, setStreak] = useState(0)
  const freeDouble = q.size === 2 && !q.soft && q.total >= 9 && q.total <= 11
  const choices = [HIT, STAND, freeDouble ? FREE_DOUBLE : DOUBLE, FREE_SPLIT]
  const right = picked === q.best
  const pick = (move) => {
    if (picked) return
    setPicked(move)
    setStreak(s => (move === q.best ? s + 1 : 0))
  }
  return (
    <div className="lh-card">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div className="lh-kicker">Trainer: whose money is it?</div>
        <div className="lh-streak">Streak <b className="gold-text">{streak}</b></div>
      </div>
      <div className="lh-scene-row justify-center my-4">
        <div>
          <div className="lh-scene-lbl">{q.pair ? 'pair' : `${q.soft ? 'soft' : 'hard'} ${q.total}`} · {STAKES[q.stake].toLowerCase()}</div>
          <div className="flex">{q.cards.map((c, i) => <PlayingCard key={`${c}-${i}`} cardStr={c} size="md" dealAnim style={{ marginLeft: i ? '-16px' : 0, zIndex: i }} />)}</div>
        </div>
        <span className="lh-vs">vs</span>
        <div>
          <div className="lh-scene-lbl">Dealer shows</div>
          <PlayingCard cardStr={q.up} size="md" dealAnim />
        </div>
      </div>
      <div className="lh-quiz-btns">
        {choices.map(m => (
          <button key={m.code} onClick={() => pick(m)} style={{ '--qc': m.color }}
            disabled={(m === FREE_SPLIT && (!q.pair || value(q.cards[0].slice(0, -1)) === 10)) || (m === DOUBLE && q.size > 2)}
            className={`lh-quiz-btn ${picked && m === q.best ? 'lh-quiz-btn--right' : ''} ${picked === m && !right ? 'lh-quiz-btn--wrong' : ''} disabled:opacity-30`}>
            {m.label}
          </button>
        ))}
      </div>
      {picked && (
        <div className={`lh-quiz-result lh-fade-in ${right ? 'lh-quiz-result--right' : 'lh-quiz-result--wrong'}`}>
          <b>{right ? 'Correct.' : `Best is ${q.best.label}.`}</b> {why(q)}
        </div>
      )}
      <button className="lh-btn lh-btn--gold w-full mt-3" onClick={() => { setQ(drawQuiz(chart)); setPicked(null) }}>
        {picked ? 'Next hand →' : 'Skip hand'}
      </button>
    </div>
  )
}

export function FreeBetSection({ settings }) {
  const chart = freeBetChart(settings)
  return (
    <>
      <h2 className="lh-h2 font-display">Free Bet Blackjack</h2>
      <p className="lh-lead">The house pays for your best doubles and nearly all your splits. The catch is that a dealer 22 only ties. Played well, the house edge is <b className="text-white">{chart.houseEdgePct.toFixed(2)}%</b> at your table settings.</p>
      <LessonRules rules={RULES} />
      <Chart chart={chart} />
      <Trainer chart={chart} />
    </>
  )
}
