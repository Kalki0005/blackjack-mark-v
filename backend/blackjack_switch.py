"""
Blackjack Switch (rules: BLACKJACK_SWITCH.md).

Every seat gets two hands with equal bets and may swap their second cards before
playing them. In return blackjack pays 1:1 and a dealer 22 pushes.
"""

import json
import os

import switch_solver as solver
from game import Hand
from push22 import Push22Table, card_values, chart_key
from solver import Result

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "switch_charts.json"), encoding="utf-8") as _f:
    CHARTS = json.load(_f)
# {chart key: {(a, b): [EV against 2..10, A]}}, ace = 1, a <= b
VALUES = {key: {tuple(map(int, hand.split(","))): [int(v) / 10000 for v in row.split()]
                for hand, row in c["values"].items()} for key, c in CHARTS.items()}


class SwitchHand(Hand):
    SAVED = ("choice", "start")

    def __init__(self, bet=0):
        super().__init__(bet)
        self.choice = None       # None until decided, then "keep" or "switch"

    def is_blackjack(self):
        return super().is_blackjack() and self.choice != "switch"


class SwitchTable(Push22Table):
    VARIANT = "switch"
    SOLVER = solver
    CHARTS = CHARTS
    HAND = SwitchHand
    STARTING_HANDS = 2
    CARDS_RESERVED_PER_HAND = 8
    ACTIONS = Push22Table.ACTIONS + ("switch", "keep")

    def add_player(self, player_name, seat_numbers, main_bet, pp_bet, t3_bet,
                   current_balance=5000):
        # Perfect Pairs and 21+3 are for one hand, so there are no side bets.
        super().add_player(player_name, seat_numbers, main_bet, 0, 0, current_balance)

    # -- the switch ----------------------------------------------------------

    def _open_choice(self, seat):
        first, second = seat.hands[0], seat.hands[1]
        if first.choice is not None:
            return False
        # Swapping equal cards, or behind equal cards, gives the same two hands.
        if any(a.value() == b.value() for a, b in zip(first.cards, second.cards)):
            first.choice = second.choice = "keep"
            return False
        return True

    def _choosing(self, seat):
        return (self.game_state == "playing" and len(seat.hands) > 1
                and seat.hands[0].choice is None)

    def _legal_actions(self, seat, hand):
        if self._choosing(seat):
            return {"switch", "keep"} if hand is seat.hands[0] else set()
        return super()._legal_actions(seat, hand)

    def default_action(self):
        if self.game_state == "playing" and self.current_seat_turn_idx < len(self.active_seat_numbers):
            seat = self.seats[self.active_seat_numbers[self.current_seat_turn_idx] - 1]
            if self._choosing(seat):
                return "keep"
        return super().default_action()

    def _special_action(self, action, seat, hand):
        first, second = seat.hands[0], seat.hands[1]
        if action == "switch":
            first.cards[1], second.cards[1] = second.cards[1], first.cards[1]
        first.choice = second.choice = action
        totals = f"{first.total()} and {second.total()}"
        self.log(f"S{seat.number} {'switches: now' if action == 'switch' else 'keeps'} {totals}.")
        self.skip_unplayable_hands()

    # -- splitting: up to four hands from each dealt hand ----------------------

    def _hand_count(self, seat, hand):
        return sum(h.start == hand.start for h in seat.hands)

    def _stake_split(self, seat, hand):
        new = super()._stake_split(seat, hand)
        new.choice, new.start = hand.choice, hand.start
        return new

    # -- settling ----------------------------------------------------------

    def _judge(self, hand):
        if hand.is_blackjack() and not self.dealer_hand.is_blackjack():
            return "blackjack", hand.bet * 2, f"Blackjack! +${hand.bet * 2}"
        return super()._judge(hand)

    def _mistake_outcome(self, seat, hand, mistake):
        if "switch_hands" not in mistake:
            return hand.outcome
        net = sum(h.payout - h.bet for h in seat.hands)
        return "win" if net > 0 else "loss" if net < 0 else "push"

    # -- advice and grading --------------------------------------------------

    def _chart_for(self, hand):
        return self._charts

    def _worth(self, cards, upcard, dealt):
        """What a two-card hand is worth, in bets."""
        pair = tuple(sorted(1 if c.rank == 'A' else c.value() for c in cards))
        if dealt and pair == (1, 10):
            return solver.NATURAL.ev
        key = chart_key(self.settings["numDecks"], self.settings["dealerHitsSoft17"])
        return VALUES[key][pair][upcard.value() - 2]

    def _play_values(self, seat, hand, upcard):
        if self._choosing(seat):
            keep, switch = solver.pairings(seat.hands[0].cards, seat.hands[1].cards)
            # Two hands at once: an average result, but no single chance of winning.
            return {"keep": Result(sum(self._worth(h, upcard, True) for h in keep), None, None, None),
                    "switch": Result(sum(self._worth(h, upcard, False) for h in switch), None, None, None)}
        return solver.evaluate(self._limits, card_values(hand), upcard.value(),
                               self._legal_actions(seat, hand), self._hand_count(seat, hand))

    def _is_mistake(self, hand, upcard, action, ev_loss):
        if action in ("switch", "keep"):
            return ev_loss >= self.CHART_ALLOWANCE      # closer than anyone can judge
        return super()._is_mistake(hand, upcard, action, ev_loss)

    def _grade_action(self, seat, hand, upcard, action):
        mistake = super()._grade_action(seat, hand, upcard, action)
        if mistake and action in ("switch", "keep"):
            keep, switch = solver.pairings(seat.hands[0].cards, seat.hands[1].cards)
            mistake["is_pair"] = False
            mistake["switch_hands"] = {name: [[str(c) for c in h] for h in way]
                                       for name, way in (("keep", keep), ("switch", switch))}
        return mistake

    def _special_reason(self, hand, upcard, suggestion):
        if suggestion in ("switch", "keep"):
            seat = self.seats[self.active_seat_numbers[self.current_seat_turn_idx] - 1]
            values = self._play_values(seat, hand, upcard)
            gap = abs(values["switch"].ev - values["keep"].ev)
            if gap < self.CHART_ALLOWANCE:
                return "Very close: both ways are worth about the same."
            return (f"{'Switching' if suggestion == 'switch' else 'Keeping these hands'} "
                    f"is worth {gap:.0%} of a bet more.")
        if suggestion == "stand" and upcard.value() <= 6:
            return f"Let the dealer {upcard.rank} draw, though a dealer 22 is only a push here."
        return None
