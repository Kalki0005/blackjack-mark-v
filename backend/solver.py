"""
Rule-aware blackjack solver.

Computes the expected value (EV) of every legal play for a hand, from the rules
in force, instead of reading a hand-typed chart. One unit = the original bet.

Method
  - Cards are drawn WITHOUT replacement from a fresh shoe minus the cards the
    decision is about (player's hand + dealer upcard). Other seats and the
    running count are deliberately ignored: this is basic strategy.
  - Hit / stand / double are exact under that model.
  - Splits treat each split hand independently (the standard approximation):
    every hand is played from a shoe missing both pair cards, and resplits are
    followed up to `max_hands`. The error is far smaller than any grading step.
  - The dealer always peeks under an Ace. Under a ten he peeks only when
    `peek_ten` is set. Without the peek, a late dealer blackjack takes doubled
    and split stakes too, which is why correct play vs 10 is more cautious.

Ranks are indexed by value: 1 = ace, 2..9, 10 = any ten-value card.
"""

from collections import namedtuple
from functools import lru_cache

HIT, STAND, DOUBLE, SPLIT, SURRENDER = "hit", "stand", "double", "split", "surrender"


class Rules(namedtuple("Rules", [
        "decks", "h17", "peek_ten", "das", "max_hands", "resplit_aces",
        "bj_pays", "surrender", "tens_per_deck", "draw_split_aces"])):
    """Everything the maths depends on. Hashable, so results can be cached."""
    __slots__ = ()

    def __new__(cls, decks=6, h17=False, peek_ten=False, das=True, max_hands=4,
                resplit_aces=False, bj_pays=1.5, surrender=False, tens_per_deck=16,
                draw_split_aces=False):
        return super().__new__(cls, int(decks), bool(h17), bool(peek_ten), bool(das),
                               int(max_hands), bool(resplit_aces), float(bj_pays),
                               bool(surrender), int(tens_per_deck), bool(draw_split_aces))


# A play's result: ev in original bets; win/push/lose are probabilities (per
# hand, for a split).
Result = namedtuple("Result", "ev win push lose")


def _total(cards):
    """(best total, is_soft) for a tuple of rank values."""
    hard = sum(cards)
    if 1 in cards and hard <= 11:
        return hard + 10, True
    return hard, False


@lru_cache(maxsize=None)
def _dealer_tree(up, h17):
    """Every way the dealer can finish from `up`, as a prefix tree over the
    cards drawn (order ignored), so shared draws are only multiplied once.

    Returns nodes [(parent, rank, copies already drawn, depth, outcome, orders)].
    Node 0 is the implicit root. `orders` counts the draw orders that END on
    that node (0 = just a prefix). Outcome: 17..21, 22 = bust, 0 = blackjack.
    """
    found = {}

    def draw(cards):
        total, soft = _total(cards)
        if len(cards) >= 2 and (total > 17 or (total == 17 and not (soft and h17))):
            outcome = 22 if total > 21 else total
            if len(cards) == 2 and total == 21:
                outcome = 0
            key = tuple(sorted(cards[1:]))
            found[key] = (outcome, found.get(key, (0, 0))[1] + 1)
            return
        for r in range(1, 11):
            draw(cards + (r,))

    draw((up,))
    index, nodes = {(): 0}, []
    for key in sorted({k[:i] for k in found for i in range(1, len(k) + 1)},
                      key=lambda k: (len(k), k)):
        outcome, orders = found.get(key, (0, 0))
        index[key] = len(nodes) + 1
        nodes.append((index[key[:-1]], key[-1], key.count(key[-1]) - 1,
                      len(key) - 1, outcome, orders))
    return nodes


class _Upcard:
    """Solves every player hand against one dealer upcard under one rule set."""

    def __init__(self, rules, up):
        self.rules, self.up = rules, up
        shoe = [0] + [4 * rules.decks] * 9 + [rules.tens_per_deck * rules.decks]
        shoe[up] -= 1
        self.shoe = shoe
        # The rank the hole card is known NOT to be once the dealer has peeked.
        self.barred = 10 if up == 1 else (1 if up == 10 and rules.peek_ten else 0)
        self._stand, self._play, self._dealer = {}, {}, {}

    # -- the shoe -----------------------------------------------------------

    def unseen(self, removed):
        left = self.shoe[:]
        for r in removed:
            left[r] -= 1
        return left

    def draws(self, removed):
        """[(rank, probability)] for the player's next card."""
        left = self.unseen(removed)
        n = sum(left)
        bar = self.barred
        if not bar:
            return [(r, left[r] / n) for r in range(1, 11) if left[r] > 0]
        # The hole card is some non-barred card, so barred ranks are a little
        # more likely to be drawn than their share of the unseen cards.
        others = n - left[bar]
        out = []
        for r in range(1, 11):
            if left[r] > 0:
                p = left[r] / (n - 1)
                out.append((r, p if r == bar else p * (others - 1) / others))
        return out

    # -- the dealer ---------------------------------------------------------

    def dealer(self, removed):
        """{outcome: probability}, given the player's (and split) cards."""
        removed = tuple(sorted(removed))
        cached = self._dealer.get(removed)
        if cached is not None:
            return cached
        left = self.unseen(removed)
        n = sum(left)
        inv = [1.0 / (n - d) for d in range(20)]
        dist = dict.fromkeys((0, 17, 18, 19, 20, 21, 22), 0.0)
        reach = [1.0]
        for parent, r, k, depth, outcome, orders in _dealer_tree(self.up, self.rules.h17):
            p = reach[parent] * (left[r] - k) * inv[depth]
            reach.append(p)
            if orders:
                dist[outcome] += p * orders
        if self.barred:                    # he peeked: blackjack is ruled out
            keep = 1.0 - dist[0]
            dist = {k: v / keep for k, v in dist.items()}
            dist[0] = 0.0
        self._dealer[removed] = dist
        return dist

    # -- the player ---------------------------------------------------------

    def stand(self, cards, gone=()):
        key = (cards, gone)
        r = self._stand.get(key)
        if r is None:
            total, _ = _total(cards)
            if total > 21:
                r = Result(-1.0, 0.0, 0.0, 1.0)
            else:
                win = push = lose = 0.0
                for outcome, p in self.dealer(cards + gone).items():
                    if outcome == 22 or 0 < outcome < total:
                        win += p
                    elif outcome == total:
                        push += p
                    else:                  # higher total, or a late blackjack
                        lose += p
                r = Result(win - lose, win, push, lose)
            self._stand[key] = r
        return r

    def _after_draw(self, cards, gone, value):
        ev = win = push = lose = 0.0
        for r, p in self.draws(cards + gone):
            s = value(tuple(sorted(cards + (r,))), gone)
            ev += p * s.ev
            win += p * s.win
            push += p * s.push
            lose += p * s.lose
        return Result(ev, win, push, lose)

    def hit(self, cards, gone=()):
        return self._after_draw(cards, gone, self.play_on)

    def play_on(self, cards, gone=()):
        """Best hit/stand line from here (no more doubling or splitting)."""
        key = (cards, gone)
        r = self._play.get(key)
        if r is None:
            r = self.stand(cards, gone)
            total, soft = _total(cards)
            # Hitting hard 18+ or soft 19+ is never right under any rules, so
            # those lines are not explored (21 stands automatically anyway).
            if total < (19 if soft else 18):
                h = self.hit(cards, gone)
                if h.ev > r.ev:
                    r = h
            self._play[key] = r
        return r

    def double(self, cards, gone=()):
        r = self._after_draw(cards, gone, self.stand)
        return r._replace(ev=2 * r.ev)

    def split(self, rank):
        """EV of splitting a pair of `rank` for the first time."""
        rules = self.rules
        ace = rank == 1
        one_card = ace and not rules.draw_split_aces   # usually one card each
        gone = (rank,)                     # the other half of the pair

        def finish(cards):
            if one_card:
                return self.stand(cards, gone)
            best = self.play_on(cards, gone)
            if rules.das and _total(cards)[0] < 21:
                d = self.double(cards, gone)
                if d.ev > best.ev:
                    best = d
            return best

        draws = self.draws((rank, rank))
        p_pair, paired, rest = 0.0, None, Result(0.0, 0.0, 0.0, 0.0)
        for r, p in draws:
            s = finish(tuple(sorted((rank, r))))
            if r == rank:
                p_pair, paired = p, s
            else:
                rest = Result(*(a + p * b for a, b in zip(rest, s)))
        if paired is None:
            paired = Result(0.0, 0.0, 0.0, 0.0)
        may_resplit = not ace or rules.resplit_aces

        # Resplits: value of `pending` one-card hands with `room` splits left.
        # Returns summed Results plus the expected number of hands played.
        @lru_cache(maxsize=None)
        def run(pending, room):
            if pending == 0:
                return (0.0, 0.0, 0.0, 0.0, 0.0)
            after = run(pending - 1, room)
            q = 1.0 - p_pair
            plain = tuple(a + q * b for a, b in zip(rest, after[:4])) + (q * (1 + after[4]),)
            keep = tuple(a + b for a, b in zip(paired, after[:4])) + (1 + after[4],)
            if may_resplit and room > 0 and p_pair:
                again = run(pending + 1, room - 1)
                if again[0] > keep[0]:
                    keep = again
            return tuple(a + p_pair * b for a, b in zip(plain, keep))

        ev, win, push, lose, hands = run(2, rules.max_hands - 2)
        return Result(ev, win / hands, push / hands, lose / hands)

    def bust_if_hit(self, cards, gone=()):
        return sum(p for r, p in self.draws(cards + gone) if _total(cards + (r,))[0] > 21)


@lru_cache(maxsize=64)
def _upcard(rules, up):
    return _Upcard(rules, up)


@lru_cache(maxsize=20000)
def _evaluate(rules, cards, up, can_double, can_split, can_surrender):
    solver = _upcard(rules, up)
    plays = {STAND: solver.stand(cards), HIT: solver.hit(cards)}
    if can_double:
        plays[DOUBLE] = solver.double(cards)
    if can_split:
        plays[SPLIT] = solver.split(cards[0])
    if can_surrender:
        plays[SURRENDER] = Result(-0.5, 0.0, 0.0, 1.0)
    return plays


def evaluate(rules, cards, up, can_double=True, can_split=None, can_surrender=False):
    """{play: Result} for a hand. `cards`/`up` are values (ace = 1 or 11)."""
    cards = tuple(sorted(1 if c == 11 else c for c in cards))
    up = 1 if up == 11 else up
    two = len(cards) == 2
    pair = two and cards[0] == cards[1]
    if can_split is None:
        can_split = pair
    return dict(_evaluate(rules, cards, up, bool(can_double and two),
                          bool(can_split and pair), bool(can_surrender and two)))


def bust_if_hit(rules, cards, up):
    cards = tuple(sorted(1 if c == 11 else c for c in cards))
    return _upcard(rules, 1 if up == 11 else up).bust_if_hit(cards)


# --------------------------------------------------------------------------
# The chart: basic strategy by total, averaged over the two-card hands that
# make each total (weighted by how often they are dealt).
# --------------------------------------------------------------------------

UPCARDS = (2, 3, 4, 5, 6, 7, 8, 9, 10, 11)


def _hands_for(kind, total):
    if kind == "soft":
        return [(1, total - 11)]
    hands = [(a, total - a) for a in range(2, 11) if a < total - a <= 10]
    return hands or [(total // 2, total // 2)]      # hard 4 and 20 are pairs only


@lru_cache(maxsize=None)
def chart_cell(rules, kind, total, up):
    """Ordered preference for a total: the best play first, then the fallback
    when the first is not allowed (e.g. ('double', 'hit'))."""
    solver = _upcard(rules, 1 if up == 11 else up)
    ev = {STAND: 0.0, HIT: 0.0, DOUBLE: 0.0}
    for a, b in _hands_for(kind, total):
        left = solver.shoe
        w = left[a] * (left[b] - (a == b))
        for play, r in evaluate(rules, (a, b), up, can_split=False).items():
            ev[play] += w * r.ev
    order = sorted(ev, key=ev.get, reverse=True)
    if order[0] == DOUBLE:
        return DOUBLE, next(p for p in order if p != DOUBLE)
    return (order[0],)


@lru_cache(maxsize=None)
def pair_splits(rules, rank, up):
    """True when splitting is the best play for a pair."""
    r = 1 if rank == 11 else rank
    plays = evaluate(rules, (r, r), up)
    return max(plays, key=lambda p: plays[p].ev) == SPLIT


def chart(rules):
    """The full chart, as {'pairs', 'soft', 'hard'} of {row: {upcard: play}}.
    'double' cells that fall back to stand are written 'double/stand'."""
    def cell(kind, total, up):
        c = chart_cell(rules, kind, total, up)
        return "double/stand" if c == (DOUBLE, STAND) else c[0]

    hard = {t: {u: cell("hard", t, u) for u in UPCARDS} for t in range(4, 21)}
    soft = {t: {u: cell("soft", t, u) for u in UPCARDS} for t in range(12, 21)}
    pairs = {}
    for r in range(1, 11):
        total, is_soft = _total((r, r))
        row = (soft if is_soft else hard)[total]
        pairs["A" if r == 1 else str(r)] = {
            u: SPLIT if pair_splits(rules, r, u) else row[u] for u in UPCARDS}
    return {"pairs": pairs, "soft": soft, "hard": hard}


def house_edge(rules):
    """House edge per original bet with perfect play on the first two cards'
    exact composition (no insurance, no counting)."""
    full = [0] + [4 * rules.decks] * 9 + [rules.tens_per_deck * rules.decks]
    n = sum(full)
    ev = 0.0
    for up in range(1, 11):
        p_up = full[up] / n
        solver = _upcard(rules, up)
        for a in range(1, 11):
            for b in range(a, 11):
                left = solver.shoe[:]
                ways = left[a]
                left[a] -= 1
                ways *= left[b] * (1 if a == b else 2)
                p = p_up * ways / ((n - 1) * (n - 2))
                left[b] -= 1
                hole = {1: 10, 10: 1}.get(up)
                p_bj = left[hole] / (n - 3) if hole else 0.0
                if (a, b) == (1, 10):
                    ev += p * (1 - p_bj) * rules.bj_pays
                    continue
                best = max(r.ev for r in evaluate(
                    rules, (a, b), up, can_surrender=rules.surrender).values())
                if solver.barred:          # dealer blackjack settled up front
                    best = p_bj * -1.0 + (1 - p_bj) * best
                ev += p * best
    return -ev
