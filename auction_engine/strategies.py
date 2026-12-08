"""Win rates by scoring strategy: franchise-heavy, mixed and ability-heavy players.

    python -m auction_engine.strategies RESULTS_DIR [RESULTS_DIR ...]

Each player is classified by the share of their final score that came from franchising (franchise sets plus
starting-card points). The share is taken on the unmultiplied scale (franchise points divided by the run's
franchise_points_mult), so the groups mean the same thing in every run of a multiplier sweep: a player who
franchised the same cards lands in the same group at x1.0 and x1.3. The groups come from outcomes, not plans,
so a player whose engine took off counts as ability-heavy because it took off.

Also prints, per run, the win rate of the buyers of each card type (every bought card counts once for its buyer).
Winners buy a little more than others, so the average sits near 26%, not 25%. At 800 games each type is about
+-1.5 points (bootstrap over games: a winner's several buys move together), so a change between two runs needs
about 3 points to stand out.
"""
from __future__ import annotations

import json
import os
import statistics as st
import sys

GROUPS = (('franchise-heavy', 0.65), ('mixed', 0.35), ('ability-heavy', 0.0))   # franchise share at least


def _mult(d: str) -> float:
    try:
        with open(os.path.join(d, 'meta.json'), encoding='utf-8') as fh:
            return float(json.load(fh)['config'].get('franchise_points_mult', 1.0))
    except (OSError, KeyError, ValueError):
        return 1.0


def group(x: dict, mult: float) -> str:
    fr_raw = x['franchise'] / mult if mult else x['franchise']
    total_raw = x['total'] - x['franchise'] + fr_raw
    share = (fr_raw + x.get('starter', 0)) / total_raw if total_raw else 0.0
    return next(name for name, lo in GROUPS if share >= lo)


def table(rows: list, mult: float) -> dict:
    acc = {name: {'n': 0, 'win': 0, 'last': 0, 'vs': []} for name, _ in GROUPS}
    games = {'last_share': [], 'cv': [], 'gap': [], 'fr_share': []}
    n = 0
    for r in rows:
        sc = r['scores']
        tot = [x['total'] for x in sc]
        avg = st.mean(tot)
        last = min(range(len(tot)), key=lambda p: tot[p])
        win = max(tot)
        games['last_share'].append(min(tot) / win if win else 0.0)
        games['cv'].append(st.pstdev(tot) / avg if avg else 0.0)
        games['gap'].append(win - min(tot))
        games['fr_share'].append(sum(x['franchise'] + x.get('starter', 0) for x in sc) / sum(tot) if sum(tot) else 0.0)
        for p, x in enumerate(sc):
            a = acc[group(x, mult)]
            a['n'] += 1
            a['win'] += p in r['winners']
            a['last'] += p == last
            a['vs'].append(x['total'] - avg)
            n += 1
    out = {'mult': mult, 'games': len(rows), 'groups': {}}
    for name, a in acc.items():
        if a['n']:
            out['groups'][name] = {'share': a['n'] / n, 'win': a['win'] / a['n'], 'last': a['last'] / a['n'],
                                   'vs_table': st.mean(a['vs'])}
    out.update({k: st.mean(v) for k, v in games.items() if v})
    out['types'] = type_wins(rows)
    return out


def type_wins(rows: list) -> dict:
    """{type: buyer win rate} over every bought business card."""
    from . import cardtext
    typ = {r['concept']: r['type'] for r in cardtext.load()}
    acc = {}
    for r in rows:
        for b in r.get('buys', []):
            k = typ.get(b[1])
            if k and k != '(none)':
                a = acc.setdefault(k, [0, 0])
                a[0] += b[0] in r['winners']
                a[1] += 1
    return {k: a[0] / a[1] for k, a in sorted(acc.items())}


def main():
    from .overnight import load
    print(f"{'run':16} {'mult':>4}  {'group':16} {'players':>7} {'win':>6} {'last':>6} {'vs table':>8}")
    for d in sys.argv[1:]:
        rows = load(os.path.join(d, 'games.jsonl'))
        name = os.path.basename(os.path.normpath(d))
        if not rows:                             # a run that failed or hasn't started
            print(f'{name:16} skipped: no games\n')
            continue
        t = table(rows, _mult(d))
        for g, v in t['groups'].items():
            print(f"{name:16} {t['mult']:4.2f}  {g:16} {v['share']:7.1%} {v['win']:6.1%} {v['last']:6.1%} {v['vs_table']:+8.1f}")
        print(f"{name:16} {'':4}  games {t['games']}: last share {t['last_share']:.3f}, SD/average {t['cv']:.3f}, "
              f"winner - last {t['gap']:.1f}, franchise share of points {t['fr_share']:.1%}")
        print(f"{name:16} {'':4}  buyer win rate by type: " + ', '.join(f'{k} {v:.1%}' for k, v in t['types'].items()))
        print()


if __name__ == '__main__':
    main()
