"""What Free Bet Blackjack and Blackjack Switch share: 6 or 8 full decks, a dealer
who always checks for blackjack, a dealer 22 that pushes, and grading against a
solver and a printed chart."""

from game import Table

PUSH_22 = 22


def chart_key(decks, h17):
    return f"{decks}-{'H17' if h17 else 'S17'}"


def card_values(hand):
    return [1 if c.rank == 'A' else c.value() for c in hand.cards]


class Push22Table(Table):
    VARIANT = None
    SOLVER = None              # module with rules() and bust_if_hit()
    CHARTS = None              # by chart_key

    @classmethod
    def _normalize_settings(cls, settings=None):
        """6 or 8 decks; soft 17 is a choice; the dealer always checks."""
        s = Table._normalize_settings(settings)
        return {**s, "variant": cls.VARIANT, "peekOnTen": True,
                "numDecks": 8 if s["numDecks"] == 8 else 6}

    @property
    def _limits(self):
        return self.SOLVER.rules(self.settings["numDecks"], self.settings["dealerHitsSoft17"])

    @property
    def _charts(self):
        return self.CHARTS[chart_key(self.settings["numDecks"], self.settings["dealerHitsSoft17"])]

    def _chart_for(self, hand):
        """{'hard'|'soft'|'pairs': rows} for this hand."""
        raise NotImplementedError

    def _judge(self, hand):
        if (self.dealer_hand.total() == PUSH_22 and not hand.is_bust()
                and not hand.is_blackjack()):
            hand.note = "Dealer 22 pushes"
            return "push", hand.bet, f"dealer 22 — push, ${hand.bet} back."
        return super()._judge(hand)

    def _recommended_action(self, seat, hand, upcard):
        values = self._play_values(seat, hand, upcard)
        return max(sorted(values), key=lambda p: values[p].ev)

    def _bust_chance(self, hand, upcard):
        return self.SOLVER.bust_if_hit(self._limits, card_values(hand), upcard.value())

    def chart_play(self, hand, upcard, legal):
        """What the printed chart says, or None when that play is not possible."""
        chart = self._chart_for(hand)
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
        return {"variant": self.VARIANT}
