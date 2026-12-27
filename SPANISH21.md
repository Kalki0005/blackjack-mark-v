# Spanish 21: rules and design

Status: **built** (`backend/spanish21.py`). Rules follow Wizard of Odds and Wikipedia ("Spanish 21").

| Rule | Ours |
|---|---|
| Shoe | 6 or 8 decks of 48 cards: no 10s; J, Q, K stay |
| Dealer | Hole card, checked under an ace or picture. Soft 17: the table's setting (default stands) |
| Blackjack | 3:2, and beats a dealer blackjack. Not after a split |
| Player's 21 | Always wins, paid at once |
| Double | Any number of cards, also after a split. No bonus afterwards. No redoubling |
| Rescue | After doubling, without busting: lose the original bet, take back the double |
| Split | To four hands, aces included. Split aces may hit and double |
| Surrender | First two cards, any dealer card, after the check: lose half |
| Insurance | 2:1 against an ace |
| Bonus 21s | Same as Pontoon (see `PONTOON.md`), also after a split, not after doubling |
| Super bonus | Suited 7-7-7 against a dealer 7, no split or double: extra 1,000 (bets 5-24) or 5,000 (25+) |

Left out: redoubling, the $50 "envy" bonus for other players, Perfect Pairs and 21+3.

## House edge (before the super bonus)

| Rules | Computed | Published (Wikipedia) |
|---|---|---|
| 6 decks, stands on soft 17 | 0.365% | 0.37% |
| 6 decks, hits soft 17 | 0.778% | 0.78% |
| 8 decks, stands on soft 17 | 0.385% | 0.38% |
| 8 decks, hits soft 17 | 0.799% | 0.80% |

The published figures average in a super bonus; Wizard of Odds, without it, gives 0.40% and 0.76%.

Simulated on the real engine at $100, super bonus included, 1.05 million rounds each (6 decks): 0.36% standing on
soft 17 and 0.75% hitting it (standard error about 0.12 points).

## How it is built

`no_tens.py` holds what this game shares with Pontoon (instant 21s, bonuses, rescue, surrender,
grading); `no_tens_solver.py` computes both games; `variants.py` picks the table class.
