"""
Free Bet Blackjack (rules: FREE_BET.md).

The house pays for doubles on hard 9, 10 and 11 and for splits of every pair but
tens. In return a dealer 22 pushes every hand still in play. `hand.bet` is the
player's own chips on a hand and `hand.free` the house's.
"""

import json
import os

import free_bet_solver as solver
from game import Hand, Table

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "free_bet_charts.json"), encoding="utf-8") as _f:
    CHARTS = json.load(_f)


def chart_key(decks, h17):
    return f"{decks}-{'H17' if h17 else 'S17'}"


def _values(hand):
    return [1 if c.rank == 'A' else c.value() for c in hand.cards]


class FreeBetHand(Hand):
    def can_split(self):                   # split aces may be split again
        return len(self.cards) == 2 and self.cards[0].value() == self.cards[1].value()


class FreeBetTable(Table):
    HAND = FreeBetHand

    @staticmethod
    def _normalize_settings(settings=None):
        """6 or 8 decks; soft 17 is a choice; the dealer always checks."""
        s = Table._normalize_settings(settings)
        return {**s, "variant": "freebet", "peekOnTen": True,
                "numDecks": 8 if s["numDecks"] == 8 else 6}

    @property
    def _limits(self):
        return solver.rules(self.settings["numDecks"], self.settings["dealerHitsSoft17"])

    # -- free and paid bets -----------------------------------------------

    def _free_plays(self, hand):
        values = _values(hand)
        plays = set()
        if solver.is_free_double(tuple(values)):
            plays.add("double")
        if hand.can_split() and solver.is_free_split(values[0]):
            plays.add("split")
        return plays

    def _legal_actions(self, seat, hand):
        legal = {"stand"}
        if hand.from_split_aces:
            if hand.can_split() and len(seat.hands) < self.MAX_HANDS:
                legal.add("split")         # one card each, but A-A may split again
            return legal
        legal.add("hit")
        free = self._free_plays(hand)
        can_pay = seat.player.can_afford(self._unit_bet(hand))
        if len(hand.cards) == 2 and (can_pay or "double" in free):
            legal.add("double")
        if (len(seat.hands) < self.MAX_HANDS and hand.can_split()
                and (can_pay or "split" in free)):
            legal.add("split")
        return legal

    def _forced_stand(self, seat, hand):
        return (super()._forced_stand(seat, hand)
                and "split" not in self._legal_actions(seat, hand))

    def _unit_bet(self, hand):
        """The seat's original bet, real or free. Asked before any double."""
        return hand.bet + hand.free

    def _stake_double(self, seat, hand):
        unit = self._unit_bet(hand)
        if "double" in self._free_plays(hand):
            hand.free += unit
            self.log(f"Free double: the house adds ${unit}.")
        else:
            seat.player.deduct(unit)
            hand.bet += unit

    def _stake_split(self, seat, hand):
        unit = self._unit_bet(hand)
        if "split" not in self._free_plays(hand):
            seat.player.deduct(unit)
            return self.HAND(bet=unit)
        new = self.HAND()
        new.free = unit
        self.log(f"Free split: the house bets ${unit} on the new hand.")
        return new

    # -- settling ----------------------------------------------------------

    def _judge(self, hand):
        dealer = self.dealer_hand.total()
        if dealer == solver.PUSH_22 and not hand.is_bust() and not hand.is_blackjack():
            hand.note = "Dealer 22 pushes"
            return "push", hand.bet, f"dealer 22 — push, ${hand.bet} back."
        outcome, payout, text = super()._judge(hand)
        if outcome == "win":
            payout = 2 * hand.bet + hand.free
            text = f"wins {hand.total()}v{dealer} +${payout}"
        elif outcome == "loss" and hand.free and not hand.bet:
            text = "loses a free hand — it cost nothing."
        return outcome, payout, text

    # -- advice and grading --------------------------------------------------

    @staticmethod
    def _kind(hand):
        return solver.REAL if hand.bet else solver.FREE

    def _play_values(self, seat, hand, upcard):
        return solver.evaluate(self._limits, _values(hand), upcard.value(), self._kind(hand),
                               self._legal_actions(seat, hand), len(seat.hands))

    def _recommended_action(self, seat, hand, upcard):
        values = self._play_values(seat, hand, upcard)
        return max(sorted(values), key=lambda p: values[p].ev)

    def _bust_chance(self, hand, upcard):
        return solver.bust_if_hit(self._limits, _values(hand), upcard.value())

    def chart_play(self, hand, upcard, legal):
        """What the printed chart says, or None when that play is not possible."""
        s = self.settings
        chart = CHARTS[chart_key(s["numDecks"], s["dealerHitsSoft17"])]
        chart = chart["real" if hand.bet else "free"]
        column = upcard.value() - 2
        if "split" in legal and hand.can_split():
            value = hand.cards[0].value()
            if chart["pairs"]["A" if value == 11 else str(value)][column] == "P":
                return "split"
        code = chart["soft" if self._is_soft(hand) else "hard"][str(hand.total())][column]
        order = {"H": ("hit",), "S": ("stand",), "D": ("double", "hit"), "d": ("double", "stand")}
        return next((p for p in order[code] if p in legal), None)

    CHART_ALLOWANCE = 0.02

    def _is_mistake(self, hand, upcard, action, ev_loss):
        # Following the chart is fine even where the exact cards say otherwise.
        if ev_loss < self.CHART_ALLOWANCE:
            legal = {"hit", "stand", "split"} | ({"double"} if len(hand.cards) == 2 else set())
            if action == self.chart_play(hand, upcard, legal):
                return False
        return super()._is_mistake(hand, upcard, action, ev_loss)

    def _mistake_rules(self):
        return {"variant": "freebet"}

    def _grade_action(self, seat, hand, upcard, action):
        mistake = super()._grade_action(seat, hand, upcard, action)
        if mistake:
            mistake["free_hand"] = not hand.bet
            mistake["free_plays"] = sorted(self._free_plays(hand))
        return mistake

    def _special_reason(self, hand, upcard, suggestion):
        total, up = hand.total(), upcard.rank
        if suggestion in self._free_plays(hand):
            return {"double": f"A free double on {total}: twice the win, and no more to lose.",
                    "split": "A free split: a second hand that costs you nothing."}[suggestion]
        if not hand.bet and suggestion == "hit" and total >= 12:
            return f"This hand is on a free bet, so busting costs nothing. Only a win counts: draw to {total}."
        if suggestion == "stand" and upcard.value() <= 6:
            return f"Let the dealer {up} draw, though a dealer 22 is only a push here."
        return None
