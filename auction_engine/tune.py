"""Head-to-head strength tests for choosing the MCTS search size and tree reuse.

    python -m auction_engine.tune --battery            # the standard set below, ~1.5-2 hours on 15 cores
    python -m auction_engine.tune --a mcts:3000:2:own --b mcts:1000:2:own --a-seats 1 --games 40

Each game seats `a-seats` copies of agent A (positions rotate with the seed) and B in the rest.
A's share of wins is compared with its fair share (a-seats / players). If a bigger search wins
barely more than its fair share, the smaller search is enough.
"""
from __future__ import annotations
import argparse
import json
import os
import statistics as st
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

from .config import GameConfig, PRESETS
from .overnight import play_one

BATTERY = [
    # label, A, B, A seats
    ('3000 vs 1000 iterations', 'mcts:3000:2:own', 'mcts:1000:2:own', 1),
    ('9000 vs 3000 iterations', 'mcts:9000:2:own', 'mcts:3000:2:own', 1),
    ('tree reuse: own vs none (3000)', 'mcts:3000:2:own', 'mcts:3000:2:none', 1),
    ('tree reuse: shared vs own (3000, 2 seats each)', 'mcts:3000:2:shared', 'mcts:3000:2:own', 2),
    ('horizon 4 vs 2 (3000)', 'mcts:3000:4:own', 'mcts:3000:2:own', 1),
    ('horizon 1 vs 2 (3000)', 'mcts:3000:1:own', 'mcts:3000:2:own', 1),
]


def layout(seed, n, a, b, a_seats):
    seats = [b] * n
    for k in range(a_seats):
        seats[(seed + k * (n // a_seats)) % n] = a
    return seats


def _job(args):
    seed, cfg, names = args
    return play_one(seed, cfg, names)


def match(cfg, a, b, a_seats, games, workers, seed0=0):
    n = cfg.num_players
    rows = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(_job, (s, cfg, layout(s, n, a, b, a_seats))) for s in range(seed0, seed0 + games)]
        for f in as_completed(futs):
            rows.append(f.result())
    share = st.mean(sum(r['names'][w] == a for w in r['winners']) / len(r['winners']) for r in rows)
    diff = st.mean(st.mean(r['scores'][q]['total'] for q in range(n) if r['names'][q] == a)
                   - st.mean(r['scores'][q]['total'] for q in range(n) if r['names'][q] != a) for r in rows)
    se = (share * (1 - share) / len(rows)) ** 0.5
    return {'a_win_share': round(share, 3), 'fair_share': round(a_seats / n, 3), 'stderr': round(se, 3),
            'score_diff_a_minus_b': round(diff, 2), 'games': len(rows),
            'seconds_per_game': round(st.mean(r['seconds'] for r in rows), 1)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--battery', action='store_true')
    ap.add_argument('--a')
    ap.add_argument('--b')
    ap.add_argument('--a-seats', type=int, default=1)
    ap.add_argument('--games', type=int, default=40)
    ap.add_argument('--workers', type=int, default=None)
    ap.add_argument('--preset', default='v5')
    ap.add_argument('--set', action='append', default=[], metavar='KEY=VALUE')
    ap.add_argument('--out', default='results/tune.jsonl')
    args = ap.parse_args(argv)
    cfg = GameConfig.from_strings(args.set, **PRESETS[args.preset])
    workers = args.workers or max(1, (os.cpu_count() or 2) - 1)
    plan = BATTERY if args.battery else [(f'{args.a} vs {args.b}', args.a, args.b, args.a_seats)]
    os.makedirs(os.path.dirname(args.out) or '.', exist_ok=True)
    for label, a, b, k in plan:
        t0 = time.time()
        res = match(cfg, a, b, k, args.games, workers)
        res.update(label=label, a=a, b=b, minutes=round((time.time() - t0) / 60, 1))
        with open(args.out, 'a') as fh:
            fh.write(json.dumps(res) + '\n')
        print(f'{label:<48} A wins {res["a_win_share"]:.0%} (fair {res["fair_share"]:.0%} '
              f'± {res["stderr"]:.0%}), score diff {res["score_diff_a_minus_b"]:+.1f}, '
              f'{res["seconds_per_game"]:.0f} s/game, {res["minutes"]} min', flush=True)


if __name__ == '__main__':
    main()
