"""
Exact EVs for Asian Pontoon (rules and sources: PONTOON.md).

Builds on solver.py: same shoe model (cards drawn without replacement, split
hands treated as independent). What Pontoon changes:
  - No 10s in the deck, and no hole card, so nothing is known about the dealer's
    second card while the player acts.
  - A player 21 wins at once, with bonuses for how it was made, so the best play
    depends on HOW MANY cards are held, and slightly on their suits.
  - A dealer pontoon takes only the original bet of each hand still in play.
  - After doubling, the player may give up the original bet to save the double.

One unit = the hand's original bet (before doubling).
"""

from functools import lru_cache

import solver
from solver import HIT, STAND, DOUBLE, SPLIT, SURRENDER, Result, Rules, _total

RESCUE = "rescue"
RULES = Rules(decks=8, h17=True, peek_ten=False, das=True, max_hands=3,
              resplit_aces=True, bj_pays=1.5, surrender=True, tens_per_deck=12)

MUST_DRAW_BELOW = 12
BONUS_BY_CARDS = {5: 1.5, 6: 2.0}      # 7 or more cards: 3.0
_LOST = Result(-1.0, 0.0, 0.0, 1.0)


def bonus_multiple(values, suits):
    """What an undoubled 21 pays per unit bet, apart from a natural."""
    n = len(values)
    if n >= 7:
        return 3.0
    if n in BONUS_BY_CARDS:
        return BONUS_BY_CARDS[n]
    if tuple(sorted(values)) in ((6, 7, 8), (7, 7, 7)):
        if len(set(suits)) == 1:
            return 3.0 if suits[0] == "♠" else 2.0
        return 1.5
    return 1.0


def super_bonus(bet):
    """Extra chips for a suited 7-7-7 against a dealer 7."""
    return 5000 if bet >= 100 else 1000 if bet >= 10 else 0


def _suited_share(up):
    """Chance that three 7s share a suit, with the dealer showing `up`."""
    d = RULES.decks
    left = [d] * 4
    if up == 7:
        left[0] -= 1
    n = sum(left)
    return sum(k * (k - 1) * (k - 2) for k in left) / (n * (n - 1) * (n - 2))


class _Upcard(solver._Upcard):
    def __init__(self, up):
        super().__init__(RULES, up)
        self.barred = 0                    # no hole card: nothing was peeked at
        s = _suited_share(up)
        # Average payout when the suits are not known (three of four suits pay 2).
        self._bonus3 = {(6, 7, 8): 1.5 * 15 / 16 + 2.25 / 16,
                        (7, 7, 7): 1.5 * (1 - s) + 2.25 * s}

    def natural(self, seen):
        return self.dealer(seen)[0]

    def _pays(self, cards, gone):
        if len(cards) == 2:
            return 1.0 if gone else 1.5
        return self._bonus3.get(cards) or bonus_multiple(cards, "xy")

    def _against_dealer(self, total, seen, stake):
        d = self.dealer(seen)
        win = d[22] + sum(p for t, p in d.items() if 0 < t < total)
        push = d.get(total, 0.0)
        lose = 1.0 - win - push
        # Of the losses, d[0] is a dealer pontoon: that only takes one unit.
        return Result(stake * (win - (lose - d[0])) - d[0], win, push, lose)

    def stand(self, cards, gone=()):
        key = (cards, gone)
        r = self._stand.get(key)
        if r is None:
            total, _ = _total(cards)
            if total > 21:
                r = _LOST
            elif total == 21:
                r = Result(self._pays(cards, gone), 1.0, 0.0, 0.0)
            else:
                r = self._against_dealer(total, cards + gone, 1)
            self._stand[key] = r
        return r

    def play_on(self, cards, gone=()):
        key = (cards, gone)
        r = self._play.get(key)
        if r is None:
            r = self.stand(cards, gone)
            total, soft = _total(cards)
            if total < 21 and (soft or total < 19):
                h = self.hit(cards, gone)
                if h.ev > r.ev or total < MUST_DRAW_BELOW:
                    r = h
            self._play[key] = r
        return r

    def doubled(self, total, seen):
        """After the double card: {stand, rescue}. EV in original bets."""
        return {STAND: self._against_dealer(total, seen, 2), RESCUE: _LOST}

    def double(self, cards, gone=()):
        base = sum(cards)                  # aces already held count as 1
        ev = win = push = lose = 0.0
        for r, p in self.draws(cards + gone):
            total = base + (11 if r == 1 and base <= 10 else r)
            if total > 21:
                s = Result(-2.0, 0.0, 0.0, 1.0)
            elif total == 21:
                s = Result(2.0, 1.0, 0.0, 0.0)
            else:
                s = max(self.doubled(total, cards + (r,) + gone).values(), key=lambda x: x.ev)
            ev += p * s.ev
            win += p * s.win
            push += p * s.push
            lose += p * s.lose
        return Result(ev, win, push, lose)

    def surrender(self, cards):
        n = self.natural(cards)
        return Result(-0.5 * (1 - n) - n, 0.0, 0.0, 1.0)


@lru_cache(maxsize=10)
def _upcard(up):
    return _Upcard(up)


@lru_cache(maxsize=200000)
def _evaluate(cards, up, after_split, plays):
    s = _upcard(up)
    gone = (cards[0],) if after_split and len(cards) == 2 else ()
    # A split hand's other card is not tracked once it has drawn; `after_split`
    # still matters for a two-card 21, which has already been paid by then.
    make = {STAND: lambda: s.stand(cards, gone), HIT: lambda: s.hit(cards, gone),
            DOUBLE: lambda: s.double(cards, gone), SPLIT: lambda: s.split(cards[0]),
            SURRENDER: lambda: s.surrender(cards)}
    return {p: make[p]() for p in plays}


def _suit_edge(cards, suits, up, up_suit, bet, after_split):
    """How much better a hit is than the suit-blind average, when one more card
    can complete 6-7-8 or 7-7-7."""
    if len(cards) != 2:
        return 0.0
    for made in ((6, 7, 8), (7, 7, 7)):
        rest = list(made)
        if all(c in rest and not rest.remove(c) for c in cards):
            break
    else:
        return 0.0
    need, s = rest[0], _upcard(up)
    p = dict(s.draws(cards))[need]
    average = s._bonus3[made]
    if suits[0] != suits[1]:
        return p * (1.5 - average)
    suit = suits[0]
    left = RULES.decks - sum(1 for c, x in zip(cards, suits) if c == need)
    if up == need and up_suit == suit:
        left -= 1
    share = left / s.unseen(cards)[need]
    pays = 3.0 if suit == "♠" else 2.0
    if made == (7, 7, 7) and up == 7 and not after_split and bet:
        pays += super_bonus(bet) / bet
    return p * (share * pays + (1 - share) * 1.5 - average)


def evaluate(cards, suits, up, up_suit, legal, bet=0, after_split=False):
    """{play: Result} for the legal plays. Ace = 1 or 11."""
    values = tuple(1 if c == 11 else c for c in cards)
    up = 1 if up == 11 else up
    out = dict(_evaluate(tuple(sorted(values)), up, bool(after_split), tuple(sorted(legal))))
    if HIT in out:
        extra = _suit_edge(values, suits, up, up_suit, bet, after_split)
        if extra:
            out[HIT] = out[HIT]._replace(ev=out[HIT].ev + extra)
    return out


def evaluate_doubled(total, cards, up):
    """{stand, rescue} after a double, in original bets."""
    values = tuple(sorted(1 if c == 11 else c for c in cards))
    return _upcard(1 if up == 11 else up).doubled(total, values)


def bust_if_hit(cards, up):
    values = tuple(sorted(1 if c == 11 else c for c in cards))
    return _upcard(1 if up == 11 else up).bust_if_hit(values)


def opening_plays(a, b, up):
    plays = [HIT, DOUBLE]
    if _total((a, b))[0] >= MUST_DRAW_BELOW:
        plays.append(STAND)
    if a == b:
        plays.append(SPLIT)
    if up in (1, 10):
        plays.append(SURRENDER)
    return plays


def edge_for_upcard(up):
    """This upcard's share of the player's EV (super bonus left out)."""
    s = _upcard(up)
    full = [0] + [4 * RULES.decks] * 9 + [RULES.tens_per_deck * RULES.decks]
    n = sum(full)
    ev = 0.0
    for a in range(1, 11):
        for b in range(a, 11):
            left = s.shoe[:]
            ways = left[a]
            left[a] -= 1
            ways *= left[b] * (1 if a == b else 2)
            if _total((a, b))[0] == 21:
                best = 1.5
            else:
                plays = _evaluate((a, b), up, False, tuple(opening_plays(a, b, up)))
                best = max(r.ev for r in plays.values())
            ev += full[up] / n * ways / ((n - 1) * (n - 2)) * best
    return ev


# --------------------------------------------------------------------------
# The chart: best play by total AND number of cards held.
# --------------------------------------------------------------------------

UPCARDS = (2, 3, 4, 5, 6, 7, 8, 9, 10, 1)


def _hands(total, soft, n):
    """Every unsuited, unpaired-as-a-pair composition of `n` cards for a total."""
    out = []

    def grow(cards, low, left, need):
        if left == 0:
            if need == 0 and _total(cards) == (total, soft):
                out.append(cards)
            return
        for r in range(low, 11):
            if r * left > need:
                break
            grow(cards + (r,), r, left - 1, need - r)
    grow((), 1, n, total - 10 if soft else total)
    if n == 2 and len(out) > 1:
        out = [c for c in out if c[0] != c[1]] or out
    return out


def _weight(shoe, cards):
    w = 1.0
    for r in set(cards):
        k = cards.count(r)
        for i in range(k):
            w *= (shoe[r] - i) / (i + 1)
    return w


def chart_column(up):
    """{'hard'|'soft': {total: code}, 'pairs': {rank: code}} for one upcard.

    Codes: H hit, S stand, D double (else hit), d double (else stand), P split,
    R surrender (else hit); a digit n means "stand, but hit with n or more cards".
    """
    s = _upcard(up)

    def best(total, soft, n):
        sums = {}
        for cards in _hands(total, soft, n):
            w = _weight(s.shoe, cards)
            plays = {HIT: s.hit(cards), STAND: s.stand(cards)}
            if n == 2:
                plays[DOUBLE] = s.double(cards)
                if up in (1, 10):
                    plays[SURRENDER] = s.surrender(cards)
            for p, r in plays.items():
                sums[p] = sums.get(p, 0.0) + w * r.ev
        if total < MUST_DRAW_BELOW:
            sums.pop(STAND, None)
        return sorted(sums, key=sums.get, reverse=True)

    def code(total, soft):
        order = best(total, soft, 2) if _hands(total, soft, 2) else best(total, soft, 3)
        rest = next(p for p in order if p in (HIT, STAND))
        if order[0] == DOUBLE:
            return "D" if rest == HIT else "d"
        if order[0] == SURRENDER:
            return "R"
        if rest == HIT:
            return "H"
        for n in range(3, 7):
            if _hands(total, soft, n) and best(total, soft, n)[0] == HIT:
                return str(n)
        return "S"

    out = {"hard": {str(t): code(t, False) for t in range(4, 21)},
           "soft": {str(t): code(t, True) for t in range(12, 21)}, "pairs": {}}
    for r in range(1, 11):
        plays = _evaluate((r, r), up, False, tuple(opening_plays(r, r, up)))
        total, soft = _total((r, r))
        out["pairs"]["A" if r == 1 else str(r)] = (
            "P" if max(plays, key=lambda p: plays[p].ev) == SPLIT
            else out["soft" if soft else "hard"][str(total)])
    return out


def rescue_up_to(up):
    """After a double, rescue on this total or less (0 = never). Totals below 12
    are left out: they behave like 12, as no dealer hand stops that low."""
    return max((t for t in range(12, 21)
                if _upcard(up).doubled(t, ())[STAND].ev < _LOST.ev), default=0)


def upcard_summary(up):
    return up, edge_for_upcard(up), chart_column(up), rescue_up_to(up)
