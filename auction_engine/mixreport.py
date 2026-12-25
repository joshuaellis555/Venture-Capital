"""Score mix report (Dec 17): where each run's points come from, and which kind of player wins.

    python -m auction_engine.mixreport RUN_DIR [RUN_DIR ...]

For each run: average total, franchise points (type sets, after franchise_points_mult), in-game points (abilities,
the Civic Fund and other spaces, untyped starting cards, End abilities) and the franchise share of the total; the
winner, the last player and last/winner; then the players split by their own franchise share (under 40%, 40-60%,
60-75%, 75% and up) with each group's share of players and its win rate (a tie counts as a share). A win rate
far from 25% (4 players) in a group means that kind of score mix is favoured.
"""
from __future__ import annotations

import json
import os
import statistics as st
import sys

from .overnight import load

BANDS = ((0.0, 0.40, 'under 40%'), (0.40, 0.60, '40-60%'), (0.60, 0.75, '60-75%'), (0.75, 1.01, '75%+'))


def mix(path: str) -> dict:
    rows = load(os.path.join(path, 'games.jsonl'))
    if not rows:
        return {}
    meta = json.load(open(os.path.join(path, 'meta.json'), encoding='utf-8'))
    tot, fr, win, last, ratio = [], [], [], [], []
    band = {b[2]: [0, 0.0] for b in BANDS}
    for g in rows:
        t = [x['total'] for x in g['scores']]
        best, worst = max(t), min(t)
        win.append(best), last.append(worst), ratio.append(worst / best if best else 0.0)
        winners = [p for p, x in enumerate(t) if x == best]
        for p, x in enumerate(g['scores']):
            tot.append(x['total']), fr.append(x['franchise'])
            share = x['franchise'] / x['total'] if x['total'] > 0 else 0.0
            name = next(b[2] for b in BANDS if b[0] <= share < b[1])
            band[name][0] += 1
            band[name][1] += 1 / len(winners) if p in winners else 0.0
    n = len(tot)
    return {'run': os.path.basename(os.path.normpath(path)), 'games': len(rows),
            'mult': meta['config'].get('franchise_points_mult', 1.0), 'total': st.mean(tot),
            'franchise': st.mean(fr), 'ingame': st.mean(tot) - st.mean(fr), 'share': sum(fr) / sum(tot),
            'winner': st.mean(win), 'last': st.mean(last), 'ratio': st.mean(ratio),
            'bands': {k: (v[0] / n, v[1] / v[0] if v[0] else None) for k, v in band.items()}}


def main(argv=None):
    paths = [p for p in (argv if argv is not None else sys.argv[1:]) if os.path.exists(os.path.join(p, 'games.jsonl'))]
    if not paths:
        print(__doc__)
        return
    runs = [m for m in map(mix, paths) if m]
    print(f'{"run":<14}{"games":>6}{"mult":>6}{"total":>8}{"fran":>7}{"in-game":>8}{"fran %":>7}'
          f'{"winner":>8}{"last":>7}{"last/win":>9}')
    for r in runs:
        print(f'{r["run"]:<14}{r["games"]:>6}{r["mult"]:>6.2f}{r["total"]:>8.1f}{r["franchise"]:>7.1f}{r["ingame"]:>8.1f}'
              f'{100 * r["share"]:>6.0f}%{r["winner"]:>8.1f}{r["last"]:>7.1f}{r["ratio"]:>9.3f}')
    print('\nPlayers by their own franchise share: share of players / win rate')
    print(f'{"run":<14}' + ''.join(f'{b[2]:>16}' for b in BANDS))
    for r in runs:
        cells = ''
        for b in BANDS:
            sh, w = r['bands'][b[2]]
            cells += f'{100 * sh:>7.0f}% / ' + (f'{100 * w:>4.1f}%' if w is not None else '   - ')
        print(f'{r["run"]:<14}{cells}')


if __name__ == '__main__':
    main()
