import { useState } from 'react'
import { PlayingCard } from './casino/PlayingCard'
import { BRITISH_CHART } from '../lib/strategyCharts'

const SUITS = ['♠', '♥', '♦', '♣']
const RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']
const any = (list) => list[Math.floor(Math.random() * list.length)]
const value = (r) => (r === 'A' ? 1 : ['10', 'J', 'Q', 'K'].includes(r) ? 10 : Number(r))

const MOVES = {
  H: { label: 'Twist', color: '#5be39a', bg: 'rgba(30,160,90,0.55)' },
  S: { label: 'Stick', color: '#ff8585', bg: 'rgba(180,35,35,0.55)' },
  D: { label: 'Buy', color: '#f5b042', bg: 'rgba(200,120,10,0.55)' },
  P: { label: 'Split', color: '#7fb2ff', bg: 'rgba(45,100,220,0.5)' },
}

const RULES = [
  ['The deck', '8 full decks', 'All the 10s are in, so ten-value cards are as common as at blackjack.'],
  ['The dealer', 'Both cards hidden', 'You play without seeing a dealer card. The dealer checks for a pontoon first, and shows it straight away.'],
  ['Pontoon', 'Ace + ten-value card pays 2:1', 'Also after a split. It loses only to a dealer pontoon.'],
  ['Five-card trick', 'Pays 2:1', 'Five cards without going bust, whatever the total. It loses only to a dealer with five cards or a pontoon.'],
  ['Ties', 'The dealer wins', 'This is what pays for the 2:1 hands. You need to beat the dealer, not match them.'],
  ['Twist', 'Take a card', 'The British word for hit.'],
  ['Stick', 'From 15 up', 'The British word for stand. Below 15 you have to act.'],
  ['Buy', 'Double your bet for one card', 'Once per hand, with two, three or four cards. Unlike a double at blackjack, you can go on twisting.'],
  ['Split', 'Pairs, up to three hands', 'Split hands play on as normal.'],
  ['Dealer play', 'Draws to 17, hits soft 17', 'The dealer also stops at five cards, and that beats everything except a pontoon.'],
]

const TABS = {
  hard: { label: 'Hard totals', rows: [18, 17, 16, 15, 14, 13, 12, 11, 10, 9, 8, 7, 6].map(t => [t === 18 ? '18+' : t === 6 ? '6 or less' : String(t), String(t)]) },
  soft: { label: 'Soft totals', rows: [21, 20, 19, 18, 17, 16, 15, 14, 13].map(t => [t === 21 ? 'Soft 21' : `A,${t - 11}`, String(t)]) },
}

/** The chart's play for a hand of `size` cards. */
const chartCode = (kind, total, size) => BRITISH_CHART[kind][String(total)].split(' ')[size - 2]

function Chart() {
  const [tab, setTab] = useState('hard')
  return (
    <div className="lh-card">
      <div className="flex items-center justify-between flex-wrap gap-2 mb-3">
        <div className="lh-kicker">The British Pontoon chart</div>
        <div className="lh-chart-tabs">
          {Object.entries(TABS).map(([k, t]) => (
            <button key={k} onClick={() => setTab(k)} className={`lh-chart-tab ${tab === k ? 'lh-chart-tab--on' : ''}`}>{t.label}</button>
          ))}
        </div>
      </div>
      <p className="lh-note mb-2">There is no dealer card to look at. What matters is your total and how many cards made it.</p>
      <div className="lh-chart-scroll">
        <table className="lh-chart">
          <thead>
            <tr><th className="lh-chart-corner">Your total</th>{[2, 3, 4].map(n => <th key={n}>{n} cards</th>)}</tr>
          </thead>
          <tbody>
            {TABS[tab].rows.map(([label, total]) => (
              <tr key={label}>
                <td className="lh-chart-rowlbl">{label}</td>
                {[2, 3, 4].map(size => {
                  const m = MOVES[chartCode(tab, total, size)]
                  return (
                    <td key={size}>
                      <div className="lh-cell flex items-center justify-center" style={m ? { background: m.bg, color: '#fff' } : { opacity: 0.3 }}>{m ? m.label : '–'}</div>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="lh-p mt-3"><b className="text-white">Pairs:</b> split aces and 8s. Play every other pair by its total.</p>
      <p className="lh-p"><b className="text-white">After buying:</b> twist until you have at least 15. Then stick with three cards, but twist every soft hand below 21. With four cards, stick only on a hard 18 or more.</p>
    </div>
  )
}

function drawQuiz() {
  for (;;) {
    const size = any([2, 2, 3, 3, 4, 4])
    const ranks = Array.from({ length: size }, () => any(RANKS))
    const low = ranks.reduce((s, r) => s + value(r), 0)
    const soft = ranks.includes('A') && low <= 11
    const total = soft ? low + 10 : low
    if (total > 21 || (size === 2 && total === 21) || (!soft && total === 21)) continue
    const pair = size === 2 && value(ranks[0]) === value(ranks[1])
    return {
      cards: ranks.map(r => r + any(SUITS)), total, soft, pair,
      best: pair ? BRITISH_CHART.pairs[ranks[0] === 'A' ? 'A' : String(value(ranks[0]))]
        : chartCode(soft ? 'soft' : 'hard', total, size),
    }
  }
}

function why({ cards, best, total }) {
  const left = 5 - cards.length
  if (best === 'P') return 'Aces and 8s do better as two hands.'
  if (best === 'S') return 'It wins often enough, and the next card could ruin it.'
  if (left === 1) return 'One more card without going bust pays 2:1.'
  if (best === 'D') return 'A strong start, and you can still twist after buying.'
  return total < 15 ? 'Below 15 you have to act, and this is not strong enough to buy.' : `${left} more cards without going bust pay 2:1.`
}

function Trainer() {
  const [q, setQ] = useState(drawQuiz)
  const [picked, setPicked] = useState(null)
  const [streak, setStreak] = useState(0)
  const right = picked === q.best
  const pick = (code) => {
    if (picked) return
    setPicked(code)
    setStreak(s => (code === q.best ? s + 1 : 0))
  }
  return (
    <div className="lh-card">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div className="lh-kicker">Trainer: twist, stick or buy</div>
        <div className="lh-streak">Streak <b className="gold-text">{streak}</b></div>
      </div>
      <div className="lh-scene-row justify-center my-4">
        <div>
          <div className="lh-scene-lbl">{q.pair ? 'pair' : `${q.soft ? 'soft' : 'hard'} ${q.total}`} · {q.cards.length} cards</div>
          <div className="flex">{q.cards.map((c, i) => <PlayingCard key={`${c}-${i}`} cardStr={c} size="md" dealAnim style={{ marginLeft: i ? '-16px' : 0, zIndex: i }} />)}</div>
        </div>
      </div>
      <div className="lh-quiz-btns">
        {Object.entries(MOVES).map(([code, m]) => (
          <button key={code} onClick={() => pick(code)} style={{ '--qc': m.color }}
            disabled={(code === 'P' && !q.pair) || (code === 'S' && q.total < 15)}
            className={`lh-quiz-btn ${picked && code === q.best ? 'lh-quiz-btn--right' : ''} ${picked === code && !right ? 'lh-quiz-btn--wrong' : ''} disabled:opacity-30`}>
            {m.label}
          </button>
        ))}
      </div>
      {picked && (
        <div className={`lh-quiz-result lh-fade-in ${right ? 'lh-quiz-result--right' : 'lh-quiz-result--wrong'}`}>
          <b>{right ? 'Correct.' : `Best is ${MOVES[q.best].label}.`}</b> {why(q)}
        </div>
      )}
      <button className="lh-btn lh-btn--gold w-full mt-3" onClick={() => { setQ(drawQuiz()); setPicked(null) }}>
        {picked ? 'Next hand →' : 'Skip hand'}
      </button>
    </div>
  )
}

export function BritishPontoonSection() {
  return (
    <>
      <h2 className="lh-h2 font-display">British Pontoon</h2>
      <p className="lh-lead">The pub classic as online casinos deal it. The dealer’s cards stay hidden and win every tie, but pontoons and five-card tricks pay you double. Played well, the house edge is <b className="text-white">{BRITISH_CHART.houseEdgePct.toFixed(2)}%</b>.</p>
      <div className="lh-card">
        <div className="lh-kicker">The rules</div>
        <div className="lh-rulelist">
          {RULES.map(([k, v, more]) => (
            <div key={k} className="lh-ruleitem">
              <div className="lh-ruleitem-head">
                <span className="lh-scene-lbl">{k}</span>
                <span className="text-white font-bold text-[13px] text-right">{v}</span>
              </div>
              <div className="lh-dim text-[12px] leading-relaxed">{more}</div>
            </div>
          ))}
        </div>
      </div>
      <Chart />
      <Trainer />
    </>
  )
}
