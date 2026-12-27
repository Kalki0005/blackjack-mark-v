"""
Exact EVs for Blackjack Switch (BLACKJACK_SWITCH.md).

Two hands with equal bets; the player may swap their second cards before playing.
Then each hand is played on its own, by the shoe model of free_bet_solver.py: a
dealer 22 pushes, but every bet is the player's. A dealt blackjack pays 1:1. A 21
made by the swap is an ordinary 21.

One unit = the bet on one hand. As in the other games, a hand's value counts the
cards of that hand and the dealer's, not those of the other hand.
"""

from functools import lru_cache

import free_bet_solver
import solver
from free_bet_solver import REAL
from solver import DOUBLE, HIT, SPLIT, STAND, Result, Rules, _total

UPCARDS = (2, 3, 4, 5, 6, 7, 8, 9, 10, 1)
NATURAL = Result(1.0, 1.0, 0.0, 0.0)       # the dealer has already checked


def rules(decks=6, h17=True, resplit_aces=False):
    return Rules(decks=decks, h17=h17, peek_ten=True, max_hands=4, resplit_aces=resplit_aces)


class _Upcard(free_bet_solver._Upcard):
    @staticmethod
    def double_stake(cards, kind):
        return (kind[0] + 1, kind[1])

    @staticmethod
    def split_kind(rank):
        return REAL


@lru_cache(maxsize=64)
def upcard(limits, up):
    return _Upcard(limits, up)


@lru_cache(maxsize=20000)
def _evaluate(limits, cards, up, plays, hands):
    s = upcard(limits, up)
    make = {STAND: lambda: s.stand(cards), HIT: lambda: s.hit(cards),
            DOUBLE: lambda: s.double(cards), SPLIT: lambda: s.split(cards[0], REAL, hands)}
    return {p: make[p]() for p in plays}


def _norm(cards):
    return tuple(sorted(1 if c == 11 else c for c in cards))


def evaluate(limits, cards, up, legal=None, hands=1):
    """{play: Result} for one hand after the switch. Values, ace = 1 or 11.
    `hands`: how many hands its starting hand has become so far."""
    cards = _norm(cards)
    if legal is None:
        legal = {STAND, HIT} | ({DOUBLE} if len(cards) == 2 else set())
        if len(cards) == 2 and cards[0] == cards[1]:
            legal.add(SPLIT)
    return dict(_evaluate(limits, cards, 1 if up == 11 else up, tuple(sorted(legal)), hands))


def best(limits, cards, up):
    """The best play's Result for a two-card hand that is not a blackjack."""
    return max(evaluate(limits, cards, up).values(), key=lambda r: r.ev)


def bust_if_hit(limits, cards, up):
    return upcard(limits, 1 if up == 11 else up).bust_if_hit(_norm(cards))


def pairings(first, second):
    """((keep), (switch)): the two hands each way. Each hand is (card, card)."""
    (a, b), (c, d) = first, second
    return ((a, b), (c, d)), ((a, d), (c, b))


def positions(limits, up):
    """Every deal of four cards against `up`: (probability, first, second,
    chance that the dealer has blackjack)."""
    s = upcard(limits, up)
    n = sum(s.shoe)
    whole = 52 * limits.decks
    p_up = (16 if up == 10 else 4) * limits.decks / whole
    left = s.shoe[:]

    def draw(cards, p):
        if len(cards) == 4:
            natural = left[s.barred] / (n - 4) if s.barred else 0.0
            yield p, cards[:2], cards[2:], natural
            return
        for r in range(1, 11):
            if left[r]:
                q = p * left[r] / (n - len(cards))
                left[r] -= 1
                yield from draw(cards + (r,), q)
                left[r] += 1

    yield from draw((), p_up)


def hand_values(limits, up):
    """{(a, b): EV of the best play} for every two-card hand, a <= b. (1, 10) is
    a 21 made by the switch, not a blackjack."""
    return {(a, b): best(limits, (a, b), up).ev
            for a in range(1, 11) for b in range(a, 11)}


def edge_for_upcard(limits, up, values, choose=None):
    """This upcard's share of the player's EV per bet (each deal has two bets).
    `choose(keep, switch)` -> True to switch; the best choice by default."""
    natural = (1, 10)
    ev = 0.0
    for p, first, second, dealer_bj in positions(limits, up):
        keep, switch = ([tuple(sorted(h)) for h in way] for way in pairings(first, second))
        kept = sum(NATURAL.ev if h == natural else values[h] for h in keep)
        switched = sum(values[h] for h in switch)
        if choose is None:
            value = max(kept, switched)
        else:
            value = switched if choose(keep, switch) else kept
        lost = sum(h != natural for h in keep)
        ev += p * ((1 - dealer_bj) * value - dealer_bj * lost)
    return ev / 2


# --------------------------------------------------------------------------
# The charts: how to play a hand, and what each hand is worth when switching.
# --------------------------------------------------------------------------

def _row_code(limits, up, total, soft):
    """H, S, D (double, else hit) or d (double, else stand)."""
    s = upcard(limits, up)
    sums = {STAND: 0.0, HIT: 0.0, DOUBLE: 0.0}
    for a, b in solver._hands_for("soft" if soft else "hard", total):
        weight = s.shoe[a] * (s.shoe[b] - (a == b))
        for play, r in evaluate(limits, (a, b), up, (STAND, HIT, DOUBLE)).items():
            sums[play] += weight * r.ev
    order = sorted(sums, key=sums.get, reverse=True)
    if order[0] == DOUBLE:
        return "D" if order[1] == HIT else "d"
    return "H" if order[0] == HIT else "S"


def chart_part(limits, up):
    """(EV share, EV share without ever switching, hand values, chart) for an upcard."""
    hard = {str(t): _row_code(limits, up, t, False) for t in range(4, 21)}
    soft = {str(t): _row_code(limits, up, t, True) for t in range(12, 21)}
    pairs = {}
    for r in range(1, 11):
        total, is_soft = _total((r, r))
        plays = evaluate(limits, (r, r), up)
        top = max(plays, key=lambda p: plays[p].ev)
        pairs["A" if r == 1 else str(r)] = (
            "P" if top == SPLIT else (soft if is_soft else hard)[str(total)])
    values = hand_values(limits, up)
    return (edge_for_upcard(limits, up, values),
            edge_for_upcard(limits, up, values, lambda keep, switch: False),
            values, {"hard": hard, "soft": soft, "pairs": pairs})


# A points table to switch by without a computer: tenths of a bet, for a dealer
# showing 2-6, 7-8 or 9-A. A dealt blackjack is 10. Add up both ways; more is better.
POINT_GROUPS = ((2, 3, 4, 5, 6), (7, 8), (9, 10, 1))
BLACKJACK_POINTS = 10


def point_row(hand):
    """The row a two-card hand is in: 'P8', 'S18' or 'H16'."""
    a, b = hand
    if a == b:
        return "P" + ("A" if a == 1 else str(a))
    total, soft = _total(hand)
    return f"{'S' if soft else 'H'}{total}"


def points(values):
    """{row: [points against 2-6, 7-8, 9-A]} from {up: hand_values}."""
    rows = {}
    for hand in values[2]:
        rows.setdefault(point_row(hand), []).append(
            [sum(values[u][hand] for u in g) / len(g) for g in POINT_GROUPS])
    return {row: [round(10 * sum(c) / len(c)) for c in zip(*hands)]
            for row, hands in rows.items()}


def edge_by_points(limits, up, values, table):
    column = next(i for i, g in enumerate(POINT_GROUPS) if up in g)

    def worth(hand):
        return table[point_row(hand)][column]

    def choose(keep, switch):
        kept = sum(BLACKJACK_POINTS if h == (1, 10) else worth(h) for h in keep)
        return sum(map(worth, switch)) > kept

    return edge_for_upcard(limits, up, values, choose)
