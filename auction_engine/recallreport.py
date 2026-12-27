"""Recall report (Dec 27): how players use Recall stops (config recall_stops) and partial Recall (recall_pick).

    python -m auction_engine.recallreport RUN_DIR [RUN_DIR ...]

Per run: Recalls per player, the track at Recall, how often a stop was offered and taken (and where), how much
money that left on the table, and with partial Recall how often tokens were left out and how many. Then the win
rate of players by what they did (kept track at some Recall or never; left tokens out or never). Needs games
recorded by engine 26 (recall_keeps, recall_picks); older runs show only the Recall counts.
"""
from __future__ import annotations

import collections
import os
import statistics as st
import sys

from .overnight import load


def _wr(rows, flag) -> str:
    """Win rate of the players for whom flag(record, player) is true, and of the rest."""
    n = len(rows[0]['scores'])
    out = []
    for want in (True, False):
        pl = w = 0.0
        for r in rows:
            for q in range(n):
                if bool(flag(r, q)) == want:
                    pl += 1
                    w += (q in r['winners']) / len(r['winners'])
        out.append(f'{100 * w / pl:5.1f}% of {int(pl)}' if pl else '    -')
    return f'{out[0]}   rest {out[1]}'


def report(path: str) -> None:
    rows = load(os.path.join(path, 'games.jsonl'))
    print(f'== {os.path.basename(path.rstrip(os.sep))}: {len(rows)} games')
    if not rows:
        return
    G, n = len(rows), len(rows[0]['scores'])
    rec = sum(sum(r['recalls']) for r in rows)
    print(f'  Recalls per player        {rec / G / n:.2f}')
    keeps = [k for r in rows for k in r.get('recall_keeps', [])]
    picks = [k for r in rows for k in r.get('recall_picks', [])]
    if 'recall_keeps' not in rows[0]:
        print('  (recorded before engine 26: no keep or pick details)')
        return
    if keeps:
        kept = [k for k in keeps if k[2] > 0]
        where = collections.Counter(k[2] for k in keeps)
        print(f'  Recalls with a stop offered {len(keeps) / max(rec, 1):6.1%}  ({len(keeps) / G:.1f} a game)')
        print(f'  ...stop taken             {len(kept) / len(keeps):6.1%}   kept: '
              + ', '.join(f'{t}: {c}' for t, c in sorted(where.items())))
        print(f'  ...track when offered     {st.mean(k[3] for k in keeps):.1f}   money given up per stop taken '
              f'${st.mean(k[2] for k in kept) if kept else 0:.1f}')
        by_round = collections.defaultdict(lambda: [0, 0])
        for k in keeps:
            b = by_round[min((k[1] - 1) // 5, 3)]
            b[0] += 1
            b[1] += k[2] > 0
        print('  ...taken by round         ' + '   '.join(
            f'{("1-5", "6-10", "11-15", "16+")[i]}: {b[1] / b[0]:.0%} of {b[0]}' for i, b in sorted(by_round.items())))
        print(f'  win rate, kept track at some Recall:  {_wr(rows, lambda r, q: any(k[0] == q and k[2] > 0 for k in r["recall_keeps"]))}')
    else:
        print('  no Recall stops offered')
    if picks:
        part = [k for k in picks if k[3] > 0]
        print(f'  Recalls with 2+ cards to pick from {len(picks) / max(rec, 1):6.1%}   partial (some left) '
              f'{len(part) / len(picks):6.1%}')
        if part:
            print(f'  ...in a partial Recall: cards taken {st.mean(k[2] for k in part):.1f}, cards left '
                  f'{st.mean(k[3] for k in part):.1f}, tokens left {st.mean(k[4] for k in part):.1f}')
        print(f'  win rate, left tokens out at some Recall:  {_wr(rows, lambda r, q: any(k[0] == q and k[3] > 0 for k in r["recall_picks"]))}')
    else:
        print('  no partial Recall')
    print()


def main(argv=None) -> None:
    for path in (argv if argv is not None else sys.argv[1:]):
        report(path)


if __name__ == '__main__':
    main()
