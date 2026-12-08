"""Paired comparison of runs played on the same seeds (v6): every run against a baseline, game for game.

    python -m auction_engine.compare BASE_DIR RUN_DIR [RUN_DIR ...]      (writes compare.csv in BASE_DIR)

Runs with the same seeds deal the same cards in the same order, so subtracting each game's baseline value from
the same seed's value in the other run cancels most of the luck of the deal. The standard errors here are of
those per-seed differences, usually much smaller than comparing two runs' averages.
"""
from __future__ import annotations

import csv
import math
import os
import statistics as st
import sys

from .overnight import load

MEASURES = ('winner', 'last', 'last_share', 'score_sd', 'score_cv', 'spread', 'avg', 'ability_avg', 'franchise_avg',
            'low20_share')
RATIOS = ('last_share', 'low20_share', 'score_cv')     # shown to 4 places; score_cv = score SD / table average,
                                                        # comparable across game lengths


def measures(r) -> dict:
    tot = [x['total'] for x in r['scores']]
    win, last = max(tot), min(tot)
    return {'winner': win, 'last': last, 'last_share': last / win if win else 0.0, 'score_sd': st.pstdev(tot),
            'score_cv': st.pstdev(tot) / st.mean(tot) if st.mean(tot) else 0.0,
            'spread': win - last, 'avg': st.mean(tot),
            'ability_avg': st.mean(x['recall_pts'] for x in r['scores']),
            'franchise_avg': st.mean(x['franchise'] + x['starter'] for x in r['scores']),
            'low20_share': sum(t <= 20 for t in tot) / len(tot)}


def strategy_wins(rows) -> dict:
    """Win rate of players by share of points from abilities (franchise-led < 10%, ability-led 40%+)."""
    out = {'franchise_led': [0, 0], 'ability_led': [0, 0]}
    for r in rows:
        for q, x in enumerate(r['scores']):
            sh = x['recall_pts'] / x['total'] if x['total'] > 0 else 0.0
            k = 'franchise_led' if sh < 0.10 else 'ability_led' if sh >= 0.40 else None
            if k:
                out[k][0] += q in r['winners']
                out[k][1] += 1
    return {k: (round(w / n, 3) if n else None) for k, (w, n) in out.items()}


def compare(base_dir: str, run_dirs: list) -> list:
    base = {r['seed']: measures(r) for r in load(os.path.join(base_dir, 'games.jsonl'))}
    out = []
    for d in run_dirs:
        rows = load(os.path.join(d, 'games.jsonl'))
        pairs = [(measures(r), base[r['seed']]) for r in rows if r['seed'] in base]
        if len(pairs) < 2:                       # a run that failed or hasn't started: say so, compare the rest
            print(f"{os.path.basename(os.path.normpath(d)):<24} skipped: {len(pairs)} games paired with the base")
            continue
        row = {'run': os.path.basename(os.path.normpath(d)), 'games': len(pairs)}
        for k in MEASURES:
            diffs = [a[k] - b[k] for a, b in pairs]
            row[k] = round(st.mean(a[k] for a, _ in pairs), 4 if k in RATIOS else 2)
            row[k + '_vs_base'] = round(st.mean(diffs), 4 if k in RATIOS else 2)
            row[k + '_se'] = round(st.stdev(diffs) / math.sqrt(len(diffs)), 4 if k in RATIOS else 2)
        sw = strategy_wins(rows)
        row['win_franchise_led'], row['win_ability_led'] = sw['franchise_led'], sw['ability_led']
        out.append(row)
    return out


def main():
    base, runs = sys.argv[1], sys.argv[2:]
    res = compare(base, runs)
    if not res:
        print('no runs to compare')
        return
    path = os.path.join(base, 'compare.csv')
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(res[0]))
        w.writeheader()
        w.writerows(res)
    for r in res:
        print(f"{r['run']:<24} games {r['games']:>4}  last share {100 * r['last_share_vs_base']:+.1f} ± "
              f"{100 * r['last_share_se']:.1f} pp   score SD {r['score_sd_vs_base']:+.2f} ± {r['score_sd_se']:.2f}   "
              f"winner {r['winner_vs_base']:+.2f} ± {r['winner_se']:.2f}   SD/average {100 * r['score_cv_vs_base']:+.1f} ± "
              f"{100 * r['score_cv_se']:.1f} pp")
    print(f'written to {path}')


if __name__ == '__main__':
    main()
