"""Change sweep report (Dec 16): for each change in a --changes run, the changed card's numbers in the games that
turned it on against the games that left it off, plus the whole table's average score.

    python -m auction_engine.sweepreport RUN_DIR

Each change line: the card, the tuning (on) and what it was off; then off and on, each as the buyer's win rate /
points per copy bought (ability + franchise + end ★, the card's own) with its games, and the change (on minus off)
A card's off/on arms each hold about half the games, so a win rate moves about ±3 pp by chance at 1500 games.
Writes sweepreport.csv in RUN_DIR.
"""
from __future__ import annotations

import csv
import json
import math
import os
import statistics as st
import sys
from collections import defaultdict

from .cardreport import gather, new_stats, rows_for, run_info
from .cardtext import parse_tunings
from .overnight import load
from .sampler import options_of


def card_row(games, d, card):
    stats, starters = defaultdict(new_stats), set()
    gather(games, d, set(), stats, starters)
    for r in rows_for(stats, starters, run_info(d)):
        if r['card'] == card:
            pts = sum(r.get(k) or 0.0 for k in ('ability_pts', 'franchise_pts', 'end_pts'))
            return r['win'], r['win_se'], pts, r.get('buys') or r.get('games')
    return None


def main(argv=None):
    try:
        sys.stdout.reconfigure(errors='replace')
    except (AttributeError, ValueError):
        pass
    args = sys.argv[1:] if argv is None else argv
    d = args[0]
    meta = json.load(open(os.path.join(d, 'meta.json'), encoding='utf-8'))
    changes = parse_tunings(meta.get('changes') or '')
    base_t = parse_tunings(meta['config'].get('card_tunings') or '')
    games = list(load(os.path.join(d, 'games.jsonl')))
    print(f'{d}: {len(games)} games, changes per game: {meta.get("n") or "1 to m"}')
    avg = st.mean(st.mean(x['total'] for x in g['scores']) for g in games)
    print(f'average score {avg:.2f}\n')
    head = f'{"card":18} {"on":>3} {"off":>3}   {"off wr/pts":>16}   {"on wr/pts":>16}   {"change":>18}   table avg on-off'
    print(head)
    out = []
    # a concept with several options ('Kiln=G|H', Dec 16) gets a line for each: that option against the games
    # that left the concept off (the config's own tuning for it)
    pairs = [(card, t, opts) for card, text in sorted(changes.items()) for opts in [options_of(text)] for t in opts]
    for card, t, opts in pairs:
        on = [g for g in games if (g.get('tunings') or {}).get(card) == t]
        off = [g for g in games if (g.get('tunings') or {}).get(card) not in opts]
        a, b = card_row(off, d, card), card_row(on, d, card)
        if not a or not b:
            print(f'{card:18} {t:>3}   (not enough games)')
            continue
        dw = b[0] - a[0]
        se = math.hypot(a[1] or 0.0, b[1] or 0.0)
        tab = st.mean(st.mean(x['total'] for x in g['scores']) for g in on) - \
            st.mean(st.mean(x['total'] for x in g['scores']) for g in off)
        was = base_t.get(card, '-')
        print(f'{card:18} {t:>3} {was:>3}   {a[0]*100:5.1f}%/{a[2]:5.1f} ({len(off):4})   '
              f'{b[0]*100:5.1f}%/{b[2]:5.1f} ({len(on):4})   {dw*100:+5.1f}±{se*100:3.1f}/{b[2]-a[2]:+5.1f}   {tab:+.2f}')
        out.append({'card': card, 'on': t, 'off': was, 'off_wr': a[0], 'off_pts': a[2], 'off_games': len(off),
                    'on_wr': b[0], 'on_pts': b[2], 'on_games': len(on), 'd_wr': dw, 'd_wr_se': se,
                    'd_pts': b[2] - a[2], 'table_avg_d': tab})
    if out:
        with open(os.path.join(d, 'sweepreport.csv'), 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=list(out[0]))
            w.writeheader()
            w.writerows(out)


if __name__ == '__main__':
    main()
