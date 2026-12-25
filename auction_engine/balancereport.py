"""Card balance report (Dec 25): how evenly the cards win, run against run.

    python -m auction_engine.balancereport RUN_DIR [RUN_DIR ...]

For each run, business cards (buyer's win rate) and starting cards (owner's win rate) with 30+ buys or keeps:
par (the weighted mean win rate), SD (buy-weighted spread of the cards' win rates from par), noise (the SD that
noise alone would give, from each card's standard error), true spread (sqrt(SD^2 - noise^2): the part noise
doesn't explain; lower = better balanced), and the cards over 2 SE from par, highest first. A tie counts as a
share of the win.
"""
from __future__ import annotations

import math
import os
import sys
from collections import defaultdict

from .cardreport import gather, new_stats, rows_for, run_info
from .overnight import load

MIN_N = 30


def card_rows(d: str) -> list:
    stats, starters = defaultdict(new_stats), set()
    gather(load(os.path.join(d, 'games.jsonl')), d, set(), stats, starters)
    out = []
    for r in rows_for(stats, starters, run_info(d)):
        n = r.get('buys') if r.get('kind') == 'business' else r.get('owners')
        if n and n >= MIN_N and r['win'] is not None:
            out.append((r['card'], r['kind'], r['win'], r['win_se'] or 0.0, n))
    return out


def summary(rows: list, kind: str) -> dict | None:
    rs = [r for r in rows if r[1] == kind]
    tot = sum(r[4] for r in rs)
    if not tot:
        return None
    par = sum(r[2] * r[4] for r in rs) / tot
    sd = math.sqrt(sum(r[4] * (r[2] - par) ** 2 for r in rs) / tot)
    noise = math.sqrt(sum(r[4] * r[3] ** 2 for r in rs) / tot)
    off = sorted(((r[2] - par, r) for r in rs if r[3] and abs(r[2] - par) > 2 * r[3]), key=lambda x: -x[0])
    return {'par': par, 'sd': sd, 'noise': noise, 'true': math.sqrt(max(sd * sd - noise * noise, 0.0)),
            'cards': len(rs), 'off': off}


def main(argv=None):
    try:
        sys.stdout.reconfigure(errors='replace')
    except (AttributeError, ValueError):
        pass
    dirs = [d for d in (sys.argv[1:] if argv is None else argv) if os.path.exists(os.path.join(d, 'games.jsonl'))]
    if not dirs:
        print(__doc__)
        return
    names = [os.path.basename(os.path.normpath(d)) for d in dirs]
    data = {n: card_rows(d) for n, d in zip(names, dirs)}
    for kind, label in (('business', 'business cards (buyer wins)'), ('starting', 'starting cards (owner wins)')):
        print(f'\n{label}, cards with {MIN_N}+ buys/keeps; win rates in %')
        print(f'  {"run":16} {"games":>6} {"cards":>5} {"par":>6} {"SD":>6} {"noise":>6} {"true":>6} {">2SE":>5}')
        for n, d in zip(names, dirs):
            s = summary(data[n], kind)
            if not s:
                continue
            g = sum(1 for _ in load(os.path.join(d, 'games.jsonl')))
            print(f'  {n:16} {g:>6} {s["cards"]:>5} {100 * s["par"]:6.1f} {100 * s["sd"]:6.2f} '
                  f'{100 * s["noise"]:6.2f} {100 * s["true"]:6.2f} {len(s["off"]):>5}')
        for n in names:
            s = summary(data[n], kind)
            if s and s['off']:
                print(f'  {n} over 2 SE from par: ' + ', '.join(
                    f'{r[0]} {100 * r[2]:.1f}±{100 * r[3]:.1f}' for _, r in s['off']))


if __name__ == '__main__':
    main()
