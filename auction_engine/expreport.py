"""Experiment report (Dec 15): a base run against variant runs played on the same seeds.

    python -m auction_engine.expreport BASE_DIR RUN_DIR [RUN_DIR ...]

Prints the runs side by side (scores, pace, track, prices, Civic Fund and public-space use, seats), then the
paired comparison against the base from compare.py (same seeds, game for game) and each run's seat report.
"""
from __future__ import annotations

import os
import statistics as st
import sys

from .compare import compare
from .overnight import load
from .seatreport import report as seat_report


def _tiers(rows) -> str:
    t = [e[3] for r in rows for e in r['effects'] if e[2] == 'launch' and e[3]]
    return '/'.join(f'{100 * t.count(k) / len(t):.0f}' for k in (1, 2, 3)) if t else '-'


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
        'White made/pl': st.mean(x['made_W'] for r in rows for x in r['scores']),
        'Civic pts/pl': st.mean(x['space_pts'] for r in rows for x in r['scores']),
        'Civic pts from W/pl': sum(u[2] for r in rows for u in r['space_uses'] if u[1] == 'W') / G / n,
        'court buys/g': sum(1 for r in rows for e in r['effects'] if e[2] == 'court_buy' and e[3]) / G,
        'registry uses/g': sum(1 for r in rows for e in r['effects'] if e[2] == 'launch' and e[3]) / G,
        ' ...tier 1/2/3 %': _tiers(rows),
        'claims/g': sum(len(r['claims']) for r in rows) / G,
        'seat spread %': 100 * (max(wins) - min(wins)) / G,
    }


def side_by_side(paths: list) -> str:
    cols = [(os.path.basename(os.path.normpath(p)), _row(p)) for p in paths]
    cols = [(name, r) for name, r in cols if r]
    if not cols:
        return 'no games yet'
    keys = list(cols[0][1])
    out = [f"{'':<20}" + ''.join(f'{name:>15}' for name, _ in cols)]
    for k in keys:
        out.append(f'{k:<20}' + ''.join(f'{r[k]:>15.0f}' if k == 'games' else f'{r[k]:>15}' if isinstance(r[k], str)
                                        else f'{r[k]:>15.2f}' for _, r in cols))
    return '\n'.join(out)


def main(argv=None):
    paths = argv if argv is not None else sys.argv[1:]
    paths = [p for p in paths if os.path.exists(os.path.join(p, 'games.jsonl'))]   # unused slots of the batch file
    if len(paths) < 2:
        print(__doc__)
        return
    print(side_by_side(paths))
    print('\nPaired against', os.path.basename(os.path.normpath(paths[0])), '(same seeds; ± is one standard error):')
    for r in compare(paths[0], paths[1:]):
        print(f"  {r['run']:<14} avg {r['avg_vs_base']:+6.2f} ±{r['avg_se']:.2f}   winner {r['winner_vs_base']:+6.2f} "
              f"±{r['winner_se']:.2f}   last {r['last_vs_base']:+6.2f} ±{r['last_se']:.2f}   last/winner "
              f"{100 * r['last_share_vs_base']:+5.1f} ±{100 * r['last_share_se']:.1f} pp")
    print()
    print('\n\n'.join(seat_report(p) for p in paths))


if __name__ == '__main__':
    main()
