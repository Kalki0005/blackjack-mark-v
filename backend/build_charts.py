"""
Regenerate the strategy charts from the solver.

    python backend/build_charts.py

Writes the same charts to backend/strategy_charts.json (hints, grading, bots)
and frontend/src/lib/strategyCharts.js (Learning Hub). Run it after changing
solver.py or the rule options; a test fails if either file is out of date.

A row is ten characters, dealer 2..10 then Ace:
  H hit · S stand · P split · D double, else hit · d double, else stand
The games without 10s (backend/no_tens_charts.json and NO_TENS_CHARTS) have rows of
ten codes instead: H, S, D, P, R (surrender, else hit), and a number after S or D
means "but hit with that many cards or more".
British Pontoon (backend/british_chart.json and BRITISH_CHART) has no dealer card:
a row is the play with 2, 3 and 4 cards.
Free Bet (backend/free_bet_charts.json and FREE_BET_CHARTS) uses the classic codes,
with one chart for a hand on the player's own bet and one for a free hand.
Switch (backend/switch_charts.json and SWITCH_CHARTS) has the classic codes for playing
a hand, `values` (what each two-card hand is worth, in 1/10000 of a bet, 2..10 then A)
and `points`, a rough version of them for a dealer 2-6, 7-8 and 9-A.
"""

import json
import os
from concurrent.futures import ProcessPoolExecutor

import british_solver
import free_bet_solver
import no_tens_solver
import switch_solver
from solver import Rules, UPCARDS, chart, house_edge

DECKS = (1, 2, 4, 6, 8)
CODES = {"hit": "H", "stand": "S", "double": "D", "double/stand": "d", "split": "P"}
HERE = os.path.dirname(os.path.abspath(__file__))
JSON_PATH = os.path.join(HERE, "strategy_charts.json")
NO_TENS_PATH = os.path.join(HERE, "no_tens_charts.json")
BRITISH_PATH = os.path.join(HERE, "british_chart.json")
FREE_BET_PATH = os.path.join(HERE, "free_bet_charts.json")
SWITCH_PATH = os.path.join(HERE, "switch_charts.json")
JS_PATH = os.path.join(HERE, "..", "frontend", "src", "lib", "strategyCharts.js")


def ruleset_key(decks, h17, peek_ten):
    return f"{decks}-{'H17' if h17 else 'S17'}-{'peek' if peek_ten else 'nopeek'}"


def build_one(args):
    decks, h17, peek_ten = args
    rules = Rules(decks=decks, h17=h17, peek_ten=peek_ten)
    edge = house_edge(rules)
    tables = {kind: {str(row): "".join(CODES[cells[u]] for u in UPCARDS)
                     for row, cells in rows.items()}
              for kind, rows in chart(rules).items()}
    return ruleset_key(*args), {"houseEdgePct": round(edge * 100, 3), **tables}


NO_TENS_GAMES = {"pontoon": None, **{f"spanish21-{d}-{'H17' if h else 'S17'}": (d, h)
                                     for d in (6, 8) for h in (False, True)}}


def no_tens_part(args):
    game, up = args
    rules = NO_TENS_GAMES[game]
    solver = no_tens_solver.spanish21(*rules) if rules else no_tens_solver.PONTOON
    return solver.chart_part(up)


def no_tens_charts(run=map, games=tuple(NO_TENS_GAMES)):
    jobs = [(game, up) for game in games for up in no_tens_solver.UPCARDS]
    parts = dict(zip(jobs, run(no_tens_part, jobs)))
    out = {}
    for game in games:
        columns = [parts[game, up] for up in no_tens_solver.UPCARDS]
        out[game] = {
            "houseEdgePct": round(-100 * sum(c[0] for c in columns), 3),
            "rescueUpTo": [c[1] for c in columns],
            **{kind: {row: " ".join(c[2][kind][row] for c in columns)
                      for row in columns[0][2][kind]} for kind in ("pairs", "soft", "hard")}}
    return out


FREE_BET_GAMES = {f"{d}-{'H17' if h else 'S17'}": (d, h) for d in (6, 8) for h in (False, True)}


def free_bet_part(args):
    game, up = args
    return free_bet_solver.chart_part(free_bet_solver.rules(*FREE_BET_GAMES[game]), up)


def free_bet_charts(run=map, games=tuple(FREE_BET_GAMES)):
    jobs = [(game, up) for game in games for up in no_tens_solver.UPCARDS]
    parts = dict(zip(jobs, run(free_bet_part, jobs)))
    out = {}
    for game in games:
        columns = [parts[game, up] for up in no_tens_solver.UPCARDS]
        out[game] = {"houseEdgePct": round(-100 * sum(c[0] for c in columns), 3)}
        for stake in ("real", "free"):
            out[game][stake] = {
                kind: {row: "".join(c[1][stake][kind][row] for c in columns) for row in rows}
                for kind, rows in columns[0][1][stake].items()}
    return out


def switch_part(args):
    game, up = args
    return switch_solver.chart_part(switch_solver.rules(*FREE_BET_GAMES[game]), up)


def switch_charts(run=map, games=tuple(FREE_BET_GAMES)):
    ups = switch_solver.UPCARDS
    jobs = [(game, up) for game in games for up in ups]
    parts = dict(zip(jobs, run(switch_part, jobs)))
    out = {}
    for game in games:
        columns = [parts[game, up] for up in ups]
        limits = switch_solver.rules(*FREE_BET_GAMES[game])
        values = {up: c[2] for up, c in zip(ups, columns)}
        points = switch_solver.points(values)
        by_points = sum(switch_solver.edge_by_points(limits, up, values[up], points) for up in ups)
        out[game] = {
            "houseEdgePct": round(-100 * sum(c[0] for c in columns), 3),
            "pointsEdgePct": round(-100 * by_points, 3),
            "neverSwitchEdgePct": round(-100 * sum(c[1] for c in columns), 3),
            **{kind: {row: "".join(c[3][kind][row] for c in columns) for row in rows}
               for kind, rows in columns[0][3].items()},
            "points": {row: " ".join(map(str, p)) for row, p in points.items()},
            "values": {f"{a},{b}": " ".join(str(round(10000 * values[up][a, b])) for up in ups)
                       for a, b in values[2]}}
    return out


def main():
    jobs = [(d, h, p) for d in DECKS for h in (False, True) for p in (False, True)]
    with ProcessPoolExecutor(max_workers=min(8, os.cpu_count() or 1)) as pool:
        charts = dict(pool.map(build_one, jobs))
        no_tens = no_tens_charts(pool.map)
        free_bet = free_bet_charts(pool.map)
        switch = switch_charts(pool.map)
    text = json.dumps(charts, indent=1)
    with open(JSON_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n")
    no_tens_text = json.dumps(no_tens, indent=1)
    with open(NO_TENS_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(no_tens_text + "\n")
    british = british_solver.chart()
    british_text = json.dumps(british, indent=1)
    with open(BRITISH_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(british_text + "\n")
    free_bet_text = json.dumps(free_bet, indent=1)
    with open(FREE_BET_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(free_bet_text + "\n")
    switch_text = json.dumps(switch, indent=1)
    with open(SWITCH_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(switch_text + "\n")
    with open(JS_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write("// GENERATED by backend/build_charts.py from the solver. Do not edit.\n"
                "// Row = dealer 2..10, A. H hit, S stand, P split, D double else hit,\n"
                "// d double else stand.\n"
                f"export const CHARTS = {text}\n\n"
                "// Games without 10s: a number means hit with that many cards or more.\n"
                f"export const NO_TENS_CHARTS = {no_tens_text}\n\n"
                "// British Pontoon: the play with 2, 3 and 4 cards.\n"
                f"export const BRITISH_CHART = {british_text}\n\n"
                "// Free Bet: codes as in CHARTS, by whose bet is on the hand.\n"
                f"export const FREE_BET_CHARTS = {free_bet_text}\n\n"
                "// Blackjack Switch: how to play a hand, and what each is worth when switching.\n"
                f"export const SWITCH_CHARTS = {switch_text}\n")
    for key, c in switch.items():
        print(f"switch   {key:7s} house edge {c['houseEdgePct']:+.3f}%  "
              f"by points {c['pointsEdgePct']:+.3f}%  never switching {c['neverSwitchEdgePct']:+.3f}%")
    for key, c in free_bet.items():
        print(f"free bet {key:7s} house edge {c['houseEdgePct']:+.3f}%")
    print(f"british          house edge {british['houseEdgePct']:+.3f}%")
    for key, c in charts.items():
        print(f"{key:14s} house edge {c['houseEdgePct']:+.3f}%")
    for key, c in no_tens.items():
        print(f"{key:16s} house edge {c['houseEdgePct']:+.3f}%")


if __name__ == "__main__":
    main()
