# Blackjack Switch: rules and design

Status: **built** (`backend/blackjack_switch.py`). Rules follow Wizard of Odds ("Blackjack Switch", Las Vegas rules).

| Rule | Ours |
|---|---|
| Shoe | 6 or 8 full decks |
| Hands | Two per seat, with equal bets |
| Switch | Swap the second cards of the two hands, once, before playing either |
| Dealer | Hole card, checked under an ace or ten. Soft 17: the table's setting (Las Vegas hits) |
| Dealer blackjack | Takes both bets before the switch; a dealt blackjack pushes |
| Blackjack | Pays 1:1, and still wins against a dealer 22 |
| 21 made by switching | An ordinary 21 |
| Dealer 22 | Pushes every other hand still in play |
| Double | Any first two cards, also after a split |
| Split | Up to four hands from each dealt hand |
| Split aces | One card each, no second split |
| Insurance | 2:1 against an ace, half of both bets together |
| Surrender | None |

**Our own readings, where the source says nothing:** split aces, insurance, and "up to four hands" counted for
each dealt hand. The published value of a pair of aces fits one card and no second split (allowing one would add
0.1 of a bet). The table skips the question when swapping would give the same two hands.

Left out: side bets, including Super Match. Perfect Pairs and 21+3 are for a single hand.

## House edge (`backend/switch_solver.py`), as a share of all starting bets

| | Computed | Engine, 1.5 million rounds | Published |
|---|---|---|---|
| 6 decks, hits soft 17 | 0.541% | 0.59% | 0.58% |
| 6 decks, stands on soft 17 | 0.143% | 0.16% | about 0.28% |
| 8 decks, hits soft 17 | 0.585% | | about 0.60% |

The published gain from standing on soft 17 is 0.30 points; ours is 0.40, and the simulation agrees with ours. We
have no explanation for the difference. The 160 published hand values we compared (16 hands against every dealer
card) agree within 0.002 of a bet, except a pair of aces, which is up to 0.006 lower here.

## Switching

- Never switching would cost over 9% of all bets.
- The lesson's points table costs 0.12% against perfect switching (6 decks, hits soft 17). It is our own: the
  average value of each hand in tenths of a bet, against a dealer 2-6, 7-8 and 9-A.
- A wrong switch is reviewed only when it costs 2% of a bet or more.

The published chart for playing the hands is an image, so ours was not compared with it cell by cell.
