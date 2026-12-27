# Asian Pontoon: the rules to build

The no-10s game played at Genting Highlands. Status: **proposed**, not built yet.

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
| Rescue | After doubling against an ace or picture, without busting: give up the original bet, take back the double | None |
| Split | Twice, to three hands. Aces can be resplit; one card each. 21 after a split is not a pontoon | To four hands; aces not resplit |
| Dealer pontoon | Takes busted bets plus one original bet; live doubles and splits are returned | Takes everything |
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

## House edge (`backend/pontoon_edge.py`)

- These rules: **0.496%**. Published for Malaysia: 0.49%.
- Doubling on any number of cards: 0.336%. Published: 0.34%.
- Surrender adds nothing: hitting is always at least as good, because 21 wins at once.

## Sources and confidence

- Genting itself: Wikipedia "Malaysian Pontoon" (two-card doubles, original bet only, aces
  resplit once, super bonus) and Wizard of Odds "Australian Pontoon", Malaysia row (8 decks,
  2 splits, 0.49%).
- Everything else: the official "Pontoon Plus" sheet of Resorts World Sentosa, Genting's sister
  casino (version 6, 13 February 2026). **Assumed, not confirmed, to match Genting Highlands:**
  the 5/6/7-card and 6-7-8 payouts, insurance, the below-12 rule, and rescue.
- Rescue is limited to an ace or picture (as in Australia) because that fits the published edge.
  Sentosa allows it against any card; that would be 0.48%.
- Sentosa differs: three splits, aces split once, and a dealer pontoon takes all split bets (0.55%).
- One source disputes that Malaysia limits doubling to two cards.

## What the build needs

1. Engine: a rule set per table, 48-card shoe, no hole card, instant 21s, bonuses, rescue, surrender.
2. Solver and charts: best play depends on the number of cards held, so charts need that too.
3. Table: Rescue and Surrender buttons, bonus call-outs, one dealer card until the draw.
4. Classic / Pontoon choice in the menu, and a Pontoon lesson in the Learning Hub.
5. Perfect Pairs and 21+3 odds are set for 52-card decks: recompute them or leave them off.
