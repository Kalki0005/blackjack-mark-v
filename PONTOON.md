# Asian Pontoon: rules and design

The no-10s game played at Genting Highlands. Status: **built** (`backend/pontoon.py`); the owner
confirmed on 27 December 2026 that these rules match what they played.

## Rules

| | Pontoon | Our classic table |
|---|---|---|
| Shoe | 8 decks of 48 cards: no 10s; J, Q, K stay | 6 decks of 52 |
| Dealer's second card | Dealt after everyone has played (no hole card) | Dealt face down |
| Dealer on soft 17 | Hits | Stands (setting) |
| Pontoon (ace + picture) | 3:2, paid at once, even if the dealer could also have one | 3:2, ties a dealer blackjack |
| Player's 21 | Always wins, paid at once | Can tie or lose |
| Other ties | Push | Push |
| Double | First two cards, also after a split. Aces already in the hand count as 1; an ace drawn may be 11. Pays 1:1, no bonus | First two cards |
| Rescue | After doubling, without busting: give up the original bet, take back the double | None |
| Split | Twice, to three hands. Aces can be resplit; one card each. 21 after a split is not a pontoon | To four hands; aces not resplit |
| Dealer pontoon | Takes busted bets, plus the original bet of each hand still in play; doubles are returned | Takes everything |
| Surrender | First two cards, against an ace or picture: lose half, or all if the dealer makes pontoon | None |
| Insurance | 2:1 against an ace | 2:1 |
| Minimum | Below 12 you must draw (or double or split) | None |

Bonus 21s (not after doubling):

| Hand | Pays |
|---|---|
| 5 cards; or mixed 6-7-8 or 7-7-7 | 3:2 |
| 6 cards; or suited 6-7-8 or 7-7-7 | 2:1 |
| 7 or more cards; or 6-7-8 or 7-7-7 in spades | 3:1 |
| Super bonus: suited 7-7-7 against a dealer 7, no split or double | Extra 1,000 (bets 10-99) or 5,000 (100+) |

## House edge (`backend/no_tens_solver.py`)

- These rules: **0.507%** before the super bonus. Published for Malaysia: 0.49%.
- Simulation of the real engine, 8 million rounds at $100, super bonus included: 0.491% (standard
  error about 0.04 points).
- Surrender adds nothing: hitting is always at least as good, because 21 wins at once.

Two rules changed from the first draft, after testing both readings against six published edges:

- **Dealer pontoon.** The draft said "one original bet" in total. Wizard of Odds describes Genting's
  rule as one original bet from *each* live hand, which only matters after a split.
- **Rescue** is allowed against any dealer card, as on the Sentosa sheet. That gives 0.50% for
  Malaysia and 0.34% for doubling on any number of cards (published: 0.49% and 0.34%); limiting it
  to an ace or picture gives 0.52% and 0.36%. It is only ever right against 8 or higher.

## Sources and confidence

- Genting itself: Wikipedia "Malaysian Pontoon" (two-card doubles, original bet only, aces
  resplit once, super bonus) and Wizard of Odds "Australian Pontoon", Malaysia row (8 decks,
  2 splits, 0.49%).
- Everything else: the official "Pontoon Plus" sheet of Resorts World Sentosa, Genting's sister
  casino (version 6, 13 February 2026). **Assumed, not confirmed, to match Genting Highlands:**
  the 5/6/7-card and 6-7-8 payouts, insurance, the below-12 rule, and rescue.
- Sentosa differs: three splits, aces split once, and a dealer pontoon takes all split bets (0.55%).
- One source disputes that Malaysia limits doubling to two cards.

## How it is built

- `pontoon.py`: `PontoonTable`, a `Table` with the differences above. `make_table` in `variants.py` picks the game
  from `settings.variant`. The deck count and dealer rules are fixed.
- `no_tens_solver.py`: exact EVs, including the number of cards held and suited 6-7-8 / 7-7-7 draws.
  Hints use the exact cards. Following the chart is not graded as a mistake unless it costs 2% or more.
- `build_charts.py` writes the chart to `no_tens_charts.json` and `strategyCharts.js`. A number (S5) means
  "stand, but hit with that many cards or more".
- A player who runs out of time stands, or draws first while below 12.
- Hi-Lo starts at -32: the missing 10s are 32 high cards.
- Perfect Pairs and 21+3 are off: their odds are set for 52-card decks.
