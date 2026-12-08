"""Antitrust Court test report (Dec 1): what the court does to buying and to the spread of scores.

    python -m auction_engine.courtreport RUN_DIR [RUN_DIR ...]

One block per run (put each court run beside its control):
  table     games, players, rounds; cards bought per player per game; mean price over printed cost; longest
            stretch of rounds a player went without buying (mean); share of players who bought 2 cards or fewer
  scores    mean winner's score, mean last place, first-to-last gap, first-to-second gap (lower = closer games)
  court     placements and purchases per game; for court purchases: how far the buyer's track was below the top
            bid, the premium paid over printed cost, the card's tier, the buyer's standing when buying
            (leading, tied for the lead, or behind, by points so far), and how often a court buyer went on to win (vs 1/players by chance)
A purchase counts as a court purchase from the court's own effect log; the buyer's place uses the score
snapshot taken at the start of that round (franchise + ability + End points so far).
"""
from __future__ import annotations

import json
import os
import sys

COURT = 'Antitrust Court'


def _games(path):
    with open(os.path.join(path, 'games.jsonl'), encoding='utf-8') as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def _mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float('nan')


def summarize(path) -> dict:
    g_n, players, rounds = 0, 0, []
    buys_pp, over, drought, shut = [], [], [], []
    top, last, gap, gap2 = [], [], [], []
    c_place, c_buy, c_deficit, c_prem, c_tier, c_rank, c_win = [], [], [], [], [], [], []
    for g in _games(path):
        g_n += 1
        n = players = len(g['names'])
        rounds.append(g['rounds'])
        scores = sorted((x['total'] for x in g['scores']), reverse=True)
        top.append(scores[0])
        last.append(scores[-1])
        gap.append(scores[0] - scores[-1])
        gap2.append(scores[0] - scores[1])
        typed = [b for b in g['buys'] if b[6] and b[6] > 0]
        for q in range(n):
            mine = [b for b in typed if b[0] == q]
            buys_pp.append(len(mine))
            shut.append(len(mine) <= 2)
            rnds = sorted(b[4] // n + 1 for b in mine)   # from the purchases (court purchases are placements)
            marks = [0] + rnds + [g['rounds']]
            drought.append(max(b - a for a, b in zip(marks, marks[1:])))
        over += [b[3] for b in typed]
        c_place.append(sum(1 for p in g['places'] if p[1] == COURT))
        # court purchases: the court's effect (court_buy, 1) is logged just before its buy; match them in order
        court_users = [e[0] for e in g['effects'] if e[1] == COURT and e[2] == 'court_buy' and e[3]]
        c_buy.append(len(court_users))
        pending = list(court_users)
        for b in typed:
            if pending and b[0] == pending[0] and b[5] is not None and b[5] < b[3]:
                pending.pop(0)
                c_deficit.append(b[3] - b[5])
                c_prem.append(b[3])
                c_tier.append(b[6])
                rnd = min(len(g['by_round']) - 1, max(0, b[4] // n))
                snap = g['by_round'][rnd]
                pts = [sum(x) for x in snap]
                best = max(pts)
                c_rank.append('behind' if pts[b[0]] < best else
                              'tied' if pts.count(best) > 1 else 'leading')
        for q in set(court_users):
            c_win.append(1.0 / len(g['winners']) if q in g['winners'] else 0.0)
    return {'run': os.path.basename(os.path.normpath(path)), 'games': g_n, 'players': players,
            'rounds': _mean(rounds), 'buys': _mean(buys_pp), 'over': _mean(over), 'drought': _mean(drought),
            'shut': _mean(shut), 'top': _mean(top), 'last': _mean(last), 'gap': _mean(gap), 'gap2': _mean(gap2),
            'court_places': _mean(c_place), 'court_buys': _mean(c_buy), 'court_deficit': _mean(c_deficit),
            'court_premium': _mean(c_prem), 'court_tier': {t: c_tier.count(t) for t in (1, 2, 3)},
            'court_rank': {r: c_rank.count(r) for r in ('leading', 'tied', 'behind')}, 'court_buyer_win': _mean(c_win),
            'court_buyers': len(c_win)}


def main():
    for path in sys.argv[1:]:
        s = summarize(path)
        print(f"{s['run']}: {s['games']} games, {s['players']} players, {s['rounds']:.1f} rounds")
        print(f"  buying   {s['buys']:.2f} cards per player, ${s['over']:.2f} over printed cost, "
              f"longest dry spell {s['drought']:.1f} rounds, {s['shut'] * 100:.0f}% of players bought 2 or fewer")
        print(f"  scores   winner {s['top']:.1f}, last {s['last']:.1f}, first-to-last gap {s['gap']:.1f}, "
              f"first-to-second {s['gap2']:.1f}")
        if s['court_places'] > 0:
            nb = sum(s['court_rank'].values()) or 1
            ranks = ', '.join(f"{r}: {c * 100 / nb:.0f}%" for r, c in s['court_rank'].items())
            share = s['court_buys'] / (s['buys'] * s['players']) if s['buys'] else 0
            print(f"  court    {s['court_places']:.2f} placements and {s['court_buys']:.2f} purchases per game "
                  f"({share * 100:.0f}% of all purchases); "
                  f"buyer {s['court_deficit']:.1f} track below the top bid, paid ${s['court_premium']:.2f} over cost; "
                  f"tiers {s['court_tier']}")
            print(f"           buyer vs the leader when buying (points so far) {ranks}; court buyers won {s['court_buyer_win'] * 100:.1f}% "
                  f"(chance {100 / s['players']:.0f}%, {s['court_buyers']} buyer-games)")
        with open(os.path.join(path, 'courtreport.json'), 'w') as f:
            json.dump(s, f, indent=1)


if __name__ == '__main__':
    main()
