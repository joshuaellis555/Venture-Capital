"""Bot strength check (Dec 20): are deeper bots stronger than the 6000-iteration bots the sweeps used?

    python -m auction_engine.botcheck RUN_DIR [RUN_DIR ...]

Each run is a --mode mix battery with two candidate bots and two base bots at every table (seat order cycled). For
each bot: games, win rate ± SE (a tie shares the win; even = 25%), score vs the table average ± SE, and seconds per
game. A candidate that doesn't win clearly more than 25% (about 2 SE) isn't worth its extra time.
"""
from __future__ import annotations

import json
import math
import os
import statistics as st
import sys
from collections import defaultdict


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print(__doc__)
        return
    for d in args:
        path = os.path.join(d, 'games.jsonl')
        if not os.path.exists(path):
            print(f'{d}: no games yet')
            continue
        by = defaultdict(lambda: {'n': 0, 'w': [], 'vs': []})
        secs = []
        with open(path, encoding='utf-8') as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    g = json.loads(line)
                except json.JSONDecodeError:
                    continue
                tot = [x['total'] for x in g['scores']]
                avg = sum(tot) / len(tot)
                secs.append(g.get('seconds', 0))
                for q, nm in enumerate(g['names']):
                    x = by[nm]
                    x['n'] += 1
                    x['w'].append(1 / len(g['winners']) if q in g['winners'] else 0.0)
                    x['vs'].append(tot[q] - avg)
        n_games = len(secs)
        print(f'{d}: {n_games} games, {st.mean(secs) if secs else 0:.0f} s per game (one worker)')
        for nm, x in sorted(by.items()):
            wr = st.mean(x['w'])
            se = st.stdev(x['w']) / math.sqrt(len(x['w'])) if len(x['w']) > 1 else float('nan')
            vs = st.mean(x['vs'])
            vse = st.stdev(x['vs']) / math.sqrt(len(x['vs'])) if len(x['vs']) > 1 else float('nan')
            print(f'  {nm:28} seats {x["n"]:>5}   win {100 * wr:5.1f}% ± {100 * se:3.1f}   '
                  f'score vs table {vs:+5.1f} ± {vse:3.1f}')
        print()


if __name__ == '__main__':
    main()
