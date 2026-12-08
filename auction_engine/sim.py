"""Batch simulation with multiprocessing.

    python -m auction_engine.sim --games 10000 --workers 8
    python -m auction_engine.sim --games 5000 --set tie_can_buy=false --set max_rounds=25 --out results/no_ties

Writes games.csv (one row per game), cards.csv (per-card statistics) and summary.json.
"""
from __future__ import annotations
import argparse
import csv
import json
import os
import statistics as st
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

from .config import GameConfig
from .runner import play_game


def _worker(job):
    seeds, cfg, agents = job
    out = []
    for seed in seeds:
        r = play_game(seed, cfg, agents)
        out.append(_compact(r))
    return out


def _compact(r: dict) -> dict:
    """Shrink a game result to what the aggregator needs (keeps inter-process traffic small)."""
    n = len(r['scores'])
    bought, franchised = [], []
    places = Counter()
    recalls = Counter()
    for e in r['events']:
        if e[0] == 'buy':
            bought.append((e[1], r['card_names'][e[2]], e[3], e[4]))
        elif e[0] == 'fran':
            franchised.append((e[1], r['card_names'][e[2]]))
        elif e[0] in ('place', 'blind'):
            places[e[0]] += 1
        elif e[0] == 'recall':
            recalls[e[1]] += 1
    return {'seed': r['seed'], 'rounds': r['rounds'], 'turns': r['turns'], 'decisions': r['decisions'],
            'end_reason': r['end_reason'], 'winners': r['winners'], 'scores': r['scores'],
            'bought': bought, 'franchised': franchised, 'places': dict(places),
            'recalls': [recalls[p] for p in range(n)]}


def run_batch(cfg: GameConfig, agents: list[str], games: int, seed0: int = 0,
              workers: int | None = None, chunk: int = 50) -> list[dict]:
    seeds = list(range(seed0, seed0 + games))
    jobs = [(seeds[i:i + chunk], cfg, agents) for i in range(0, len(seeds), chunk)]
    workers = workers or os.cpu_count() or 1
    if workers == 1:
        return [g for job in jobs for g in _worker(job)]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return [g for batch in ex.map(_worker, jobs) for g in batch]


def summarize(results: list[dict], cfg: GameConfig) -> tuple[dict, list[dict]]:
    n = cfg.num_players
    G = len(results)
    wins = [0.0] * n
    for r in results:
        for w in r['winners']:
            wins[w] += 1 / len(r['winners'])
    totals = [x['total'] for r in results for x in r['scores']]
    margins = [sorted((x['total'] for x in r['scores']), reverse=True) for r in results]
    parts = ['franchise', 'recall_pts', 'end', 'money']
    winner_parts = {k: st.mean(r['scores'][r['winners'][0]][k] for r in results) for k in parts}
    all_parts = {k: st.mean(x[k] for r in results for x in r['scores']) for k in parts}

    card = defaultdict(lambda: Counter())
    prices = defaultdict(list)
    for r in results:
        winners = set(r['winners'])
        for p, name, cost, second in r['bought']:
            card[name]['bought'] += 1
            card[name]['contested'] += second > 0
            card[name]['buyer_won'] += p in winners
            prices[name].append(cost)
        for p, name in r['franchised']:
            card[name]['franchised'] += 1
            card[name]['franchiser_won'] += p in winners
    from .cards import CARD_DEFS
    rows = []
    for d in CARD_DEFS:
        c = card[d.name]
        b = c['bought']
        rows.append({'name': d.name, 'tier': d.tier, 'type': d.type, 'cost': d.cost,
                     'bought_per_game': round(b / G, 3),
                     'avg_price': round(st.mean(prices[d.name]), 2) if b else '',
                     'contested_rate': round(c['contested'] / b, 3) if b else '',
                     'buyer_win_rate': round(c['buyer_won'] / b, 3) if b else '',
                     'franchised_per_game': round(c['franchised'] / G, 3),
                     'franchiser_win_rate': round(c['franchiser_won'] / c['franchised'], 3)
                     if c['franchised'] else ''})

    summary = {
        'games': G, 'config': cfg.__dict__,
        'seat_win_rate': [round(w / G, 4) for w in wins],
        'score_mean': round(st.mean(totals), 2), 'score_stdev': round(st.pstdev(totals), 2),
        'winning_score_mean': round(st.mean(m[0] for m in margins), 2),
        'win_margin_mean': round(st.mean(m[0] - m[1] for m in margins), 2),
        'tie_rate': round(sum(len(r['winners']) > 1 for r in results) / G, 4),
        'rounds_mean': round(st.mean(r['rounds'] for r in results), 2),
        'end_reasons': dict(Counter(r['end_reason'] for r in results)),
        'decisions_per_game': round(st.mean(r['decisions'] for r in results), 1),
        'buys_per_game': round(sum(len(r['bought']) for r in results) / G, 2),
        'franchises_per_game': round(sum(len(r['franchised']) for r in results) / G, 2),
        'recalls_per_player_game': round(st.mean(x for r in results for x in r['recalls']), 2),
        'score_parts_all': {k: round(v, 2) for k, v in all_parts.items()},
        'score_parts_winner': {k: round(v, 2) for k, v in winner_parts.items()},
    }
    return summary, rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--games', type=int, default=1000)
    ap.add_argument('--players', type=int, default=4)
    ap.add_argument('--agents', default='random', help='one name, or a comma list (one per seat)')
    ap.add_argument('--workers', type=int, default=None, help='processes (default: all cores)')
    ap.add_argument('--seed', type=int, default=0, help='first seed; games use seed..seed+games-1')
    ap.add_argument('--set', action='append', default=[], metavar='KEY=VALUE', help='config override')
    ap.add_argument('--out', default='results/latest')
    args = ap.parse_args(argv)

    cfg = GameConfig.from_strings(args.set, num_players=args.players)
    agents = args.agents.split(',')
    agents = agents * cfg.num_players if len(agents) == 1 else agents
    t0 = time.time()
    results = run_batch(cfg, agents, args.games, args.seed, args.workers)
    dt = time.time() - t0
    summary, rows = summarize(results, cfg)
    summary['agents'] = agents
    summary['seconds'] = round(dt, 2)
    summary['games_per_second'] = round(len(results) / dt, 1)

    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, 'summary.json'), 'w') as fh:
        json.dump(summary, fh, indent=2)
    with open(os.path.join(args.out, 'cards.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(args.out, 'games.csv'), 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['seed', 'rounds', 'end_reason', 'winners', 'buys', 'franchises']
                   + [f'p{p}_score' for p in range(cfg.num_players)])
        for r in results:
            w.writerow([r['seed'], r['rounds'], r['end_reason'], ' '.join(map(str, r['winners'])),
                        len(r['bought']), len(r['franchised'])] + [x['total'] for x in r['scores']])
    print(json.dumps({k: v for k, v in summary.items() if k != 'config'}, indent=2))
    print(f'wrote {args.out}/summary.json, cards.csv, games.csv')


if __name__ == '__main__':
    main()
