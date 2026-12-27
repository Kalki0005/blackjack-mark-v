"""
Exact EVs for British Pontoon (BRITISH_PONTOON.md).

Both dealer cards are hidden, so nothing is known about the dealer except that
he has no pontoon (he checks first). The best play depends only on the player's
own cards: the total and HOW MANY there are, because five cards without going
bust pay 2:1.

Cards are drawn without replacement. Split hands are treated as independent, and
the small effect of the player's cards on the dealer's results is added up card
by card (8 decks: the error is far below 0.01%).

One unit = the hand's original bet (before doubling).
"""

from functools import lru_cache

from solver import DOUBLE, HIT, SPLIT, STAND, Result

DECKS = 8
STAND_FROM = 15
MAX_HANDS = 3
FIVE = "five"
BUST = "bust"
_FULL = (0,) + (4 * DECKS,) * 9 + (16 * DECKS,)


def _total(cards):
    t = sum(cards)
    return (t + 10, True) if 1 in cards and t <= 11 else (t, False)


def _dealer(shoe):
    """({17..21, "five", "bust": chance}, chance of a pontoon); the first part
    is given that the dealer has no pontoon. Hits soft 17, stops at five cards."""
    out = {k: 0.0 for k in (17, 18, 19, 20, 21, FIVE, BUST)}
    left = list(shoe)
    natural = 0.0

    def draw(low, ace, n, p, size):
        nonlocal natural
        for r in range(1, 11):
            if not left[r]:
                continue
            q = p * left[r] / size
            t, a = low + r, ace or r == 1
            soft = a and t <= 11
            total = t + 10 if soft else t
            if n == 1 and total == 21:
                natural += q
            elif t > 21:
                out[BUST] += q
            elif n == 4:
                out[FIVE] += q
            elif n >= 1 and total >= 17 and not (soft and total == 17):
                out[total] += q
            else:
                left[r] -= 1
                draw(t, a, n + 1, q, size - 1)
                left[r] += 1

    draw(0, False, 0, 1.0, sum(left))
    return {k: v / (1 - natural) for k, v in out.items()}, natural


def _without(cards):
    left = list(_FULL)
    for c in cards:
        left[c] -= 1
    return left


@lru_cache(maxsize=None)
def _effects():
    base, natural = _dealer(_FULL)
    each = {}
    for r in range(1, 11):
        d, n = _dealer(_without((r,)))
        each[r] = ({k: d[k] - base[k] for k in base}, n - natural)
    return base, natural, each


@lru_cache(maxsize=None)
def _dealer_given(cards):
    base, _, each = _effects()
    return {k: v + sum(each[c][0][k] for c in cards) for k, v in base.items()}


def _natural_chance(left):
    n = sum(left)
    return 2 * left[1] * left[10] / (n * (n - 1))


@lru_cache(maxsize=None)
def draws(cards):
    """((rank, chance), ...) for the next card, given no dealer pontoon."""
    left = _without(cards)
    n = sum(left)
    weights = []
    for r in range(1, 11):
        w = left[r] / n
        left[r] -= 1
        weights.append((r, w * (1 - _natural_chance(left))))
        left[r] += 1
    whole = sum(w for _, w in weights)
    return tuple((r, w / whole) for r, w in weights)


def _scale(r, m):
    return r._replace(ev=r.ev * m)


def _average(parts):
    parts = list(parts)
    return Result(*(sum(p * r[i] for p, r in parts) for i in range(4)))


@lru_cache(maxsize=None)
def stand(cards):
    """The hand against the dealer, one unit. Ties lose."""
    d = _dealer_given(cards)
    total = _total(cards)[0]
    if len(cards) == 5:
        return Result(2 * (1 - d[FIVE]) - d[FIVE], 1 - d[FIVE], 0.0, d[FIVE])
    win = d[BUST] + sum(d[t] for t in range(17, total))
    return Result(2 * win - 1, win, 0.0, 1 - win)


_LOST = Result(-1.0, 0.0, 0.0, 1.0)


@lru_cache(maxsize=None)
def _drawn(cards, doubled):
    """One more card, then the best play. One unit = the bet now on the hand."""
    return _average((p, best(tuple(sorted(cards + (r,))), doubled)) for r, p in draws(cards))


@lru_cache(maxsize=None)
def best(cards, doubled=False):
    if _total(cards)[0] > 21:
        return _LOST
    if len(cards) == 5:
        return stand(cards)
    return max(evaluate(cards, doubled=doubled).values(), key=lambda r: r.ev)


@lru_cache(maxsize=None)
def evaluate(cards, doubled=False):
    """{play: Result} without splitting, in bets now on the hand."""
    out = {HIT: _drawn(cards, doubled)}
    if _total(cards)[0] >= STAND_FROM:
        out[STAND] = stand(cards)
    if not doubled:
        out[DOUBLE] = _scale(_drawn(cards, True), 2)
    return out


@lru_cache(maxsize=None)
def split(rank, hands=1, split_pontoon=True):
    """Splitting a pair when the seat already has `hands` hands."""
    pair = (rank, rank)
    parts, again, chance = [], None, 0.0
    for r, p in draws(pair):
        cards = tuple(sorted((rank, r)))
        one = (Result(2.0, 1.0, 0.0, 0.0) if split_pontoon and _total(cards)[0] == 21
               else best(cards))
        parts.append((p, one))
        if r == rank:
            again, chance = one, p
    each = _average(parts)
    ev = 2 * each.ev
    slots = MAX_HANDS - hands - 1          # further splits still allowed
    if slots > 0:
        gain = max(0.0, 2 * each.ev - again.ev)
        ev += chance * gain * (2 - chance)
    return each._replace(ev=ev)


def house_edge(split_pontoon=True):
    n = sum(_FULL)
    ev = 0.0
    for a in range(1, 11):
        for b in range(a, 11):
            ways = _FULL[a] * (_FULL[b] - (a == b)) * (1 if a == b else 2) / (n * (n - 1))
            natural = _natural_chance(_without((a, b)))
            if _total((a, b))[0] == 21:
                top = 2.0
            else:
                top = best((a, b)).ev
                if a == b:
                    top = max(top, split(a, 1, split_pontoon).ev)
            ev += ways * ((1 - natural) * top - natural)
    return -ev


def hands(total, soft, n):
    """Every set of `n` cards making a total."""
    out = []

    def grow(cards, low, left, need):
        if not left:
            if not need and _total(cards) == (total, soft):
                out.append(cards)
            return
        for r in range(low, 11):
            if r * left > need:
                break
            grow(cards + (r,), r, left - 1, need - r)
    grow((), 1, n, total - 10 if soft else total)
    return out


def _weight(cards):
    left, w = list(_FULL), 1.0
    for i, c in enumerate(cards):
        w *= left[c]
        left[c] -= 1
    for c in set(cards):
        for k in range(2, cards.count(c) + 1):
            w /= k
    return w


def ranked(total, soft, n, doubled=False):
    """[(play, average EV)], best first, over the hands making this total."""
    sums, weight = {}, 0.0
    for cards in hands(total, soft, n):
        w = _weight(cards)
        weight += w
        for play, r in evaluate(cards, doubled).items():
            sums[play] = sums.get(play, 0.0) + w * r.ev
    return sorted(((p, v / weight) for p, v in sums.items()), key=lambda x: -x[1])


def bust_if_hit(cards):
    return sum(p for r, p in draws(cards) if _total(cards + (r,))[0] > 21)


CODES = {HIT: "H", STAND: "S", DOUBLE: "D"}


def chart():
    """{'hard'|'soft': {total: codes for 2, 3 and 4 cards}, 'afterDouble': same,
    'pairs': {rank: code}}. "-" means that hand cannot happen."""
    def row(total, soft, doubled):
        codes = [CODES[ranked(total, soft, n, doubled)[0][0]] if hands(total, soft, n) else "-"
                 for n in (2, 3, 4)]
        if doubled or (soft and total == 21):
            codes[0] = "-"                 # a pontoon, or no card bought yet
        return " ".join(codes)

    def rows(doubled):
        return {"hard": {str(t): row(t, False, doubled) for t in range(4, 22)},
                "soft": {str(t): row(t, True, doubled) for t in range(12, 22)}}

    pairs = {}
    for r in range(1, 11):
        plays = {p: v.ev for p, v in evaluate((r, r)).items()}
        plays[SPLIT] = split(r).ev
        play = max(plays, key=plays.get)
        pairs["A" if r == 1 else str(r)] = "P" if play == SPLIT else CODES[play]
    return {"houseEdgePct": round(100 * house_edge(), 3), **rows(False),
            "pairs": pairs, "afterDouble": rows(True)}
