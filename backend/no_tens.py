"""
What Asian Pontoon and Spanish 21 share: a 48-card deck, player 21s paid on the
spot with bonuses, rescue after a double, and surrender. EVs come from
no_tens_solver.py.
"""

import json
import os

from game import RANKS, Table
from no_tens_solver import BONUS_BY_CARDS, bonus_multiple

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "no_tens_charts.json"), encoding="utf-8") as _f:
    CHARTS = json.load(_f)

ODDS = {1.5: "3:2", 2.0: "2:1", 3.0: "3:1"}


def chart_play(chart, hand, upcard, legal):
    """What the printed chart says for this hand, among `legal`."""
    def code(kind, row):
        return chart[kind][row].split()[upcard.value() - 2]     # 2..10, then ace

    if "split" in legal and len(hand.cards) == 2 and hand.can_split():
        value = hand.cards[0].value()
        if code("pairs", "A" if value == 11 else str(value)) == "P":
            return "split"
    total = hand.total()
    soft = total > sum(1 if c.rank == 'A' else c.value() for c in hand.cards)
    cell = code("soft" if soft else "hard", str(total))
    play = {"H": "hit", "S": "stand", "D": "double", "R": "surrender"}[cell[0]]
    if cell[1:] and len(hand.cards) >= int(cell[1:]):
        play = "hit"
    return play if play in legal else "hit"


class NoTensTable(Table):
    RANKS = [r for r in RANKS if r != '10']
    ACTIONS = Table.ACTIONS + ("rescue", "surrender")

    @property
    def solver(self):
        raise NotImplementedError

    @property
    def chart(self):
        raise NotImplementedError

    @staticmethod
    def super_bonus(bet):
        """Extra chips for an unsplit, suited 7-7-7 against a dealer 7."""
        raise NotImplementedError

    def add_player(self, player_name, seat_numbers, main_bet, pp_bet, t3_bet,
                   current_balance=5000):
        # Perfect Pairs and 21+3 pay odds worked out for 52-card decks.
        super().add_player(player_name, seat_numbers, main_bet, 0, 0, current_balance)

    # -- 21s are paid on the spot -------------------------------------

    def _pay_21s(self):
        for num in self.active_seat_numbers:
            seat = self.seats[num - 1]
            for hand in seat.hands:
                if hand.outcome is None and hand.total() == 21:
                    self._pay_21(seat, hand)

    def _pay_21(self, seat, hand):
        bet = hand.bet
        if hand.is_blackjack():
            hand.note = f"{self.NATURAL} pays 3:2"
            self._pay(seat, hand, "blackjack", int(bet * 2.5), f"{self.NATURAL}! +${int(bet * 2.5)}")
            return
        times, extra = 1.0, 0
        values = [c.value() for c in hand.cards]
        suits = [c.suit for c in hand.cards]
        if not hand.doubled and len(values) > 2:
            low = [1 if v == 11 else v for v in values]
            times = bonus_multiple(low, suits)
            if (values == [7, 7, 7] and len(set(suits)) == 1 and not hand.from_split
                    and self.dealer_hand.cards[0].rank == '7'):
                extra = self.super_bonus(bet)
        if times > 1:
            name = {(6, 7, 8): "6-7-8", (7, 7, 7): "7-7-7"}.get(tuple(sorted(values)))
            if name and times > 1.5:
                name = ("Spade " if suits[0] == '♠' else "Suited ") + name
            hand.note = f"{name or f'{len(values)}-card 21'} pays {ODDS[times]}"
        if extra:
            hand.note += f" + ${extra:,} super bonus"
        payout = int(bet + bet * times) + extra
        self._pay(seat, hand, "win", payout, f"{hand.note or '21 wins'}! +${payout}")

    def _open_insurance(self):
        self._pay_21s()
        # A paid natural has nothing left to insure.
        for num in self.active_seat_numbers:
            if self.seats[num - 1].hands[0].outcome is not None:
                self.insurance_responses[str(num)] = False
        if len(self.insurance_responses) == len(self.active_seat_numbers):
            self.check_initial_blackjacks()
        else:
            super()._open_insurance()

    # -- the player's turn ----------------------------------------------

    def skip_unplayable_hands(self):
        self._pay_21s()
        super().skip_unplayable_hands()

    def _legal_actions(self, seat, hand):
        if hand.outcome is not None or hand.surrendered or hand.is_bust():
            return set()
        if hand.doubled:
            return {"stand", "rescue"}
        legal = super()._legal_actions(seat, hand)
        if len(hand.cards) == 2 and not hand.from_split and self._may_surrender():
            legal.add("surrender")
        return legal

    def _may_surrender(self):
        return bool(self.dealer_hand.cards)

    def _after_double(self, seat, hand):
        if hand.is_bust():
            self.advance_indices()
        # Otherwise the turn stays here: stand, or rescue. A 21 is paid now.
        self.skip_unplayable_hands()

    def _special_action(self, action, seat, hand):
        if action == "rescue":
            back = hand.bet // 2
            hand.note = "Rescued"
            self._pay(seat, hand, "loss", back, f"rescues the double — ${back} back.")
        elif action == "surrender":
            self._surrender(seat, hand)
        self.advance_indices()
        self.skip_unplayable_hands()

    def _surrender(self, seat, hand):
        hand.surrendered = True
        hand.note = "Surrendered"
        back = hand.bet // 2
        self._pay(seat, hand, "loss", back, f"surrenders — ${back} back.")

    # -- the dealer -----------------------------------------------------

    def _undecided(self):
        """Hands the dealer still has to play against."""
        return [h for n in self.active_seat_numbers for h in self.seats[n - 1].hands
                if h.outcome is None and not h.is_bust()]

    def finish_playing_phase(self):
        if self._undecided():
            self.play_dealer()
        else:
            self.game_state = "game_over"
            self.resolve_game()

    def resolve_game(self):
        self._pay_21s()                    # a natural beats the dealer's too
        super().resolve_game()

    # -- advice and grading ----------------------------------------------

    def _unit_bet(self, hand):
        return hand.bet // 2 if hand.doubled else hand.bet

    def _play_values(self, seat, hand, upcard):
        legal = self._legal_actions(seat, hand)
        values = [c.value() for c in hand.cards]
        if hand.doubled:
            return self.solver.evaluate_doubled(hand.total(), values, upcard.value())
        return self.solver.evaluate(values, [c.suit for c in hand.cards], upcard.value(),
                                    upcard.suit, legal, hand.bet, self.super_bonus(hand.bet),
                                    hand.from_split)

    def _recommended_action(self, seat, hand, upcard):
        """The best play for these exact cards."""
        values = self._play_values(seat, hand, upcard)
        return max(sorted(values), key=lambda p: values[p].ev)

    def _bust_chance(self, hand, upcard):
        if hand.doubled:
            return 0.0
        return self.solver.bust_if_hit([c.value() for c in hand.cards], upcard.value())

    CHART_ALLOWANCE = 0.02

    def _is_mistake(self, hand, upcard, action, ev_loss):
        if not hand.doubled and ev_loss < self.CHART_ALLOWANCE:
            # Following the chart is fine even where the exact cards say otherwise.
            if action == chart_play(self.chart, hand, upcard, {"hit", "stand", "double", "split"}):
                return False
        return super()._is_mistake(hand, upcard, action, ev_loss)

    def _mistake_rules(self):
        return {"variant": self.settings["variant"]}

    def _special_reason(self, hand, upcard, suggestion):
        total, up, n = hand.total(), upcard.rank, len(hand.cards)
        if suggestion == "rescue":
            return f"{total} against {up} loses more than half the time: give up one bet, save the other."
        if suggestion == "surrender":
            return f"{total} against {up} loses more than half a bet on average: take half back."
        if hand.doubled:
            return f"{total} still wins often enough against {up}. Let the double ride."
        if suggestion == "double":
            return f"{total} wins often enough against {up} to bet twice, and you can still rescue a bad card."
        if suggestion == "hit":
            values = [c.value() for c in hand.cards]
            if n == 2 and any(v in values for v in (6, 7, 8)) and 21 - total in (6, 7, 8):
                rest = sorted(values + [21 - total])
                if rest in ([6, 7, 8], [7, 7, 7]):
                    return f"A {21 - total} makes {'-'.join(map(str, rest))}, a bonus 21."
            if n >= 4 and total >= 14:
                return f"{n} cards already: a {n + 1}-card 21 pays {ODDS[BONUS_BY_CARDS.get(n + 1, 3.0)]} and wins at once."
            if total <= 16 and upcard.value() <= 6:
                return "With no 10s in the shoe you bust less, and any 21 wins at once. Draw."
        return None
