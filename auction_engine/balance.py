"""Balance trend (v6): is the card pool converging, or is the strongest card just moving around?

    python -m auction_engine.balance RUN_DIR [RUN_DIR ...]

Give one run per cycle, oldest first, each played with that cycle's whole card set (a base run, or a run like
c4_all with every change in). For each run, every business card's buyer score vs the table is measured against
that run's par (the average over every buy), and so is every type and every starting card.

  true SD     the spread of the cards around par with the measuring noise taken out:
              sqrt(spread of the measured values^2 - average standard error^2). This is the number that should
              shrink cycle by cycle if balancing works. Shown in points and as % of the average score.
  noise       the average standard error of one card's value in that run (what the true SD is cleaned of)
  top / bottom  the farthest cards each way after shrinking each toward par by how noisy it is (a card measured
              on few buys is pulled in more), so one lucky run doesn't make a card look like the outlier.
              raw = the measured value, shrunk = the estimate. Values are points vs par.
  floor       0.26 points: the spread left if every card were within half a star of perfect (one star is worth
              about 0.9 points vs the table, and a uniform rounding error of +-0.45 has an SD of 0.26), the
              limit of balancing with whole stars.
Cards bought (or kept) fewer than 30 times in a run are left out. Win rates are given the same way in
percentage points. Writes balance.csv in the first RUN_DIR that has games.
"""
from __future__ import annotations

import csv
import math
import os
import statistics as st
import sys
from collections import defaultdict

from . import cardtext
from .cardreport import Acc
from .overnight import load

STAR_FLOOR = 0.9 / math.sqrt(12)
MIN_N = 30            # a card bought (or kept) fewer times than this in a run is left out: its error is unreliable


def _types() -> dict:
    try:
        return {r['concept']: r['type'] for r in cardtext.load()}
    except Exception:
        return {}


def measure(rows: list, types: dict) -> dict:
    """{'cards': {name: (vs, se, win, win_se, buys)}, 'types': {...}, 'starters': {...}, 'games': {...}}."""
    cards, typ, starters = defaultdict(lambda: (Acc(), Acc())), defaultdict(lambda: (Acc(), Acc())), \
        defaultdict(lambda: (Acc(), Acc()))
    last_share, cv, avgs = [], [], []
    for i, r in enumerate(rows):
        tot = [x['total'] for x in r['scores']]
        avg = st.mean(tot)
        avgs.append(avg)
        last_share.append(min(tot) / max(tot) if max(tot) else 0.0)
        cv.append(st.pstdev(tot) / avg if avg else 0.0)
        win = r['winners']
        share = lambda p: (1 / len(win)) if p in win else 0.0
        for b in r['buys']:
            p, name = b[0], b[1]
            for acc in (cards[name], typ[types.get(name, '?')]):
                acc[0].add(i, tot[p] - avg)
                acc[1].add(i, share(p))
        kept = {p: cards_ for p, cards_, *_ in r.get('starter_picks', [])}
        for p, names in kept.items():
            for name in names:
                starters[name][0].add(i, tot[p] - avg)
                starters[name][1].add(i, share(p))

    def table(d):
        out = {}
        for name, (v, w) in d.items():
            vm, vs = v.mean_se()
            wm, ws = w.mean_se()
            if vm is not None and vs and v.n >= MIN_N:
                out[name] = (vm, vs, wm, ws, v.n)
        return out

    typ.pop('?', None)
    typ.pop('(none)', None)
    return {'cards': table(cards), 'types': table(typ), 'starters': table(starters),
            'games': {'n': len(rows), 'avg': st.mean(avgs), 'last_share': st.mean(last_share), 'cv': st.mean(cv)}}


def spread(t: dict, idx: int, se_idx: int) -> dict:
    """Par (buy-weighted mean), true SD, noise, and the shrunk extremes of one column of a table."""
    if len(t) < 3:
        return {}
    n_tot = sum(x[4] for x in t.values())
    par = sum(x[idx] * x[4] for x in t.values()) / n_tot
    dev = {k: x[idx] - par for k, x in t.items()}
    se2 = {k: x[se_idx] ** 2 for k, x in t.items()}
    raw_var = sum(d * d for d in dev.values()) / (len(dev) - 1)
    noise2 = st.mean(se2.values())
    true_var = max(0.0, raw_var - noise2)
    shrunk = {k: dev[k] * (true_var / (true_var + se2[k]) if true_var + se2[k] else 0.0) for k in dev}
    top = max(shrunk, key=shrunk.get)
    bot = min(shrunk, key=shrunk.get)
    return {'par': par, 'true_sd': math.sqrt(true_var), 'raw_sd': math.sqrt(raw_var), 'noise': math.sqrt(noise2),
            'top': (top, dev[top], shrunk[top]), 'bottom': (bot, dev[bot], shrunk[bot]), 'n': len(dev),
            'within_half_star': sum(1 for k in shrunk if abs(shrunk[k]) <= 0.45) / len(shrunk)}


def main(argv=None):
    dirs = list(sys.argv[1:] if argv is None else argv)
    if not dirs:
        print(__doc__)
        return
    types = _types()
    results = []
    out_dir = None
    for d in dirs:
        rows = load(os.path.join(d, 'games.jsonl'))
        name = os.path.basename(os.path.normpath(d))
        if not rows:
            print(f'{name}: no games, skipped')
            continue
        m = measure(rows, types)
        results.append((name, m))
        out_dir = out_dir or d                        # balance.csv goes in the first run that has games

    print(f"Balance trend, one run per cycle. Values are points vs par (score vs table) unless marked pp. "
          f"Star floor {STAR_FLOOR:.2f} points.\n")
    head = (f"{'run':14} {'games':>5} {'avg':>5} {'last':>5} {'SD/avg':>6} | {'true SD':>7} {'% avg':>5} {'noise':>5} "
            f"{'in 1/2 star':>11} | {'top card (raw -> shrunk)':34} | {'bottom card (raw -> shrunk)':34}")
    out_rows = []
    for title, key in (('Business cards', 'cards'), ('Types', 'types'), ('Starting cards', 'starters')):
        print(title)
        print(head)
        for name, m in results:
            g = m['games']
            s = spread(m[key], 0, 1)
            if not s:
                print(f'{name:14} too few to measure')
                continue
            tn, tr, ts = s['top']
            bn, br, bs = s['bottom']
            print(f"{name:14} {g['n']:5d} {g['avg']:5.1f} {g['last_share']:5.3f} {g['cv']:6.3f} | "
                  f"{s['true_sd']:7.2f} {s['true_sd'] / g['avg']:5.1%} {s['noise']:5.2f} {s['within_half_star']:11.0%} | "
                  f"{(tn[:18] + ' ' + format(tr, '+.1f') + ' -> ' + format(ts, '+.1f')):34} | "
                  f"{(bn[:18] + ' ' + format(br, '+.1f') + ' -> ' + format(bs, '+.1f')):34}")
            w = spread(m[key], 2, 3)
            out_rows.append({'run': name, 'group': key, 'games': g['n'], 'avg_score': round(g['avg'], 2),
                             'last_share': round(g['last_share'], 4), 'sd_over_avg': round(g['cv'], 4),
                             'n': s['n'], 'true_sd_pts': round(s['true_sd'], 3), 'raw_sd_pts': round(s['raw_sd'], 3),
                             'noise_pts': round(s['noise'], 3), 'within_half_star': round(s['within_half_star'], 3),
                             'top': tn, 'top_raw': round(tr, 2), 'top_shrunk': round(ts, 2),
                             'bottom': bn, 'bottom_raw': round(br, 2), 'bottom_shrunk': round(bs, 2),
                             'true_sd_win_pp': round(w['true_sd'] * 100, 2) if w else None,
                             'noise_win_pp': round(w['noise'] * 100, 2) if w else None})
        print()
    print('Win rate spread (pp, noise taken out): ' + ', '.join(
        f"{r['run']} {r['group']} {r['true_sd_win_pp']}" for r in out_rows if r['true_sd_win_pp'] is not None))
    if not out_rows:
        return
    path = os.path.join(out_dir, 'balance.csv')
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(out_rows[0].keys()))
        w.writeheader()
        w.writerows(out_rows)
    print(f'\nwritten to {path}')


if __name__ == '__main__':
    main()
