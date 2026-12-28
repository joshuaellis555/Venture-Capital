"""Public-space report (Dec 21): how much each public space is used, run against run.

    python -m auction_engine.spacereport RUN_DIR [RUN_DIR ...]

For each run: tokens placed per game on each public space (a token there pays the space's Recall ability, if it
has one, when its owner next Recalls), the ★ the Assayer's Yard's Recall gives per game, and where a player's
points come from (franchise, ability ★, Civic Fund and other spaces, End abilities). Written for the public-space
Recall test (Assayer's Yard E ★1, Back Room Deal B ↑1, Grain Cart B 1 Green, Smallholding B 1 Red).
"""
from __future__ import annotations

import os
import statistics as st
import sys

from .overnight import load

SPACES = ('Smallholding', 'Grain Cart', "Assayer's Yard", 'Back Room Deal', "Broker's Desk", 'Wholesaler',
          'Civic Fund', 'Antitrust Court', 'Business Meeting', 'Referral')


def numbers(path: str) -> dict:
    rows = load(os.path.join(path, 'games.jsonl'))
    if not rows:
        return {}
    g = len(rows)
    out = {'games': g}
    for sp in SPACES:
        out[f'{sp} places/g'] = sum(1 for r in rows for _, c in r['places'] if c == sp) / g
    out["Assayer's Yard ★/g"] = sum(e[2] for r in rows for e in r['card_pts'] if e[1] == "Assayer's Yard") / g
    sc = [x for r in rows for x in r['scores']]
    for k, nm in (('total', 'points/pl'), ('franchise', 'franchise/pl'), ('recall_pts', 'ability ★/pl'),
                  ('space_pts', 'space ★/pl'), ('end', 'End ★/pl')):
        out[nm] = st.mean(float(x[k]) for x in sc)
    out['recalls/pl'] = st.mean(n for r in rows for n in r['recalls'])
    return out


def by_version(path: str) -> list:
    """Dec 28: in a sweep, each public space's use per version it was played at (the game's tunings, else the run's
    card_tunings): [(space, version, games, places per game, share of games with any place, places per placer)]."""
    import json
    from collections import defaultdict
    from .cardtext import parse_tunings
    rows = load(os.path.join(path, 'games.jsonl'))
    try:
        meta = json.load(open(os.path.join(path, 'meta.json'), encoding='utf-8'))
        base = parse_tunings(meta.get('config', {}).get('card_tunings') or '')
    except (OSError, ValueError):
        base = {}
    tally = defaultdict(lambda: [0, 0, 0, 0])          # games, places, games with a place, placers
    for r in rows:
        tun = r.get('tunings') or {}
        n = defaultdict(int)
        who = defaultdict(set)
        for pl, c in r['places']:
            n[c] += 1
            who[c].add(pl)
        for sp in SPACES:
            v = tun.get(sp) or base.get(sp) or 'default'
            t = tally[(sp, v)]
            t[0] += 1
            t[1] += n[sp]
            t[2] += 1 if n[sp] else 0
            t[3] += len(who[sp])
    seen = defaultdict(set)
    for sp, v in tally:
        seen[sp].add(v)
    return [(sp, v, t[0], t[1] / t[0], t[2] / t[0], t[1] / t[3] if t[3] else 0.0)
            for (sp, v), t in sorted(tally.items()) if len(seen[sp]) > 1]


def main(paths: list[str]) -> None:
    cols = [(os.path.basename(os.path.normpath(p)), numbers(p)) for p in paths]
    cols = [(n, c) for n, c in cols if c]
    if not cols:
        print('no games yet')
        return
    keys = list(cols[0][1])
    w = max(len(k) for k in keys) + 2
    print(''.join([' ' * w] + [f'{n:>12}' for n, _ in cols]))
    for k in keys:
        cells = []
        for _, c in cols:
            v = c.get(k)
            cells.append(f'{v:>12}' if isinstance(v, int) else f'{v:>12.2f}' if v is not None else f'{"-":>12}')
        print(f'{k:<{w}}' + ''.join(cells))
    for p in paths:
        vs = by_version(p)
        if vs:
            print(f'\n{os.path.basename(os.path.normpath(p))}: spaces by version (games it was in play)')
            print(f'  {"space":<18} {"ver":<4} {"games":>6} {"places/g":>9} {"any place":>10} {"per placer":>11}')
            for sp, v, g, pg, anyp, per in vs:
                print(f'  {sp:<18} {v:<4} {g:>6} {pg:>9.2f} {anyp:>9.0%} {per:>11.2f}')


if __name__ == '__main__':
    main(sys.argv[1:])
