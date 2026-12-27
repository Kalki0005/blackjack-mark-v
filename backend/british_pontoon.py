"""
British Pontoon as online casinos deal it (rules: BRITISH_PONTOON.md).

Both dealer cards are hidden, a pontoon or five cards without going bust pay 2:1,
the dealer wins ties, and hands below 15 must act. Doubling ("buying") is allowed
once, on any number of cards, and the player may go on drawing afterwards.
"""

import json
import os

import british_solver as solver
from game import Hand, Table

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "british_chart.json"), encoding="utf-8") as _f:
    CHART = json.load(_f)

FIVE = 5


def _low(hand):
    """The solver's form of a hand: sorted values, ace = 1."""
    return tuple(sorted(1 if c.rank == 'A' else c.value() for c in hand.cards))


def is_five_card_trick(hand):
    return len(hand.cards) == FIVE and not hand.is_bust()


def chart_play(hand, legal):
    """What the printed chart says, or None when that play is not possible."""
    if "split" in legal and CHART["pairs"].get("A" if hand.cards[0].rank == 'A'
                                               else str(hand.cards[0].value())) == "P":
        return "split"
    kind = "soft" if Table._is_soft(hand) else "hard"
    rows = CHART["afterDouble"] if hand.doubled else CHART
    code = rows[kind][str(hand.total())].split()[len(hand.cards) - 2]
    play = {"H": "hit", "S": "stand", "D": "double"}.get(code)
    return play if play in legal else None


class PontoonHand(Hand):
    def is_blackjack(self):                # split hands can make a pontoon too
        return len(self.cards) == 2 and self.total() == 21


class BritishPontoonTable(Table):
    HAND = PontoonHand
    MAX_HANDS = solver.MAX_HANDS
    DEALER_FACE_UP = 0
    SPLIT_ACES_ONE_CARD = False
    NATURAL = "Pontoon"
    STANDS_ON, DOUBLES = "sticks on", "buys a card"
    CARDS_RESERVED_PER_HAND = 6            # five-card hands are common here

    @staticmethod
    def _normalize_settings(settings=None):
        """The deck count and dealer rules are fixed."""
        return {**Table._normalize_settings(settings), "variant": "british",
                "numDecks": solver.DECKS, "dealerHitsSoft17": True, "peekOnTen": True}

    def add_player(self, player_name, seat_numbers, main_bet, pp_bet, t3_bet,
                   current_balance=5000):
        # 21+3 needs a dealer card to look at, so there are no side bets.
        super().add_player(player_name, seat_numbers, main_bet, 0, 0, current_balance)

    def _open_play(self):
        if self.dealer_hand.is_blackjack():
            self.log("Dealer turns over a Pontoon!")
            self.game_state = "game_over"
            self.resolve_game()
        else:
            self.check_initial_blackjacks()

    # -- the player's turn ----------------------------------------------

    def _is_finished(self, hand):
        """A soft 21 may still draw: it cannot bust, and five cards pay 2:1."""
        return (hand.is_bust() or len(hand.cards) >= FIVE
                or (hand.total() == 21 and not self._is_soft(hand)))

    def _legal_actions(self, seat, hand):
        if hand.outcome is not None or hand.is_blackjack() or self._is_finished(hand):
            return set()
        legal = {"hit"}
        if hand.total() >= solver.STAND_FROM:
            legal.add("stand")
        can_pay = seat.player.can_afford(hand.bet)
        if not hand.doubled and can_pay:
            legal.add("double")
            if len(seat.hands) < self.MAX_HANDS and hand.can_split():
                legal.add("split")
        return legal

    def _after_double(self, seat, hand):
        # The turn stays here: twist again or stick.
        if self._is_finished(hand):
            self.advance_indices()
        self.skip_unplayable_hands()

    def default_action(self):
        seat = self.seats[self.active_seat_numbers[self.current_seat_turn_idx] - 1]
        legal = self._legal_actions(seat, seat.hands[self.current_hand_idx])
        return "stand" if "stand" in legal else "hit"

    # -- the dealer -----------------------------------------------------

    def _dealer_draws(self):
        return len(self.dealer_hand.cards) < FIVE and super()._dealer_draws()

    def _judge(self, hand):
        bet, total, dealer = hand.bet, hand.total(), self.dealer_hand
        if hand.is_bust():
            return "loss", 0, f"bust — lost ${bet}."
        if dealer.is_blackjack():
            return "loss", 0, f"dealer Pontoon — lost ${bet}."
        if hand.is_blackjack():
            hand.note = "Pontoon pays 2:1"
            return "blackjack", bet * 3, f"Pontoon! +${bet * 3}"
        if is_five_card_trick(dealer):
            return "loss", 0, f"dealer five-card trick — lost ${bet}."
        if is_five_card_trick(hand):
            hand.note = "Five-card trick pays 2:1"
            return "win", bet * 3, f"five-card trick wins! +${bet * 3}"
        if dealer.is_bust() or total > dealer.total():
            return "win", bet * 2, f"wins {total}v{dealer.total()} +${bet * 2}"
        if total == dealer.total():
            return "loss", 0, f"ties on {total} and loses: ties go to the dealer."
        return "loss", 0, f"loses {total}v{dealer.total()}."

    # -- advice and grading: only the player's own cards matter ---------

    def _play_values(self, seat, hand, upcard):
        """One unit = the bet now on the hand."""
        cards = _low(hand)
        legal = self._legal_actions(seat, hand)
        values = {p: r for p, r in solver.evaluate(cards, hand.doubled).items() if p in legal}
        if "split" in legal:
            values["split"] = solver.split(cards[0], len(seat.hands))
        return values

    def _recommended_action(self, seat, hand, upcard):
        values = self._play_values(seat, hand, upcard)
        return max(sorted(values), key=lambda p: values[p].ev)

    def _bust_chance(self, hand, upcard):
        return solver.bust_if_hit(_low(hand))

    CHART_ALLOWANCE = 0.02

    def _is_mistake(self, hand, upcard, action, ev_loss):
        # Following the chart is fine even where the exact cards say otherwise.
        if ev_loss < self.CHART_ALLOWANCE and action == chart_play(
                hand, {"hit", "stand"} if hand.doubled else {"hit", "stand", "double"}):
            return False
        return super()._is_mistake(hand, upcard, action, ev_loss)

    def _mistake_rules(self):
        # Nobody saw a dealer card, so the review must not show one.
        return {"variant": "british", "dealer_upcard": None}

    def _special_reason(self, hand, upcard, suggestion):
        """Always a reason: the usual ones would give away the dealer's card."""
        total, n = hand.total(), len(hand.cards)
        left = FIVE - n
        more = "one more card" if left == 1 else f"{left} more cards"
        safe = solver.bust_if_hit(_low(hand)) == 0
        if suggestion == "split":
            return "Two fresh hands do better than this pair played as one."
        if suggestion == "stand":
            return f"{total} wins often enough. Another card would risk it for too little."
        if left == 1 and safe:
            return ("Any card makes a five-card trick, which pays 2:1."
                    + (" Buy it." if suggestion == "double" else ""))
        if suggestion == "double":
            return (f"{more.capitalize()} makes a five-card trick at 2:1. Good enough to double the bet."
                    if left == 1 else
                    f"{total} is a strong start. Double the bet: you can still twist after buying.")
        if total < solver.STAND_FROM:
            return f"Below {solver.STAND_FROM} you have to act. Twist: {more} without going bust pays 2:1."
        return f"Twist: {more} without going bust makes a five-card trick, which pays 2:1."
