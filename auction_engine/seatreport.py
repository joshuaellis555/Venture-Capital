"""Seat balance report: how each seat does, per run (Dec 4).

    python -m auction_engine.seatreport RUN_DIR [RUN_DIR ...]

For each run (its player count is read from the games): each seat's win rate (a tie counts as a share) with its
standard error, final score vs the table average, cards bought, franchises, and how often it bought first.
Seat 1 is the start player. Even is 1/players.
"""
from __future__ import annotations

import json
import math
import os
import statistics as st
import sys


def report(path: str) -> str:
    games = [json.loads(l) for l in open(os.path.join(path, 'games.jsonl'), encoding='utf-8')]
    if not games:
        return f'{path}: no games'
    by_n = {}
    for g in games:
        by_n.setdefault(len(g['scores']), []).append(g)
    out = []
    for n, gs in sorted(by_n.items()):
        wins = [[0.0] * len(gs) for _ in range(n)]
        vt = [[] for _ in range(n)]
        buys = [0] * n
        fr = [0] * n
        first = [0] * n
        for gi, g in enumerate(gs):
            tot = [s['total'] for s in g['scores']]
            for p in g['winners']:
                wins[p][gi] = 1 / len(g['winners'])
            for p in range(n):
                vt[p].append(tot[p] - (sum(tot) - tot[p]) / (n - 1))
                fr[p] += g['scores'][p].get('n_franchised', 0)
            for b in g['buys']:
                buys[b[0]] += 1
            if g['buys']:
                first[g['buys'][0][0]] += 1
        G = len(gs)
        meta = {}
        try:
            meta = json.load(open(os.path.join(path, 'meta.json')))
        except (OSError, ValueError):
            pass
        cfg = meta.get('config', {})
        bonus = ', '.join(f'{k[5:]} {cfg[k]}' for k in ('seat_track', 'seat_money', 'seat_red', 'seat_green', 'seat_points')
                          if cfg.get(k))
        out.append(f'{os.path.basename(os.path.normpath(path))}: {G} games, {n} players, {meta.get("spec", "?")}  '
                   f'(even = {100 / n:.1f}%)')
        out.append(f'  seat bonuses: {bonus or "none"}   (start track {cfg.get("start_track", 0)}'
                   f'{"" if cfg.get("seed_track", True) is False else " + seeding"})')
        out.append('  seat     win            vs table        buys/g  franchised/g  bought first')
        for p in range(n):
            w = st.mean(wins[p])
            se = math.sqrt(w * (1 - w) / G)
            v, vse = st.mean(vt[p]), st.stdev(vt[p]) / math.sqrt(G)
            out.append(f'  {p + 1}     {100 * w:5.1f}% ±{100 * se:3.1f}   {v:+6.2f} ±{vse:4.2f}    {buys[p] / G:5.2f}   '
                       f'{fr[p] / G:6.2f}       {100 * first[p] / G:5.1f}%')
        spread = max(st.mean(w) for w in wins) - min(st.mean(w) for w in wins)
        out.append(f'  spread between the best and worst seat: {100 * spread:.1f} points')
    return '\n'.join(out)


def main(argv=None):
    paths = (argv if argv is not None else sys.argv[1:])
    if not paths:
        print(__doc__)
        return
    print('\n\n'.join(report(p) for p in paths))


if __name__ == '__main__':
    main()
