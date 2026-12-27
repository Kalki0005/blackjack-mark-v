"""
Exact EVs for Free Bet Blackjack (FREE_BET.md).

Same shoe model as solver.py. What changes:
  - The house pays for doubles on hard 9, 10 and 11 and for splits of every pair
    but tens. A free chip wins like a real one and costs nothing when it loses.
  - A dealer 22 pushes every hand still in play instead of losing.
So a hand is worth  win * (real + free) - lose * real,  and the best play depends
on whether the hand's own bet is real or free (a hand made by a free split).

One unit = the seat's original bet.
"""

from functools import lru_cache

import solver
from solver import DOUBLE, HIT, SPLIT, STAND, Result, Rules, _total

REAL, FREE = (1, 0), (0, 1)            # (real, free) units on a hand
FREE_DOUBLES = (9, 10, 11)
PUSH_22 = 22
BUST = 23


def rules(decks=6, h17=True):
    return Rules(decks=decks, h17=h17, peek_ten=True, max_hands=4, resplit_aces=True)


def is_free_double(cards):
    total, soft = _total(cards)
    return len(cards) == 2 and not soft and total in FREE_DOUBLES


def is_free_split(rank):
    return rank != 10


def doubled(cards, kind):
    """The stake after doubling: the house adds the chip on a hard 9 to 11."""
    real, free = kind
    return (real, free + 1) if is_free_double(cards) else (real + 1, free)


@lru_cache(maxsize=None)
def _dealer_paths(up, h17):
    """((ranks drawn, outcome, orders), ...): every way the dealer can finish.
    Outcome 0 = blackjack, 22 = exactly 22, 23 = any other bust."""
    paths = {}

    def draw(low, ace, drawn):
        for r in range(1, 11):
            t, a = low + r, ace or r == 1
            cards = tuple(sorted(drawn + (r,)))
            soft = a and t <= 11
            total = t + 10 if soft else t
            if len(cards) == 1 and total == 21:
                end = 0
            elif t > 21:
                end = PUSH_22 if t == 22 else BUST
            elif total >= 17 and not (soft and total == 17 and h17):
                end = total
            else:
                draw(t, a, drawn + (r,))
                continue
            paths[cards, end] = paths.get((cards, end), 0) + 1

    draw(up, up == 1, ())
    return tuple((tuple((r, cards.count(r)) for r in sorted(set(cards))), len(cards), end, n)
                 for (cards, end), n in paths.items())


class _Upcard(solver._Upcard):
    def dealer(self, removed):
        removed = tuple(sorted(removed))
        dist = self._dealer.get(removed)
        if dist is not None:
            return dist
        left = self.unseen(removed)
        n = sum(left)
        below = [1.0]
        for d in range(20):
            below.append(below[-1] / (n - d))
        ways = [[1.0] for _ in left]       # ways[r][k]: k cards of rank r in a row
        for r, c in enumerate(left):
            for k in range(20):
                ways[r].append(ways[r][-1] * max(0, c - k))
        dist = dict.fromkeys((0, 17, 18, 19, 20, 21, PUSH_22, BUST), 0.0)
        for counts, size, end, orders in _dealer_paths(self.up, self.rules.h17):
            p = orders * below[size]
            for r, k in counts:
                p *= ways[r][k]
            dist[end] += p
        if self.barred:                    # he checked: no blackjack
            keep = 1.0 - dist[0]
            dist = {k: v / keep for k, v in dist.items()}
            dist[0] = 0.0
        self._dealer[removed] = dist
        return dist

    # Who pays for a double or a split. Blackjack Switch changes these two.
    @staticmethod
    def double_stake(cards, kind):
        return doubled(cards, kind)

    @staticmethod
    def split_kind(rank):
        return FREE if is_free_split(rank) else REAL

    # -- one hand, carrying `kind` = (real, free) units ---------------------

    def stand(self, cards, gone=(), kind=REAL):
        key = (cards, gone, kind)
        r = self._stand.get(key)
        if r is None:
            total = _total(cards)[0]
            if total > 21:
                win, push, lose = 0.0, 0.0, 1.0
            else:
                d = self.dealer(cards + gone)
                push = d[PUSH_22] + d.get(total, 0.0)
                win = d[BUST] + sum(d[t] for t in range(17, total))
                lose = 1.0 - win - push
            r = self._stand[key] = Result(win * sum(kind) - lose * kind[0], win, push, lose)
        return r

    def hit(self, cards, gone=(), kind=REAL):
        return self._after_draw(cards, gone, lambda c, g: self.play_on(c, g, kind))

    def play_on(self, cards, gone=(), kind=REAL):
        key = (cards, gone, kind)
        r = self._play.get(key)
        if r is None:
            r = self.stand(cards, gone, kind)
            # A free hand has nothing to lose, so no total is ruled out up front.
            if _total(cards)[0] < 21:
                h = self.hit(cards, gone, kind)
                if h.ev > r.ev:
                    r = h
            self._play[key] = r
        return r

    def double(self, cards, gone=(), kind=REAL):
        stake = self.double_stake(cards, kind)
        return self._after_draw(cards, gone, lambda c, g: self.stand(c, g, stake))

    def split(self, rank, kind=REAL, hands=1):
        """Splitting a pair on a hand of `kind` when the seat has `hands` hands."""
        limits, ace = self.rules, rank == 1
        gone = (rank,)
        new = self.split_kind(rank)

        def finish(cards, k):
            if ace and not limits.draw_split_aces:
                return self.stand(cards, gone, k)
            best = self.play_on(cards, gone, k)
            if limits.das and _total(cards)[0] < 21:
                best = max(best, self.double(cards, gone, k), key=lambda r: r.ev)
            return best

        chances = dict(self.draws((rank, rank)))
        again = chances.get(rank, 0.0)
        may_resplit = not ace or limits.resplit_aces

        @lru_cache(maxsize=None)
        def one(k):
            """(sum over the cards that do not pair up, value of a new pair)"""
            rest = [0.0] * 4
            for r, p in chances.items():
                if r != rank:
                    rest = [a + p * b for a, b in zip(rest, finish(tuple(sorted((rank, r))), k))]
            return tuple(rest), finish((rank, rank), k)

        @lru_cache(maxsize=None)
        def run(pending, room):
            """Summed Results, and the hands played, for one-card hands `pending`."""
            if not pending:
                return (0.0,) * 5
            k, others = pending[0], pending[1:]
            rest, paired = one(k)
            after = run(others, room)
            q = 1.0 - again
            plain = tuple(a + q * b for a, b in zip(rest, after)) + (q * (1 + after[4]),)
            if not again:
                return plain
            keep = tuple(a + b for a, b in zip(paired, after)) + (1 + after[4],)
            if may_resplit and room > 0:
                keep = max(keep, run((k, new) + others, room - 1))
            return tuple(a + again * b for a, b in zip(plain, keep))

        ev, win, push, lose, played = run((kind, new), limits.max_hands - hands - 1)
        return Result(ev, win / played, push / played, lose / played)


@lru_cache(maxsize=64)
def upcard(limits, up):
    return _Upcard(limits, up)


@lru_cache(maxsize=20000)
def _evaluate(limits, cards, up, kind, plays, hands):
    s = upcard(limits, up)
    make = {STAND: lambda: s.stand(cards, (), kind), HIT: lambda: s.hit(cards, (), kind),
            DOUBLE: lambda: s.double(cards, (), kind),
            SPLIT: lambda: s.split(cards[0], kind, hands)}
    return {p: make[p]() for p in plays}


def evaluate(limits, cards, up, kind=REAL, legal=None, hands=1):
    """{play: Result} in original bets. Values, ace = 1 or 11."""
    cards = tuple(sorted(1 if c == 11 else c for c in cards))
    if legal is None:
        legal = {STAND, HIT} | ({DOUBLE} if len(cards) == 2 else set())
        if len(cards) == 2 and cards[0] == cards[1]:
            legal.add(SPLIT)
    return dict(_evaluate(limits, cards, 1 if up == 11 else up, kind,
                          tuple(sorted(legal)), hands))


def bust_if_hit(limits, cards, up):
    cards = tuple(sorted(1 if c == 11 else c for c in cards))
    return upcard(limits, 1 if up == 11 else up).bust_if_hit(cards)


def edge_for_upcard(limits, up):
    """This upcard's share of the player's EV."""
    s = upcard(limits, up)
    full = [0] + [4 * limits.decks] * 9 + [16 * limits.decks]
    n = sum(full)
    ev = 0.0
    for a in range(1, 11):
        for b in range(a, 11):
            left = s.shoe[:]
            ways = left[a]
            left[a] -= 1
            ways *= left[b] * (1 if a == b else 2)
            left[b] -= 1
            natural = left[s.barred] / (n - 3) if s.barred else 0.0
            if _total((a, b))[0] == 21:
                value = 1.5 * (1 - natural)
            else:
                best = max(r.ev for r in evaluate(limits, (a, b), up).values())
                value = (1 - natural) * best - natural
            ev += full[up] / n * ways / ((n - 1) * (n - 2)) * value
    return ev


# --------------------------------------------------------------------------
# The chart: one for a hand with the player's own bet, one for a free hand.
# --------------------------------------------------------------------------

def _row_code(limits, up, kind, total, soft):
    """H, S, D (double, else hit) or d (double, else stand)."""
    s = upcard(limits, up)
    sums = {STAND: 0.0, HIT: 0.0, DOUBLE: 0.0}
    for a, b in solver._hands_for("soft" if soft else "hard", total):
        weight = s.shoe[a] * (s.shoe[b] - (a == b))
        for play, r in evaluate(limits, (a, b), up, kind, (STAND, HIT, DOUBLE)).items():
            sums[play] += weight * r.ev
    order = sorted(sums, key=sums.get, reverse=True)
    if order[0] == DOUBLE:
        return "D" if order[1] == HIT else "d"
    return "H" if order[0] == HIT else "S"


def chart_column(limits, up):
    """{'real'|'free': {'hard'|'soft'|'pairs': {row: code}}} for one upcard."""
    out = {}
    for name, kind in (("real", REAL), ("free", FREE)):
        hard = {str(t): _row_code(limits, up, kind, t, False) for t in range(4, 21)}
        soft = {str(t): _row_code(limits, up, kind, t, True) for t in range(12, 21)}
        pairs = {}
        for r in range(1, 11 if kind == REAL else 10):     # tens never split for free
            total, is_soft = _total((r, r))
            plays = evaluate(limits, (r, r), up, kind)
            best = max(plays, key=lambda p: plays[p].ev)
            pairs["A" if r == 1 else str(r)] = (
                "P" if best == SPLIT else (soft if is_soft else hard)[str(total)])
        out[name] = {"hard": hard, "soft": soft, "pairs": pairs}
    return out


def chart_part(limits, up):
    return edge_for_upcard(limits, up), chart_column(limits, up)
