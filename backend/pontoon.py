"""
Asian Pontoon, the no-10s game played at Genting (rules: PONTOON.md).

On top of no_tens.py: one dealer card until everyone has played, no standing
below 12, aces that count as 1 when doubling, and a dealer pontoon that takes
only the original bet of each hand still in play.
"""

from game import Hand, Table
from no_tens import CHARTS, NoTensTable
from no_tens_solver import PONTOON

MUST_DRAW_BELOW = 12


class PontoonHand(Hand):
    def total(self):
        if not self.doubled:
            return super().total()
        # Aces held before the double count as 1; an ace drawn may be 11.
        held = sum(1 if c.rank == 'A' else c.value() for c in self.cards[:2])
        drawn = self.cards[2:]
        if not drawn:
            return held
        if drawn[0].rank == 'A':
            return held + (11 if held <= 10 else 1)
        return held + drawn[0].value()

    def can_split(self):                   # split aces may be split again
        return len(self.cards) == 2 and self.cards[0].value() == self.cards[1].value()


class PontoonTable(NoTensTable):
    HAND = PontoonHand
    MAX_HANDS = 3
    DEALER_STARTS_WITH = 1
    NATURAL = "Pontoon"
    solver = PONTOON
    chart = CHARTS["pontoon"]

    @staticmethod
    def _normalize_settings(settings=None):
        """Pontoon's deck count and dealer rules are fixed."""
        return {**Table._normalize_settings(settings), "variant": "pontoon",
                "numDecks": 8, "dealerHitsSoft17": True, "peekOnTen": False}

    @staticmethod
    def super_bonus(bet):
        return 5000 if bet >= 100 else 1000 if bet >= 10 else 0

    def resolve_insurance_phase(self):
        # No hole card: insurance is settled when the dealer draws.
        self.log("Insurance is closed. The dealer draws after everyone has played.")
        self.check_initial_blackjacks()

    # -- the player's turn ----------------------------------------------

    def _forced_stand(self, seat, hand):
        return (super()._forced_stand(seat, hand)
                and "split" not in self._legal_actions(seat, hand))

    def _legal_actions(self, seat, hand):
        legal = super()._legal_actions(seat, hand)
        if hand.doubled or not legal:
            return legal
        if hand.from_split_aces:           # one card each, but A-A may split again
            if (hand.can_split() and len(seat.hands) < self.MAX_HANDS
                    and seat.player.can_afford(hand.bet)):
                legal.add("split")
        elif hand.total() < MUST_DRAW_BELOW:
            legal.discard("stand")
        return legal

    def _may_surrender(self):
        return super()._may_surrender() and self.dealer_hand.cards[0].value() >= 10

    def _surrender(self, seat, hand):
        # Settled at the end: a dealer pontoon still takes the whole bet.
        hand.surrendered = True
        hand.note = "Surrendered"
        self.log(f"S{seat.number} surrenders.")

    def default_action(self):
        seat = self.seats[self.active_seat_numbers[self.current_seat_turn_idx] - 1]
        legal = self._legal_actions(seat, seat.hands[self.current_hand_idx])
        return "stand" if "stand" in legal else "hit"

    # -- the dealer -----------------------------------------------------

    def finish_playing_phase(self):
        undecided = self._undecided()
        insured = any(self.seats[n - 1].insurance_bet for n in self.active_seat_numbers)
        if (undecided or insured) and all(h.surrendered for h in undecided):
            # Only a pontoon matters now: one card settles it.
            self.dealer_hand.add(self.deal_card())
            self.game_state = "game_over"
            self.resolve_game()
        else:
            super().finish_playing_phase()

    def _judge(self, hand):
        bet = hand.bet
        unit = self._unit_bet(hand)
        pontoon = self.dealer_hand.is_blackjack()
        if hand.surrendered:
            if pontoon:
                return "loss", 0, f"surrender void, dealer Pontoon — lost ${bet}."
            return "loss", bet // 2, f"surrendered — ${bet // 2} back."
        if pontoon and not hand.is_bust():
            back = bet - unit
            return "loss", back, (f"dealer Pontoon — lost ${unit}."
                                  + (f" Double of ${back} returned." if back else ""))
        return super()._judge(hand)

    def resolve_game(self):
        pontoon = self.dealer_hand.is_blackjack()
        if pontoon:
            self.log("Dealer has Pontoon!")
        for num in self.active_seat_numbers:
            seat = self.seats[num - 1]
            if seat.insurance_bet and pontoon:
                seat.player.add(seat.insurance_bet * 3)
                self.log(f"S{num} insurance won! +${seat.insurance_bet * 3}")
            elif seat.insurance_bet:
                self.log(f"S{num} insurance lost.")
        super().resolve_game()

    def _special_reason(self, hand, upcard, suggestion):
        if suggestion == "hit" and hand.total() < MUST_DRAW_BELOW:
            return f"Below {MUST_DRAW_BELOW} you have to draw at this table."
        return super()._special_reason(hand, upcard, suggestion)
