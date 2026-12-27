# Blackjack Mark V — Shared Contracts

The interface boundary between departments. **Read before any task. Changing anything here
is a negotiated edit announced to all departments — never a silent drift.** Backend owns the
server side of these; Frontend/3D code against them; a new field is additive and
back-compatible unless called out.

Verified against code Nov 2026 (`backend/app.py`, `backend/game.py` `to_json`/`to_snapshot`);
Phase 1 engine fixes (E2–E6, E8) reflected.

---

## 1. WebSocket — client → server
Socket.IO, default namespace. Connect with `auth: {token}` (§3); a bad token is refused with
`connect_error` "auth". The server knows who you are from the connection: **no event carries a
username**, and any sent is ignored. Room events need you to have joined that room. After every
change each member gets their own `state_update`. `room` is the 6-char code.

| Event | Payload | Notes |
|---|---|---|
| `create_room` | `{settings?, is_public?, solo?, room_name?, bots?}` | `settings` overrides the host's saved settings; `bots` 0–3 (ignored if `solo`). |
| `join_room` | `{room, rejoin?}` | Rebuilds from the DB snapshot if not in memory. With `rejoin`, a missing room gives `room_gone` instead of `error`. |
| `sit_player` | `{room, seats:[int], main_bet, pp_bet, t3_bet}` | Locks bets; cap 3 seats/player in rooms, uncapped solo. Validated: ints, `main_bet > 0`, side bets ≥ 0, unique seats in 1..7. |
| `leave_table` | `{room}` | Give up your seats but stay in the room. Only during `betting`. |
| `leave_room` | `{room}` | Walk away at any time. Hands in play stand; seats are freed when the round ends. |
| `execute_deal` | `{room, cut?}` | `cut` 0.05–0.95 cut fraction (math-neutral rotation) when a shuffle is pending. |
| `submit_action` | `{room, action}` | `action ∈ {hit, stand, double, split}`, plus `rescue` and `surrender` at a Pontoon or Spanish 21 table and `switch`/`keep` at a Blackjack Switch table. Only the player whose turn it is. Anything not legal for the hand right now (unknown verb, split on a non-pair or at 4 hands, double on 3+ cards or unaffordable) is a silent no-op and is **not** graded as a strategy mistake. Mistakes are graded against the best *legal* play ("double" unavailable → hit, or stand on soft 18/19). |
| `buy_insurance` | `{room, seat_number, wants_insurance}` | Exactly one decision per seat **in the round**; repeats and seats not in `activeSeatNumbers` are ignored. Unaffordable insurance counts as declined. The phase closes once every active seat has decided. Your own seats only. |
| `clear_round` | `{room}` | Reset to `betting` for the next round. |
| `reload_bankroll` | `{room}` | Tops balance up to $5,000 (only raises), seated or not, between rounds. |

`execute_deal`, `submit_action`, `buy_insurance` and `clear_round` need a seat. A player sits at one
table at a time: sitting down elsewhere leaves the old one. Events are rate limited per connection.

## 2. WebSocket — server → client
| Event | Payload |
|---|---|
| `room_created` | `{room, state}` (state = §4 snapshot) |
| `room_joined` | `{room, state}` |
| `state_update` | §4 as **you** may see it (`Table.view_for` + clock fields) |
| `profile` | `{username, balance}` after a round, a reload or leaving |
| `room_gone` | `{room}`: it no longer exists |
| `error` | `{message}` |

## 3. REST
`POST /api/register`, `POST /api/login`, `POST /api/auth/google`, `POST /api/auth/exchange {code}`;
the last three return `{username, balance, token}`. Send the token as `Authorization: Bearer <token>`;
401 means sign in again. It is signed with `SECRET_KEY` and lasts 30 days.
Discord: `GET /api/auth/discord/login` → callback → `FRONTEND_URL/?login_code=…` (one use, 60 s) →
`/api/auth/exchange`. Public: `GET /api/auth/config`, `GET /api/rooms/public`.
Signed in: `GET /api/me`, `GET /api/me/stats`, `GET|PUT /api/me/settings`,
`POST /api/account/rename {new_username}` (409 while seated).

## 4. Game state snapshot (`Table.to_json()`)
The server's own full state. Clients never get this: they get `view_for(name)`, in which, until the
round ends, the dealer's second card is `"?"`, `dealerHand.total` is the upcard and the count leaves
the hidden card out; `learnerPanel` is null unless it is your turn; `roundMistakes` are yours only;
`playerStats` is `{}`. Rooms add `turnSecondsLeft` (null when nobody is on the clock) and
`awayPlayers: [name]`. Shape:
```
{
  gameState: "betting"|"insurance"|"playing"|"dealer_turn"|"game_over",
  isPublic, isSolo, shoePendingShuffle, hostName, roomName,
  botNames: [str],
  logs: [str],                       // verbose round log (Learner mode only)
  roundMistakes: [mistake],          // harvested at game_over for the review screen
  activeSeatNumbers: [int], activeSeatTurnIdx, activeHandIndex,
  seats: [{
    number, isOccupied, playerName, balance,
    bet, ppBet, t3Bet, insuranceBet,   // insuranceBet: 0 unless bought this round
    ppDisplay, t3Display,            // total return if resolved, else the stake
    sidebetResults: {pp, t3},        // null=unresolved, 0=lost, >0=total returned
    isActiveTurn, insuranceDecisionMade,
    hands: [{
      cards:[str], total, bet, isBust, isBlackjack,
      canDouble, canSplit, canHit, canStand, canSurrender, canRescue,  // UI gating — authoritative
      free, freePlays,               // house chips on the hand; plays the house pays for (Free Bet)
      doubled, surrendered, note,    // note: null or a short label, e.g. "5-card 21 pays 3:2"
      fromSplit, fromSplitAces,
      outcome: null|"win"|"loss"|"push"|"blackjack", payout  // Pontoon sets these mid-round when a 21 is paid
    }]
  }],
  players: [{name, balance, seats:[int], isReady}],
  playerStats: { <name>: {hands_won, hands_lost, hands_push, blackjacks,
                          total_earned, mistakes_count, lucky_mistakes_count,
                          mistakes_history:[mistake]} },
  learnerPanel: null | { suggestion, activeSeat, activePlayer, reasoning,
                         bustIfHit, winIfStand:{win,lose,push},  // each null when that play is not legal
                         optimalPlay:{win,lose,push},   // the suggested play
                         evPct:{<legal play>: % of bet} },
  cardCounting: { runningCount, trueCount, remainingCards },
  settings: <settings>,              // §5
  dealerHand: { cards:[str], total }
}
mistake = {player_total, dealer_upcard, user_action, recommended_action,
           is_soft, is_pair, cards:[str], hand_outcome?, username?,
           ev_loss, ev_best, ev_played,   // shares of the hand's bet
           ev_cost, peek_on_ten,          // chips; these five absent on old records
           variant?}                      // "pontoon" or "spanish21" (then no peek_on_ten)
A play is a mistake only if it loses EV against the suggested one (exact cards).
```
Card string = rank+suit, e.g. `"A♠"`, `"10♥"`. Suits: ♠♥♦♣.

**Persisted snapshot (`Table.to_snapshot()`, server-only).** `GameRoom.state` stores the §4
snapshot **plus** a private `engine` block: `{shoe:{numDecks, cards:[str], cutCardPosition,
reshuffleNeeded}, insuranceResponses:{"<seat>":bool}, readyPlayers:[str],
openingBalances:{name:int}, pendingMistakes:{"<seat>":[[mistake]...per hand]}}`. `from_snapshot(to_snapshot())`
round-trips exactly (one `Player` per name across seats, insurance bet, shoe and count).
The `engine` block holds the **future card order** — never send it to a client. Legacy
snapshots without it restore with a fresh shoe and `runningCount` 0.

## 5. Settings schema (`Table._normalize_settings`)
```
{ variant:"classic"|"pontoon"|"spanish21"|"british"|"freebet"|"switch" /* pontoon: fixed 8 decks, H17, no peek; spanish21: 6 or 8 decks, always peeks */,
  numDecks:int, dealerHitsSoft17:bool, peekOnTen:bool /* default false */,
  countVisibility:"always"|"hover"|"hidden",
  showStrategyHints:bool, showBustProb:bool, showWinProb:bool,
  dealSpeed:"slow"|"normal"|"fast", audioEnabled:bool, tableTheme:str }
```
Persisted per user (`UserSettings`); a room snapshots the host's at creation. 
**Strategy has one source:** `backend/solver.py` computes the charts; `backend/build_charts.py`
writes them to `backend/strategy_charts.json` and `frontend/src/lib/strategyCharts.js`. Never
edit those two by hand: change the solver, rerun the script, run the tests.

## 6. Variants
A variant is a subclass of `Table` that overrides its hooks (`_legal_actions`, `_after_double`, `_judge`,
`finish_playing_phase`, `_play_values`, …), chosen by `settings.variant` through `variants.make_table`
and `restore_table`. Always create tables through those two. Classic behaviour lives in `game.py` and
must not change when a variant is added. Each variant ships its own solver, generated chart, rules file
(`PONTOON.md`, `SPANISH21.md`, `BRITISH_PONTOON.md`, `FREE_BET.md`, `BLACKJACK_SWITCH.md`) and Learning Hub lesson.

At a Pontoon table the dealer has one card (never `"?"`) until everyone has played, side bets are
forced to 0, and insurance is settled when the dealer draws.

At a British Pontoon table both dealer cards are `"?"` until everyone has played, there is no insurance,
and mistake records have `dealer_upcard: null`. A doubled hand may go on hitting.

At a Free Bet table a hand's `bet` is only the player's own chips and `free` is the house's: a win pays
`2*bet + free`, a push returns `bet`, a loss nothing. `freePlays` lists which of the legal double/split
the house pays for. Mistake records add `free_hand` and `free_plays`.

At a Blackjack Switch table every seat is dealt two hands, each with the seat's `bet`, so a seat costs `2*bet`
(`STARTING_HANDS`). A seat's turn opens with `switch` or `keep` (`canSwitch` on its first hand; the clock keeps),
unless swapping would change nothing. Hands carry `choice` and `start` (which dealt hand they come from). The
learner panel's `optimalPlay` is null for that choice, and its mistake record adds `switch_hands`.
Every seat has `insuranceCost`, the price of insurance there.

## 7. Invariants (QA guards these)
- Money: bet deducted up front; win pays 2×, blackjack 2.5×, push 1×, double/split stake ×2.
  Basic-strategy sim house edge ≈ 0.5% (6-deck S17/DAS/no-peek-on-10; solver: 0.506%).
- Peek on Ace (insurance resolves, dealer BJ ends round pre-action); **no peek on 10
  by default** (doubles/splits lost to a late dealer BJ stay lost) — intentional, do not "fix".
  `peekOnTen: true` ends the round at the deal instead when a ten-up dealer has BJ.
- Split aces: one card each, auto-stand, 21 is **not** blackjack (pays 1:1).
- Blackjack only on the initial 2 cards, never after split.
- Shoe: cut card at ~75% penetration (72–78% dealt, any deck count). A round only starts
  with ≥ (seats+1)×4 cards left, else the shoe is reshuffled first (`shoePendingShuffle`
  is raised at `clear_round`). If a shoe still runs dry mid-round, only the discards are
  reshuffled (never a card on the table) and the count restarts from the cards in play.
  Hi-Lo invariant: `runningCount` + Hi-Lo sum of the cards left in the shoe = 0
  (so a fresh shoe without 10s starts at -4 per deck).

## 8. Rooms and the clock (`rooms.py`)
- The server owns the clock: 30 s per decision (a hit restarts it; insurance is one 30 s phase).
  At zero it stands, or declines insurance. Moves made by the clock are not graded as mistakes.
- A dropped connection keeps its seat for 20 s, then its hands stand and the seat is freed.
- Everything touching a table holds `room.lock`. `SEAT_LOCK` is taken before a room lock, never
  after, and only one room lock is held at a time.
- Rooms are saved about once a second by the clock thread. After a restart an interrupted round
  continues if every player's account is unchanged; otherwise it is void and bets are returned.
- Rooms live in one process's memory, so run exactly one server process.

## 9. Known gaps
- `countVisibility: "hover"` is unimplemented.
- Signing out forgets the token but cannot revoke it; it stays valid until it expires.
- Anyone seated can deal while others are still choosing their bets.
- **`dealer_turn` is never observed** by clients: the dealer plays out inside one call.
