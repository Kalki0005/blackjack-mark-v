# Free Bet Blackjack: rules and design

Status: **built** (`backend/free_bet.py`). Rules follow Wizard of Odds ("Free Bet Blackjack").

| Rule | Ours |
|---|---|
| Shoe | 6 or 8 full decks |
| Dealer | Hole card, checked under an ace or ten. Soft 17: the table's setting (casinos usually hit) |
| Blackjack | 3:2, not after a split |
| Free double | Hard 9, 10 or 11 on two cards, also after a split |
| Free split | Every pair except tens, to four hands |
| Paid plays | Any other two-card double, and splitting tens |
| Free chips | A win pays them in real chips. A loss or a push pays nothing for them |
| Dealer 22 | Pushes every hand still in play |
| Split aces | One card each; another ace may be split again |
| Insurance | 2:1 against an ace |
| Surrender | None |

Perfect Pairs and 21+3 work as at the classic table. Left out: the Push 22 and Pot of Gold side bets.

**Our own readings, where the source says nothing:** the dealer checks for blackjack; a player blackjack still
beats a dealer 22; split aces get one card; doubles on a free hand outside 9-11 cost the player's own chips.
The figures below support the first three.

## House edge (`backend/free_bet_solver.py`)

| | Computed | Published |
|---|---|---|
| 6 decks, hits soft 17 | 1.014% | 1.04% |
| Dealer stands on soft 17 | -0.312 | -0.31 |
| No resplitting aces | +0.078 | +0.08 |
| No doubling after a split | +0.705 | +0.70 |
| 8 decks | -0.005 | -0.01 |
| 2 decks | +0.033 | +0.06 |
| 1 deck | +0.056 | +0.14 |

The one- and two-deck figures differ most from the published ones; only 6 and 8 decks are offered.

Playing 1.5 million rounds on the real engine gave 1.09% (hits soft 17) and 0.75% (stands), each ±0.09,
against 1.01% and 0.70% computed.

## How it is built

- `hand.bet` is the player's own chips and `hand.free` the house's. A win pays `2*bet + free`.
- The best play depends on whose bet is on the hand, so there are two charts.
- The published strategy is only available as images, so the charts were not compared cell by cell.
