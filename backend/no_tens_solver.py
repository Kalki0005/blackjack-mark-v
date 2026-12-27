"""
Exact EVs for the games played without 10s: Asian Pontoon (PONTOON.md) and
Spanish 21 (SPANISH21.md).

Builds on solver.py: same shoe model (cards drawn without replacement, split
hands treated as independent). What both games change:
  - A player 21 wins at once, with bonuses for how it was made, so the best play
    depends on HOW MANY cards are held, and slightly on their suits.
  - After doubling, the player may give up the original bet to save the double.
Only Pontoon: no hole card (nothing is known about the dealer's second card),
and a dealer pontoon takes only the original bet of each hand still in play.
Only Spanish 21: the dealer checks for blackjack first, doubling is allowed on
any number of cards, and split aces may draw.

One unit = the hand's original bet (before doubling).
"""

from functools import lru_cache, partial

import solver
from solver import HIT, STAND, DOUBLE, SPLIT, SURRENDER, Result, Rules, _total

RESCUE = "rescue"
PONTOON_RULES = Rules(decks=8, h17=True, max_hands=3, resplit_aces=True,
                      surrender=True, tens_per_deck=12)


def spanish21_rules(decks=6, h17=False):
    return Rules(decks=decks, h17=h17, peek_ten=True, max_hands=4, resplit_aces=True,
                 draw_split_aces=True, surrender=True, tens_per_deck=12)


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


def _suited_share(up, decks):
    """Chance that three 7s share a suit, with the dealer showing `up`."""
    left = [decks] * 4
    if up == 7:
        left[0] -= 1
    n = sum(left)
    return sum(k * (k - 1) * (k - 2) for k in left) / (n * (n - 1) * (n - 2))


class _NoTens(solver._Upcard):
    """What both games share."""
    MUST_DRAW_BELOW = 0
    DOUBLE_ANY_COUNT = False
    ACES_COUNT_ONE_IN_DOUBLE = False
    SURRENDER_UPCARDS = tuple(range(1, 11))

    def __init__(self, rules, up):
        super().__init__(rules, up)
        s = _suited_share(up, rules.decks)
        # Average payout when the suits are not known (three of four suits pay 2).
        self._bonus3 = {(6, 7, 8): 1.5 * 15 / 16 + 2.25 / 16,
                        (7, 7, 7): 1.5 * (1 - s) + 2.25 * s}
        self._evaluated = {}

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
                if h.ev > r.ev or total < self.MUST_DRAW_BELOW:
                    r = h
                if self.DOUBLE_ANY_COUNT:
                    d = self.double(cards, gone)
                    if d.ev > r.ev:
                        r = d
            self._play[key] = r
        return r

    def doubled(self, total, seen):
        """After the double card: {stand, rescue}. EV in original bets."""
        return {STAND: self._against_dealer(total, seen, 2), RESCUE: _LOST}

    def double(self, cards, gone=()):
        base = sum(cards)
        held_ace = 1 in cards and not self.ACES_COUNT_ONE_IN_DOUBLE
        ev = win = push = lose = 0.0
        for r, p in self.draws(cards + gone):
            total = base + r
            if (r == 1 or held_ace) and total <= 11:
                total += 10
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
        n = self.dealer(cards)[0]          # a dealer pontoon takes the whole bet
        return Result(-0.5 * (1 - n) - n, 0.0, 0.0, 1.0)

    def evaluate(self, cards, plays, after_split=False):
        """{play: Result}. `cards` sorted, ace = 1."""
        key = (cards, plays, after_split)
        out = self._evaluated.get(key)
        if out is None:
            # A split hand's other card is not tracked once it has drawn.
            gone = (cards[0],) if after_split and len(cards) == 2 else ()
            make = {STAND: partial(self.stand, cards, gone), HIT: partial(self.hit, cards, gone),
                    DOUBLE: partial(self.double, cards, gone),
                    SPLIT: partial(self.split, cards[0]),
                    SURRENDER: partial(self.surrender, cards)}
            out = self._evaluated[key] = {p: make[p]() for p in plays}
        return out

    def opening_plays(self, a, b):
        plays = [HIT, DOUBLE]
        if _total((a, b))[0] >= self.MUST_DRAW_BELOW:
            plays.append(STAND)
        if a == b:
            plays.append(SPLIT)
        if self.up in self.SURRENDER_UPCARDS:
            plays.append(SURRENDER)
        return tuple(plays)


class _Pontoon(_NoTens):
    MUST_DRAW_BELOW = 12
    ACES_COUNT_ONE_IN_DOUBLE = True
    SURRENDER_UPCARDS = (1, 10)

    def __init__(self, rules, up):
        super().__init__(rules, up)
        self.barred = 0                    # no hole card: nothing was checked


class _Spanish21(_NoTens):
    DOUBLE_ANY_COUNT = True


UPCARDS = (2, 3, 4, 5, 6, 7, 8, 9, 10, 1)       # chart columns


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


class NoTensSolver:
    """One game under one set of rules."""

    def __init__(self, upcard_class, rules):
        self.rules = rules
        self.upcard = lru_cache(maxsize=10)(partial(upcard_class, rules))

    def _suit_edge(self, cards, suits, up, up_suit, bet, super_bonus, after_split):
        """How much better a hit is than the suit-blind average, when one more
        card can complete 6-7-8 or 7-7-7."""
        if len(cards) != 2:
            return 0.0
        for made in ((6, 7, 8), (7, 7, 7)):
            rest = list(made)
            if all(c in rest and not rest.remove(c) for c in cards):
                break
        else:
            return 0.0
        need, s = rest[0], self.upcard(up)
        p = dict(s.draws(cards))[need]
        average = s._bonus3[made]
        if suits[0] != suits[1]:
            return p * (1.5 - average)
        suit = suits[0]
        left = self.rules.decks - sum(1 for c in cards if c == need)
        if up == need and up_suit == suit:
            left -= 1
        share = left / s.unseen(cards)[need]
        pays = 3.0 if suit == "♠" else 2.0
        if made == (7, 7, 7) and up == 7 and not after_split and bet:
            pays += super_bonus / bet
        return p * (share * pays + (1 - share) * 1.5 - average)

    def evaluate(self, cards, suits, up, up_suit, legal, bet=0, super_bonus=0, after_split=False):
        """{play: Result} for the legal plays. Ace = 1 or 11."""
        values = tuple(1 if c == 11 else c for c in cards)
        up = 1 if up == 11 else up
        out = dict(self.upcard(up).evaluate(tuple(sorted(values)), tuple(sorted(legal)),
                                            bool(after_split)))
        if HIT in out:
            extra = self._suit_edge(values, suits, up, up_suit, bet, super_bonus, after_split)
            if extra:
                out[HIT] = out[HIT]._replace(ev=out[HIT].ev + extra)
        return out

    def evaluate_doubled(self, total, cards, up):
        """{stand, rescue} after a double, in original bets."""
        values = tuple(sorted(1 if c == 11 else c for c in cards))
        return self.upcard(1 if up == 11 else up).doubled(total, values)

    def bust_if_hit(self, cards, up):
        values = tuple(sorted(1 if c == 11 else c for c in cards))
        return self.upcard(1 if up == 11 else up).bust_if_hit(values)

    def edge_for_upcard(self, up):
        """This upcard's share of the player's EV (super bonus left out)."""
        s = self.upcard(up)
        full = [0] + [4 * self.rules.decks] * 9 + [self.rules.tens_per_deck * self.rules.decks]
        n = sum(full)
        ev = 0.0
        for a in range(1, 11):
            for b in range(a, 11):
                left = s.shoe[:]
                ways = left[a]
                left[a] -= 1
                ways *= left[b] * (1 if a == b else 2)
                left[b] -= 1
                if _total((a, b))[0] == 21:
                    best = 1.5
                else:
                    best = max(r.ev for r in s.evaluate((a, b), s.opening_plays(a, b)).values())
                    if s.barred:           # the dealer checked: settled up front
                        p = left[s.barred] / (n - 3)
                        best = (1 - p) * best - p
                ev += full[up] / n * ways / ((n - 1) * (n - 2)) * best
        return ev

    # -- the chart: best play by total AND number of cards held ------------

    def _best_by_total(self, up, total, soft, n):
        """Plays for a total made with `n` cards, best first (average over the
        hands that make it, weighted by how often they are dealt)."""
        s = self.upcard(up)
        sums = {}
        for cards in _hands(total, soft, n):
            plays = {HIT, STAND}
            if n == 2 or s.DOUBLE_ANY_COUNT:
                plays.add(DOUBLE)
            if n == 2 and up in s.SURRENDER_UPCARDS:
                plays.add(SURRENDER)
            for play, r in s.evaluate(cards, tuple(sorted(plays))).items():
                sums[play] = sums.get(play, 0.0) + _weight(s.shoe, cards) * r.ev
        if total < s.MUST_DRAW_BELOW:
            sums.pop(STAND, None)
        return sorted(sums, key=sums.get, reverse=True)

    def chart_code(self, up, total, soft):
        """H hit, S stand, D double, R surrender (else hit). A number means "but
        hit with that many cards or more": S5 = stand, hit with 5 or more."""
        any_count = self.upcard(up).DOUBLE_ANY_COUNT
        plays = {n: self._best_by_total(up, total, soft, n)[0]
                 for n in range(2, 8) if _hands(total, soft, n)}
        first = plays[min(plays)]
        code = {HIT: "H", STAND: "S", DOUBLE: "D", SURRENDER: "R"}[first]
        if first == STAND or (first == DOUBLE and any_count):
            # Seven cards hardly ever happens: not worth a chart entry.
            change = next((n for n in range(3, 7) if plays.get(n) == HIT), None)
            if change:
                code += str(change)
        return code

    def chart_column(self, up):
        """{'hard'|'soft': {total: code}, 'pairs': {rank: code}}; P = split."""
        out = {"hard": {str(t): self.chart_code(up, t, False) for t in range(4, 21)},
               "soft": {str(t): self.chart_code(up, t, True) for t in range(12, 21)},
               "pairs": {}}
        s = self.upcard(up)
        for r in range(1, 11):
            plays = s.evaluate((r, r), s.opening_plays(r, r))
            total, soft = _total((r, r))
            out["pairs"]["A" if r == 1 else str(r)] = (
                "P" if max(plays, key=lambda p: plays[p].ev) == SPLIT
                else out["soft" if soft else "hard"][str(total)])
        return out

    def rescue_up_to(self, up):
        """After a double, rescue on this total or less (0 = never). Totals below
        12 are left out: they behave like 12, as no dealer hand stops that low."""
        return max((t for t in range(12, 21)
                    if self.upcard(up).doubled(t, ())[STAND].ev < _LOST.ev), default=0)

    def chart_part(self, up):
        """Everything build_charts.py needs about one upcard."""
        return self.edge_for_upcard(up), self.rescue_up_to(up), self.chart_column(up)


@lru_cache(maxsize=None)
def spanish21(decks=6, h17=False):
    return NoTensSolver(_Spanish21, spanish21_rules(decks, h17))


PONTOON = NoTensSolver(_Pontoon, PONTOON_RULES)
