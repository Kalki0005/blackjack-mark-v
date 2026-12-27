"""
Basic strategy for the rules actually in force.

The charts are computed by solver.py and stored by build_charts.py; nothing
here is hand-typed. `recommend` gives the best play that is legal right now,
and `play_values` gives the exact EV of each legal play for grading.
"""

import json
import os

import solver
from solver import Rules

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "strategy_charts.json"), encoding="utf-8") as _f:
    CHARTS = json.load(_f)

CHART_DECKS = sorted({int(k.split("-")[0]) for k in CHARTS})

# Chart code -> plays in order of preference.
_CODES = {"H": ("hit",), "S": ("stand",), "P": ("split",),
          "D": ("double", "hit"), "d": ("double", "stand")}


def rules_from_settings(settings=None):
    settings = settings or {}
    return Rules(decks=max(1, settings.get("numDecks", 6)),
                 h17=settings.get("dealerHitsSoft17", False),
                 peek_ten=settings.get("peekOnTen", False))


def _chart_for(rules):
    decks = min(CHART_DECKS, key=lambda d: abs(d - rules.decks))
    return CHARTS[f"{decks}-{'H17' if rules.h17 else 'S17'}-"
                  f"{'peek' if rules.peek_ten else 'nopeek'}"]


def recommend(hand, upcard, rules=Rules(), legal=("hit", "stand", "double", "split")):
    """Best play for `hand` among `legal`, by the chart for `rules`."""
    chart = _chart_for(rules)
    column = upcard.value() - 2                      # 2..10 -> 0..8, ace -> 9
    if "split" in legal and hand.can_split():
        value = hand.cards[0].value()
        if chart["pairs"]["A" if value == 11 else str(value)][column] == "P":
            return "split"
    total = hand.total()
    if total >= 21:
        return "stand"
    hard = sum(1 if c.rank == "A" else c.value() for c in hand.cards)
    code = chart["soft" if hard != total else "hard"][str(total)][column]
    return next((p for p in _CODES[code] if p in legal), "stand")


def basic_strategy(hand, upcard, rules=Rules()):
    """The chart play, assuming every option the hand's cards allow."""
    legal = {"hit", "stand"}
    if len(hand.cards) == 2:
        legal |= {"double", "split"}
    return recommend(hand, upcard, rules, legal)


def play_values(hand, upcard, rules, legal):
    """{play: solver.Result} for each legal play. EVs are in units of the
    hand's current bet, computed from the exact cards in the hand."""
    values = solver.evaluate(rules, [c.value() for c in hand.cards], upcard.value(),
                             can_double="double" in legal, can_split="split" in legal)
    return {play: r for play, r in values.items() if play in legal}


def bust_chance(hand, upcard, rules):
    return solver.bust_if_hit(rules, [c.value() for c in hand.cards], upcard.value())
