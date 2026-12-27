// The games on offer. `id` is the table's settings.variant. `fixedRules` means the
// deck and dealer rules cannot be changed; `words` renames the plays; `decks` limits
// the shoe, `alwaysPeeks` hides the peek setting, `h17Cost` is what soft 17 adds.
export const VARIANTS = [
  { id: 'classic', name: 'Blackjack', icon: '♠', sideBets: true, blurb: 'The classic game, with the rules you set below.' },
  {
    id: 'pontoon', name: 'Pontoon', icon: '♦', noTens: true,
    fixedRules: 'Pontoon always uses 8 decks without 10s, and the dealer hits soft 17.',
    tagline: 'Genting rules: no 10s, and every 21 wins',
    blurb: 'Genting rules: no 10s, every 21 wins, bonus 21s. No side bets.',
  },
  {
    id: 'spanish21', name: 'Spanish 21', icon: '♣', noTens: true, decks: [6, 8], alwaysPeeks: true, h17Cost: '0.4',
    tagline: 'No 10s, double any time, bonus 21s',
    blurb: 'No 10s, every 21 wins, double on any number of cards. No side bets.',
  },
  {
    id: 'british', name: 'British Pontoon', icon: '♥',
    fixedRules: 'British Pontoon always uses 8 decks, and the dealer hits soft 17.',
    tagline: 'Twist, stick or buy, with both dealer cards hidden',
    blurb: 'Dealer cards hidden, five-card tricks pay 2:1, the dealer wins ties. No side bets.',
    words: { hit: 'Twist', stand: 'Stick', double: 'Buy' },
  },
  {
    id: 'freebet', name: 'Free Bet Blackjack', icon: '★', sideBets: true, decks: [6, 8], alwaysPeeks: true, h17Cost: '0.3',
    tagline: 'The house pays for your doubles and splits',
    blurb: 'Free doubles on 9, 10 and 11 and free splits, but a dealer 22 is only a push.',
  },
]

export const variantInfo = (id) => VARIANTS.find(v => v.id === id) || VARIANTS[0]

const PLAIN = { hit: 'Hit', stand: 'Stand', double: 'Double', split: 'Split', rescue: 'Rescue', surrender: 'Surrender' }

/** What a play is called in this game: playName('british', 'HIT') is 'Twist'. */
export const playName = (id, play = '') => variantInfo(id).words?.[play.toLowerCase()] || PLAIN[play.toLowerCase()] || play
