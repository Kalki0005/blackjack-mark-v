// The games on offer. `id` is the table's settings.variant.
export const VARIANTS = [
  { id: 'classic', name: 'Blackjack', icon: '♠', blurb: 'The classic game, with the rules you set below.' },
  {
    id: 'pontoon', name: 'Pontoon', icon: '♦', noTens: true,
    tagline: 'Genting rules: no 10s, and every 21 wins',
    blurb: 'Genting rules: no 10s, every 21 wins, bonus 21s. No side bets.',
  },
  {
    id: 'spanish21', name: 'Spanish 21', icon: '♣', noTens: true,
    tagline: 'No 10s, double any time, bonus 21s',
    blurb: 'No 10s, every 21 wins, double on any number of cards. No side bets.',
  },
]

export const variantInfo = (id) => VARIANTS.find(v => v.id === id) || VARIANTS[0]
