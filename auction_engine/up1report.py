"""Dec 15 "up 1" experiment report: v6 final against the two ways of dropping the up 1 on Place.

    python -m auction_engine.up1report BASE_DIR RUN_DIR [RUN_DIR ...]

Prints the rule sets side by side (scores, pace, track, prices, seats), then the paired comparison against
the base from compare.py (same seeds, game for game) and each run's seat report.
"""
from __future__ import annotations

import os
import statistics as st
import sys

from .compare import compare
from .overnight import load
from .seatreport import report as seat_report


def _row(path: str) -> dict:
    rows = load(os.path.join(path, 'games.jsonl'))
    if not rows:
        return {}
    n = len(rows[0]['scores'])
    tot = [x['total'] for r in rows for x in r['scores']]
    G = len(rows)
    buys = [b for r in rows for b in r['buys']]
    mains = [m for r in rows for m in r['mains']]
    wins = [0.0] * n
    for r in rows:
        for w in r['winners']:
            wins[w] += 1 / len(r['winners'])
    return {
        'games': G,
        'avg score': st.mean(tot),
        'winner': st.mean(max(x['total'] for x in r['scores']) for r in rows),
        'last': st.mean(min(x['total'] for x in r['scores']) for r in rows),
        'ability pts': st.mean(x['recall_pts'] for r in rows for x in r['scores']),
        'franchise pts': st.mean(x['franchise'] + x['starter'] for r in rows for x in r['scores']),
        'cards bought/pl': len(buys) / G / n,
        'franchised/pl': st.mean(x['n_franchised'] for r in rows for x in r['scores']),
        'price paid': st.mean(b[2] for b in buys) if buys else 0.0,
        'over printed': st.mean(b[3] for b in buys) if buys else 0.0,
        'contested buys %': 100 * sum(b[3] > 0 for b in buys) / len(buys) if buys else 0.0,
        'place mains %': 100 * sum(m[2] == 'place' for m in mains) / len(mains) if mains else 0.0,
        'recalls/pl': st.mean(x for r in rows for x in r['recalls']),
        'peak track': st.mean(x['max_track'] for r in rows for x in r['scores']),
        'seat spread %': 100 * (max(wins) - min(wins)) / G,
    }


def side_by_side(paths: list) -> str:
    cols = [(os.path.basename(os.path.normpath(p)), _row(p)) for p in paths]
    cols = [(name, r) for name, r in cols if r]
    if not cols:
        return 'no games yet'
    keys = list(cols[0][1])
    out = [f"{'':<20}" + ''.join(f'{name:>12}' for name, _ in cols)]
    for k in keys:
        out.append(f'{k:<20}' + ''.join(f'{r[k]:>12.0f}' if k == 'games' else f'{r[k]:>12.2f}' for _, r in cols))
    return '\n'.join(out)


def main(argv=None):
    paths = argv if argv is not None else sys.argv[1:]
    if len(paths) < 2:
        print(__doc__)
        return
    print(side_by_side(paths))
    print('\nPaired against', os.path.basename(os.path.normpath(paths[0])), '(same seeds; ± is one standard error):')
    for r in compare(paths[0], paths[1:]):
        print(f"  {r['run']:<10} avg {r['avg_vs_base']:+6.2f} ±{r['avg_se']:.2f}   winner {r['winner_vs_base']:+6.2f} "
              f"±{r['winner_se']:.2f}   last {r['last_vs_base']:+6.2f} ±{r['last_se']:.2f}   last/winner "
              f"{100 * r['last_share_vs_base']:+5.1f} ±{100 * r['last_share_se']:.1f} pp")
    print()
    print('\n\n'.join(seat_report(p) for p in paths))


if __name__ == '__main__':
    main()
