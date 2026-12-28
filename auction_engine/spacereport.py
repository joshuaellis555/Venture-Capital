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


if __name__ == '__main__':
    main(sys.argv[1:])
