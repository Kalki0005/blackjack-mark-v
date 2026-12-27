import { useState } from 'react'
import { PlayingCard } from './casino/PlayingCard'
import { DEALER_KEYS, noTensChart, noTensMove } from '../lib/strategy'

const SUITS = ['♠', '♥', '♦', '♣']
const any = (list) => list[Math.floor(Math.random() * list.length)]
const dealerLabel = (v) => (v === 11 ? 'A' : v === 10 ? 'J Q K' : String(v))
const MOVES = {
  hit: { code: 'H', label: 'Hit', color: '#5be39a', bg: 'rgba(30,160,90,0.55)' },
  stand: { code: 'S', label: 'Stand', color: '#ff8585', bg: 'rgba(180,35,35,0.55)' },
  double: { code: 'D', label: 'Double', color: '#f5b042', bg: 'rgba(200,120,10,0.55)' },
  split: { code: 'P', label: 'Split', color: '#7fb2ff', bg: 'rgba(45,100,220,0.5)' },
  surrender: { code: 'R', label: 'Surrender', color: '#e8d48b', bg: 'rgba(110,110,120,0.6)' },
}

const COUNTING = ['Counting', 'Hi-Lo starts below 0', 'Taking out the 10s removes four high cards per deck, so the count starts at −4 for each deck. The bets and plays taught in the counting course are for the classic table.']

const PONTOON_RULES = [
  ['The deck', '8 decks, no 10s', 'Jacks, Queens and Kings stay. Fewer ten-value cards means you bust less, but you also make fewer pontoons.'],
  ['The dealer', 'One card until you have finished', 'The second card is drawn after everyone has played. The dealer hits soft 17.'],
  ['Your 21', 'Always wins, paid at once', 'It does not matter what the dealer makes later. This is what pays for the missing 10s.'],
  ['Pontoon', 'Ace + picture pays 3:2', 'Two cards only, and not after a split.'],
  ['Below 12', 'You must draw', 'Or double or split. Standing is not offered.'],
  ['Double', 'First two cards', 'Aces you already hold count as 1. The win pays 1:1, with no bonus.'],
  ['Rescue', 'After a double', 'Don’t like the card? Give up your original bet and take the double back.'],
  ['Split', 'Up to three hands', 'Split aces get one card each, and can be split again.'],
  ['Dealer pontoon', 'Costs one bet per live hand', 'Doubled money comes back. Hands that already busted stay lost.'],
  ['Surrender', 'Against an ace or picture', 'You lose half, or everything if the dealer has a pontoon. It is never the best play.'],
  ['Insurance', 'Against an ace, pays 2:1', 'Settled when the dealer draws the second card. With no 10s it is an even worse bet than at blackjack.'],
  COUNTING,
]

const SPANISH_RULES = [
  ['The deck', '6 or 8 decks, no 10s', 'Jacks, Queens and Kings stay. Fewer ten-value cards means you bust less, but you also make fewer blackjacks.'],
  ['The dealer', 'Checks under an ace or picture', 'A dealer blackjack ends the round before you can put more money out. Soft 17 follows your table settings.'],
  ['Your 21', 'Always wins, paid at once', 'It never ties. This is what pays for the missing 10s.'],
  ['Blackjack', 'Pays 3:2, even against a dealer blackjack', 'Two cards only, and not after a split.'],
  ['Double', 'Any number of cards', 'Also after a split. You get one card, and no bonus for a 21.'],
  ['Rescue', 'After a double', 'Don’t like the card? Give up your original bet and take the double back.'],
  ['Split', 'Up to four hands', 'Split aces play on like any other hand: hit, double or split again.'],
  ['Surrender', 'First two cards', 'Give up half your bet. Only right against an ace: with a hard 17, and also with 16 or 8-8 if the dealer hits soft 17.'],
  ['Insurance', 'Against an ace, pays 2:1', 'With no 10s it is an even worse bet than at blackjack.'],
  COUNTING,
]

const bonuses = (superBonus) => [
  ['5-card 21', '3:2'],
  ['6-7-8 or 7-7-7, mixed suits', '3:2'],
  ['6-card 21', '2:1'],
  ['6-7-8 or 7-7-7, all one suit', '2:1'],
  ['21 with 7 or more cards', '3:1'],
  ['6-7-8 or 7-7-7, all spades', '3:1'],
  ['Suited 7-7-7 against a dealer 7', superBonus],
]

const TABS = {
  hard: { label: 'Hard totals', rows: [18, 17, 16, 15, 14, 13, 12, 11, 10, 9].map(t => [t === 18 ? '18+' : String(t), String(t)]) },
  soft: { label: 'Soft totals', rows: [20, 19, 18, 17, 16, 15, 14, 13].map(t => [`A,${t - 11}`, String(t)]) },
  pairs: { label: 'Pairs', rows: ['A', '10', '9', '8', '7', '6', '5', '4', '3', '2'].map(r => [r === '10' ? 'J Q K' : `${r},${r}`, r]) },
}

const GAMES = {
  pontoon: {
    title: 'Asian Pontoon', chartName: 'The Pontoon chart', rules: PONTOON_RULES, doubleAny: false,
    lead: 'The game played at Genting: blackjack without the 10s. In return every 21 you make wins on the spot, and long or special 21s pay extra.',
    bonuses: bonuses('+$1,000, or +$5,000 on a $100 bet'), minSuper: '$10',
  },
  spanish21: {
    title: 'Spanish 21', chartName: 'The Spanish 21 chart', rules: SPANISH_RULES, doubleAny: true,
    lead: 'The American no-10s game. Every 21 you make wins, bonus 21s pay extra, and you can double whenever you like.',
    bonuses: bonuses('+$1,000, or +$5,000 on a $25 bet'), minSuper: '$5',
  },
}

function explain({ label, dealerVal, code, move, from }) {
  const vs = `${label} against ${dealerLabel(dealerVal)}`
  if (from) return `${vs}: ${code[0] === 'D' ? 'double' : 'stand'} with ${from - 1} cards or fewer, but hit with ${from} or more. The closer you are to a 5, 6 or 7-card 21, the more the next card can pay.`
  if (move === 'surrender') return `${vs}: surrender with your first two cards, otherwise hit.`
  return `${vs}: ${MOVES[move].label.toLowerCase()}.`
}

function Chart({ game, chart }) {
  const [tab, setTab] = useState('hard')
  const [sel, setSel] = useState(null)
  return (
    <div className="lh-card">
      <div className="flex items-center justify-between flex-wrap gap-2 mb-3">
        <div className="lh-kicker">{game.chartName}</div>
        <div className="lh-chart-tabs">
          {Object.entries(TABS).map(([k, t]) => (
            <button key={k} onClick={() => { setTab(k); setSel(null) }} className={`lh-chart-tab ${tab === k ? 'lh-chart-tab--on' : ''}`}>{t.label}</button>
          ))}
        </div>
      </div>
      <p className="lh-note mb-2">A number means the play depends on how many cards you hold: <b className="text-white">S5</b> is “stand, but hit with 5 or more cards”.</p>
      <div className="lh-legend">
        {Object.entries(MOVES).filter(([k]) => k !== 'surrender' || game.doubleAny).map(([k, m]) => (
          <span key={k} className="lh-legend-item"><span className="lh-legend-swatch" style={{ background: m.bg, color: m.color }}>{m.code}</span>{m.label}</span>
        ))}
      </div>
      <div className="lh-chart-scroll">
        <table className="lh-chart">
          <thead>
            <tr>
              <th className="lh-chart-corner">You ↓ · Dealer →</th>
              {DEALER_KEYS.map(d => <th key={d}>{dealerLabel(d)}</th>)}
            </tr>
          </thead>
          <tbody>
            {TABS[tab].rows.map(([label, row]) => (
              <tr key={label}>
                <td className="lh-chart-rowlbl">{label}</td>
                {DEALER_KEYS.map(dealerVal => {
                  const cell = noTensMove(chart, tab, row, dealerVal)
                  const on = sel?.label === label && sel.dealerVal === dealerVal
                  return (
                    <td key={dealerVal}>
                      <button className={`lh-cell ${on ? 'lh-cell--on' : ''}`} style={{ background: MOVES[cell.move].bg, color: '#fff' }}
                        onClick={() => setSel(on ? null : { label, dealerVal, ...cell })}>
                        {cell.code}
                      </button>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {sel && <div className="lh-cell-explain lh-fade-in">{explain(sel)}</div>}
    </div>
  )
}

const RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', 'J', 'Q', 'K']
const value = (r) => (r === 'A' ? 1 : 'JQK'.includes(r) ? 10 : Number(r))

function drawQuiz(game, chart) {
  for (;;) {
    const size = any([2, 2, 3, 4, 5])
    const ranks = Array.from({ length: size }, () => any(RANKS))
    const low = ranks.reduce((s, r) => s + value(r), 0)
    const soft = ranks.includes('A') && low <= 11
    const total = soft ? low + 10 : low
    if (total < 9 || total > 20 || (!soft && total > 18)) continue
    const pair = size === 2 && value(ranks[0]) === value(ranks[1])
    const upRank = any(RANKS)
    const dealerVal = upRank === 'A' ? 11 : value(upRank)
    const row = pair ? (ranks[0] === 'A' ? 'A' : String(value(ranks[0]))) : String(total)
    const kind = pair ? 'pairs' : soft ? 'soft' : 'hard'
    const suits = ranks.map((_, i) => SUITS[i % 4])       // mixed, so no suited bonus draw
    return {
      cards: ranks.map((r, i) => r + suits[i]), up: upRank + any(SUITS), dealerVal,
      label: `${pair ? 'pair' : `${soft ? 'soft' : 'hard'} ${total}`} · ${size} cards`,
      ...noTensMove(chart, kind, row, dealerVal, size, game.doubleAny),
    }
  }
}

function Trainer({ game, chart }) {
  const [q, setQ] = useState(() => drawQuiz(game, chart))
  const [picked, setPicked] = useState(null)
  const [streak, setStreak] = useState(0)
  const right = picked === q.move
  const pick = (move) => {
    if (picked) return
    setPicked(move)
    setStreak(s => (move === q.move ? s + 1 : 0))
  }
  return (
    <div className="lh-card">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div className="lh-kicker">Trainer: count your cards</div>
        <div className="lh-streak">Streak <b className="gold-text">{streak}</b></div>
      </div>
      <div className="lh-scene-row justify-center my-4">
        <div>
          <div className="lh-scene-lbl">{q.label}</div>
          <div className="flex">{q.cards.map((c, i) => <PlayingCard key={`${c}-${i}`} cardStr={c} size="md" dealAnim style={{ marginLeft: i ? '-16px' : 0, zIndex: i }} />)}</div>
        </div>
        <span className="lh-vs">vs</span>
        <div>
          <div className="lh-scene-lbl">Dealer shows</div>
          <PlayingCard cardStr={q.up} size="md" dealAnim />
        </div>
      </div>
      <div className="lh-quiz-btns">
        {Object.entries(MOVES).filter(([k]) => k !== 'surrender' || game.doubleAny).map(([k, m]) => (
          <button key={k} onClick={() => pick(k)} style={{ '--qc': m.color }}
            disabled={q.cards.length > 2 && (k === 'split' || k === 'surrender' || (k === 'double' && !game.doubleAny))}
            className={`lh-quiz-btn ${picked && k === q.move ? 'lh-quiz-btn--right' : ''} ${picked === k && !right ? 'lh-quiz-btn--wrong' : ''} disabled:opacity-30`}>
            {m.label}
          </button>
        ))}
      </div>
      {picked && (
        <div className={`lh-quiz-result lh-fade-in ${right ? 'lh-quiz-result--right' : 'lh-quiz-result--wrong'}`}>
          <b>{right ? 'Correct.' : `Best is ${MOVES[q.move].label}.`}</b>{' '}
          {q.from && `The play turns into a hit with ${q.from} or more cards, and you hold ${q.cards.length}.`}
        </div>
      )}
      <button className="lh-btn lh-btn--gold w-full mt-3" onClick={() => { setQ(drawQuiz(game, chart)); setPicked(null) }}>
        {picked ? 'Next hand →' : 'Skip hand'}
      </button>
    </div>
  )
}

function Lesson({ id, settings }) {
  const game = GAMES[id]
  const chart = noTensChart(id, settings)
  return (
    <>
      <h2 className="lh-h2 font-display">{game.title}</h2>
      <p className="lh-lead">{game.lead} Played well, the house edge is <b className="text-white">{chart.houseEdgePct.toFixed(2)}%</b>{id === 'spanish21' && ' at your table settings'}.</p>
      <div className="lh-card">
        <div className="lh-kicker">What is different</div>
        <div className="lh-rulelist">
          {game.rules.map(([k, v, why]) => (
            <div key={k} className="lh-ruleitem">
              <div className="lh-ruleitem-head">
                <span className="lh-scene-lbl">{k}</span>
                <span className="text-white font-bold text-[13px] text-right">{v}</span>
              </div>
              <div className="lh-dim text-[12px] leading-relaxed">{why}</div>
            </div>
          ))}
        </div>
      </div>
      <div className="lh-card">
        <div className="lh-kicker">Bonus 21s</div>
        <p className="lh-p">Not after doubling. The 7-7-7 jackpot also needs an unsplit hand and a bet of at least {game.minSuper}.</p>
        <div className="lh-rulelist">
          {game.bonuses.map(([hand, pays]) => (
            <div key={hand} className="lh-ruleitem lh-ruleitem-head">
              <span className="lh-dim text-[13px]">{hand}</span>
              <span className="text-white font-bold text-[13px] text-right">{pays}</span>
            </div>
          ))}
        </div>
      </div>
      <Chart game={game} chart={chart} />
      <div className="lh-card">
        <div className="lh-kicker">When to rescue a double</div>
        <p className="lh-p">Only against a strong dealer card. Rescue your double with this total or less:</p>
        <div className="lh-rulelist">
          {DEALER_KEYS.map((d, i) => [d, chart.rescueUpTo[i]]).filter(([, t]) => t > 0).map(([d, t]) => (
            <div key={d} className="lh-ruleitem lh-ruleitem-head">
              <span className="lh-dim text-[13px]">Dealer {dealerLabel(d)}</span>
              <span className="text-white font-bold text-[13px]">{t} or less</span>
            </div>
          ))}
        </div>
      </div>
      <Trainer game={game} chart={chart} />
    </>
  )
}

export const PontoonSection = () => <Lesson id="pontoon" />
export const Spanish21Section = ({ settings }) => <Lesson id="spanish21" settings={settings} />
