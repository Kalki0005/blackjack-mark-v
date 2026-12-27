# British Pontoon: rules and design

Status: **built** (`backend/british_pontoon.py`). This is the online-casino game, not the home card game.
Main source: Arnold Snyder, "How to Play Pontoon" (lasvegasadvisor.com).

| Rule | Ours |
|---|---|
| Shoe | 8 full decks |
| Dealer | Both cards hidden. Checks for a pontoon first and shows it. Hits soft 17, stops at five cards |
| Pontoon | Ace + ten-value card, 2:1, also after a split. Loses to a dealer pontoon |
| Five-card trick | Five cards, not bust: 2:1 on the whole bet. Loses to a dealer's five cards |
| Dealer's five cards | Beat everything except a pontoon |
| Ties | Dealer wins |
| Stick (stand) | On 15 or more |
| Buy (double) | Once per hand, with 2, 3 or 4 cards, also after a split. The player may twist (hit) again |
| Split | Any two cards of the same value, to three hands |

No insurance, surrender or side bets.

**Our own readings, where the source says nothing:** split aces play on normally; unlike ten-value cards may
be split; a player pontoon beats a dealer's five cards.

## House edge (`backend/british_solver.py`)

- Computed: **0.422%**. A separate simulation written without the solver's or the engine's code
  (8 million hands): 0.47% (standard error 0.05). Simulation of the real engine: 0.34% over 3 million hands
  (standard error about 0.08).
- The computed chart matches Snyder's table for every total and number of cards.
- **Open point:** Snyder gives 0.17% for this game, and we could not reproduce that. His cost for losing the
  2:1 pontoon after a split (0.17% to 0.62%, 0.45 points) is close to ours (0.41). No single rule change we
  tried gives 0.17%: standing on soft 17 gives -0.04%, for example.

## How it is built

- Nothing about the dealer is known, so the best play depends only on the player's own cards.
- The dealer's cards are sent as `"?"`, are left out of the count, and are never named in hints or reviews.
- Action names in the code stay `hit`, `stand`, `double`; the screens call them twist, stick and buy.
