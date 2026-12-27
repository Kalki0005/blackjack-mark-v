"""
Spanish 21 (rules: SPANISH21.md).

On top of no_tens.py: the dealer has a hole card and checks it under an ace or
a picture, doubling is allowed on any number of cards, split aces play on like
any other hand, and surrender is settled at once.
"""

from game import Table
from no_tens import CHARTS, NoTensTable
from no_tens_solver import spanish21


class Spanish21Table(NoTensTable):
    SPLIT_ACES_ONE_CARD = False

    @staticmethod
    def _normalize_settings(settings=None):
        """6 or 8 decks; soft 17 is a choice; the dealer always checks."""
        s = Table._normalize_settings(settings)
        return {**s, "variant": "spanish21", "peekOnTen": True,
                "numDecks": 8 if s["numDecks"] == 8 else 6}

    @property
    def solver(self):
        return spanish21(self.settings["numDecks"], self.settings["dealerHitsSoft17"])

    @property
    def chart(self):
        s = self.settings
        return CHARTS[f"spanish21-{s['numDecks']}-{'H17' if s['dealerHitsSoft17'] else 'S17'}"]

    @staticmethod
    def super_bonus(bet):
        return 5000 if bet >= 25 else 1000 if bet >= 5 else 0

    def _legal_actions(self, seat, hand):
        legal = super()._legal_actions(seat, hand)
        if "hit" in legal and seat.player.can_afford(hand.bet):
            legal.add("double")
        return legal
