"""Random starting keeps report (Dec 19): runs with random_starters > 0, where about 1 player in 4 keeps a random
2 of their 3 dealt starting cards instead of choosing.

    python -m auction_engine.randstartreport RUN_DIR [RUN_DIR ...]

players   random keepers against players who chose: share of players, win rate (a tie shares the win), score
          against the table average
starters  each starting card, for the players who kept at random: how often it was kept, the win rate when kept and
          when given up, and the difference (kept minus given up). A random keep makes the card's presence a coin flip,
          so the difference is the card's own effect, free of the bots' choices. Then, for players who chose: how often
          they kept it and their win rate with it.
games     games with no random keeper against games with one or more: winner, last, gap, last / winner
"""
from __future__ import annotations

import math
import os
import statistics as st
import sys
from collections import defaultdict

from .overnight import load


def _share(g, p):
    return 1 / len(g['winners']) if p in g['winners'] else 0.0


def _mean_se(xs):
    if not xs:
        return float('nan'), float('nan')
    m = st.mean(xs)
    return m, (st.stdev(xs) / math.sqrt(len(xs)) if len(xs) > 1 else float('nan'))


def _pct(m, se):
    return f'{100 * m:5.1f}% ±{100 * se:4.1f}' if m == m else '      -      '


def report(d):
    games = list(load(os.path.join(d, 'games.jsonl')))
    print(f'{d}: {len(games)} games')
    if not any('random_keeps' in g for g in games):
        print('  no random_keeps in these games (a run from before Rust engine 20, or random_starters is 0)\n')
        return
    win_r, win_c, vs_r, vs_c = [], [], [], []
    kept_r, drop_r = defaultdict(list), defaultdict(list)       # card -> win shares of random keepers
    kept_c, dealt_c = defaultdict(list), defaultdict(int)       # card -> win shares / deals of choosers
    by_n = defaultdict(list)
    for g in games:
        rk = set(g.get('random_keeps') or [])
        tot = [x['total'] for x in g['scores']]
        avg = st.mean(tot)
        picks = {p: set(c) for p, c, *_ in g.get('starter_picks', [])}
        for p, dealt in g.get('starter_deals', []):
            w, v = _share(g, p), tot[p] - avg
            kept = picks.get(p, set())
            if p in rk:
                win_r.append(w)
                vs_r.append(v)
                for c in dealt:
                    (kept_r if c in kept else drop_r)[c].append(w)
            else:
                win_c.append(w)
                vs_c.append(v)
                for c in dealt:
                    dealt_c[c] += 1
                    if c in kept:
                        kept_c[c].append(w)
        by_n[min(len(rk), 1)].append(g)

    n_pl = len(win_r) + len(win_c)
    print(f'\nplayers          share     win rate        vs table')
    for name, w, v in (('random keep', win_r, vs_r), ('chose', win_c, vs_c)):
        m, se = _mean_se(w)
        vm, vse = _mean_se(v)
        print(f'  {name:12} {100 * len(w) / n_pl:5.1f}%   {_pct(m, se)}   {vm:+6.2f} ±{vse:.2f}')

    print('\nstarting cards, kept at random: kept / win kept / win given up / kept minus given up;'
          ' then the choosers: kept / win kept')
    print(f'  {"card":14} {"kept":>5}  {"win kept":>13}  {"win given up":>13}  {"difference":>14}'
          f'   {"chosen":>6}  {"win kept":>13}')
    rows = []
    for c in sorted(set(kept_r) | set(drop_r) | set(dealt_c)):
        k, dr = kept_r.get(c, []), drop_r.get(c, [])
        mk, sk = _mean_se(k)
        md, sd = _mean_se(dr)
        diff = mk - md if k and dr else float('nan')
        sdiff = math.sqrt(sk ** 2 + sd ** 2) if k and dr else float('nan')
        mc, sc = _mean_se(kept_c.get(c, []))
        keep_c = len(kept_c.get(c, [])) / dealt_c[c] if dealt_c[c] else float('nan')
        rows.append((diff if diff == diff else -9, c, len(k), len(k) + len(dr), mk, sk, md, sd, diff, sdiff, keep_c, mc, sc))
    for _, c, nk, nd, mk, sk, md, sd, diff, sdiff, keep_c, mc, sc in sorted(rows, reverse=True):
        d_txt = f'{100 * diff:+6.1f} ±{100 * sdiff:4.1f}' if diff == diff else '       -      '
        print(f'  {c:14} {100 * nk / nd if nd else 0:4.0f}%  {_pct(mk, sk)}  {_pct(md, sd)}  {d_txt}'
              f'   {100 * keep_c:5.0f}%  {_pct(mc, sc)}')

    print('\ngames            games   winner     last      gap   last/winner')
    for k, name in ((0, 'no random keep'), (1, '1+ random keep')):
        gs = by_n.get(k, [])
        if not gs:
            continue
        hi = [max(x['total'] for x in g['scores']) for g in gs]
        lo = [min(x['total'] for x in g['scores']) for g in gs]
        gap = [a - b for a, b in zip(hi, lo)]
        lw = [b / a for a, b in zip(hi, lo) if a > 0]
        print(f'  {name:15} {len(gs):5}   {st.mean(hi):6.1f}   {st.mean(lo):6.1f}   {st.mean(gap):6.1f}'
              f'   {100 * st.mean(lw):5.1f}%')
    print()


def main(argv=None):
    try:
        sys.stdout.reconfigure(errors='replace')
    except (AttributeError, ValueError):
        pass
    for d in (sys.argv[1:] if argv is None else argv):
        report(d)


if __name__ == '__main__':
    main()
