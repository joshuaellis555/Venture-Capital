"""Starting-card pairs (v6): for every pair of starting cards, how often players keep it when it's dealt, and how
the players who keep it do.

    python -m auction_engine.pairs RUN_DIR [RUN_DIR ...] [--min N]

Each player is dealt 3 starting cards and keeps 2, so every deal offers 3 pairs. Per pair:
  dealt      times the pair was in one player's deal (both cards, so it could be kept)
  kept       times a player kept it; pick = kept / dealt
  win        win rate of the players who kept it (a tie counts as a share of a win); par is 25% with 4 players
  vs table   their score minus the game's average score, with its standard error
Several run directories are pooled (use runs with the same rules, or the pool mixes them).
Pairs kept fewer than --min times (default 20) are left out of the table. Writes pairs.csv in the first RUN_DIR.
"""
from __future__ import annotations

import csv
import itertools
import math
import os
import statistics as st
import sys

from .overnight import load


def pair_stats(rows) -> dict:
    out = {}
    for r in rows:
        tot = [x['total'] for x in r['scores']]
        avg = st.mean(tot)
        win = set(r['winners'])
        kept = {p: tuple(sorted(cards)) for p, cards, *_ in r.get('starter_picks', [])}
        for p, cards in r.get('starter_deals', []):
            for pair in itertools.combinations(sorted(cards), 2):
                d = out.setdefault(pair, {'dealt': 0, 'kept': 0, 'wins': 0.0, 'diffs': []})
                d['dealt'] += 1
                if kept.get(p) == pair:
                    d['kept'] += 1
                    d['wins'] += (1 / len(win)) if p in win else 0.0
                    d['diffs'].append(tot[p] - avg)
    return out


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    min_kept = 20
    if '--min' in argv:
        i = argv.index('--min')
        min_kept = int(argv[i + 1])
        del argv[i:i + 2]
    if not argv:
        print(__doc__)
        return
    rows = []
    for d in argv:
        rows.extend(load(os.path.join(d, 'games.jsonl')))
    if not rows:
        print(f"no games in {', '.join(argv)}")
        return
    stats = pair_stats(rows)
    table = []
    for pair, d in stats.items():
        n = d['kept']
        win = d['wins'] / n if n else 0.0
        vs = st.mean(d['diffs']) if n else 0.0
        se = st.stdev(d['diffs']) / math.sqrt(n) if n > 1 else 0.0
        win_se = math.sqrt(win * (1 - win) / n) if n else 0.0
        table.append({'pair': f'{pair[0]} + {pair[1]}', 'dealt': d['dealt'], 'kept': n,
                      'pick': n / d['dealt'] if d['dealt'] else 0.0, 'win': win, 'win_se': win_se,
                      'vs_table': vs, 'vs_se': se})
    table.sort(key=lambda t: -t['vs_table'])
    print(f"{len(rows)} games from {', '.join(argv)}; pairs kept at least {min_kept} times, best first")
    print(f"{'pair':36} {'dealt':>6} {'kept':>5} {'pick':>6} {'win':>12} {'vs table':>13}")
    for t in table:
        if t['kept'] >= min_kept:
            print(f"{t['pair']:36} {t['dealt']:6} {t['kept']:5} {t['pick']:6.0%} "
                  f"{t['win']:6.1%} ±{t['win_se']:4.1%} {t['vs_table']:+6.1f} ±{t['vs_se']:4.1f}")
    rare = sorted((t for t in table if t['kept'] < min_kept), key=lambda t: t['pick'])
    if rare:
        print(f"\nKept fewer than {min_kept} times (pick rate only):")
        for t in rare:
            print(f"{t['pair']:36} {t['dealt']:6} {t['kept']:5} {t['pick']:6.0%}")
    path = os.path.join(argv[0], 'pairs.csv')
    with open(path, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    print(f'\nwritten to {path}')


if __name__ == '__main__':
    main()
