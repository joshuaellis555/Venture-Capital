"""Lockout test report (Dec 1): does one player bidding on every market card and never Recalling shut the
others out? Compares runs with a lockout bot ('lock-mcts:...', any seat) against control runs without one.

    python -m auction_engine.lockreport RUN_DIR [RUN_DIR ...]

For each run: games, players, and for the lockout seat and the other seats separately:
    win      share of games won (ties split)
    score    mean final score
    buys     cards bought per player per game
    price    mean price paid; over = mean amount paid above the printed cost (the rival track it beat)
    recalls  Recalls per player per game
    drought  longest stretch of rounds without a purchase (from the start, between buys, to the end), mean
    shut     share of games where the player bought no more than 2 cards
    mains    share of main actions that were place / buy (Recall is free in v6, not a main action)
A control run (no lockout seat) reports every seat under "others".
"""
from __future__ import annotations

import json
import os
import sys


def _games(path):
    with open(os.path.join(path, 'games.jsonl'), encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


def _drought(rounds_bought, last_round):
    marks = [0] + sorted(rounds_bought) + [last_round]
    return max(b - a for a, b in zip(marks, marks[1:]))


def summarize(path) -> dict:
    acc = {'lock': [], 'others': []}
    n_games, players, rounds = 0, None, []
    for g in _games(path):
        n = len(g['names'])
        players = n
        n_games += 1
        last = g['rounds']
        rounds.append(last)
        win_share = 1 / len(g['winners'])
        mains_round = {}
        for q, rnd, kind in g['mains']:
            mains_round.setdefault(q, []).append((rnd, kind))
        for q, name in enumerate(g['names']):
            side = 'lock' if name.startswith('lock-') else 'others'
            buys = [b for b in g['buys'] if b[0] == q and b[6] and b[6] > 0]
            ms = mains_round.get(q, [])
            buy_rounds = [r for r, k in ms if k == 'buy']
            acc[side].append({
                'win': win_share if q in g['winners'] else 0.0,
                'score': g['scores'][q]['total'],
                'buys': len(buys),
                'price': [b[2] for b in buys],
                'over': [b[3] for b in buys],
                'recalls': g['recalls'][q],
                'drought': _drought(buy_rounds, last),
                'shut': len(buys) <= 2,
                'mains': [k for _, k in ms],
            })
    out = {'run': os.path.basename(os.path.normpath(path)), 'games': n_games, 'players': players,
           'rounds': sum(rounds) / max(1, len(rounds))}
    for side, rows in acc.items():
        if not rows:
            continue
        m = lambda k: sum(r[k] for r in rows) / len(rows)
        prices = [x for r in rows for x in r['price']]
        overs = [x for r in rows for x in r['over']]
        mains = [k for r in rows for k in r['mains']]
        out[side] = {
            'n': len(rows), 'win': m('win'), 'score': m('score'), 'buys': m('buys'),
            'price': sum(prices) / max(1, len(prices)), 'over': sum(overs) / max(1, len(overs)),
            'recalls': m('recalls'), 'drought': m('drought'), 'shut': m('shut'),
            'mains': {k: mains.count(k) / max(1, len(mains)) for k in ('place', 'buy', 'recall')},
        }
    return out


def main():
    for path in sys.argv[1:]:
        s = summarize(path)
        print(f"{s['run']}: {s['games']} games, {s['players']} players, {s['rounds']:.1f} rounds")
        print(f"  {'seat':7s} {'win':>6s} {'score':>6s} {'buys':>5s} {'price':>6s} {'over':>5s} {'recalls':>7s} "
              f"{'drought':>7s} {'shut':>5s}  main actions place/buy")
        for side in ('lock', 'others'):
            x = s.get(side)
            if not x:
                continue
            mm = x['mains']
            print(f"  {side:7s} {x['win'] * 100:5.1f}% {x['score']:6.1f} {x['buys']:5.2f} {x['price']:6.2f} "
                  f"{x['over']:5.2f} {x['recalls']:7.2f} {x['drought']:7.1f} {x['shut'] * 100:4.0f}%  "
                  f"{mm['place'] * 100:.0f}/{mm['buy'] * 100:.0f}%")
        with open(os.path.join(path, 'lockreport.json'), 'w') as f:
            json.dump(s, f, indent=1)


if __name__ == '__main__':
    main()
