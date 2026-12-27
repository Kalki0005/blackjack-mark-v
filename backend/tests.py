"""
Blackjack Mark V — automated test suite  (QA / Phase 0 regression net)
======================================================================

Runs against the CURRENT engine API (game.py: Table.add_player / deal_initial /
execute_action / buy_insurance / reset_round / to_json / from_snapshot;
Hand / Shoe / Card / Player / Seat).

HOW TO RUN (one documented command, from the repo root):

    "C:\\Users\\Sai Shetty\\OneDrive\\Desktop\\Blackjack\\Mark V\\venv\\Scripts\\python.exe" backend\\tests.py

or, equivalently, from inside backend/ with the same interpreter:

    <venv-python> -m unittest tests -v

Import convention: the whole backend uses FLAT imports (`from game import ...`,
`from db import db`). This file matches that — the `sys.path` insert below puts
backend/ on the path so the suite runs from any working directory. (The old
`from backend.X import *` style conflicted with models.py's `from db import db`
and is gone.)

The engine's game logic and money math are VERIFIED CORRECT and are NOT modified
by QA. If a test here fails, it means a real regression — see QA_FINDINGS.md.
"""

import json
import os
import sys
import unittest
from unittest.mock import patch

# --- Put backend/ on the path so flat imports resolve from any cwd. ----------
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from game import Table, Card, Hand, Shoe, Player, Seat, hi_lo
from variants import make_table, restore_table
from solver import Rules, chart_cell, evaluate, house_edge
from strategy import CHARTS, basic_strategy, recommend, rules_from_settings
from sidebets import check_perfect_pairs, check_21_plus_3


# =====================================================================
# Test helpers — deterministic dealing via a stacked shoe.
# =====================================================================

def make_hand(*cards, bet=0):
    """Build a Hand from (rank, suit) tuples."""
    h = Hand(bet=bet)
    for rank, suit in cards:
        h.add(Card(rank, suit))
    return h


def _stack(table, seq):
    """Replace the table's shoe with an exact, ordered deck (front dealt first).

    cut_card_position is pushed far negative so the engine never auto-reshuffles
    mid-scenario (which would rebuild a random shoe and ruin determinism). A
    random filler shoe follows the stacked cards so the pre-deal "enough cards
    left?" check never forces a reshuffle; draws past `seq` are random, as
    before.
    """
    filler = Shoe(6).cards
    table.shoe.cards = [Card(r, s) for (r, s) in seq] + filler
    table.shoe.cut_card_position = -10 ** 9
    table.shoe.reshuffle_needed = False


def seat_and_deal(player_cards, dealer_cards, rest=None, bet=100,
                  pp=0, t3=0, settings=None, balance=100000, name="P"):
    """Seat one player on seat 1 and deal a controlled round.

    deal_initial deals in the order p0, d0, p1, d1, so the player ends up with
    `player_cards` and the dealer with `dealer_cards`; `rest` feeds later draws.
    Returns (table, seat_1).
    """
    t = Table(settings=settings)
    t.add_player(name, [1], bet, pp, t3, current_balance=balance)
    seq = [player_cards[0], dealer_cards[0], player_cards[1], dealer_cards[1]]
    seq += (rest or [])
    _stack(t, seq)
    t.deal_initial()
    return t, t.seats[0]


# =====================================================================
# 1. Hand totals, soft-ace demotion, blackjack detection
# =====================================================================

def _is_soft_total(hand):
    """True when an ace is counting as 11."""
    return sum(1 if c.rank == 'A' else c.value() for c in hand.cards) != hand.total()


class TestHandTotals(unittest.TestCase):

    def test_simple_hard_total(self):
        self.assertEqual(make_hand(('8', '♠'), ('9', '♥')).total(), 17)

    def test_face_cards_are_ten(self):
        self.assertEqual(make_hand(('J', '♠'), ('Q', '♥')).total(), 20)

    def test_soft_seventeen(self):
        self.assertEqual(make_hand(('A', '♠'), ('6', '♥')).total(), 17)

    def test_ace_demotes_to_one_when_needed(self):
        # A + K + 5  ->  ace must count as 1  ->  16
        self.assertEqual(make_hand(('A', '♠'), ('K', '♥'), ('5', '♦')).total(), 16)

    def test_two_aces(self):
        self.assertEqual(make_hand(('A', '♠'), ('A', '♥')).total(), 12)

    def test_two_aces_plus_nine(self):
        self.assertEqual(make_hand(('A', '♠'), ('A', '♥'), ('9', '♦')).total(), 21)

    def test_many_aces_demote(self):
        # 4 aces -> 11 + 1 + 1 + 1 = 14
        self.assertEqual(make_hand(('A', '♠'), ('A', '♥'),
                                   ('A', '♦'), ('A', '♣')).total(), 14)

    def test_bust(self):
        h = make_hand(('K', '♠'), ('J', '♥'), ('5', '♦'))
        self.assertEqual(h.total(), 25)
        self.assertTrue(h.is_bust())

    def test_soft_flag(self):
        self.assertTrue(_is_soft_total(make_hand(('A', '♠'), ('6', '♥'))))
        self.assertFalse(_is_soft_total(make_hand(('9', '♠'), ('6', '♥'))))
        # ace forced to 1 is no longer soft
        self.assertFalse(_is_soft_total(make_hand(('A', '♠'), ('K', '♥'), ('5', '♦'))))


class TestBlackjackDetection(unittest.TestCase):

    def test_natural_blackjack(self):
        self.assertTrue(make_hand(('A', '♠'), ('K', '♥')).is_blackjack())

    def test_three_card_21_is_not_blackjack(self):
        h = make_hand(('7', '♠'), ('7', '♥'), ('7', '♦'))
        self.assertEqual(h.total(), 21)
        self.assertFalse(h.is_blackjack())

    def test_blackjack_not_on_split_hand(self):
        # A hand built from a split can never be a "blackjack" even at 21.
        h = make_hand(('A', '♠'), ('K', '♥'))
        h.from_split = True
        self.assertFalse(h.is_blackjack())

    def test_can_split_same_rank(self):
        self.assertTrue(make_hand(('8', '♠'), ('8', '♥')).can_split())

    def test_can_split_ten_values(self):
        self.assertTrue(make_hand(('K', '♠'), ('J', '♥')).can_split())

    def test_cannot_split_different_values(self):
        self.assertFalse(make_hand(('8', '♠'), ('9', '♥')).can_split())

    def test_ace_split_cannot_resplit(self):
        h = make_hand(('A', '♠'), ('A', '♥'))
        h.from_split_aces = True
        self.assertFalse(h.can_split())


# =====================================================================
# 2. Split mechanics (regular + aces), resplit limit
# =====================================================================

class TestSplit(unittest.TestCase):

    def test_split_aces_one_card_each_and_auto_stand(self):
        # A,A vs dealer 9/8 (17). Split aces: one card each, auto-stand.
        t, seat = seat_and_deal(
            player_cards=[('A', '♠'), ('A', '♥')],
            dealer_cards=[('9', '♣'), ('8', '♦')],
            rest=[('10', '♣'), ('6', '♦')],   # hand0 -> A+10=21, hand1 -> A+6=17
            bet=100, balance=10000,
        )
        t.execute_action("P", "split")

        self.assertEqual(t.game_state, "game_over")
        self.assertEqual(len(seat.hands), 2)
        h0, h1 = seat.hands
        # one card each -> each hand has exactly 2 cards
        self.assertEqual(len(h0.cards), 2)
        self.assertEqual(len(h1.cards), 2)
        self.assertTrue(h0.from_split_aces and h1.from_split_aces)

    def test_split_ace_21_is_not_blackjack_pays_1_to_1(self):
        t, seat = seat_and_deal(
            player_cards=[('A', '♠'), ('A', '♥')],
            dealer_cards=[('9', '♣'), ('8', '♦')],   # dealer 17
            rest=[('10', '♣'), ('6', '♦')],           # hand0 = A+10 = 21
            bet=100, balance=10000,
        )
        t.execute_action("P", "split")
        h0 = seat.hands[0]
        self.assertEqual(h0.total(), 21)
        self.assertFalse(h0.is_blackjack())          # 21 after split != blackjack
        self.assertEqual(h0.outcome, "win")          # beats 17
        self.assertEqual(h0.payout, 200)             # 1:1 -> 2x stake (NOT 2.5x)

    def test_split_ace_cannot_hit(self):
        t, seat = seat_and_deal(
            player_cards=[('A', '♠'), ('A', '♥')],
            dealer_cards=[('9', '♣'), ('8', '♦')],
            rest=[('5', '♣'), ('6', '♦')],
            bet=100, balance=10000,
        )
        t.execute_action("P", "split")
        for h in t.to_json()["seats"][0]["hands"]:
            self.assertFalse(h["canHit"])            # split aces: no more cards

    def test_regular_split_resolves_both_hands(self):
        # 8,8 vs dealer 20. Each 8 draws one card; we then stand both.
        t, seat = seat_and_deal(
            player_cards=[('8', '♠'), ('8', '♥')],
            dealer_cards=[('K', '♣'), ('10', '♦')],  # dealer 20
            rest=[('10', '♣'), ('10', '♥')],          # hand0=18, hand1=18
            bet=100, balance=10000,
        )
        t.execute_action("P", "split")
        self.assertEqual(len(seat.hands), 2)
        # both are 8+10 = 18, playable, stand them
        t.execute_action("P", "stand")
        t.execute_action("P", "stand")
        self.assertEqual(t.game_state, "game_over")
        for h in seat.hands:
            self.assertEqual(h.outcome, "loss")       # 18 loses to 20

    def test_resplit_capped_at_four_hands(self):
        t, seat = seat_and_deal(
            player_cards=[('8', '♠'), ('8', '♥')],
            dealer_cards=[('10', '♣'), ('7', '♦')],   # dealer 17
            rest=[('8', '♦')] * 10,                    # endless 8s to split
            bet=100, balance=100000,
        )
        t.execute_action("P", "split")   # 2 hands
        t.execute_action("P", "split")   # 3 hands
        t.execute_action("P", "split")   # 4 hands
        self.assertEqual(len(seat.hands), 4)
        t.execute_action("P", "split")   # rejected — max 4 hands
        self.assertEqual(len(seat.hands), 4)
        for h in seat.hands:
            self.assertEqual(len(h.cards), 2)          # one card each on split


# =====================================================================
# 3. Resolution paths + double stake/payout math
# =====================================================================

class TestResolution(unittest.TestCase):

    def test_win_pays_2x(self):
        t, seat = seat_and_deal(
            player_cards=[('10', '♠'), ('10', '♥')],   # 20
            dealer_cards=[('10', '♣'), ('8', '♦')],    # 18
            bet=100, balance=10000,
        )
        t.execute_action("P", "stand")
        h = seat.hands[0]
        self.assertEqual(h.outcome, "win")
        self.assertEqual(h.payout, 200)
        self.assertEqual(seat.player.balance, 10000 - 100 + 200)

    def test_blackjack_pays_2_5x(self):
        t, seat = seat_and_deal(
            player_cards=[('A', '♠'), ('K', '♥')],     # natural BJ
            dealer_cards=[('9', '♣'), ('8', '♦')],     # dealer 17, no BJ
            bet=100, balance=10000,
        )
        h = seat.hands[0]
        self.assertEqual(t.game_state, "game_over")
        self.assertEqual(h.outcome, "blackjack")
        self.assertEqual(h.payout, 250)                # int(100 * 2.5)
        self.assertEqual(seat.player.balance, 10000 - 100 + 250)

    def test_push_returns_stake(self):
        t, seat = seat_and_deal(
            player_cards=[('10', '♠'), ('10', '♥')],   # 20
            dealer_cards=[('10', '♣'), ('10', '♦')],   # 20
            bet=100, balance=10000,
        )
        t.execute_action("P", "stand")
        h = seat.hands[0]
        self.assertEqual(h.outcome, "push")
        self.assertEqual(h.payout, 100)
        self.assertEqual(seat.player.balance, 10000)

    def test_loss_pays_nothing(self):
        t, seat = seat_and_deal(
            player_cards=[('10', '♠'), ('8', '♥')],    # 18
            dealer_cards=[('10', '♣'), ('10', '♦')],   # 20
            bet=100, balance=10000,
        )
        t.execute_action("P", "stand")
        h = seat.hands[0]
        self.assertEqual(h.outcome, "loss")
        self.assertEqual(h.payout, 0)
        self.assertEqual(seat.player.balance, 10000 - 100)

    def test_bust_loses(self):
        t, seat = seat_and_deal(
            player_cards=[('10', '♠'), ('6', '♥')],    # 16
            dealer_cards=[('9', '♣'), ('7', '♦')],     # 16 (won't matter)
            rest=[('10', '♦')],                         # hit -> 26 bust
            bet=100, balance=10000,
        )
        t.execute_action("P", "hit")
        h = seat.hands[0]
        self.assertTrue(h.is_bust())
        self.assertEqual(h.outcome, "loss")
        self.assertEqual(seat.player.balance, 10000 - 100)

    def test_double_win_doubles_stake_and_payout(self):
        t, seat = seat_and_deal(
            player_cards=[('6', '♠'), ('5', '♥')],     # 11
            dealer_cards=[('6', '♣'), ('10', '♦')],    # 16, will draw
            rest=[('9', '♠'), ('10', '♥')],            # double -> 20 ; dealer 26 bust
            bet=100, balance=10000,
        )
        t.execute_action("P", "double")
        h = seat.hands[0]
        self.assertEqual(h.bet, 200)                   # stake doubled
        self.assertEqual(h.outcome, "win")
        self.assertEqual(h.payout, 400)                # 2x the doubled stake
        self.assertEqual(seat.player.balance, 10000 - 100 - 100 + 400)

    def test_double_loss_loses_doubled_stake(self):
        t, seat = seat_and_deal(
            player_cards=[('6', '♠'), ('5', '♥')],     # 11
            dealer_cards=[('10', '♣'), ('9', '♦')],    # 19
            rest=[('2', '♠')],                          # double -> 13
            bet=100, balance=10000,
        )
        t.execute_action("P", "double")
        h = seat.hands[0]
        self.assertEqual(h.bet, 200)
        self.assertEqual(h.outcome, "loss")
        self.assertEqual(seat.player.balance, 10000 - 200)


# =====================================================================
# 4. Insurance — peek on Ace, and no-peek on 10
# =====================================================================

class TestInsurance(unittest.TestCase):

    def test_ace_upcard_opens_insurance(self):
        t, seat = seat_and_deal(
            player_cards=[('10', '♠'), ('7', '♥')],
            dealer_cards=[('A', '♣'), ('5', '♦')],     # Ace up, no BJ
            bet=100, balance=10000,
        )
        self.assertEqual(t.game_state, "insurance")

    def test_insurance_wins_on_dealer_blackjack(self):
        # Ace up + 10 hole = dealer BJ. Insurance pays 2:1 (returns 3x stake).
        t, seat = seat_and_deal(
            player_cards=[('10', '♠'), ('7', '♥')],    # 17, not BJ
            dealer_cards=[('A', '♣'), ('10', '♦')],    # dealer BJ
            bet=100, balance=10000,
        )
        self.assertEqual(t.game_state, "insurance")
        t.buy_insurance(1, True)                        # stake = 100 // 2 = 50
        self.assertEqual(t.game_state, "game_over")
        h = seat.hands[0]
        self.assertEqual(h.outcome, "loss")             # main bet lost to dealer BJ
        # -100 main -50 insurance +150 insurance payout = net 0
        self.assertEqual(seat.player.balance, 10000)

    def test_insurance_lost_when_no_dealer_blackjack(self):
        t, seat = seat_and_deal(
            player_cards=[('10', '♠'), ('9', '♥')],     # 19
            dealer_cards=[('A', '♣'), ('6', '♦')],      # Ace up, soft 17, NO BJ
            bet=100, balance=10000,
        )
        t.buy_insurance(1, True)                         # -50, insurance lost
        self.assertEqual(t.game_state, "playing")
        # insurance already resolved as lost: main (-100) + insurance (-50) gone
        self.assertEqual(seat.player.balance, 10000 - 100 - 50)
        t.execute_action("P", "stand")                   # stand 19; dealer stands soft 17
        h = seat.hands[0]
        self.assertEqual(h.outcome, "win")               # 19 beats 17
        # -100 main -50 insurance (lost) +200 win = +50
        self.assertEqual(seat.player.balance, 10050)

    def test_declining_insurance_costs_nothing(self):
        t, seat = seat_and_deal(
            player_cards=[('10', '♠'), ('7', '♥')],
            dealer_cards=[('A', '♣'), ('10', '♦')],      # dealer BJ
            bet=100, balance=10000,
        )
        t.buy_insurance(1, False)
        self.assertEqual(t.game_state, "game_over")
        self.assertEqual(seat.player.balance, 10000 - 100)  # only main bet lost

    def test_no_peek_on_ten_doubled_hand_stays_lost(self):
        # Dealer shows 10 (NOT Ace) with an Ace in the hole = blackjack, but the
        # table intentionally does NOT peek on a 10. The player doubles, then
        # loses the full doubled stake to the late dealer blackjack.
        t, seat = seat_and_deal(
            player_cards=[('6', '♠'), ('5', '♥')],       # 11
            dealer_cards=[('10', '♣'), ('A', '♦')],      # dealer BJ, 10 up
            rest=[('9', '♠')],                             # double -> 20
            bet=100, balance=10000,
        )
        self.assertEqual(t.game_state, "playing")        # no insurance on a 10
        t.execute_action("P", "double")
        h = seat.hands[0]
        self.assertEqual(h.bet, 200)
        self.assertEqual(h.outcome, "loss")              # 20 loses to dealer BJ
        self.assertEqual(seat.player.balance, 10000 - 200)  # full doubled stake lost


# =====================================================================
# 5. Side bets — Perfect Pairs + 21+3 (resolved by the engine at deal)
# =====================================================================

class TestSideBets(unittest.TestCase):

    def _deal_sidebet(self, p0, p1, up, hole, pp=0, t3=0, bet=100, balance=10000):
        return seat_and_deal(
            player_cards=[p0, p1],
            dealer_cards=[up, hole],
            pp=pp, t3=t3, bet=bet, balance=balance,
        )

    # ---- Perfect Pairs: perfect 25x / colored 12x / mixed 6x ----

    def test_perfect_pair(self):
        _, seat = self._deal_sidebet(('8', '♠'), ('8', '♠'),
                                     ('9', '♣'), ('5', '♦'), pp=10)
        self.assertEqual(seat.sidebet_results["pp"], 10 * 25 + 10)   # 260

    def test_colored_pair(self):
        _, seat = self._deal_sidebet(('8', '♠'), ('8', '♣'),
                                     ('9', '♣'), ('5', '♦'), pp=10)
        self.assertEqual(seat.sidebet_results["pp"], 10 * 12 + 10)   # 130

    def test_mixed_pair(self):
        _, seat = self._deal_sidebet(('8', '♠'), ('8', '♥'),
                                     ('9', '♣'), ('5', '♦'), pp=10)
        self.assertEqual(seat.sidebet_results["pp"], 10 * 6 + 10)    # 70

    def test_no_pair_loses_pp(self):
        _, seat = self._deal_sidebet(('8', '♠'), ('9', '♥'),
                                     ('2', '♣'), ('5', '♦'), pp=10)
        self.assertEqual(seat.sidebet_results["pp"], 0)

    def test_pp_capped_at_main_bet(self):
        # pp requested 100 but main bet is 50 -> capped to 50.
        _, seat = self._deal_sidebet(('8', '♠'), ('8', '♠'),
                                     ('9', '♣'), ('5', '♦'),
                                     pp=100, bet=50)
        self.assertEqual(seat.perfect_pairs_amount, 50)
        self.assertEqual(seat.sidebet_results["pp"], 50 * 25 + 50)   # 1300

    # ---- 21+3: suited trips 100x / straight flush 40x / trips 30x /
    #            straight 10x / flush 5x ----

    def test_suited_trips(self):
        _, seat = self._deal_sidebet(('7', '♠'), ('7', '♠'),
                                     ('7', '♠'), ('5', '♦'), t3=10)
        self.assertEqual(seat.sidebet_results["t3"], 10 * 100 + 10)  # 1010

    def test_straight_flush(self):
        _, seat = self._deal_sidebet(('7', '♠'), ('8', '♠'),
                                     ('9', '♠'), ('2', '♦'), t3=10)
        self.assertEqual(seat.sidebet_results["t3"], 10 * 40 + 10)   # 410

    def test_three_of_a_kind(self):
        _, seat = self._deal_sidebet(('7', '♠'), ('7', '♥'),
                                     ('7', '♦'), ('2', '♣'), t3=10)
        self.assertEqual(seat.sidebet_results["t3"], 10 * 30 + 10)   # 310

    def test_straight(self):
        _, seat = self._deal_sidebet(('7', '♠'), ('8', '♥'),
                                     ('9', '♦'), ('2', '♣'), t3=10)
        self.assertEqual(seat.sidebet_results["t3"], 10 * 10 + 10)   # 110

    def test_flush(self):
        _, seat = self._deal_sidebet(('2', '♠'), ('7', '♠'),
                                     ('K', '♠'), ('5', '♦'), t3=10)
        self.assertEqual(seat.sidebet_results["t3"], 10 * 5 + 10)    # 60

    def test_no_21_plus_3(self):
        _, seat = self._deal_sidebet(('2', '♠'), ('7', '♥'),
                                     ('K', '♦'), ('5', '♣'), t3=10)
        self.assertEqual(seat.sidebet_results["t3"], 0)


class TestSideBetDetectors(unittest.TestCase):
    """Pure detector functions (sidebets.py)."""

    def test_perfect_pairs_detector(self):
        self.assertEqual(check_perfect_pairs(make_hand(('8', '♠'), ('8', '♠'))), 'perfect')
        self.assertEqual(check_perfect_pairs(make_hand(('8', '♠'), ('8', '♣'))), 'colored')
        self.assertEqual(check_perfect_pairs(make_hand(('8', '♠'), ('8', '♥'))), 'mixed')
        self.assertIsNone(check_perfect_pairs(make_hand(('8', '♠'), ('9', '♥'))))

    def test_21_plus_3_edge_straights(self):
        # A-2-3 low straight
        self.assertEqual(check_21_plus_3(make_hand(('A', '♠'), ('2', '♥')),
                                         Card('3', '♦')), 'straight')
        # Q-K-A high straight
        self.assertEqual(check_21_plus_3(make_hand(('Q', '♠'), ('K', '♥')),
                                         Card('A', '♦')), 'straight')


# =====================================================================
# 6. Dealer rule: stand-on-17 vs hit-soft-17
# =====================================================================

class TestDealerRules(unittest.TestCase):

    def test_dealer_stands_on_soft_17_by_default(self):
        # Default dealerHitsSoft17 = False -> dealer stands on A,6 = soft 17.
        t, seat = seat_and_deal(
            player_cards=[('10', '♠'), ('7', '♥')],     # 17
            dealer_cards=[('6', '♣'), ('A', '♦')],      # soft 17, 6 up
            rest=[('5', '♥')],                            # would be drawn if H17
            bet=100, balance=10000,
        )
        t.execute_action("P", "stand")
        self.assertEqual(len(t.dealer_hand.cards), 2)    # did NOT hit
        self.assertEqual(t.dealer_hand.total(), 17)

    def test_dealer_hits_soft_17_when_enabled(self):
        t, seat = seat_and_deal(
            player_cards=[('10', '♠'), ('7', '♥')],
            dealer_cards=[('6', '♣'), ('A', '♦')],      # soft 17
            rest=[('3', '♥')],                            # -> soft 20, then stands
            settings={"dealerHitsSoft17": True},
            bet=100, balance=10000,
        )
        t.execute_action("P", "stand")
        self.assertEqual(len(t.dealer_hand.cards), 3)    # DID hit the soft 17
        self.assertEqual(t.dealer_hand.total(), 20)


# =====================================================================
# 7. Shoe: build / deal / cut / reshuffle
# =====================================================================

class TestShoe(unittest.TestCase):

    def test_build_size(self):
        self.assertEqual(len(Shoe(6).cards), 312)
        self.assertEqual(len(Shoe(2).cards), 104)
        self.assertEqual(len(Shoe(1).cards), 52)

    def test_composition(self):
        shoe = Shoe(6)
        counts = {}
        for c in shoe.cards:
            counts[(c.rank, c.suit)] = counts.get((c.rank, c.suit), 0) + 1
        self.assertEqual(len(counts), 52)                # all 52 unique cards
        self.assertTrue(all(v == 6 for v in counts.values()))  # each x6

    def test_deal_pops_from_front_and_shrinks(self):
        shoe = Shoe(6)
        front = shoe.cards[0]
        dealt = shoe.deal()
        self.assertIs(dealt, front)
        self.assertEqual(len(shoe.cards), 311)

    def test_penetration_is_about_75_percent_for_every_deck_count(self):
        # REVIEW E5/E6, QA B1: the cut is a FRACTION of the shoe (72-78% dealt),
        # not a fixed 104-156 cards, so it works for 1-2 decks and deepens
        # with more decks instead of shrinking.
        for decks in (1, 2, 4, 6, 8):
            for _ in range(50):
                shoe = Shoe(decks)
                n = len(shoe.cards)
                self.assertGreater(shoe.cut_card_position, 0, decks)
                dealt = (n - shoe.cut_card_position) / n
                self.assertTrue(0.70 <= dealt <= 0.80, (decks, dealt))

    def test_low_deck_shoe_flags_reshuffle_before_running_dry(self):
        for decks in (1, 2):
            shoe = Shoe(decks)
            dealt = 0
            while not shoe.reshuffle_needed:
                shoe.deal()
                dealt += 1
            self.assertGreater(len(shoe.cards), 0, decks)
            self.assertLess(dealt, decks * 52)

    def test_snapshot_dict_roundtrip(self):
        shoe = Shoe(2)
        for _ in range(30):
            shoe.deal()
        again = Shoe.from_dict(shoe.to_dict())
        self.assertEqual(again.to_dict(), shoe.to_dict())

    def test_rebuild_without_excludes_cards_in_play(self):
        shoe = Shoe(1)
        in_play = [Card('A', '♠'), Card('K', '♥'), Card('7', '♦')]
        shoe.rebuild_without(in_play)
        self.assertEqual(len(shoe.cards), 49)
        names = {str(c) for c in shoe.cards}
        self.assertFalse(names & {"A♠", "K♥", "7♦"})

    def test_reshuffle_flag_and_rebuild(self):
        shoe = Shoe(6)
        shoe.cut_card_position = len(shoe.cards) - 1   # force near-immediate flag
        shoe.deal()
        self.assertTrue(shoe.reshuffle_needed)
        shoe.reshuffle_if_needed()
        self.assertEqual(len(shoe.cards), 312)          # rebuilt a full shoe
        self.assertFalse(shoe.reshuffle_needed)

    def test_cut_fraction_preserves_composition(self):
        # A player cut is a pure rotation: same multiset, same count, math-neutral.
        shoe = Shoe(6)
        shoe.build(cut_fraction=0.5)
        self.assertEqual(len(shoe.cards), 312)
        counts = {}
        for c in shoe.cards:
            counts[(c.rank, c.suit)] = counts.get((c.rank, c.suit), 0) + 1
        self.assertTrue(all(v == 6 for v in counts.values()))

    def test_cut_fraction_clamped(self):
        # out-of-range cut fractions are clamped to [0.05, 0.95]; still 312 cards.
        shoe = Shoe(6)
        shoe.build(cut_fraction=5.0)
        self.assertEqual(len(shoe.cards), 312)
        shoe.build(cut_fraction=-5.0)
        self.assertEqual(len(shoe.cards), 312)


# =====================================================================
# 9. Basic strategy spot-checks
# =====================================================================

class TestBasicStrategy(unittest.TestCase):

    PEEK = Rules(peek_ten=True)

    def test_aces_always_split(self):
        for rank in ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'A']:
            for rules in (Rules(), self.PEEK):
                self.assertEqual(basic_strategy(make_hand(('A', '♠'), ('A', '♥')),
                                                Card(rank, '♦'), rules), 'split')

    def test_eights_split_except_vs_ten_without_the_peek(self):
        eights = make_hand(('8', '♠'), ('8', '♥'))
        for rank in ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'A']:
            up = Card(rank, '♦')
            self.assertEqual(basic_strategy(eights, up, self.PEEK), 'split')
            self.assertEqual(basic_strategy(eights, up), 'hit' if rank == '10' else 'split')

    def test_never_split_fives_or_tens(self):
        up = Card('6', '♦')
        self.assertNotEqual(basic_strategy(make_hand(('5', '♠'), ('5', '♥')), up), 'split')
        self.assertNotEqual(basic_strategy(make_hand(('10', '♠'), ('10', '♥')), up), 'split')

    def test_hard_11_vs_10_depends_on_the_peek(self):
        eleven, up = make_hand(('6', '♠'), ('5', '♥')), Card('10', '♦')
        self.assertEqual(basic_strategy(eleven, up, self.PEEK), 'double')
        self.assertEqual(basic_strategy(eleven, up), 'hit')

    def test_hard_17_stands(self):
        self.assertEqual(basic_strategy(make_hand(('K', '♠'), ('7', '♥')), Card('10', '♦')), 'stand')

    def test_soft_18_vs_9_hits_vs_7_stands(self):
        self.assertEqual(basic_strategy(make_hand(('A', '♠'), ('7', '♥')), Card('9', '♦')), 'hit')
        self.assertEqual(basic_strategy(make_hand(('A', '♠'), ('7', '♥')), Card('7', '♦')), 'stand')


# =====================================================================
# 10. Serialization round-trip: to_json -> from_snapshot
# =====================================================================

class TestSnapshotRoundTrip(unittest.TestCase):
    """to_snapshot -> JSON (as stored in Postgres) -> from_snapshot must rebuild
    an IDENTICAL table — shoe, count, insurance and pending mistakes included
    (REVIEW E4, QA B3/B4). No fields are excluded from the comparison."""

    @staticmethod
    def _via_db(snap):
        return json.loads(json.dumps(snap))

    def _assert_roundtrip(self, table):
        snap = self._via_db(table.to_snapshot())
        rebuilt = Table.from_snapshot(snap)
        self.assertEqual(self._via_db(rebuilt.to_snapshot()), snap)
        return rebuilt

    def test_roundtrip_betting(self):
        t = Table()
        t.add_player("Alice", [1], 100, 0, 0, current_balance=5000)
        t.add_player("Bob", [3], 50, 10, 0, current_balance=3000)
        self._assert_roundtrip(t)

    def test_roundtrip_playing_with_split(self):
        t, seat = seat_and_deal(
            player_cards=[('8', '♠'), ('8', '♥')],
            dealer_cards=[('9', '♣'), ('5', '♦')],
            rest=[('3', '♦'), ('5', '♣')],   # post-split: 11 and 13, both playable
            bet=100, balance=10000,
        )
        t.execute_action("P", "split")
        self.assertEqual(t.game_state, "playing")
        self._assert_roundtrip(t)

    def test_roundtrip_game_over(self):
        t, seat = seat_and_deal(
            player_cards=[('10', '♠'), ('10', '♥')],
            dealer_cards=[('10', '♣'), ('8', '♦')],
            bet=100, balance=10000,
        )
        t.execute_action("P", "stand")
        self.assertEqual(t.game_state, "game_over")
        self._assert_roundtrip(t)

    def test_roundtrip_pending_shuffle(self):
        t = Table(settings={"numDecks": 1})
        t.add_player("P", [1], 100, 0, 0, current_balance=5000)
        while not t.shoe.reshuffle_needed:
            t.shoe.deal()
        r = self._assert_roundtrip(t)
        self.assertTrue(r.to_json()["shoePendingShuffle"])

    def test_multi_seat_player_stays_one_player(self):
        t = Table()
        t.add_player("A", [1, 2], 100, 0, 0, current_balance=5000)
        _stack(t, [('9', '♠'), ('8', '♠'), ('6', '♥'),
                   ('7', '♦'), ('7', '♣'), ('K', '♦')])
        t.deal_initial()
        r = self._assert_roundtrip(t)
        self.assertIs(r.seats[0].player, r.seats[1].player)
        self.assertEqual(len(r.get_unique_players()), 1)
        self.assertEqual(r.seats[0].player.balance, 4800)
        # Finishing the round pays into ONE balance, exactly as the original.
        for tbl in (t, r):
            tbl.execute_action("A", "stand")
            tbl.execute_action("A", "stand")
        self.assertEqual(r.to_json(), t.to_json())

    def test_insurance_bet_survives_restore_and_pays(self):
        # QA B3: insurance_bet used to be dropped on restore, forfeiting 2:1.
        t = Table()
        t.add_player("A", [1], 100, 0, 0, current_balance=5000)
        t.add_player("B", [2], 100, 0, 0, current_balance=5000)
        # deal order: s1, s2, dealer, s1, s2, dealer  (dealer A + K = blackjack)
        _stack(t, [('10', '♠'), ('10', '♥'), ('A', '♣'),
                   ('10', '♦'), ('7', '♠'), ('K', '♠')])
        t.deal_initial()
        t.buy_insurance(1, True)            # seat 2 still undecided
        r = self._assert_roundtrip(t)
        self.assertEqual(r.seats[0].insurance_bet, 50)
        self.assertEqual(r.game_state, "insurance")
        r.buy_insurance(1, True)            # already decided: ignored
        self.assertEqual(r.seats[0].player.balance, 5000 - 100 - 50)
        r.buy_insurance(2, False)
        self.assertEqual(r.game_state, "game_over")
        self.assertEqual(r.seats[0].player.balance, 5000 - 100 - 50 + 150)

    def test_restored_table_plays_on_identically(self):
        # The shoe is persisted, so both tables draw the same cards.
        import random
        random.seed(11)
        t = Table()
        t.add_player("P", [1, 2], 100, 0, 0, current_balance=100000)
        t.deal_initial()
        for n in (1, 2):
            t.buy_insurance(n, False)       # no-op unless insurance is open
        r = Table.from_snapshot(self._via_db(t.to_snapshot()))
        for tbl in (t, r):
            while tbl.game_state == "playing":
                seat = tbl.seats[tbl.active_seat_numbers[tbl.current_seat_turn_idx] - 1]
                hand = seat.hands[tbl.current_hand_idx]
                tbl.execute_action("P", "hit" if hand.total() < 17 else "stand")
        self.assertEqual(r.to_snapshot(), t.to_snapshot())

    def test_pending_mistakes_survive_restore(self):
        t, seat = seat_and_deal(
            player_cards=[('8', '♠'), ('8', '♥')],
            dealer_cards=[('9', '♣'), ('7', '♦')],
            rest=[('8', '♦'), ('9', '♣')],
            bet=100, balance=10000,
        )
        t.execute_action("P", "split")
        t.execute_action("P", "stand")             # 8,8 vs 9: split again
        self.assertEqual(len(seat.hands[0].pending_mistakes), 1)
        r = self._assert_roundtrip(t)
        self.assertEqual(len(r.seats[0].hands[0].pending_mistakes), 1)
        r.execute_action("P", "stand")             # 8,9 = 17: correct
        self.assertEqual(r.game_state, "game_over")
        self.assertEqual(len(r.round_mistakes), 1)

    def test_unsplit_ace_pair_stays_playable_after_restore(self):
        # from_snapshot used to mark ANY A,A hand as split aces (frozen).
        t, seat = seat_and_deal(
            player_cards=[('A', '♠'), ('A', '♥')],
            dealer_cards=[('9', '♣'), ('7', '♦')],
            bet=100, balance=10000,
        )
        r = self._assert_roundtrip(t)
        self.assertFalse(r.seats[0].hands[0].from_split_aces)
        self.assertTrue(r.to_json()["seats"][0]["hands"][0]["canSplit"])

    def test_player_view_never_exposes_the_shoe(self):
        t = Table()
        t.add_player("P", [1], 100, 0, 0, current_balance=5000)
        self.assertIn(Table.PRIVATE_KEY, t.to_snapshot())
        self.assertNotIn(Table.PRIVATE_KEY, t.view_for("P"))


# =====================================================================
# 11. Per-round money invariant (quick sim) — the money-math regression guard
# =====================================================================

class TestMoneyInvariant(unittest.TestCase):

    def test_invariant_holds_over_many_rounds(self):
        from sim import run_sim
        result = run_sim(rounds=5000, bet=100, seed=7)
        # balance delta each round must equal (payout - staked) exactly
        self.assertTrue(result["invariant_ok"], result)
        # a short run should still land in a sane house-edge ballpark
        self.assertTrue(-0.05 < result["house_edge"] < 0.05, result)


# =====================================================================
# 12. Bot driver sanity (app.py _seed_bots / _run_bots)
# =====================================================================

def _import_app():
    """Import app.py with an in-memory DB so no file is written. Returns the
    module, or None if backend web deps are unavailable."""
    # FORCE (not setdefault): a dev shell may already export the real Neon
    # DATABASE_URL, and importing app runs db.create_all() against it.
    os.environ["DATABASE_URL"] = "sqlite://"
    try:
        import app  # noqa: F401
        return app
    except Exception:
        return None


class TestBots(unittest.TestCase):

    def setUp(self):
        self.app = _import_app()
        if self.app is None:
            self.skipTest("app.py (web deps) unavailable")

    def test_seed_bots_seats_and_bets(self):
        import random
        random.seed(99)
        t = Table()
        self.app._seed_bots(t, 2)
        self.assertEqual(len(t.bot_names), 2)
        occupied = [s for s in t.seats if s.occupied]
        self.assertEqual(len(occupied), 2)
        self.assertTrue(all(s.bet > 0 for s in occupied))

    def test_seed_bots_clamped_to_three(self):
        t = Table()
        self.app._seed_bots(t, 9)
        self.assertLessEqual(len(t.bot_names), 3)

    def test_bots_play_a_full_round_to_game_over(self):
        import random
        random.seed(2024)
        t = Table()
        self.app._seed_bots(t, 3)
        t.deal_initial()
        self.app._run_bots(t)                 # bots answer insurance + play out
        self.assertEqual(t.game_state, "game_over")
        for s in t.seats:
            if s.occupied:
                self.assertIsInstance(s.player.balance, int)
                self.assertGreaterEqual(s.player.balance, 0)


# =====================================================================
# 13. Settings (CONTRACTS.md §5) — engine-side behaviour
#     (frontend-side behaviour is audited by reading code: see QA_FINDINGS.md)
# =====================================================================

CONTRACT_SETTINGS_KEYS = {
    "variant",
    "numDecks", "dealerHitsSoft17", "peekOnTen", "countVisibility", "showStrategyHints",
    "showBustProb", "showWinProb", "dealSpeed", "audioEnabled", "tableTheme",
}


class TestSettings(unittest.TestCase):

    def test_schema_keys_match_contract(self):
        self.assertEqual(set(Table._normalize_settings({}).keys()), CONTRACT_SETTINGS_KEYS)

    def test_defaults(self):
        s = Table._normalize_settings({})
        self.assertEqual(s["variant"], "classic")
        self.assertEqual(s["numDecks"], 6)
        self.assertFalse(s["dealerHitsSoft17"])
        self.assertFalse(s["peekOnTen"])            # owner's default: no peek on 10
        self.assertEqual(s["countVisibility"], "always")
        self.assertTrue(s["showStrategyHints"])
        self.assertTrue(s["showBustProb"])
        self.assertTrue(s["showWinProb"])
        self.assertEqual(s["dealSpeed"], "normal")
        self.assertFalse(s["audioEnabled"])
        self.assertEqual(s["tableTheme"], "green")

    def test_num_decks_sizes_the_shoe(self):
        # Every deck count the frontend offers (1,2,4,6,8) builds the right shoe.
        for n in (1, 2, 4, 6, 8):
            self.assertEqual(len(Table({"numDecks": n}).shoe.cards), 52 * n)

    def test_num_decks_falsy_falls_back_to_six(self):
        self.assertEqual(Table._normalize_settings({"numDecks": 0})["numDecks"], 6)
        self.assertEqual(Table._normalize_settings({"numDecks": None})["numDecks"], 6)

    def test_dealer_hits_soft17_is_coerced_to_bool(self):
        self.assertIs(Table._normalize_settings({"dealerHitsSoft17": 1})["dealerHitsSoft17"], True)
        self.assertIs(Table._normalize_settings({"dealerHitsSoft17": 0})["dealerHitsSoft17"], False)

    def test_settings_survive_snapshot_and_resize_shoe(self):
        t = Table({"numDecks": 2, "dealerHitsSoft17": True,
                   "tableTheme": "blue", "countVisibility": "hover"})
        r = Table.from_snapshot(t.to_json())
        self.assertEqual(r.settings, t.settings)
        self.assertEqual(len(r.shoe.cards), 104)

    def test_junk_settings_fall_back_to_defaults(self):
        s = Table._normalize_settings({"dealSpeed": "warp", "countVisibility": ["x"],
                                       "tableTheme": "neon", "numDecks": "abc"})
        self.assertEqual((s["dealSpeed"], s["countVisibility"], s["tableTheme"], s["numDecks"]),
                         ("normal", "always", "green", 6))
        self.assertEqual(Table._normalize_settings({"numDecks": 10 ** 6})["numDecks"], 8)
        self.assertEqual(Table._normalize_settings("junk"), Table._normalize_settings({}))



# =====================================================================
# 14. Frontend <-> backend strategy sync (CONTRACTS.md §5: "Frontend keeps
#     lib/strategy.js in sync with backend/strategy.py")
# =====================================================================

class TestFrontendStrategySync(unittest.TestCase):

    def test_strategy_js_matches_strategy_py_for_every_two_card_hand(self):
        import json
        import shutil
        import subprocess

        node = shutil.which("node")
        js_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "..", "frontend", "src", "lib", "strategy.js")
        js_path = os.path.abspath(js_path)
        if not node:
            self.skipTest("node not installed")
        if not os.path.exists(js_path):
            self.skipTest("frontend strategy.js not found")

        ranks = ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A']
        dealer_ranks = ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'A']
        cases, expected = [], []
        for settings in ({}, {"peekOnTen": True}, {"numDecks": 1, "dealerHitsSoft17": True},
                         {"numDecks": 8, "dealerHitsSoft17": True, "peekOnTen": True}):
            rules = rules_from_settings(settings)
            for r1 in ranks:
                for r2 in ranks:
                    hand = make_hand((r1, '♠'), (r2, '♥'))
                    is_pair = hand.can_split()
                    for d in dealer_ranks:
                        up = Card(d, '♦')
                        cases.append({
                            "total": hand.total(),
                            "isSoft": _is_soft_total(hand),
                            "isPair": is_pair,
                            "pairRank": r1 if is_pair else None,
                            "dealerVal": up.value(),   # A -> 11
                            "settings": settings,
                        })
                        expected.append(basic_strategy(hand, up, rules))

        script = (
            "import { bestMove } from " + json.dumps("file:///" + js_path.replace("\\", "/")) + ";"
            "let d='';process.stdin.on('data',c=>d+=c).on('end',()=>{"
            "const cs=JSON.parse(d);"
            "console.log(JSON.stringify(cs.map(c=>bestMove(c,c.dealerVal,c.settings))));});"
        )
        proc = subprocess.run([node, "--input-type=module", "-e", script],
                              input=json.dumps(cases), capture_output=True,
                              text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        got = json.loads(proc.stdout)
        self.assertEqual(len(got), len(expected))
        diffs = [(c, e, g) for c, e, g in zip(cases, expected, got) if e != g]
        self.assertEqual(diffs, [], f"{len(diffs)} strategy.js/strategy.py mismatches: {diffs[:5]}")


# =====================================================================
# 15. Phase 1 engine fixes (REVIEW §1.2 / QA_FINDINGS §3). These replace the
#     former TestKnownBugs expected-failures and fold in the useful probes
#     from review_harness/probes.py.
# =====================================================================

def _two_seat_insurance_table():
    """A on seat 1, B on seat 2, dealer shows an Ace (no blackjack)."""
    t = Table()
    t.add_player("A", [1], 100, 0, 0, current_balance=5000)
    t.add_player("B", [2], 100, 0, 0, current_balance=5000)
    # deal order: s1, s2, dealer, s1, s2, dealer
    _stack(t, [('9', '♠'), ('9', '♥'), ('A', '♠'),
               ('7', '♦'), ('7', '♣'), ('6', '♦')])
    t.deal_initial()
    return t


class TestInsuranceDecisions(unittest.TestCase):
    """REVIEW E2/E3: exactly one insurance decision per seat in the round."""

    def test_insurance_cannot_be_bought_twice(self):
        t = _two_seat_insurance_table()
        self.assertEqual(t.game_state, "insurance")
        for _ in range(3):
            t.buy_insurance(1, True)
        self.assertEqual(t.seats[0].player.balance, 5000 - 100 - 50)
        self.assertEqual(t.seats[0].insurance_bet, 50)
        self.assertEqual(t.game_state, "insurance")   # still waiting on B

    def test_decision_cannot_be_changed(self):
        t = _two_seat_insurance_table()
        t.buy_insurance(1, False)
        t.buy_insurance(1, True)
        self.assertEqual(t.seats[0].insurance_bet, 0)
        self.assertEqual(t.seats[0].player.balance, 5000 - 100)

    def test_seat_not_in_round_cannot_close_insurance(self):
        t = _two_seat_insurance_table()
        t.buy_insurance(1, False)
        t.buy_insurance(5, False)                     # empty seat
        t.buy_insurance(5, True)                      # used to raise
        t.buy_insurance(0, False)
        t.buy_insurance("x", False)
        self.assertEqual(t.game_state, "insurance")
        self.assertNotIn("5", t.insurance_responses)
        t.buy_insurance(2, False)
        self.assertEqual(t.game_state, "playing")

    def test_numeric_string_seat_accepted(self):
        t = _two_seat_insurance_table()
        t.buy_insurance("1", True)
        self.assertEqual(t.seats[0].insurance_bet, 50)

    def test_unaffordable_insurance_counts_as_declined(self):
        t = Table()
        t.add_player("P", [1], 100, 0, 0, current_balance=120)
        _stack(t, [('9', '♠'), ('A', '♠'), ('7', '♦'), ('6', '♦')])
        t.deal_initial()                              # balance 20 < 50
        t.buy_insurance(1, True)
        self.assertEqual(t.seats[0].insurance_bet, 0)
        self.assertEqual(t.seats[0].player.balance, 20)
        self.assertIs(t.insurance_responses["1"], False)
        self.assertEqual(t.game_state, "playing")


class TestMistakeTracking(unittest.TestCase):
    """REVIEW E8 / QA B2: only legal, performed actions are graded, and they
    are graded against the best LEGAL play."""

    def _mistakes(self, seat):
        return [m["user_action"] for m in getattr(seat.hands[0], "pending_mistakes", [])]

    def test_rejected_actions_are_not_strategy_mistakes(self):
        t, seat = seat_and_deal(
            player_cards=[('10', '♠'), ('7', '♥')],
            dealer_cards=[('9', '♣'), ('8', '♦')],
            rest=[('2', '♠')] * 5,
        )
        for bad in ("split", "banana", "surrender", "", None):
            t.execute_action("P", bad)      # not legal -> no-op
        self.assertEqual(self._mistakes(seat), [])
        self.assertEqual(len(seat.hands[0].cards), 2)
        self.assertEqual(t.game_state, "playing")

    def test_unaffordable_double_is_rejected_and_not_graded(self):
        t, seat = seat_and_deal(
            player_cards=[('6', '♠'), ('5', '♥')],    # 11 vs 9: book DOUBLE
            dealer_cards=[('9', '♣'), ('8', '♦')],
            rest=[('K', '♣')],
            bet=100, balance=150,                     # 50 left: can't double
        )
        t.execute_action("P", "double")
        self.assertEqual(len(seat.hands[0].cards), 2)
        self.assertEqual(seat.hands[0].bet, 100)
        self.assertEqual(self._mistakes(seat), [])
        # Hitting is the best legal play now, so it is not a mistake either.
        t.execute_action("P", "hit")
        self.assertEqual(self._mistakes(seat), [])

    def test_hitting_three_card_eleven_is_not_a_mistake(self):
        t, seat = seat_and_deal(
            player_cards=[('5', '♠'), ('2', '♥')],    # 7 vs 10: hit
            dealer_cards=[('10', '♣'), ('9', '♦')],
            rest=[('4', '♣'), ('K', '♠')],            # -> 11 on three cards
        )
        t.execute_action("P", "hit")
        self.assertEqual(seat.hands[0].total(), 11)
        self.assertEqual(t.to_json()["learnerPanel"]["suggestion"], "HIT")
        t.execute_action("P", "hit")
        self.assertEqual(self._mistakes(seat), [])

    def test_standing_three_card_soft_18_is_not_a_mistake(self):
        t, seat = seat_and_deal(
            player_cards=[('A', '♠'), ('2', '♥')],    # soft 13 vs 4: hit
            dealer_cards=[('4', '♣'), ('10', '♦')],
            rest=[('5', '♣')],                        # -> soft 18, three cards
        )
        t.execute_action("P", "hit")
        self.assertEqual(t.to_json()["learnerPanel"]["suggestion"], "STAND")
        t.execute_action("P", "stand")
        self.assertEqual(self._mistakes(seat), [])

    def test_real_mistake_is_still_recorded(self):
        t, seat = seat_and_deal(
            player_cards=[('10', '♠'), ('6', '♥')],   # 16 vs 10: book HIT
            dealer_cards=[('10', '♣'), ('7', '♦')],
        )
        t.execute_action("P", "stand")
        self.assertEqual(t.game_state, "game_over")
        self.assertEqual([m["user_action"] for m in t.round_mistakes], ["STAND"])


class TestShoePenetration(unittest.TestCase):
    """REVIEW E5/E6, QA B1: small shoes reshuffle on time, never deal an
    impossible card, and the count always matches the shoe."""

    @staticmethod
    def _cards_on_table(t):
        return [str(c) for c in t._cards_in_play()]

    def _play_rounds(self, decks, rounds, seed):
        import random
        from collections import Counter
        from game import hi_lo
        random.seed(seed)
        t = Table({"numDecks": decks}, is_solo=True)
        shuffles = 0
        for _ in range(rounds):
            t.add_player("P", list(range(1, 8)), 100, 0, 0, current_balance=10 ** 9)
            t.deal_initial()
            shuffles += any(l.startswith("Shoe reshuffled") for l in t.logs)
            for n in range(1, 8):
                t.buy_insurance(n, False)
            guard = 0
            while t.game_state == "playing" and guard < 500:
                guard += 1
                seat = t.seats[t.active_seat_numbers[t.current_seat_turn_idx] - 1]
                hand = seat.hands[t.current_hand_idx]
                act = "split" if hand.can_split() else ("hit" if hand.total() < 15 else "stand")
                if act == "split" and "split" not in t._legal_actions(seat, hand):
                    act = "hit"
                t.execute_action("P", act)
            self.assertEqual(t.game_state, "game_over")
            worst = max(Counter(self._cards_on_table(t)).values())
            self.assertLessEqual(worst, decks, "impossible duplicate card on the table")
            # Hi-Lo is balanced: count + count of what's left in the shoe == 0.
            self.assertEqual(t.running_count + sum(hi_lo(c) for c in t.shoe.cards), 0)
            t.reset_round()
        return shuffles

    def test_one_deck_full_table(self):
        self.assertGreater(self._play_rounds(1, 300, seed=3), 100)

    def test_two_decks_full_table(self):
        self.assertGreater(self._play_rounds(2, 300, seed=5), 50)

    def test_six_decks_reshuffles_at_about_75_percent(self):
        import random
        random.seed(8)
        t = Table(is_solo=True)
        dealt_at_shuffle = []
        for _ in range(400):
            t.add_player("P", [1, 2, 3], 100, 0, 0, current_balance=10 ** 9)
            before = len(t.shoe.cards)
            t.deal_initial()
            if any(l.startswith("Shoe reshuffled") for l in t.logs):
                dealt_at_shuffle.append(312 - before)
            for n in (1, 2, 3):
                t.buy_insurance(n, False)
            while t.game_state == "playing":
                t.execute_action("P", "stand")
            t.reset_round()
        self.assertTrue(dealt_at_shuffle)
        for dealt in dealt_at_shuffle:
            self.assertTrue(0.70 * 312 <= dealt <= 0.85 * 312, dealt)

    def test_mid_round_exhaustion_reshuffles_discards_only(self):
        from game import hi_lo
        t, seat = seat_and_deal(
            player_cards=[('5', '♠'), ('2', '♥')],
            dealer_cards=[('10', '♣'), ('9', '♦')],
            settings={"numDecks": 1},
        )
        t.shoe.cards = []                    # force the shoe dry mid-round
        t.execute_action("P", "hit")
        self.assertIn("Shoe exhausted — discards reshuffled.", t.logs)
        on_table = self._cards_on_table(t)
        self.assertEqual(len(t.shoe.cards) + len(on_table), 52)
        self.assertFalse({str(c) for c in t.shoe.cards} & set(on_table))
        self.assertEqual(t.running_count + sum(hi_lo(c) for c in t.shoe.cards), 0)

    def test_short_shoe_flags_pending_shuffle_before_next_deal(self):
        t = Table(settings={"numDecks": 1}, is_solo=True)
        t.add_player("P", list(range(1, 8)), 10, 0, 0, current_balance=10 ** 6)
        t.shoe.cards = t.shoe.cards[:20]     # 20 < (7 seats + dealer) * 4
        t.shoe.cut_card_position = 0
        t.game_state = "game_over"
        t.reset_round()
        self.assertTrue(t.to_json()["shoePendingShuffle"])


class TestTurnOwnership(unittest.TestCase):
    """probes.py §10: the engine enforces whose turn it is."""

    def _table(self):
        t = Table()
        t.add_player("A", [1], 100, 0, 0, current_balance=5000)
        t.add_player("B", [2], 100, 0, 0, current_balance=5000)
        _stack(t, [('9', '♠'), ('9', '♥'), ('7', '♠'),
                   ('7', '♦'), ('7', '♣'), ('K', '♦')])
        t.deal_initial()
        return t

    def test_other_player_cannot_act_on_your_turn(self):
        t = self._table()
        t.execute_action("B", "stand")
        self.assertEqual(t.current_seat_turn_idx, 0)
        self.assertEqual(getattr(t.seats[0].hands[0], "pending_mistakes", []), [])

    def test_cannot_leave_mid_round(self):
        t = self._table()
        t.leave_player("A")
        self.assertTrue(t.seats[0].occupied)


class TestInputValidation(unittest.TestCase):
    """REVIEW E1/E7: client-supplied bets and seats must be validated."""

    def _table(self):
        return Table(settings={"numDecks": 6}, is_solo=True)

    def test_negative_side_bet_cannot_mint_chips(self):
        t = self._table()
        t.add_player("P", [4], 100, -900000, 0, current_balance=5000)
        self.assertFalse(t.seats[3].occupied)
        t.deal_initial()  # nothing to deal; balance must be untouched
        self.assertEqual([p.balance for p in t.get_unique_players()], [])

    def test_zero_or_negative_main_bet_rejected(self):
        for bad in (0, -50):
            t = self._table()
            t.add_player("P", [4], bad, 0, 0)
            self.assertFalse(t.seats[3].occupied)

    def test_out_of_range_and_duplicate_seats_rejected(self):
        for seats in ([0], [8], [3, 3], []):
            t = self._table()
            t.add_player("P", seats, 100, 0, 0)
            self.assertFalse(any(s.occupied for s in t.seats), seats)

    def test_non_numeric_input_rejected_without_crashing(self):
        t = self._table()
        t.add_player("P", [4], "abc", 0, 0)
        t.add_player("P", ["x"], 100, 0, 0)
        self.assertFalse(any(s.occupied for s in t.seats))

    def test_numeric_strings_still_accepted(self):
        t = self._table()
        t.add_player("P", ["4"], "100", "10", "0", current_balance=5000)
        self.assertTrue(t.seats[3].occupied)
        self.assertEqual(t.seats[3].bet, 100)


# =====================================================================
# 17. The strategy solver, its generated charts, and EV grading
# =====================================================================

class TestSolver(unittest.TestCase):

    def test_probabilities_sum_to_one(self):
        for up in (2, 6, 10, 11):
            for cards in ((10, 6), (1, 7), (8, 8)):
                for play, r in evaluate(Rules(), cards, up).items():
                    self.assertAlmostEqual(r.win + r.push + r.lose, 1.0, places=9,
                                           msg=f"{cards} v {up} {play}")

    def test_dealer_distribution_by_brute_force(self):
        # Independent check: deal the dealer's hand card by card, recursively,
        # with nothing shared with the solver's prefix-tree method.
        def play(left, cards):
            hard = sum(cards)
            total = hard + 10 if 1 in cards and hard <= 11 else hard
            if len(cards) >= 2 and total >= 17:
                key = 0 if len(cards) == 2 and total == 21 else min(total, 22)
                return {key: 1.0}
            out, n = {}, sum(left)
            for r in range(1, 11):
                if left[r]:
                    rest = left[:]
                    rest[r] -= 1
                    for k, p in play(rest, cards + (r,)).items():
                        out[k] = out.get(k, 0) + p * left[r] / n
            return out

        import solver
        for up, player in ((10, (8, 8)), (9, (10, 6)), (7, (5, 6))):
            left = [0] + [8] * 9 + [32]                  # two decks
            for c in (up,) + player:
                left[c] -= 1
            got = solver._Upcard(Rules(decks=2), up).dealer(player)
            for k, p in play(left, (up,)).items():
                self.assertAlmostEqual(got[k], p, places=12)

    def test_matches_independent_review_measurements(self):
        # REVIEW 1.3 measured these by dealing 1.5M hands each.
        eights = evaluate(Rules(), (8, 8), 10)
        self.assertAlmostEqual(eights["split"].ev, -0.610, delta=0.003)
        self.assertAlmostEqual(eights["hit"].ev, -0.571, delta=0.003)

    def test_no_peek_only_changes_plays_that_add_money(self):
        free, late = (evaluate(Rules(peek_ten=p), (6, 5), 10) for p in (True, False))
        self.assertGreater(free["double"].ev, free["hit"].ev)
        self.assertLess(late["double"].ev, late["hit"].ev)

    def test_chart_is_legality_aware(self):
        up = Card('4', '♦')
        three = make_hand(('A', '♠'), ('2', '♥'), ('5', '♣'))         # soft 18
        self.assertEqual(recommend(three, up, legal=("hit", "stand")), "stand")
        eleven = make_hand(('5', '♠'), ('2', '♥'), ('4', '♣'))
        self.assertEqual(recommend(eleven, up, legal=("hit", "stand")), "hit")
        eights = make_hand(('8', '♠'), ('8', '♥'))                    # can't split
        self.assertEqual(recommend(eights, up, legal=("hit", "stand")), "stand")

    def test_stored_charts_match_the_solver(self):
        # Spot-check cells that differ between rule sets, plus a full row.
        codes = {"H": ("hit",), "S": ("stand",), "D": ("double", "hit"), "d": ("double", "stand")}
        for key, rules in (("6-S17-nopeek", Rules()),
                           ("6-S17-peek", Rules(peek_ten=True)),
                           ("2-H17-peek", Rules(decks=2, h17=True, peek_ten=True))):
            for total in (9, 10, 11, 16):
                for up in (7, 8, 9, 10):
                    self.assertEqual(chart_cell(rules, "hard", total, up),
                                     codes[CHARTS[key]["hard"][str(total)][up - 2]])

    def test_every_ruleset_has_a_complete_chart(self):
        self.assertEqual(len(CHARTS), 20)
        for c in CHARTS.values():
            self.assertEqual((len(c["hard"]), len(c["soft"]), len(c["pairs"])), (17, 9, 10))
            for kind in ("hard", "soft", "pairs"):
                self.assertTrue(all(len(row) == 10 for row in c[kind].values()))

    def test_published_house_edge(self):
        # Standard 6-deck S17 DAS game with the peek: about 0.40%.
        self.assertAlmostEqual(CHARTS["6-S17-peek"]["houseEdgePct"], 0.40, delta=0.03)


class TestEvGrading(unittest.TestCase):

    def _play(self, player, dealer, action, rest=None, **kw):
        t, seat = seat_and_deal(player, dealer, rest=rest or [('2', '♠')] * 6, **kw)
        t.execute_action("P", action)
        return t, getattr(seat.hands[0], "pending_mistakes", [])

    def test_mistake_carries_its_cost(self):
        _, ms = self._play([('10', '♠'), ('10', '♥')], [('6', '♣'), ('10', '♦')], "hit")
        self.assertEqual(ms[0]["recommended_action"], "STAND")
        self.assertGreater(ms[0]["ev_loss"], 1.0)          # hitting 20 vs 6
        self.assertAlmostEqual(ms[0]["ev_cost"], ms[0]["ev_loss"] * 100, delta=0.01)

    def test_splitting_eights_vs_ten_follows_the_rule_in_force(self):
        hand, dealer = [('8', '♠'), ('8', '♥')], [('10', '♣'), ('7', '♦')]
        _, ms = self._play(hand, dealer, "split")
        self.assertEqual([m["recommended_action"] for m in ms], ["HIT"])
        _, ms = self._play(hand, dealer, "split", settings={"peekOnTen": True})
        self.assertEqual(ms, [])

    def test_better_than_chart_play_is_not_a_mistake(self):
        # 4-5-7 = 16 vs 10: the chart says hit, but with these exact cards
        # (small cards already gone) standing is better.
        t, seat = seat_and_deal([('4', '♠'), ('5', '♥')], [('10', '♣'), ('7', '♦')],
                                rest=[('7', '♣')])
        t.execute_action("P", "hit")
        t.execute_action("P", "stand")
        self.assertEqual(t.round_mistakes, [])

    def test_learner_panel_matches_the_grading(self):
        t, _ = seat_and_deal([('6', '♠'), ('5', '♥')], [('10', '♣'), ('7', '♦')])
        panel = t.to_json()["learnerPanel"]
        self.assertEqual(panel["suggestion"], "HIT")
        self.assertEqual(max(panel["evPct"], key=panel["evPct"].get), "hit")
        self.assertEqual(panel["bustIfHit"], 0)

    def test_soft_hand_cannot_bust(self):
        t, _ = seat_and_deal([('A', '♠'), ('7', '♥')], [('9', '♣'), ('7', '♦')])
        self.assertEqual(t.to_json()["learnerPanel"]["bustIfHit"], 0)


class TestPeekOnTen(unittest.TestCase):

    CARDS = ([('10', '♠'), ('9', '♥')], [('K', '♣'), ('A', '♦')])

    def test_on_ends_the_round_before_anyone_acts(self):
        t, seat = seat_and_deal(*self.CARDS, settings={"peekOnTen": True}, balance=1000)
        self.assertEqual(t.game_state, "game_over")
        self.assertEqual(seat.player.balance, 900)
        self.assertEqual(seat.hands[0].outcome, "loss")

    def test_on_pushes_a_player_blackjack(self):
        t, seat = seat_and_deal([('A', '♠'), ('K', '♥')], self.CARDS[1],
                                settings={"peekOnTen": True}, balance=1000)
        self.assertEqual((t.game_state, seat.player.balance), ("game_over", 1000))

    def test_on_without_blackjack_play_continues(self):
        t, _ = seat_and_deal(self.CARDS[0], [('K', '♣'), ('9', '♦')],
                             settings={"peekOnTen": True})
        self.assertEqual(t.game_state, "playing")

    def test_off_by_default_play_continues_and_doubles_are_lost(self):
        t, seat = seat_and_deal([('6', '♠'), ('5', '♥')], self.CARDS[1],
                                rest=[('9', '♣')], balance=1000)
        self.assertEqual(t.game_state, "playing")
        t.execute_action("P", "double")
        self.assertEqual((t.game_state, seat.player.balance), ("game_over", 800))


# =====================================================================
# 18. Phase 3: sessions, private views, the server clock, leavers
# =====================================================================

class TestPrivateView(unittest.TestCase):

    def _dealt(self, dealer, **kw):
        return seat_and_deal([('10', '♠'), ('6', '♥')], dealer, **kw)[0]

    def test_hole_card_is_hidden_until_the_round_ends(self):
        for dealer in ([('K', '♣'), ('5', '♦')], [('A', '♣'), ('5', '♦')]):
            t = self._dealt(dealer)
            view = t.view_for("P")
            self.assertEqual(view["dealerHand"]["cards"], [str(t.dealer_hand.cards[0]), "?"])
            self.assertEqual(view["dealerHand"]["total"], t.dealer_hand.cards[0].value())
            self.assertNotIn("5♦", json.dumps(view, ensure_ascii=False))
        t = self._dealt([('K', '♣'), ('7', '♦')])
        t.execute_action("P", "stand")
        self.assertEqual(t.view_for("P")["dealerHand"]["cards"], ["K♣", "7♦"])

    def test_count_does_not_give_the_hole_card_away(self):
        low = self._dealt([('9', '♣'), ('5', '♦')]).view_for("P")["cardCounting"]
        high = self._dealt([('9', '♣'), ('K', '♦')]).view_for("P")["cardCounting"]
        self.assertEqual(low, high)

    def test_hints_and_mistakes_are_the_players_own(self):
        t = self._dealt([('K', '♣'), ('7', '♦')])
        self.assertIsNotNone(t.view_for("P")["learnerPanel"])
        self.assertIsNone(t.view_for("Q")["learnerPanel"])
        t.execute_action("P", "stand")                     # 16 v 10: may cost EV
        t.round_mistakes = [{"username": "P"}, {"username": "Q"}]
        self.assertEqual(t.view_for("Q")["roundMistakes"], [{"username": "Q"}])


class TestRoomClock(unittest.TestCase):
    """rooms.Room with a fake clock: nothing here waits."""

    def _room(self, *names, dealer=(('K', '♣'), ('7', '♦')), bots=()):
        from rooms import Room
        self.over = []
        t = Table()
        t.bot_names = list(bots)
        for i, name in enumerate(names):
            t.add_player(name, [i + 1], 100, 0, 0, current_balance=5000)
        hands = [('10', '♠')] * len(names) + [dealer[0]] + [('6', '♥')] * len(names) + [dealer[1]]
        _stack(t, hands)
        room = Room("TEST00", t, 0, on_round_over=lambda r: self.over.append(r.code))
        for name in names:
            room.join("sid-" + name, name)
        t.deal_initial()
        room.advance(0)
        return room, t

    def test_a_player_who_does_nothing_is_stood(self):
        room, t = self._room("A", "B")
        self.assertEqual(room.seconds_left(0), 30)
        self.assertFalse(room.advance(30))                 # still inside the grace
        self.assertTrue(room.advance(31.6))
        self.assertEqual(t.view_for("B")["seats"][1]["isActiveTurn"], True)
        self.assertEqual(room.seconds_left(31.6), 30)      # B gets a full turn
        self.assertEqual(t.seats[0].hands[0].total(), 16)
        self.assertEqual(getattr(t.seats[0].hands[0], "pending_mistakes", []), [])
        room.advance(70)
        self.assertEqual((t.game_state, self.over), ("game_over", ["TEST00"]))

    def test_acting_restarts_the_clock(self):
        room, t = self._room("A")
        _stack(t, [('2', '♠')])
        t.execute_action("A", "hit")
        room.advance(25)
        self.assertEqual(room.seconds_left(25), 30)

    def test_insurance_times_out_as_no(self):
        room, t = self._room("A", "B", dealer=(('A', '♣'), ('7', '♦')))
        t.buy_insurance(1, True)
        room.advance(5)
        self.assertEqual(room.seconds_left(5), 25)         # one clock for the phase
        room.advance(32)
        self.assertEqual(t.game_state, "playing")
        self.assertEqual(t.insurance_responses, {"1": True, "2": False})

    def test_closing_the_tab_does_not_hang_the_table(self):
        room, t = self._room("A", "B")
        room.disconnect("sid-A", 1)
        room.advance(10)
        self.assertTrue(t.to_json()["seats"][0]["isActiveTurn"])   # may come back
        self.assertEqual(room.view("B", 10)["awayPlayers"], ["A"])
        room.advance(21.5)
        self.assertTrue(t.to_json()["seats"][1]["isActiveTurn"])
        t.execute_action("B", "stand")
        room.advance(22)
        self.assertEqual(t.game_state, "game_over")
        t.reset_round()
        room.advance(23)
        self.assertEqual(room.seated_humans(), ["B"])

    def test_reconnecting_in_time_keeps_the_seat(self):
        room, t = self._room("A")
        room.disconnect("sid-A", 1)
        room.join("sid-A2", "A")
        room.advance(25)
        self.assertTrue(t.to_json()["seats"][0]["isActiveTurn"])

    def test_second_tab_keeps_the_player_present(self):
        room, t = self._room("A")
        room.join("sid-A2", "A")
        room.disconnect("sid-A", 1)
        self.assertEqual(room.away, {})

    def test_leaving_mid_hand_settles_at_once(self):
        room, t = self._room("A")
        room.leave("A")
        room.advance(1)
        self.assertEqual((t.game_state, self.over, room.seated_humans()),
                         ("betting", ["TEST00"], []))

    def test_empty_room_becomes_idle(self):
        room, t = self._room("A")
        room.disconnect("sid-A", 1)
        room.advance(30)
        self.assertFalse(room.is_idle(30))
        self.assertTrue(room.is_idle(700))


class TestAuthPieces(unittest.TestCase):

    def test_tokens(self):
        from auth import Sessions
        s = Sessions("k" * 32)
        token = s.issue(7)
        self.assertEqual(s.user_id(token), 7)
        for bad in (None, "", 7, token[:-1], token + "x", Sessions("other").issue(7)):
            self.assertIsNone(s.user_id(bad))
        with patch("auth.SESSION_MAX_AGE", -1):
            self.assertIsNone(s.user_id(token))

    def test_login_codes_work_once(self):
        from auth import OneTimeCodes
        codes = OneTimeCodes()
        code = codes.create(7)
        self.assertEqual((codes.redeem(code), codes.redeem(code), codes.redeem(None)), (7, None, None))
        with patch.object(OneTimeCodes, "TTL", -1):
            self.assertIsNone(codes.redeem(codes.create(7)))

    def test_rate_limiter(self):
        from auth import RateLimiter
        r = RateLimiter(per_minute=60, burst=3)
        self.assertEqual([r.allow("a", 0) for _ in range(4)], [True, True, True, False])
        self.assertTrue(r.allow("b", 0))
        self.assertEqual([r.allow("a", 1), r.allow("a", 1)], [True, False])

    def test_placeholder_keys_are_never_used(self):
        from auth import signing_key
        with patch("builtins.print"):
            for bad in (None, "", "replace_me", "dev_secret_change_me"):
                self.assertEqual(len(signing_key(bad)), 64)
        self.assertEqual(signing_key("real"), "real")


class TestServer(unittest.TestCase):
    """Real REST and socket calls against app.py with an in-memory database."""

    def setUp(self):
        self.app = _import_app()
        if self.app is None:
            self.skipTest("app.py (web deps) unavailable")
        app = self.app
        # The tests drive the clock themselves.
        ticker = patch.object(app, "_start_ticker")
        ticker.start()
        self.addCleanup(ticker.stop)
        self.ctx = app.app.app_context()
        self.ctx.push()
        self.addCleanup(self.ctx.pop)
        app.db.drop_all()
        app.db.create_all()
        app.ACTIVE_ROOMS.clear()
        app.CONNECTIONS.clear()
        for limit in (app.login_limit, app.register_limit, app.event_limit, app.new_room_limit):
            limit._buckets.clear()
        self.http = app.app.test_client()

    def _user(self, name, balance=5000):
        app = self.app
        user = app.User(username=name, password_hash="x", balance=balance)
        app.db.session.add(user)
        app.db.session.flush()
        app.db.session.add(app.PlayerStats(user_id=user.id))
        app.db.session.commit()
        return app.sessions.issue(user.id)

    def _socket(self, token):
        return self.app.socketio.test_client(self.app.app, auth={"token": token})

    def _get(self, path, token):
        return self.http.get(path, headers={"Authorization": f"Bearer {token}"})

    @staticmethod
    def _last(sock, event):
        found = [m["args"][0] for m in sock.get_received() if m["name"] == event]
        return found[-1] if found else None

    def _table(self, sock, **options):
        sock.emit("create_room", {"solo": True, **options})
        code = self._last(sock, "room_created")["room"]
        return code, self.app.ACTIVE_ROOMS[code]

    def _sit(self, sock, code, seats=(1,), bet=100):
        sock.emit("sit_player", {"room": code, "seats": list(seats), "main_bet": bet})

    def _balance(self, name):
        self.app.db.session.expire_all()
        return self.app.User.query.filter_by(username=name).first().balance

    # -- accounts ----------------------------------------------------

    def test_register_login_and_use_the_session(self):
        creds = {"username": "New Player", "password": "test-only-pass"}
        self.assertEqual(self.http.post("/api/register", json=creds).status_code, 201)
        again = {**creds, "username": "new player"}
        self.assertEqual(self.http.post("/api/register", json=again).status_code, 400)
        body = self.http.post("/api/login", json=creds).get_json()
        me = self._get("/api/me", body["token"]).get_json()
        self.assertEqual(me, {"username": "New Player", "balance": 5000})

    def test_bad_registrations(self):
        for name, pw in (("ab", "long-enough"), ("ok name", "short"), ("ok name", "x" * 73),
                         ("a@b.com", "long-enough"), ("monte", "long-enough"), (5, None)):
            self.app.register_limit._buckets.clear()
            r = self.http.post("/api/register", json={"username": name, "password": pw})
            self.assertEqual(r.status_code, 400, (name, pw))
        self.assertEqual(self.http.post("/api/login", data="junk").status_code, 401)

    def test_rest_needs_a_session(self):
        for path in ("/api/me", "/api/me/stats", "/api/me/settings"):
            self.assertEqual(self.http.get(path).status_code, 401)
            self.assertEqual(self._get(path, "forged").status_code, 401)
        self.assertEqual(self.http.post("/api/account/rename",
                                        json={"username": "A", "new_username": "Bob"}).status_code, 401)

    def test_login_attempts_are_limited(self):
        codes = [self.http.post("/api/login", json={"username": "x", "password": "y"}).status_code
                 for _ in range(12)]
        self.assertEqual((codes[0], codes[-1]), (401, 429))

    def test_other_sites_are_not_allowed(self):
        r = self.http.get("/api/auth/config", headers={"Origin": "https://evil.example"})
        self.assertNotIn("Access-Control-Allow-Origin", r.headers)
        ok = self.app.ALLOWED_ORIGINS[0]
        r = self.http.get("/api/auth/config", headers={"Origin": ok})
        self.assertEqual(r.headers["Access-Control-Allow-Origin"], ok)

    def test_discord_callback_needs_our_state(self):
        r = self.http.get("/api/auth/discord/callback?code=abc&state=guess")
        self.assertIn("auth_error=discord_denied", r.headers["Location"])

    # -- sockets -----------------------------------------------------

    def test_socket_needs_a_session(self):
        self.assertFalse(self._socket("forged").is_connected())
        self.assertFalse(self.app.socketio.test_client(self.app.app).is_connected())

    def test_cannot_play_as_someone_else(self):
        a, b = self._socket(self._user("Ann")), self._socket(self._user("Bob"))
        code, room = self._table(a, solo=False)
        self._sit(a, code)
        b.emit("submit_action", {"room": code, "username": "Ann", "action": "stand"})
        self.assertIn("not at that table", self._last(b, "error")["message"])
        b.emit("join_room", {"room": code})
        for event in ("execute_deal", "clear_round", "submit_action"):
            b.emit(event, {"room": code, "username": "Ann", "action": "stand"})
            self.assertIn("seat", self._last(b, "error")["message"])
        b.emit("leave_table", {"room": code, "username": "Ann"})
        b.emit("sit_player", {"room": code, "username": "Ann", "seats": [2], "main_bet": 50})
        self.assertEqual([s.player.name for s in room.table.seats[:2]], ["Ann", "Bob"])

    def test_cannot_answer_insurance_for_another_seat(self):
        a, b = self._socket(self._user("Ann")), self._socket(self._user("Bob"))
        code, room = self._table(a, solo=False)
        b.emit("join_room", {"room": code})
        self._sit(a, code, [1])
        self._sit(b, code, [2])
        _stack(room.table, [('9', '♠'), ('9', '♥'), ('A', '♠'), ('8', '♠'), ('8', '♥'), ('5', '♠')])
        a.emit("execute_deal", {"room": code})
        b.emit("buy_insurance", {"room": code, "seat_number": 1, "wants_insurance": True})
        self.assertEqual(room.table.insurance_responses, {})

    def test_full_round_pays_and_records_the_right_account(self):
        token = self._user("Ann")
        a = self._socket(token)
        code, room = self._table(a)
        self._sit(a, code)
        _stack(room.table, [('10', '♠'), ('10', '♣'), ('9', '♠'), ('7', '♣')])
        a.emit("execute_deal", {"room": code})
        state = self._last(a, "state_update")
        self.assertEqual(state["dealerHand"]["cards"], ["10♣", "?"])
        self.assertTrue(28 <= state["turnSecondsLeft"] <= 30)
        a.emit("submit_action", {"room": code, "action": "stand"})
        self.assertEqual(self._balance("Ann"), 5100)
        self.assertEqual(self._get("/api/me/stats", token).get_json()["hands_won"], 1)

    def test_leaving_mid_hand_settles_the_bet(self):
        a = self._socket(self._user("Ann"))
        code, room = self._table(a)
        self._sit(a, code)
        _stack(room.table, [('10', '♠'), ('10', '♣'), ('8', '♠'), ('9', '♣')])
        a.emit("execute_deal", {"room": code})
        a.emit("leave_room", {"room": code})
        self.assertEqual((self._balance("Ann"), room.members, room.seated_humans()), (4900, {}, []))
        self.assertEqual(self._last(a, "profile"), {"username": "Ann", "balance": 4900})

    def test_one_table_at_a_time(self):
        a = self._socket(self._user("Ann"))
        first, room1 = self._table(a)
        self._sit(a, first)
        second, room2 = self._table(a)
        self._sit(a, second)
        self.assertEqual((room1.seated_humans(), room2.seated_humans()), ([], ["Ann"]))

    def test_rename_waits_until_you_stand_up(self):
        token = self._user("Ann")
        a = self._socket(token)
        code, room = self._table(a)
        self._sit(a, code)
        rename = lambda new: self.http.post("/api/account/rename", json={"new_username": new},
                                            headers={"Authorization": f"Bearer {token}"}).status_code
        self.assertEqual(rename("Annie"), 409)
        a.emit("leave_table", {"room": code})
        self.assertEqual((rename("Monte"), rename("Annie")), (409, 200))
        self._sit(a, code)                                 # same socket, new name
        self.assertEqual(room.seated_humans(), ["Annie"])

    def test_reload_works_without_a_seat_and_only_raises(self):
        poor, rich = self._socket(self._user("Poor", 0)), self._socket(self._user("Rich", 9000))
        for sock in (poor, rich):
            sock.emit("reload_bankroll", {})
        self.assertEqual((self._balance("Poor"), self._balance("Rich")), (5000, 9000))

    def test_malformed_events_are_harmless(self):
        a = self._socket(self._user("Ann"))
        code, room = self._table(a, settings="junk", bots="many", room_name=5)
        junk = (None, [], "x", {"room": 5}, {"room": code, "seats": 7, "main_bet": {}},
                {"room": code, "cut": "nan", "action": ["hit"], "seat_number": "x"})
        for event in ("create_room", "join_room", "sit_player", "execute_deal", "submit_action",
                      "buy_insurance", "clear_round", "leave_table", "reload_bankroll", "leave_room"):
            self.app.event_limit._buckets.clear()
            for payload in junk:
                a.emit(event, payload)
        self.assertTrue(a.is_connected())
        self.assertEqual(self._balance("Ann"), 5000)

    def test_event_flood_is_limited(self):
        a = self._socket(self._user("Ann"))
        for _ in range(60):
            a.emit("reload_bankroll", {})
        self.assertIn("Too fast", self._last(a, "error")["message"])

    # -- saving and restarts -----------------------------------------

    def _restart(self, code, room):
        self.app._tick(room, room.saved_at + 10 if room.saved_at > 0 else 10 ** 9)
        self.app.ACTIVE_ROOMS.clear()
        return self.app._open_room(code)

    def _mid_round(self):
        a = self._socket(self._user("Ann"))
        code, room = self._table(a)
        self._sit(a, code)
        _stack(room.table, [('10', '♠'), ('10', '♣'), ('8', '♠'), ('9', '♣')])
        a.emit("execute_deal", {"room": code})
        return a, code, room

    def test_round_survives_a_restart(self):
        a, code, room = self._mid_round()
        with patch.object(room, "advance", return_value=False):
            again = self._restart(code, room)
        self.assertIsNot(again, room)
        self.assertEqual(again.table.game_state, "playing")
        a.emit("join_room", {"room": code})
        a.emit("submit_action", {"room": code, "action": "stand"})
        self.assertEqual(self._balance("Ann"), 4900)

    def test_round_is_void_if_the_balance_moved_on(self):
        a, code, room = self._mid_round()
        user = self.app.User.query.filter_by(username="Ann").first()
        user.balance = 7000
        self.app.db.session.commit()
        with patch.object(room, "advance", return_value=False):
            again = self._restart(code, room)
        self.assertEqual((again.table.game_state, again.seated_humans()), ("betting", []))
        self.assertEqual(self._balance("Ann"), 7000)

    def test_idle_room_is_dropped_and_can_be_reopened(self):
        a = self._socket(self._user("Ann"))
        code, room = self._table(a)
        a.disconnect()
        now = room.empty_since
        self.app._tick(room, now + 1)
        self.assertIn(code, self.app.ACTIVE_ROOMS)
        self.app._tick(room, now + 700)
        self.assertNotIn(code, self.app.ACTIVE_ROOMS)
        self.assertIsNotNone(self.app._open_room(code))


# =====================================================================
# Asian Pontoon (PONTOON.md)
# =====================================================================

def pontoon_deal(player, up, rest=(), bet=100, balance=100000, seats=(1,)):
    """One player at a Pontoon table. `player` is one two-card hand per seat
    and `up` the dealer's only card. Strings like "7♠"."""
    card = lambda s: (s[:-1], s[-1])
    hands = [player] if isinstance(player[0], str) else player
    t = make_table({"variant": "pontoon"})
    t.add_player("P", list(seats), bet, 0, 0, current_balance=balance)
    seq = [card(h[0]) for h in hands] + [card(up)] + [card(h[1]) for h in hands]
    seq += [card(c) for c in rest]
    t.shoe.cards = [Card(*c) for c in seq] + Shoe(8, t.RANKS).cards
    t.shoe.cut_card_position = -10 ** 9
    t.deal_initial()
    return t, t.seats[0]


class TestPontoon(unittest.TestCase):

    def play(self, player, up, rest, *actions, insurance=False, bet=100):
        t, seat = pontoon_deal(player, up, rest, bet=bet)
        if t.game_state == "insurance":
            t.buy_insurance(1, insurance)
        for a in actions:
            self.assertIn(a, t._legal_actions(seat, seat.hands[t.current_hand_idx]))
            t.execute_action("P", a)
        return t, seat, seat.player.balance - 100000

    def test_shoe_has_no_tens_and_dealer_shows_one_card(self):
        t, seat = pontoon_deal(("9♠", "7♥"), "K♦")
        shoe = make_table({"variant": "pontoon"}).shoe
        self.assertEqual(len(shoe.cards), 8 * 48)
        self.assertFalse(any(c.rank == "10" for c in shoe.cards))
        self.assertEqual([str(c) for c in t.dealer_hand.cards], ["K♦"])
        self.assertEqual(t.view_for("P")["dealerHand"], {"cards": ["K♦"], "total": 10})

    def test_rules_are_fixed_whatever_the_settings_say(self):
        s = make_table({"variant": "pontoon", "numDecks": 2, "peekOnTen": True}).settings
        self.assertEqual((s["numDecks"], s["dealerHitsSoft17"], s["peekOnTen"]), (8, True, False))

    def test_side_bets_are_off(self):
        t = make_table({"variant": "pontoon"})
        t.add_player("P", [1], 100, 50, 50)
        self.assertEqual((t.seats[0].perfect_pairs_amount, t.seats[0].twentyone_plus_3_amount), (0, 0))

    def test_pontoon_pays_at_once_and_beats_a_dealer_pontoon(self):
        t, seat = pontoon_deal([("A♠", "K♥"), ("9♠", "9♥")], "K♦", ["A♣"], seats=(1, 2))
        self.assertEqual((seat.hands[0].outcome, seat.hands[0].payout), ("blackjack", 250))
        self.assertEqual(t.game_state, "playing")
        t.execute_action("P", "stand")
        self.assertTrue(t.dealer_hand.is_blackjack())
        self.assertEqual(seat.player.balance, 100000 + 150 - 100)

    def test_lone_pontoon_against_an_ace_skips_insurance(self):
        t, seat = pontoon_deal(("A♠", "K♥"), "A♦")
        self.assertEqual(t.game_state, "game_over")
        self.assertEqual(seat.player.balance, 100150)

    def test_player_21_wins_even_if_dealer_would_tie(self):
        t, seat, net = self.play(("9♠", "5♥"), "K♦", ["7♣"], "hit")
        self.assertEqual((t.game_state, net), ("game_over", 100))

    def test_bonus_21s(self):
        cases = [
            (("2♠", "3♥"), "9♦", ["4♣", "5♦", "7♦"], 150),
            (("2♠", "3♥"), "9♦", ["4♣", "2♦", "3♦", "7♦"], 200),
            (("2♠", "2♥"), "9♦", ["2♣", "2♦", "3♦", "3♣", "7♦"], 300),
            (("6♠", "7♥"), "9♦", ["8♣"], 150),
            (("8♥", "6♥"), "9♦", ["7♥"], 200),
            (("6♠", "7♠"), "9♦", ["8♠"], 300),
            (("7♠", "7♥"), "9♦", ["7♣"], 150),
            (("7♣", "7♣"), "9♦", ["7♣"], 200),
            (("7♠", "7♠"), "9♦", ["7♠"], 300),
            (("7♣", "7♣"), "7♦", ["7♣"], 200 + 5000),
            (("9♣", "5♣"), "7♦", ["7♣"], 100),
        ]
        for player, up, rest, want in cases:
            with self.subTest(player=player, rest=rest):
                _, seat, net = self.play(player, up, rest, *["hit"] * len(rest))
                self.assertEqual(net, want)

    def test_super_bonus_by_bet_size(self):
        for bet, extra in ((5, 0), (10, 1000), (99, 1000), (100, 5000)):
            _, _, net = self.play(("7♥", "7♥"), "7♦", ["7♥"], "hit", bet=bet)
            self.assertEqual(net, 2 * bet + extra)

    def test_no_bonus_after_doubling_or_split_super_bonus(self):
        _, _, net = self.play(("6♠", "7♠"), "9♦", ["8♠"], "double")
        self.assertEqual(net, 200)
        # Split 7s: suited 7-7-7 still pays 2:1, but not the super bonus.
        _, _, net = self.play(("7♥", "7♥"), "7♦", ["7♥", "K♠", "7♥", "K♣", "K♥"],
                              "split", "hit", "stand")
        self.assertEqual(net, 200 + 0)      # 17 v 17 pushes

    def test_aces_held_when_doubling_count_as_one(self):
        t, seat = pontoon_deal(("A♠", "7♥"), "6♦", ["2♣"])
        t.execute_action("P", "double")
        self.assertEqual(seat.hands[0].total(), 10)
        t, seat = pontoon_deal(("6♠", "4♥"), "6♦", ["A♣"])
        t.execute_action("P", "double")
        self.assertEqual(seat.hands[0].total(), 21)
        self.assertEqual(seat.player.balance, 100200)

    def test_rescue_after_a_double(self):
        t, seat, net = self.play(("6♠", "5♥"), "K♦", ["2♣"], "double", "rescue")
        self.assertEqual((net, seat.hands[0].outcome, len(t.dealer_hand.cards)), (-100, "loss", 1))

    def test_dealer_pontoon_returns_the_double(self):
        _, _, net = self.play(("6♠", "5♥"), "K♦", ["9♣", "A♦"], "double", "stand")
        self.assertEqual(net, -100)

    def test_dealer_pontoon_takes_busts_and_one_bet_per_live_hand(self):
        # 8s split: first hand busts after 8-6-K, second stands on 18.
        _, _, net = self.play(("8♠", "8♥"), "K♦", ["6♣", "K♠", "K♥", "A♦"],
                              "split", "hit", "stand")
        self.assertEqual(net, -200)

    def test_split_to_three_and_no_further(self):
        t, seat, _ = self.play(("8♠", "8♥"), "6♦", ["8♣", "8♦", "8♣", "8♥"], "split", "split")
        self.assertEqual(len(seat.hands), 3)
        self.assertNotIn("split", t._legal_actions(seat, seat.hands[0]))

    def test_split_aces_one_card_each_but_may_resplit(self):
        t, seat, _ = self.play(("A♠", "A♥"), "6♦", ["A♣", "5♦"], "split")
        self.assertEqual(t._legal_actions(seat, seat.hands[0]), {"stand", "split"})
        t, seat, _ = self.play(("A♠", "A♥"), "6♦", ["K♣", "5♦"], "split")
        self.assertEqual((seat.hands[0].outcome, seat.hands[0].payout), ("win", 200))
        self.assertEqual(t.game_state, "game_over")

    def test_surrender(self):
        _, _, net = self.play(("K♠", "6♥"), "K♦", ["9♣"], "surrender")
        self.assertEqual(net, -50)
        _, _, net = self.play(("K♠", "6♥"), "K♦", ["A♣"], "surrender")
        self.assertEqual(net, -100)
        t, seat = pontoon_deal(("K♠", "6♥"), "9♦")
        self.assertNotIn("surrender", t._legal_actions(seat, seat.hands[0]))

    def test_insurance_is_settled_by_the_dealers_draw(self):
        _, _, net = self.play(("K♠", "9♥"), "A♦", ["K♣"], "stand", insurance=True)
        self.assertEqual(net, -100 + 100)
        _, _, net = self.play(("K♠", "9♥"), "A♦", ["7♣"], "stand", insurance=True)
        self.assertEqual(net, 100 - 50)
        # The player busts: the dealer still draws one card for the insurance.
        t, _, net = self.play(("K♠", "6♥"), "A♦", ["K♥", "Q♣"], "hit", insurance=True)
        self.assertEqual((net, len(t.dealer_hand.cards)), (0, 2))

    def test_must_draw_below_12_even_on_timeout(self):
        t, seat = pontoon_deal(("2♠", "3♥"), "6♦", ["2♣", "9♦"])
        self.assertNotIn("stand", t._legal_actions(seat, seat.hands[0]))
        from rooms import Room
        room = Room("R", t, 0)
        room.join("sid", "P")
        room.leave("P")
        room.disconnect("sid", 0)
        room.advance(0)
        self.assertGreaterEqual(seat.hands[0].total() if seat.hands else 12, 12)
        self.assertEqual(t.game_state, "betting")
        self.assertFalse(t.round_mistakes)

    def test_snapshot_round_trip_after_a_double(self):
        t, seat, _ = self.play(("A♠", "7♥"), "6♦", ["2♣"], "double")
        r = restore_table(json.loads(json.dumps(t.to_snapshot())))
        self.assertEqual(r.to_snapshot(), t.to_snapshot())
        self.assertEqual(r.seats[0].hands[0].total(), 10)
        r.execute_action("P", "rescue")
        self.assertEqual(r.seats[0].player.balance, 99900)

    def test_count_balances_without_tens(self):
        t, _ = pontoon_deal(("9♠", "7♥"), "K♦")
        fresh = make_table({"variant": "pontoon"})
        self.assertEqual(fresh.running_count, -32)
        self.assertEqual(fresh.running_count + sum(hi_lo(c) for c in fresh.shoe.cards), 0)

    def test_every_offered_play_has_a_value_and_only_worse_ones_are_mistakes(self):
        t, seat = pontoon_deal(("K♠", "6♥"), "7♦")
        t.execute_action("P", "stand")
        m = t.round_mistakes[0]
        self.assertEqual((m["recommended_action"], m["variant"]), ("HIT", "pontoon"))
        t, seat = pontoon_deal(("K♠", "8♥"), "7♦")
        t.execute_action("P", "stand")
        self.assertEqual(t.round_mistakes, [])

    def test_money_invariant_over_many_rounds(self):
        from sim import run_sim
        r = run_sim(rounds=3000, seed=5, settings={"variant": "pontoon"})
        self.assertTrue(r["invariant_ok"], r)

    def test_bots_play_pontoon(self):
        app = _import_app()
        t = make_table({"variant": "pontoon"})
        app._seed_bots(t, 3)
        for _ in range(20):
            t.deal_initial()
            app._run_bots(t)
            self.assertEqual(t.game_state, "game_over")
            t.reset_round()
            app._run_bots(t)


# =====================================================================
# Spanish 21 (SPANISH21.md)
# =====================================================================

class TestSpanish21(unittest.TestCase):

    def play(self, player, dealer, rest, *actions, insurance=False, bet=100, settings=None):
        card = lambda s: Card(s[:-1], s[-1])
        t = make_table({"variant": "spanish21", **(settings or {})})
        t.add_player("P", [1], bet, 50, 50, current_balance=100000)
        seq = [player[0], dealer[0], player[1], dealer[1], *rest]
        t.shoe.cards = [card(c) for c in seq] + Shoe(6, t.RANKS).cards
        t.shoe.cut_card_position = -10 ** 9
        t.deal_initial()
        seat = t.seats[0]
        if t.game_state == "insurance":
            t.buy_insurance(1, insurance)
        for a in actions:
            self.assertIn(a, t._legal_actions(seat, seat.hands[t.current_hand_idx]))
            t.execute_action("P", a)
        return t, seat, seat.player.balance - 100000

    def test_settings(self):
        for given, decks in ((1, 6), (6, 6), (8, 8)):
            s = make_table({"variant": "spanish21", "numDecks": given, "dealerHitsSoft17": True}).settings
            self.assertEqual((s["numDecks"], s["dealerHitsSoft17"], s["peekOnTen"]), (decks, True, True))
        self.assertEqual(len(make_table({"variant": "spanish21"}).shoe.cards), 288)

    def test_hole_card_is_hidden_and_side_bets_are_off(self):
        t, _, net = self.play(("9♠", "7♥"), ("K♦", "8♣"), [])
        self.assertEqual(t.view_for("P")["dealerHand"]["cards"], ["K♦", "?"])
        self.assertEqual(net, -100)

    def test_blackjack_beats_a_dealer_blackjack(self):
        for up, hole in (("K♦", "A♣"), ("A♦", "K♣")):
            t, seat, net = self.play(("A♠", "K♥"), (up, hole), [])
            self.assertEqual((t.game_state, seat.hands[0].outcome, net), ("game_over", "blackjack", 150))

    def test_dealer_checks_under_a_picture_and_an_ace(self):
        t, _, net = self.play(("9♠", "7♥"), ("K♦", "A♣"), [])
        self.assertEqual((t.game_state, net), ("game_over", -100))
        t, _, net = self.play(("9♠", "7♥"), ("A♦", "K♣"), [], insurance=True)
        self.assertEqual((t.game_state, net), ("game_over", 0))
        t, _, net = self.play(("9♠", "7♥"), ("A♦", "9♣"), [], insurance=True)
        self.assertEqual((t.game_state, net), ("playing", -150))

    def test_player_21_always_wins_with_bonus(self):
        _, _, net = self.play(("9♠", "5♥"), ("9♦", "2♣"), ["7♣"], "hit")
        self.assertEqual(net, 100)
        _, _, net = self.play(("2♠", "3♥"), ("9♦", "2♣"), ["4♣", "5♦", "7♦"], *["hit"] * 3)
        self.assertEqual(net, 150)

    def test_super_bonus_by_bet_size(self):
        for bet, extra in ((4, 0), (5, 1000), (24, 1000), (25, 5000)):
            _, _, net = self.play(("7♥", "7♥"), ("7♦", "K♣"), ["7♥"], "hit", bet=bet)
            self.assertEqual(net, 2 * bet + extra)

    def test_double_after_a_hit_and_rescue(self):
        _, _, net = self.play(("2♠", "3♥"), ("6♦", "K♣"), ["6♣", "9♦", "9♠"], "hit", "double", "stand")
        self.assertEqual(net, 200)
        _, seat, net = self.play(("2♠", "3♥"), ("K♦", "9♣"), ["6♣", "2♦"], "hit", "double", "rescue")
        self.assertEqual((net, seat.hands[0].note), (-100, "Rescued"))

    def test_aces_stay_soft_when_doubling(self):
        _, seat, _ = self.play(("A♠", "7♥"), ("6♦", "K♣"), ["2♣"], "double")
        self.assertEqual(seat.hands[0].total(), 20)

    def test_doubling_needs_the_chips(self):
        t = make_table({"variant": "spanish21"})
        t.add_player("P", [1], 100, 0, 0, current_balance=150)
        t.shoe.cards = [Card(r, "♠") for r in ("5", "6", "4", "9")] + t.shoe.cards
        t.deal_initial()
        self.assertNotIn("double", t._legal_actions(t.seats[0], t.seats[0].hands[0]))

    def test_surrender_is_settled_at_once_against_any_card(self):
        t, _, net = self.play(("K♠", "6♥"), ("9♦", "9♣"), [], "surrender")
        self.assertEqual((net, len(t.dealer_hand.cards)), (-50, 2))
        t, seat, _ = self.play(("K♠", "2♥"), ("9♦", "9♣"), ["2♣"], "hit")
        self.assertNotIn("surrender", t._legal_actions(seat, seat.hands[0]))

    def test_split_aces_play_on_and_split_to_four(self):
        t, seat, _ = self.play(("A♠", "A♥"), ("6♦", "K♣"), ["A♣", "9♣", "A♦", "8♣", "5♣", "4♦"],
                               "split", "split", "split")
        self.assertEqual(len(seat.hands), 4)
        legal = t._legal_actions(seat, seat.hands[t.current_hand_idx])
        self.assertLessEqual({"hit", "stand", "double"}, legal)
        self.assertFalse(legal & {"split", "surrender"})

    def test_ace_and_picture_after_a_split_pays_even_money(self):
        _, seat, _ = self.play(("A♠", "A♥"), ("6♦", "K♣"), ["K♠", "5♦"], "split")
        self.assertEqual((seat.hands[0].outcome, seat.hands[0].payout), ("win", 200))

    def test_snapshot_round_trip(self):
        t, _, _ = self.play(("2♠", "3♥"), ("6♦", "K♣"), ["6♣", "2♦"], "hit", "double")
        r = restore_table(json.loads(json.dumps(t.to_snapshot())))
        self.assertEqual(r.to_snapshot(), t.to_snapshot())
        r.execute_action("P", "rescue")
        self.assertEqual(r.seats[0].player.balance, 99900)

    def test_money_invariant_over_many_rounds(self):
        from sim import run_sim
        result = run_sim(rounds=3000, seed=5, settings={"variant": "spanish21"})
        self.assertTrue(result["invariant_ok"], result)

    def test_bots_play_spanish_21(self):
        app = _import_app()
        t = make_table({"variant": "spanish21"})
        app._seed_bots(t, 3)
        for _ in range(20):
            t.deal_initial()
            app._run_bots(t)
            self.assertEqual(t.game_state, "game_over")
            t.reset_round()
            app._run_bots(t)


# =====================================================================
# British Pontoon (BRITISH_PONTOON.md)
# =====================================================================

class TestBritishPontoon(unittest.TestCase):

    def play(self, player, dealer, rest, *actions, balance=100000):
        card = lambda s: Card(s[:-1], s[-1])
        t = make_table({"variant": "british"})
        t.add_player("P", [1], 100, 50, 50, current_balance=balance)
        seq = [player[0], dealer[0], player[1], dealer[1], *rest]
        t.shoe.cards = [card(c) for c in seq] + Shoe(8, t.RANKS).cards
        t.shoe.cut_card_position = -10 ** 9
        t.deal_initial()
        seat = t.seats[0]
        for a in actions:
            self.assertIn(a, t._legal_actions(seat, seat.hands[t.current_hand_idx]))
            t.execute_action("P", a)
        return t, seat, seat.player.balance - balance

    def test_settings_are_fixed(self):
        s = make_table({"variant": "british", "numDecks": 2}).settings
        self.assertEqual((s["numDecks"], s["dealerHitsSoft17"]), (8, True))
        self.assertEqual(len(make_table(s).shoe.cards), 416)

    def test_nothing_about_the_dealer_leaks(self):
        t, _, _ = self.play(("9♠", "5♥"), ("A♦", "8♣"), [])
        self.assertEqual(t.game_state, "playing")         # no insurance: nobody sees the ace
        view = t.view_for("P")
        self.assertEqual(view["dealerHand"], {"cards": ["?", "?"], "total": 0})
        self.assertEqual(view["cardCounting"]["runningCount"], 1)     # 9 and 5 only
        shown = {k: v for k, v in view.items() if k != "seats"}
        self.assertNotIn("A♦", json.dumps(shown, ensure_ascii=False))
        self.assertNotIn("8♣", json.dumps(shown, ensure_ascii=False))
        other, _, _ = self.play(("9♠", "5♥"), ("6♦", "6♣"), [])
        self.assertEqual(other.view_for("P")["learnerPanel"], view["learnerPanel"])

    def test_dealer_pontoon_ends_the_round_and_beats_a_pontoon(self):
        t, _, net = self.play(("A♠", "K♥"), ("K♦", "A♣"), [])
        self.assertEqual((t.game_state, net), ("game_over", -100))

    def test_pontoon_pays_two_to_one(self):
        _, seat, net = self.play(("A♠", "K♥"), ("K♦", "9♣"), [])
        self.assertEqual((net, seat.hands[0].outcome), (200, "blackjack"))

    def test_must_act_below_15(self):
        t, seat, _ = self.play(("9♠", "5♥"), ("K♦", "9♣"), [])
        self.assertEqual(t._legal_actions(seat, seat.hands[0]), {"hit", "double"})
        self.assertEqual(t.default_action(), "hit")
        t, seat, _ = self.play(("9♠", "6♥"), ("K♦", "9♣"), [])
        self.assertIn("stand", t._legal_actions(seat, seat.hands[0]))

    def test_dealer_wins_ties(self):
        _, _, net = self.play(("K♠", "9♥"), ("K♦", "9♣"), [], "stand")
        self.assertEqual(net, -100)
        _, _, net = self.play(("K♠", "J♥"), ("K♦", "9♣"), [], "stand")
        self.assertEqual(net, 100)

    def test_five_card_trick(self):
        cards = ["2♣", "3♦", "4♦"]
        _, seat, net = self.play(("2♠", "3♥"), ("K♦", "J♣"), cards, *["hit"] * 3)
        self.assertEqual((net, seat.hands[0].note), (200, "Five-card trick pays 2:1"))
        _, _, net = self.play(("2♠", "3♥"), ("K♦", "J♣"), cards, "hit", "hit", "double")
        self.assertEqual(net, 400)

    def test_dealer_five_card_trick_beats_everything_left(self):
        # Dealer 2-2-2-3-4 = 13 stops at five cards.
        _, _, net = self.play(("K♠", "J♥"), ("2♦", "2♣"), ["2♥", "3♦", "4♣"], "stand")
        self.assertEqual(net, -100)
        t, _, net = self.play(("A♠", "K♥"), ("2♦", "2♣"), ["2♥", "3♦", "4♣"])
        self.assertEqual((net, len(t.dealer_hand.cards)), (200, 2))

    def test_buy_once_then_twist(self):
        t, seat, net = self.play(("6♠", "5♥"), ("K♦", "9♣"), ["2♣", "7♣"], "double")
        self.assertEqual(t._legal_actions(seat, seat.hands[0]), {"hit"})      # 13
        t.execute_action("P", "hit")                                          # 20
        self.assertEqual(t._legal_actions(seat, seat.hands[0]), {"hit", "stand"})
        t.execute_action("P", "stand")
        self.assertEqual(seat.player.balance, 100200)

    def test_soft_21_may_draw_but_hard_21_is_done(self):
        t, seat, _ = self.play(("A♠", "5♥"), ("K♦", "9♣"), ["5♣"], "hit")
        self.assertEqual(seat.hands[0].total(), 21)
        self.assertEqual(t._legal_actions(seat, seat.hands[0]), {"hit", "stand", "double"})
        t, _, net = self.play(("K♠", "5♥"), ("K♦", "9♣"), ["6♣"], "hit")
        self.assertEqual((t.game_state, net), ("game_over", 100))

    def test_split_to_three_and_split_pontoon(self):
        t, seat, _ = self.play(("A♠", "A♥"), ("K♦", "9♣"), ["A♣", "K♥", "A♦", "5♣"], "split", "split")
        self.assertEqual(len(seat.hands), 3)
        self.assertNotIn("split", t._legal_actions(seat, seat.hands[t.current_hand_idx]))
        t, seat, _ = self.play(("A♠", "A♥"), ("K♦", "9♣"), ["Q♣", "K♥"], "split")
        self.assertEqual((t.game_state, seat.player.balance), ("game_over", 100400))

    def test_review_does_not_name_a_dealer_card(self):
        t, _, _ = self.play(("K♠", "J♥"), ("K♦", "9♣"), ["9♣"], "hit")
        m = t.round_mistakes[0]
        self.assertEqual((m["recommended_action"], m["dealer_upcard"], m["variant"]), ("STAND", None, "british"))

    def test_snapshot_round_trip(self):
        t, _, _ = self.play(("6♠", "5♥"), ("K♦", "9♣"), ["2♣", "7♣"], "double")
        r = restore_table(json.loads(json.dumps(t.to_snapshot())))
        self.assertEqual(r.to_snapshot(), t.to_snapshot())
        self.assertEqual(r._legal_actions(r.seats[0], r.seats[0].hands[0]), {"hit"})

    def test_solver_matches_the_published_strategy(self):
        # Arnold Snyder, "How to Play Pontoon": plays with 2, 3 and 4 cards.
        from british_pontoon import CHART
        hard = {20: "S S S", 18: "S S S", 17: "S S H", 16: "S S D", 15: "S S D", 14: "H H D",
                12: "H H D", 11: "D D D", 10: "D D D", 9: "H D D", 8: "H H D", 7: "H H -"}
        soft = {20: "S D D", 19: "S D D", 18: "H H D", 17: "H H D", 14: "H H D"}
        self.assertEqual({t: CHART["hard"][str(t)] for t in hard}, hard)
        self.assertEqual({t: CHART["soft"][str(t)] for t in soft}, soft)
        self.assertEqual([r for r, p in CHART["pairs"].items() if p == "P"], ["A", "8"])

    def test_stored_chart_matches_the_solver(self):
        import british_solver
        import build_charts
        with open(build_charts.BRITISH_PATH, encoding="utf-8") as f:
            stored = json.load(f)
        self.assertEqual(stored, british_solver.chart())
        with open(build_charts.JS_PATH, encoding="utf-8") as f:
            self.assertIn(f"export const BRITISH_CHART = {json.dumps(stored, indent=1)}\n", f.read())

    def test_money_invariant_over_many_rounds(self):
        from sim import run_sim
        result = run_sim(rounds=5000, seed=5, settings={"variant": "british"})
        self.assertTrue(result["invariant_ok"], result)

    def test_bots_play(self):
        app = _import_app()
        t = make_table({"variant": "british"})
        app._seed_bots(t, 3)
        for _ in range(30):
            t.deal_initial()
            app._run_bots(t)
            self.assertEqual(t.game_state, "game_over")
            t.reset_round()
            app._run_bots(t)


# =====================================================================
# Free Bet Blackjack (FREE_BET.md)
# =====================================================================

class TestFreeBet(unittest.TestCase):

    def play(self, player, dealer, rest, *actions, balance=100000, settings=None):
        card = lambda s: Card(s[:-1], s[-1])
        t = make_table({"variant": "freebet", **(settings or {})})
        t.add_player("P", [1], 100, 0, 0, current_balance=balance)
        seq = [player[0], dealer[0], player[1], dealer[1], *rest]
        t.shoe.cards = [card(c) for c in seq] + Shoe(6, t.RANKS).cards
        t.shoe.cut_card_position = -10 ** 9
        t.deal_initial()
        seat = t.seats[0]
        for a in actions:
            self.assertIn(a, t._legal_actions(seat, seat.hands[t.current_hand_idx]))
            t.execute_action("P", a)
        return t, seat, seat.player.balance - balance

    def test_free_double_win_loss_and_push(self):
        for dealer, net in (("8♣", 200), ("K♣", -100), ("9♣", 0)):
            hand_total = {"8♣": "8♠", "K♣": "8♠", "9♣": "8♠"}[dealer]     # 11 + 8 = 19
            _, seat, got = self.play(("6♠", "5♥"), ("K♦", dealer), [hand_total], "double")
            self.assertEqual((got, seat.hands[0].bet, seat.hands[0].free), (net, 100, 100))

    def test_only_hard_9_to_11_doubles_free(self):
        t, seat, _ = self.play(("5♠", "4♥"), ("K♦", "9♣"), [])
        self.assertEqual(t.to_json()["seats"][0]["hands"][0]["freePlays"], ["double"])
        t, seat, _ = self.play(("A♠", "6♥"), ("5♦", "9♣"), ["3♣", "6♦"], "double")
        self.assertEqual((seat.hands[0].bet, seat.hands[0].free), (200, 0))
        t, seat, _ = self.play(("4♠", "4♥"), ("5♦", "9♣"), [])
        self.assertEqual(t._free_plays(seat.hands[0]), {"split"})

    def test_free_split_costs_nothing(self):
        # 18 and 18 against 19, then against 17.
        for hole, net in (("9♣", -100), ("7♣", 200)):
            _, seat, got = self.play(("8♠", "8♥"), ("K♦", hole), ["K♠", "K♥"],
                                     "split", "stand", "stand")
            self.assertEqual((got, [(h.bet, h.free) for h in seat.hands]), (net, [(100, 0), (0, 100)]))

    def test_free_double_on_a_free_hand(self):
        _, seat, net = self.play(("8♠", "8♥"), ("K♦", "7♣"), ["K♠", "3♥", "K♣"],
                                 "split", "stand", "double")
        self.assertEqual((net, seat.hands[1].bet, seat.hands[1].free), (300, 0, 200))

    def test_paid_double_on_a_free_hand(self):
        _, seat, net = self.play(("6♠", "6♥"), ("5♦", "K♣"), ["K♠", "A♥", "4♣", "2♦"],
                                 "split", "stand", "double")
        self.assertEqual((seat.hands[1].bet, seat.hands[1].free), (100, 100))
        self.assertEqual(net, -100 + 200)              # 16 loses to 17; soft 21 wins both chips

    def test_free_plays_need_no_chips_but_paid_ones_do(self):
        t, seat, _ = self.play(("6♠", "5♥"), ("K♦", "9♣"), [], balance=100)
        self.assertIn("double", t._legal_actions(seat, seat.hands[0]))
        t, seat, _ = self.play(("8♠", "8♥"), ("K♦", "9♣"), ["K♠", "A♥"], "split", "stand", balance=100)
        self.assertNotIn("double", t._legal_actions(seat, seat.hands[1]))
        t, seat, _ = self.play(("K♠", "Q♥"), ("5♦", "9♣"), [], balance=100)
        self.assertNotIn("split", t._legal_actions(seat, seat.hands[0]))

    def test_tens_split_with_the_players_money(self):
        _, seat, _ = self.play(("K♠", "Q♥"), ("5♦", "9♣"), ["9♠", "8♥"], "split")
        self.assertEqual([(h.bet, h.free) for h in seat.hands], [(100, 0), (100, 0)])

    def test_dealer_22_pushes_but_blackjack_and_busts_do_not_change(self):
        _, seat, net = self.play(("K♠", "Q♥"), ("K♦", "6♣"), ["6♠"], "stand")
        self.assertEqual((net, seat.hands[0].outcome, seat.hands[0].note), (0, "push", "Dealer 22 pushes"))
        _, _, net = self.play(("K♠", "Q♥"), ("K♦", "6♣"), ["7♠"], "stand")
        self.assertEqual(net, 100)                     # 23 is an ordinary bust
        _, _, net = self.play(("K♠", "6♥"), ("K♦", "6♣"), ["9♠"], "hit")
        self.assertEqual(net, -100)
        _, _, net = self.play(("A♠", "K♥"), ("K♦", "6♣"), ["6♠"])
        self.assertEqual(net, 150)

    def test_split_aces_one_card_but_may_split_again(self):
        t, seat, _ = self.play(("A♠", "A♥"), ("K♦", "9♣"), ["A♣", "5♣"], "split")
        self.assertEqual(t._legal_actions(seat, seat.hands[0]), {"stand", "split"})
        t.execute_action("P", "split")
        self.assertEqual([h.bet for h in seat.hands], [100, 0, 0])
        self.assertEqual([h.free for h in seat.hands], [0, 100, 100])

    def test_dealer_checks_under_a_ten(self):
        t, _, net = self.play(("8♠", "8♥"), ("K♦", "A♣"), [])
        self.assertEqual((t.game_state, net), ("game_over", -100))

    def test_review_knows_the_hand_was_free(self):
        t, _, _ = self.play(("8♠", "8♥"), ("7♦", "K♣"), ["K♠", "9♥"], "split", "stand", "stand")
        m, = t.round_mistakes                          # a free 17 hits against a 7
        self.assertEqual((m["recommended_action"], m["free_hand"], m["cards"]), ("HIT", True, ["8♥", "9♥"]))
        t, _, _ = self.play(("6♠", "5♥"), ("7♦", "K♣"), ["9♥"], "hit", "stand")
        m = t.round_mistakes[0]
        self.assertEqual((m["recommended_action"], m["free_hand"], m["free_plays"]), ("DOUBLE", False, ["double"]))

    def test_snapshot_round_trip(self):
        t, _, _ = self.play(("8♠", "8♥"), ("K♦", "7♣"), ["K♠", "3♥"], "split", "stand")
        r = restore_table(json.loads(json.dumps(t.to_snapshot())))
        self.assertEqual(r.to_snapshot(), t.to_snapshot())
        self.assertEqual(r.seats[0].hands[1].free, 100)

    def test_money_invariant_over_many_rounds(self):
        from sim import run_sim
        result = run_sim(rounds=1500, seed=5, settings={"variant": "freebet"})
        self.assertTrue(result["invariant_ok"], result)

    def test_bots_play(self):
        app = _import_app()
        t = make_table({"variant": "freebet"})
        app._seed_bots(t, 3)
        for _ in range(15):
            t.deal_initial()
            app._run_bots(t)
            self.assertEqual(t.game_state, "game_over")
            t.reset_round()
            app._run_bots(t)


class TestFreeBetSolver(unittest.TestCase):

    def test_stored_chart_matches_the_solver(self):
        import build_charts
        with open(build_charts.FREE_BET_PATH, encoding="utf-8") as f:
            stored = json.load(f)
        self.assertEqual({"6-H17": stored["6-H17"]}, build_charts.free_bet_charts(games=("6-H17",)))
        with open(build_charts.JS_PATH, encoding="utf-8") as f:
            self.assertIn(f"export const FREE_BET_CHARTS = {json.dumps(stored, indent=1)}\n", f.read())

    def test_edges_are_close_to_the_published_figures(self):
        from free_bet import CHARTS
        # Wizard of Odds: 1.04%, and 0.31 points less when the dealer stands on soft 17.
        self.assertAlmostEqual(CHARTS["6-H17"]["houseEdgePct"], 1.04, delta=0.04)
        self.assertAlmostEqual(CHARTS["6-H17"]["houseEdgePct"] - CHARTS["6-S17"]["houseEdgePct"],
                               0.31, delta=0.01)


# =====================================================================
# Blackjack Switch (BLACKJACK_SWITCH.md)
# =====================================================================

class TestSwitch(unittest.TestCase):

    def play(self, first, second, dealer, rest, *actions, balance=100000, settings=None):
        card = lambda s: Card(s[:-1], s[-1])
        t = make_table({"variant": "switch", **(settings or {})})
        t.add_player("P", [1], 100, 50, 50, current_balance=balance)
        seq = [first[0], second[0], dealer[0], first[1], second[1], dealer[1], *rest]
        t.shoe.cards = [card(c) for c in seq] + Shoe(6, t.RANKS).cards
        t.shoe.cut_card_position = -10 ** 9
        t.deal_initial()
        seat = t.seats[0]
        for a in actions:
            self.assertIn(a, t._legal_actions(seat, seat.hands[t.current_hand_idx]))
            t.execute_action("P", a)
        return t, seat, seat.player.balance - balance

    def cards(self, seat):
        return [[c.rank for c in h.cards] for h in seat.hands]

    def test_two_bets_and_no_side_bets(self):
        _, seat, net = self.play(("K♠", "6♥"), ("5♠", "J♥"), ("6♦", "9♣"), [])
        self.assertEqual((net, [h.bet for h in seat.hands]), (-200, [100, 100]))
        t = make_table({"variant": "switch"})
        t.add_player("P", [1], 100, 0, 0, current_balance=199)
        self.assertFalse(t.seats[0].occupied)

    def test_switch_swaps_the_second_cards(self):
        t, seat, _ = self.play(("K♠", "6♥"), ("5♠", "J♥"), ("6♦", "9♣"), [], "switch")
        self.assertEqual(self.cards(seat), [["K", "J"], ["5", "6"]])
        self.assertIn("double", t._legal_actions(seat, seat.hands[0]))

    def test_the_choice_comes_first_and_only_once(self):
        t, seat, _ = self.play(("K♠", "6♥"), ("5♠", "J♥"), ("6♦", "9♣"), [])
        self.assertEqual(t._legal_actions(seat, seat.hands[0]), {"switch", "keep"})
        self.assertEqual(t._legal_actions(seat, seat.hands[1]), set())
        self.assertEqual(t.default_action(), "keep")
        t.execute_action("P", "hit")
        self.assertEqual(self.cards(seat), [["K", "6"], ["5", "J"]])
        t.execute_action("P", "keep")
        self.assertEqual(t.default_action(), "stand")
        t.execute_action("P", "switch")
        self.assertEqual(self.cards(seat), [["K", "6"], ["5", "J"]])

    def test_no_choice_when_it_changes_nothing(self):
        for first, second in ((("K♠", "6♥"), ("5♠", "6♦")), (("K♠", "6♥"), ("Q♠", "5♦"))):
            t, seat, _ = self.play(first, second, ("6♦", "9♣"), [])
            self.assertIn("hit", t._legal_actions(seat, seat.hands[0]))

    def test_dealt_blackjack_pays_even_money_and_beats_22(self):
        # 20 v 22 is a push, so only the blackjack's 100 is won.
        _, seat, net = self.play(("A♠", "K♥"), ("Q♠", "J♥"), ("6♦", "K♣"), ["6♣"], "stand")
        self.assertEqual((net, seat.hands[0].outcome, seat.hands[1].note), (100, "blackjack", "Dealer 22 pushes"))

    def test_a_blackjack_can_be_switched_away(self):
        t, seat, _ = self.play(("A♠", "K♥"), ("J♠", "A♥"), ("6♦", "K♣"), [])
        self.assertEqual(t._legal_actions(seat, seat.hands[0]), {"switch", "keep"})

    def test_switched_21_is_not_a_blackjack(self):
        # A-K made by the switch: 21, which a dealer 22 pushes.
        _, seat, net = self.play(("A♠", "5♥"), ("9♠", "K♥"), ("6♦", "K♣"), ["6♣"], "switch", "stand")
        self.assertEqual(self.cards(seat), [["A", "K"], ["9", "5"]])
        self.assertFalse(seat.hands[0].is_blackjack())
        self.assertEqual((net, seat.hands[0].outcome), (0, "push"))

    def test_dealer_blackjack_takes_both_bets_before_the_switch(self):
        t, _, net = self.play(("9♠", "K♥"), ("5♠", "6♥"), ("K♦", "A♣"), [])
        self.assertEqual((t.game_state, net), ("game_over", -200))
        _, _, net = self.play(("A♠", "K♥"), ("5♠", "6♥"), ("K♦", "A♣"), [])
        self.assertEqual(net, -100)

    def test_insurance_covers_both_bets(self):
        t, seat, _ = self.play(("9♠", "K♥"), ("5♠", "6♥"), ("A♦", "K♣"), [])
        self.assertEqual(t.to_json()["seats"][0]["insuranceCost"], 100)
        t.buy_insurance(1, True)
        self.assertEqual(seat.player.balance, 100000)

    def test_each_dealt_hand_splits_up_to_four(self):
        t, seat, _ = self.play(("8♠", "3♥"), ("8♥", "8♦"), ("6♦", "9♣"),
                               ["8♣", "2♠", "8♠", "2♥", "8♦", "2♣"], "stand")
        for hands in (3, 4, 5):
            t.execute_action("P", "split")
            self.assertEqual(len(seat.hands), hands)
        self.assertEqual([h.start for h in seat.hands], [0, 1, 1, 1, 1])
        self.assertNotIn("split", t._legal_actions(seat, seat.hands[1]))

    def test_split_aces_get_one_card_and_no_second_split(self):
        t, seat, _ = self.play(("A♠", "9♥"), ("K♠", "A♥"), ("6♦", "9♣"), ["A♣", "5♣"], "switch", "split")
        self.assertEqual((t.current_hand_idx, self.cards(seat)), (2, [["A", "A"], ["A", "5"], ["K", "9"]]))

    def test_every_seat_gets_its_own_choice(self):
        t = make_table({"variant": "switch"})
        t.add_player("P", [1, 2], 100, 0, 0)
        cards = ["K♠", "5♠", "9♠", "7♠", "6♦", "6♥", "J♥", "2♥", "K♥", "9♣"]
        t.shoe.cards = [Card(c[:-1], c[-1]) for c in cards] + Shoe(6, t.RANKS).cards
        t.deal_initial()
        for a in ("keep", "stand", "stand"):
            t.execute_action("P", a)
        self.assertEqual(t.current_seat_turn_idx, 1)
        self.assertEqual(t._legal_actions(t.seats[1], t.seats[1].hands[0]), {"switch", "keep"})

    def test_bad_switches_are_reviewed(self):
        # 16 and 15 or 20 and 11: keeping is a large mistake.
        t, _, _ = self.play(("K♠", "6♥"), ("5♠", "J♥"), ("6♦", "9♣"), ["5♦"], "keep", "stand", "stand")
        m = t.round_mistakes[0]
        self.assertEqual((m["recommended_action"], m["user_action"], m["hand_outcome"]), ("SWITCH", "KEEP", "LOSS"))
        self.assertEqual(m["switch_hands"]["switch"], [["K♠", "J♥"], ["5♠", "6♥"]])
        self.assertGreater(m["ev_loss"], 1)

    def test_snapshot_round_trip(self):
        for actions in ((), ("switch",)):
            t, _, _ = self.play(("A♠", "5♥"), ("9♠", "K♥"), ("6♦", "K♣"), ["6♣"], *actions)
            r = restore_table(json.loads(json.dumps(t.to_snapshot())))
            self.assertEqual(r.to_snapshot(), t.to_snapshot())
            self.assertEqual(r.seats[0].hands[0].choice, t.seats[0].hands[0].choice)

    def test_money_invariant_over_many_rounds(self):
        from sim import run_sim
        result = run_sim(rounds=800, seed=5, settings={"variant": "switch"})
        self.assertTrue(result["invariant_ok"], result)

    def test_bots_play(self):
        app = _import_app()
        t = make_table({"variant": "switch"})
        app._seed_bots(t, 3)
        for _ in range(10):
            t.deal_initial()
            app._run_bots(t)
            self.assertEqual(t.game_state, "game_over")
            t.reset_round()
            app._run_bots(t)


class TestSwitchSolver(unittest.TestCase):

    @staticmethod
    def stored():
        import build_charts
        with open(build_charts.SWITCH_PATH, encoding="utf-8") as f:
            return json.load(f)

    def check_column(self, up):
        import switch_solver
        c = self.stored()["6-H17"]
        i = switch_solver.UPCARDS.index(up)
        _, _, values, chart = switch_solver.chart_part(switch_solver.rules(6, True), up)
        self.assertEqual({f"{a},{b}": round(10000 * v) for (a, b), v in values.items()},
                         {hand: int(row.split()[i]) for hand, row in c["values"].items()})
        for kind, rows in chart.items():
            self.assertEqual(rows, {row: codes[i] for row, codes in c[kind].items()})

    def test_edges_and_points_follow_from_the_stored_values(self):
        import build_charts
        import switch_solver
        with open(build_charts.JS_PATH, encoding="utf-8") as f:
            self.assertIn(f"export const SWITCH_CHARTS = {json.dumps(self.stored(), indent=1)}\n", f.read())
        c = self.stored()["6-H17"]
        limits = switch_solver.rules(6, True)
        values = {up: {tuple(map(int, h.split(","))): int(row.split()[i]) / 10000
                       for h, row in c["values"].items()}
                  for i, up in enumerate(switch_solver.UPCARDS)}
        table = {row: list(map(int, p.split())) for row, p in c["points"].items()}
        edge = -100 * sum(switch_solver.edge_for_upcard(limits, up, values[up]) for up in values)
        by_points = -100 * sum(switch_solver.edge_by_points(limits, up, values[up], table) for up in values)
        self.assertAlmostEqual(edge, c["houseEdgePct"], delta=0.003)
        self.assertAlmostEqual(by_points, c["pointsEdgePct"], delta=0.003)
        # Wizard of Odds: 0.58%.
        self.assertAlmostEqual(c["houseEdgePct"], 0.58, delta=0.05)

    def test_hand_values_match_the_published_ones(self):
        # Wizard of Odds, Switch appendix 1, against 2..10 and an ace.
        values = self.stored()["8-H17"]["values"]
        for hand, published in {
            "10,10": (0.4829, 0.5466, 0.5594, 0.5752, 0.5873, 0.7077, 0.7307, 0.7001, 0.5009, 0.5472),
            "8,8": (-0.2984, -0.0946, -0.0146, 0.0627, 0.1461, 0.1814, -0.1555, -0.5026, -0.5576, -0.5595),
            "4,4": (-0.1692, -0.0884, -0.0522, -0.0160, 0.0196, 0.0359, -0.1041, -0.2525, -0.2912, -0.3049),
            "1,7": (-0.0401, 0.0439, 0.0752, 0.1168, 0.1779, 0.3364, 0.0473, -0.1433, -0.1884, -0.2023),
        }.items():
            for ours, theirs in zip(values[hand].split(), published):
                self.assertAlmostEqual(int(ours) / 10000, theirs, delta=0.003)


def _add_switch_columns():
    for up in (2, 3, 4, 5, 6, 7, 8, 9, 10, 1):
        setattr(TestSwitchSolver, f"test_stored_column_{up}", lambda self, up=up: self.check_column(up))


_add_switch_columns()


class TestNoTensCharts(unittest.TestCase):

    def test_stored_charts_match_the_solver(self):
        import build_charts
        with open(build_charts.NO_TENS_PATH, encoding="utf-8") as f:
            stored = json.load(f)
        games = ("pontoon", "spanish21-6-S17")
        self.assertEqual({g: stored[g] for g in games}, build_charts.no_tens_charts(games=games))
        with open(build_charts.JS_PATH, encoding="utf-8") as f:
            self.assertIn(f"export const NO_TENS_CHARTS = {json.dumps(stored, indent=1)}\n", f.read())

    def test_edges_are_close_to_the_published_figures(self):
        from no_tens import CHARTS
        published = {"pontoon": 0.49, "spanish21-6-S17": 0.37, "spanish21-8-S17": 0.38,
                     "spanish21-6-H17": 0.78, "spanish21-8-H17": 0.80}
        for game, edge in published.items():
            self.assertAlmostEqual(CHARTS[game]["houseEdgePct"], edge, delta=0.03, msg=game)

    def test_unknown_variant_is_classic(self):
        for junk in ("poker", ["x"], None, 3):
            self.assertIs(type(make_table({"variant": junk})), Table)


if __name__ == '__main__':
    unittest.main(verbosity=2)
