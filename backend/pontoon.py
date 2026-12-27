"""
Asian Pontoon, the no-10s game played at Genting (rules: PONTOON.md).

PontoonTable is the classic Table with these differences: a 48-card deck, one
dealer card until everyone has played, 21s paid on the spot (with bonuses),
rescue after a double, and surrender. EVs come from pontoon_solver.py.
"""

import json
import os

import pontoon_solver as solver
from game import Hand, RANKS, Table

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "pontoon_chart.json"), encoding="utf-8") as _f:
    CHART = json.load(_f)

_ODDS = {1.5: "3:2", 2.0: "2:1", 3.0: "3:1"}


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


def chart_play(hand, upcard, legal):
    """What the printed chart says for this hand, among `legal`."""
    column = upcard.value() - 2                          # 2..10 -> 0..8, ace -> 9
    if len(hand.cards) == 2 and "split" in legal and hand.can_split():
        value = hand.cards[0].value()
        if CHART["pairs"]["A" if value == 11 else str(value)][column] == "P":
            return "split"
    total = hand.total()
    soft = total > sum(1 if c.rank == 'A' else c.value() for c in hand.cards)
    code = CHART["soft" if soft else "hard"][str(total)][column]
    if code.isdigit():
        code = "H" if len(hand.cards) >= int(code) else "S"
    order = {"H": ("hit",), "S": ("stand",), "D": ("double", "hit"),
             "d": ("double", "stand"), "R": ("surrender", "hit")}[code]
    return next((p for p in order if p in legal), "stand")


class PontoonTable(Table):
    RANKS = [r for r in RANKS if r != '10']
    HAND = PontoonHand
    MAX_HANDS = 3
    DEALER_STARTS_WITH = 1
    NATURAL = "Pontoon"
    ACTIONS = Table.ACTIONS + ("rescue", "surrender")

    @staticmethod
    def _normalize_settings(settings=None):
        """Pontoon's deck count and dealer rules are fixed."""
        return {**Table._normalize_settings(settings), "variant": "pontoon",
                "numDecks": 8, "dealerHitsSoft17": True, "peekOnTen": False}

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
            hand.note = "Pontoon pays 3:2"
            self._pay(seat, hand, "blackjack", int(bet * 2.5), f"Pontoon! +${int(bet * 2.5)}")
            return
        times, extra = 1.0, 0
        values = [c.value() for c in hand.cards]
        suits = [c.suit for c in hand.cards]
        if not hand.doubled and len(values) > 2:
            low = [1 if v == 11 else v for v in values]
            times = solver.bonus_multiple(low, suits)
            if (values == [7, 7, 7] and len(set(suits)) == 1 and not hand.from_split
                    and self.dealer_hand.cards[0].rank == '7'):
                extra = solver.super_bonus(bet)
        if times > 1:
            name = {(6, 7, 8): "6-7-8", (7, 7, 7): "7-7-7"}.get(tuple(sorted(values)))
            if name and times > 1.5:
                name = ("Spade " if suits[0] == '♠' else "Suited ") + name
            hand.note = f"{name or f'{len(values)}-card 21'} pays {_ODDS[times]}"
        if extra:
            hand.note += f" + ${extra:,} super bonus"
        payout = int(bet + bet * times) + extra
        self._pay(seat, hand, "win", payout, f"{hand.note or '21 wins'}! +${payout}")

    def _open_insurance(self):
        self._pay_21s()
        # A paid pontoon has nothing left to insure.
        for num in self.active_seat_numbers:
            if self.seats[num - 1].hands[0].outcome is not None:
                self.insurance_responses[str(num)] = False
        if len(self.insurance_responses) == len(self.active_seat_numbers):
            self.check_initial_blackjacks()
        else:
            super()._open_insurance()

    def resolve_insurance_phase(self):
        # No hole card: insurance is settled when the dealer draws.
        self.log("Insurance is closed. The dealer draws after everyone has played.")
        self.check_initial_blackjacks()

    # -- the player's turn ----------------------------------------------

    def skip_unplayable_hands(self):
        self._pay_21s()
        super().skip_unplayable_hands()

    def _forced_stand(self, seat, hand):
        return (super()._forced_stand(seat, hand)
                and "split" not in self._legal_actions(seat, hand))

    def _legal_actions(self, seat, hand):
        if hand.outcome is not None or hand.surrendered or hand.is_bust():
            return set()
        if hand.doubled:
            return {"stand", "rescue"}
        legal = super()._legal_actions(seat, hand)
        if (hand.from_split_aces and hand.can_split() and len(seat.hands) < self.MAX_HANDS
                and seat.player.can_afford(hand.bet)):
            legal.add("split")
        if hand.total() < solver.MUST_DRAW_BELOW and not hand.from_split_aces:
            legal.discard("stand")
        if (len(hand.cards) == 2 and not hand.from_split and self.dealer_hand.cards
                and self.dealer_hand.cards[0].value() >= 10):
            legal.add("surrender")
        return legal

    def default_action(self):
        seat = self.seats[self.active_seat_numbers[self.current_seat_turn_idx] - 1]
        legal = self._legal_actions(seat, seat.hands[self.current_hand_idx])
        return "stand" if "stand" in legal else "hit"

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
            hand.surrendered = True
            hand.note = "Surrendered"
            self.log(f"S{seat.number} surrenders.")
        self.advance_indices()
        self.skip_unplayable_hands()

    # -- the dealer -----------------------------------------------------

    def finish_playing_phase(self):
        hands = [h for n in self.active_seat_numbers for h in self.seats[n - 1].hands]
        undecided = [h for h in hands if h.outcome is None and not h.is_bust()]
        insured = any(self.seats[n - 1].insurance_bet for n in self.active_seat_numbers)
        if any(not h.surrendered for h in undecided):
            self.play_dealer()
            return
        if undecided or insured:           # only a pontoon matters: one card
            self.dealer_hand.add(self.deal_card())
        self.game_state = "game_over"
        self.resolve_game()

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

    # -- advice and grading ----------------------------------------------

    def _unit_bet(self, hand):
        return hand.bet // 2 if hand.doubled else hand.bet

    def _play_values(self, seat, hand, upcard):
        legal = self._legal_actions(seat, hand)
        values = [c.value() for c in hand.cards]
        if hand.doubled:
            return solver.evaluate_doubled(hand.total(), values, upcard.value())
        return solver.evaluate(values, [c.suit for c in hand.cards], upcard.value(),
                               upcard.suit, legal, hand.bet, hand.from_split)

    def _recommended_action(self, seat, hand, upcard):
        """The best play for these exact cards."""
        values = self._play_values(seat, hand, upcard)
        return max(sorted(values), key=lambda p: values[p].ev)

    def _bust_chance(self, hand, upcard):
        if hand.doubled:
            return 0.0
        return solver.bust_if_hit([c.value() for c in hand.cards], upcard.value())

    CHART_ALLOWANCE = 0.02

    def _is_mistake(self, hand, upcard, action, ev_loss):
        if not hand.doubled and ev_loss < self.CHART_ALLOWANCE:
            # Following the chart is fine even where the exact cards say otherwise.
            if action == chart_play(hand, upcard, {"hit", "stand", "double", "split"}):
                return False
        return super()._is_mistake(hand, upcard, action, ev_loss)

    def _mistake_rules(self):
        return {"variant": "pontoon"}

    def _special_reason(self, hand, upcard, suggestion):
        total, up, n = hand.total(), upcard.rank, len(hand.cards)
        if suggestion == "rescue":
            return f"{total} against {up} loses more than half the time: give up one bet, save the other."
        if hand.doubled:
            return f"{total} still wins often enough against {up}. Let the double ride."
        if suggestion == "double":
            return f"{total} wins often enough against {up} to bet twice, and you can still rescue a bad card."
        if suggestion == "hit" and total < solver.MUST_DRAW_BELOW:
            return f"Below {solver.MUST_DRAW_BELOW} you have to draw at this table."
        if suggestion == "hit":
            values = [c.value() for c in hand.cards]
            if n == 2 and any(v in values for v in (6, 7, 8)) and 21 - total in (6, 7, 8):
                rest = sorted(values + [21 - total])
                if rest in ([6, 7, 8], [7, 7, 7]):
                    return f"A {21 - total} makes {'-'.join(map(str, rest))}, a bonus 21."
            if n >= 4 and total >= 14:
                return f"{n} cards already: a {n + 1}-card 21 pays {_ODDS[solver.BONUS_BY_CARDS.get(n + 1, 3.0)]} and wins at once."
            if total <= 16 and upcard.value() <= 6:
                return "With no 10s in the shoe you bust less, and any 21 wins at once. Draw."
        return None


def make_table(settings=None, **kwargs):
    """A table for the chosen game."""
    variant = settings.get("variant") if isinstance(settings, dict) else None
    return (PontoonTable if variant == "pontoon" else Table)(settings=settings, **kwargs)


def restore_table(snapshot):
    variant = ((snapshot or {}).get("settings") or {}).get("variant")
    return (PontoonTable if variant == "pontoon" else Table).from_snapshot(snapshot)
