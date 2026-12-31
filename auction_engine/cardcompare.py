"""Per-card comparison of rule variants (Dec 15): each card's buyer win rate and points, run by run.

    python -m auction_engine.cardcompare BASE_DIR RUN_DIR [RUN_DIR ...]

For every business and starting card: the base run's win rate / points, then each other run's change from the
base (win rate in percentage points, points in ★). Points are the card's own ★ for its owner per copy bought
(per keep for starting cards): ability ★ + its share of franchise ★ + End ★, as in cardreport. Each card has one
copy, so this is ★ per game the card was owned. Sorted by the base's points. Writes cardcompare.csv in BASE_DIR.
Win rates of single cards are noisy: at 300 games a card bought in half of them has a standard error of about
4 points, so look for changes that several cards of a type share.
"""
from __future__ import annotations

import csv
import os
import sys
from collections import defaultdict

from .cardreport import gather, new_stats, rows_for, run_info
from .overnight import load


def per_run(d: str) -> dict:
    stats, starters = defaultdict(new_stats), set()
    gather(load(os.path.join(d, 'games.jsonl')), d, set(), stats, starters)
    out = {}
    for r in rows_for(stats, starters, run_info(d)):
        pts = sum(r.get(k) or 0.0 for k in ('ability_pts', 'franchise_pts', 'end_pts'))
        out[r['card']] = (r['win'], pts, r.get('kind'), r.get('tier'))
    return out


def main(argv=None):
    try:
        sys.stdout.reconfigure(errors='replace')
    except (AttributeError, ValueError):
        pass
    dirs = [d for d in (sys.argv[1:] if argv is None else argv) if os.path.exists(os.path.join(d, 'games.jsonl'))]
    if len(dirs) < 2:
        print(__doc__)
        return
    names = [os.path.basename(os.path.normpath(d)) for d in dirs]
    data = [per_run(d) for d in dirs]
    base = data[0]
    cards = sorted(base, key=lambda c: (base[c][2] != 'business', -base[c][1]))
    print(f"{'card':18} {names[0]:>14}  " + ''.join(f'{n:>16}  ' for n in names[1:]))
    print(f"{'':18} {'win/pts':>14}  " + ''.join(f'{"change":>16}  ' for _ in names[1:]))
    rows = []
    for c in cards:
        w0, p0, kind, tier = base[c]
        if w0 is None or p0 is None:              # no games with the card in the first run
            continue
        line = f'{c:18} {100 * w0:7.1f}%/{p0:5.1f}  '
        row = {'card': c, 'kind': kind, 'tier': tier, f'{names[0]}_wr': round(w0, 4), f'{names[0]}_pts': round(p0, 2)}
        for n, d in zip(names[1:], data[1:]):
            if c in d and d[c][0] is not None and d[c][1] is not None:
                w, p, *_ = d[c]
                line += f'{100 * (w - w0):+8.1f}/{p - p0:+6.1f}  '
                row.update({f'{n}_wr': round(w, 4), f'{n}_pts': round(p, 2)})
            else:
                line += f'{"-":>16}  '
        print(line)
        rows.append(row)
    path = os.path.join(dirs[0], 'cardcompare.csv')
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader()
        w.writerows(rows)
    print(f'written to {path}')


if __name__ == '__main__':
    main()
