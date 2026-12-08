"""Card balance report (v6): every card's numbers pooled over several runs, with the cards each run was testing
left out of that run, so the pool only counts each card at its current version.

    python -m auction_engine.cardreport RUN_DIR [RUN_DIR ...]

How the pool is built: a card_tunings entry (Gallery=C) or card_adjust entry that appears in every run's meta.json
is the shared baseline. Any other entry is that run's test, and the cards it names are left out of that run's
numbers (the run still counts for every other card). Each test also gets its own line at the end, so a tested
version can be read next to the pooled current version. Use runs with the same card file and rules.

Business cards (one line each):
  games       games pooled for this card
  buys/g      copies bought per game (each card has one copy, so this is the share of games it sold in)
  price       average price paid; over = price minus the card's cost
  contest     share of buys where someone else bid too
  use/buy     the owner's own-card uses per copy bought
  fr/buy      franchises per copy bought; fr rnd = average round it was franchised
  win         buyer's win rate (a tie counts as a share), standard error clustered by game
  vs table    buyer's final score minus the game's average score, standard error clustered by game
  abil fran end  the card's own points per copy bought (per keep for starting cards): ★ from its Action and Recall
              abilities (Showroom's bonuses count for Showroom), its share of franchise points (★ x the size of its
              type set) and its End points, counting only the owner's. oth/g: ★ per game that other players
              took from it (its Recall fires for anyone with a token on it in the market). Runs from engine
              version 7 (Nov 30) on; '-' for older runs.
Win rate par is a little over 25%, because winners buy a little more than others; the pooled average is printed.
Starting cards: keep rate when dealt, and the owner's win rate and score vs the table.
Types: the buyer win rate and score vs table of every business card of that type.
Writes cardreport.csv in the first RUN_DIR.
"""
from __future__ import annotations

import csv
import json
import math
import os
import statistics as st
import sys
from collections import defaultdict

from . import cardtext
from .overnight import load


def _meta(d: str) -> dict:
    try:
        with open(os.path.join(d, 'meta.json'), encoding='utf-8') as fh:
            return json.load(fh).get('config', {})
    except (OSError, ValueError):
        return {}


def _items(text: str) -> set:
    return {p.strip() for p in (text or '').split(',') if p.strip()}


def _concept(item: str) -> str:
    return item.partition('=')[0].strip()


def tests_by_run(dirs: list) -> tuple[dict, dict]:
    """({dir: set of test items}, baseline tunings {concept: tuning}). Items shared by every run are baseline."""
    items = {d: _items(_meta(d).get('card_tunings')) | _items(_meta(d).get('card_adjust')) for d in dirs}
    shared = set.intersection(*items.values()) if items else set()
    base = cardtext.parse_tunings(_meta(dirs[0]).get('card_tunings')) if dirs else {}
    base = {c: t for c, t in base.items() if f'{c}={t}' in shared}
    return {d: items[d] - shared for d in dirs}, base


class Acc:
    """Means with standard errors clustered by game (a winner's several buys move together)."""

    def __init__(self):
        self.games = defaultdict(list)          # game key -> [values]

    def add(self, game, x):
        self.games[game].append(x)

    @property
    def n(self):
        return sum(len(v) for v in self.games.values())

    def mean_se(self):
        n = self.n
        if not n:
            return None, None
        m = sum(sum(v) for v in self.games.values()) / n
        g = len(self.games)
        if g < 2:
            return m, None
        var = sum(sum(x - m for x in v) ** 2 for v in self.games.values()) / n ** 2 * g / (g - 1)
        return m, math.sqrt(var)


def new_stats():
    return {'games': 0, 'bought': 0, 'contested': 0, 'price': [], 'own': 0, 'fran': 0, 'fran_round': [],
            'win': Acc(), 'vs': Acc(), 'dealt': 0, 'kept': 0,
            'cp_n': 0, 'ab_pts': 0.0, 'fr_pts': 0.0, 'end_pts': 0.0, 'other_pts': 0.0, 'cp_games': 0}


def gather(rows, run, skip: set, stats: dict, starters: set):
    """Add one run's games to stats {card: ...}, leaving out the cards in skip."""
    seen = set()
    for i, r in enumerate(rows):
        key = (run, i)
        tot = [x['total'] for x in r['scores']]
        avg = st.mean(tot)
        win = r['winners']
        share = lambda p: (1 / len(win)) if p in win else 0.0
        names = {b[1] for b in r['buys']} | {n for _, n in r['owns']} | {f[1] for f in r['franchised']}
        names |= {n for _, cards in r.get('starter_deals', []) for n in cards}
        seen |= names
        has_pts = 'card_pts' in r
        owner_of = defaultdict(set)                 # card -> players who bought or kept it this game
        for b in r['buys']:
            owner_of[b[1]].add(b[0])
        for p, cards, *_ in r.get('starter_picks', []):
            for nm in cards:
                owner_of[nm].add(p)
        for x in r.get('card_pts', []):
            if x[1] in skip:
                continue
            s = stats[x[1]]
            if x[0] in owner_of.get(x[1], ()):
                s['ab_pts'] += x[2]
                s['fr_pts'] += x[3]
                s['end_pts'] += x[4]
            else:                                   # ★ other players took from it (a market card with their token)
                s['other_pts'] += x[2]
        if has_pts:
            for name in (names | {x[1] for x in r['card_pts']}) - skip:
                stats[name]['cp_games'] += 1
        for b in r['buys']:
            p, name, price, second = b[:4]
            if name in skip:
                continue
            s = stats[name]
            s['cp_n'] += has_pts
            s['bought'] += 1
            s['contested'] += second > 0
            s['price'].append(price)
            s['win'].add(key, share(p))
            s['vs'].add(key, tot[p] - avg)
        for p, name in r['owns']:
            if name not in skip:
                stats[name]['own'] += 1
        for f in r['franchised']:
            if f[1] not in skip:
                stats[f[1]]['fran'] += 1
                stats[f[1]]['fran_round'].append(f[2])
        kept = {p: set(cards) for p, cards, *_ in r.get('starter_picks', [])}
        for p, cards in r.get('starter_deals', []):
            for name in cards:
                if name in skip:
                    continue
                starters.add(name)
                s = stats[name]
                s['dealt'] += 1
                if name in kept.get(p, ()):
                    s['kept'] += 1
                    s['cp_n'] += has_pts
                    s['win'].add(key, share(p))
                    s['vs'].add(key, tot[p] - avg)
    for name in seen - skip:
        stats[name]['games'] += len(rows)


def card_info(tunings: dict, adjust: str = '', type_adjust: str = '') -> dict:
    """{name: CardDef} for a card set (cost, points and type for the table)."""
    try:
        business, starting, _, _ = cardtext.card_set(tunings, adjust=cardtext.parse_adjust(type_adjust, adjust))
        return {d.name: d for d in business + starting}
    except Exception:                           # an older card file: the table still works without cost and type
        return {}


def run_info(d: str) -> dict:
    """The card set a run actually played (its own tunings and adjustments)."""
    m = _meta(d)
    try:
        tun = cardtext.parse_tunings(m.get('card_tunings'))
    except cardtext.CardTextError:
        tun = {}
    return card_info(tun, m.get('card_adjust', ''), m.get('type_adjust', ''))


def rows_for(stats: dict, starters: set, info: dict) -> list:
    out = []
    for name, s in stats.items():
        if not s['games']:
            continue
        d = info.get(name)
        win, win_se = s['win'].mean_se()
        vs, vs_se = s['vs'].mean_se()
        row = {'card': name, 'type': getattr(d, 'type', ''), 'tier': getattr(d, 'tier', ''),
               'cost': getattr(d, 'cost', ''), 'points': getattr(d, 'points', ''), 'games': s['games'],
               'win': win, 'win_se': win_se, 'vs_table': vs, 'vs_se': vs_se}
        if s['cp_n']:
            row.update(ability_pts=s['ab_pts'] / s['cp_n'], franchise_pts=s['fr_pts'] / s['cp_n'],
                       end_pts=s['end_pts'] / s['cp_n'])
        if s['cp_games']:
            row['others_pts'] = s['other_pts'] / s['cp_games']
        if name in starters:
            row.update(kind='starting', keep=s['kept'] / s['dealt'] if s['dealt'] else None,
                       use_per_game=s['own'] / s['games'], owners=s['kept'])
        elif s['bought']:
            b = s['bought']
            price = st.mean(s['price'])
            row.update(kind='business', buys_per_game=b / s['games'], price=price,
                       over=price - d.cost if d else None, contested=s['contested'] / b,
                       use_per_buy=s['own'] / b, fran_per_buy=s['fran'] / b,
                       fran_round=st.mean(s['fran_round']) if s['fran_round'] else None, buys=b)
        else:
            continue
        out.append(row)
    return out


def _f(x, fmt):
    return format(x, fmt) if isinstance(x, (int, float)) else '-'


def flag(r, par, par_vs):
    """HIGH/LOW: score vs table over 2 standard errors from par; high?/low?: only the win rate is."""
    if r['vs_table'] is None:
        return ''
    if r['vs_se'] and abs(r['vs_table'] - par_vs) > 2 * r['vs_se']:
        return 'HIGH' if r['vs_table'] > par_vs else 'LOW'
    if r['win_se'] and abs(r['win'] - par) > 2 * r['win_se']:
        return 'high?' if r['win'] > par else 'low?'
    return ''


def print_business(rows, par, par_vs, title):
    print(title)
    print(f"{'card':18} {'type':10} {'t':>1} {'cost':>4} {'pts':>3} {'games':>6} {'buys/g':>6} {'price':>6} {'over':>5} "
          f"{'contest':>7} {'use/buy':>7} {'fr/buy':>6} {'fr rnd':>6} {'abil':>5} {'fran':>5} {'end':>4} {'oth/g':>5} {'win':>13} "
          f"{'vs table':>12}  flag")
    for r in sorted(rows, key=lambda r: r['vs_table']):
        print(f"{r['card']:18} {r['type']:10} {_f(r['tier'], 'd'):>1} {_f(r['cost'], 'd'):>4} {_f(r['points'], 'g'):>3} "
              f"{r['games']:6d} {r['buys_per_game']:6.2f} {r['price']:6.2f} {_f(r['over'], '+5.2f'):>5} "
              f"{r['contested']:7.0%} {r['use_per_buy']:7.2f} {r['fran_per_buy']:6.2f} {_f(r['fran_round'], '6.1f'):>6} "
              f"{_f(r.get('ability_pts'), '5.1f'):>5} {_f(r.get('franchise_pts'), '5.1f'):>5} {_f(r.get('end_pts'), '4.1f'):>4} "
              f"{_f(r.get('others_pts'), '5.1f'):>5} {r['win']:6.1%} ±{_f(r['win_se'], '4.1%'):>5} {r['vs_table']:+5.1f} ±{_f(r['vs_se'], '4.1f'):>4}  {flag(r, par, par_vs)}")


def main(argv=None):
    try:                                        # a Windows console (cp1252) can't print every character
        sys.stdout.reconfigure(errors='replace')
    except (AttributeError, ValueError):
        pass
    dirs = list(sys.argv[1:] if argv is None else argv)
    if not dirs:
        print(__doc__)
        return
    loaded = {d: load(os.path.join(d, 'games.jsonl')) for d in dirs}
    for d in [d for d in dirs if not loaded[d]]:
        print(f'{d}: no games, skipped')
    dirs = [d for d in dirs if loaded[d]]
    if not dirs:
        return
    tests, base = tests_by_run(dirs)
    info = card_info(base)
    infos = {d: run_info(d) for d in dirs}
    stats, starters = defaultdict(new_stats), set()
    variant = {}                                # (run, test item) -> stats of the cards it names
    for d in dirs:
        skip = {_concept(t) for t in tests[d]}
        gather(loaded[d], d, skip, stats, starters)
        for t in sorted(tests[d]):
            vs = defaultdict(new_stats)
            vstarters = set()
            gather(loaded[d], d, set(), vs, vstarters)
            variant[(d, t)] = (vs, vstarters)
    rows = rows_for(stats, starters, info)
    business = [r for r in rows if r['kind'] == 'business']
    starting = [r for r in rows if r['kind'] == 'starting']
    total_buys = sum(r['buys'] for r in business)
    par = sum(r['win'] * r['buys'] for r in business) / total_buys if total_buys else 0.25
    par_vs = sum(r['vs_table'] * r['buys'] for r in business) / total_buys if total_buys else 0.0
    owners = sum(r['owners'] for r in starting)
    s_par_vs = sum(r['vs_table'] * r['owners'] for r in starting if r['owners']) / owners if owners else 0.0
    games = sum(len(loaded[d]) for d in dirs)
    print(f"{games} games from {len(dirs)} runs. Baseline tunings: "
          f"{', '.join(f'{c}={t}' for c, t in base.items()) or 'sheet defaults'}")
    for d in dirs:
        if tests[d]:
            print(f"  {os.path.basename(os.path.normpath(d))}: leaves out {', '.join(sorted(tests[d]))[:150]}")
    print(f"Par (the average over every buy): buyer win rate {par:.1%}, score vs table {par_vs:+.1f}. Buyers beat the "
          f"table on average because players who buy more tend to score more.\nFlags: HIGH/LOW = score vs table "
          f"over 2 standard errors from par; high?/low? = only the win rate is over 2 standard errors from par.\n")
    print_business(business, par, par_vs, 'Business cards, lowest score vs table first')

    print('\nStarting cards')
    print(f"{'card':18} {'games':>6} {'keep':>5} {'use/g':>6} {'abil':>5} {'fran':>5} {'end':>4} {'owner win':>14} "
          f"{'vs table':>12}  flag")
    for r in sorted(starting, key=lambda r: r['vs_table'] if r['vs_table'] is not None else -99):
        print(f"{r['card']:18} {r['games']:6d} {_f(r['keep'], '5.0%'):>5} {r['use_per_game']:6.2f} "
              f"{_f(r.get('ability_pts'), '5.1f'):>5} {_f(r.get('franchise_pts'), '5.1f'):>5} {_f(r.get('end_pts'), '4.1f'):>4} "
              f"{_f(r['win'], '7.1%'):>7} ±{_f(r['win_se'], '4.1%'):>5} {_f(r['vs_table'], '+5.1f'):>5} ±{_f(r['vs_se'], '4.1f'):>4}  "
              f"{flag(r, 0.25, s_par_vs)}")

    print('\nTypes (every bought business card of the type)')
    by_type = defaultdict(lambda: (Acc(), Acc()))
    for d in dirs:
        skip = {_concept(t) for t in tests[d]}
        for i, r in enumerate(loaded[d]):
            tot = [x['total'] for x in r['scores']]
            avg = st.mean(tot)
            for b in r['buys']:
                c = infos[d].get(b[1]) or info.get(b[1])
                if b[1] in skip or c is None or c.type in ('—', '(none)', ''):
                    continue
                w, v = by_type[c.type]
                w.add((d, i), (1 / len(r['winners'])) if b[0] in r['winners'] else 0.0)
                v.add((d, i), tot[b[0]] - avg)
    print(f"{'type':12} {'buys':>6} {'win':>13} {'vs table':>12} {'vs par':>7}")
    for t, (w, v) in sorted(by_type.items(), key=lambda kv: kv[1][1].mean_se()[0]):
        wm, ws = w.mean_se()
        vm, vs = v.mean_se()
        print(f"{t:12} {w.n:6d} {wm:6.1%} ±{_f(ws, '4.1%'):>5} {vm:+5.1f} ±{_f(vs, '4.1f'):>4} {vm - par_vs:+7.1f}")

    vrows = []
    if variant:
        print('\nTested versions (each from its own run only)')
        for (d, t), (vs, vstarters) in variant.items():
            names = {_concept(t)}
            vr = [r for r in rows_for(vs, vstarters, infos[d]) if r['card'] in names]
            for r in vr:
                r['card'] = f"{r['card']} [{t.partition('=')[2]}] {os.path.basename(os.path.normpath(d))}"[:40]
                vrows.append(r)
        vb = [r for r in vrows if r['kind'] == 'business']
        if vb:
            print_business(vb, par, par_vs, '')
        for r in (r for r in vrows if r['kind'] == 'starting'):
            print(f"{r['card']:40} keep {_f(r['keep'], '.0%')}  use/g {r['use_per_game']:.2f}  owner win "
                  f"{_f(r['win'], '.1%')} ±{_f(r['win_se'], '.1%')}  vs table {_f(r['vs_table'], '+.1f')} ±{_f(r['vs_se'], '.1f')}")

    keys = ['card', 'kind', 'type', 'tier', 'cost', 'points', 'games', 'buys_per_game', 'price', 'over', 'contested',
            'use_per_buy', 'fran_per_buy', 'fran_round', 'keep', 'use_per_game', 'ability_pts', 'franchise_pts',
            'end_pts', 'others_pts', 'win', 'win_se', 'vs_table', 'vs_se']
    path = os.path.join(dirs[0], 'cardreport.csv')
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=keys, extrasaction='ignore')
        w.writeheader()
        for r in rows + vrows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
    print(f'\nwritten to {path}')


if __name__ == '__main__':
    main()
