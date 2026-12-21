"""Report on a balance-and-closeness tune (overnight --tune, tune.py), from the games played so far.

    python -m auction_engine.tunereport RUN_DIR [PHASE_GAMES]

Sections:
  by phase   closeness (average, winner, last, gap, last / winner) and balance (buy-weighted spread of business
             cards' buyer win rates from par, cards with 30+ buys; starting cards the same) in blocks of PHASE_GAMES
             games (default 2000), plus each seat's win rate and starting money
  slopes     how much a card's win rate moves per ★ and per $1 of cost, by tier, from the random nudges
  cards      every tuned card: printed cost and ★, where its center is now (the version the tune would print), its
             win rate there ± SE (effective n), distance from par, its effect on last / winner per ★ and per $1 (with
             t), how often it is bought, and how many times it moved
  seats      each seat's money center and win rate there
  card list  the centers as config.card_adjust text and as a list of sheet changes
Writes tunecards.csv (the cards table) in RUN_DIR. Reads the games file a line at a time, so it works on a week's run
and mid-run.
"""
from __future__ import annotations

import csv
import json
import math
import os
import sys
from collections import defaultdict

from . import tune as tn


def _pct(x, d=1):
    return '-' if x is None else f'{100 * x:.{d}f}'


def main(argv=None):
    try:
        sys.stdout.reconfigure(errors='replace')
    except (AttributeError, ValueError):
        pass
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print(__doc__)
        return
    d = args[0]
    meta = json.load(open(os.path.join(d, 'meta.json'), encoding='utf-8'))
    if not meta.get('tune'):
        raise SystemExit(f'{d} is not a --tune run')
    log = json.load(open(os.path.join(d, 'tune.json'), encoding='utf-8'))
    phase_len = int(args[1]) if len(args) > 1 else 2000
    first = meta.get('first_seed', 0)
    cfg = tn.settings(log['settings'])
    info = {c: tuple(v) for c, v in log['cards'].items()}
    games = tn.load_compact(os.path.join(d, 'games.jsonl'))
    if not games:
        print(f'{d}: no games yet')
        return
    print(f'{d}: {len(games)} of {meta["games"]} games, bots {meta["spec"]}; {len(info)} cards tuned; settings: '
          + ', '.join(f'{k} {v:g}' for k, v in cfg.items()))

    # ---- by phase
    ph_close = defaultdict(list)
    ph_own = defaultdict(lambda: [0.0, 0])                  # (phase, card) -> [win shares, n]
    ph_par = defaultdict(lambda: [0.0, 0])                  # (phase, kind) -> [win shares, n]
    ph_seat = defaultdict(lambda: [0.0, 0, 0.0])            # (phase, seat) -> [wins, games, money]
    ph_style = defaultdict(lambda: [0.0, 0, 0.0, 0])        # phase -> [heavy wins, heavy, rest wins, rest]
    cut = cfg.get('style_cut', 0.4)
    for s in sorted(games):
        seed, winners, buys, picks, ratio, cards, seat, sjit, n = games[s][:9]
        shares = games[s][9] if len(games[s]) > 9 else ()
        ph = (s - first) // phase_len
        win = {p: 1 / len(winners) for p in winners}
        ph_close[ph].append(ratio)
        for p, c in buys:
            sh = win.get(p, 0.0)
            a = ph_par[(ph, 'business')]
            a[0] += sh
            a[1] += 1
            if c in info:
                b = ph_own[(ph, c)]
                b[0] += sh
                b[1] += 1
        for p, kept in picks:
            for c in kept:
                sh = win.get(p, 0.0)
                a = ph_par[(ph, 'starting')]
                a[0] += sh
                a[1] += 1
                if c in info:
                    b = ph_own[(ph, c)]
                    b[0] += sh
                    b[1] += 1
        for q, x in enumerate(shares):
            y = ph_style[ph]
            k = 0 if x >= cut else 2
            y[k] += win.get(q, 0.0)
            y[k + 1] += 1
        for q in range(n):
            x = ph_seat[(ph, q)]
            x[0] += win.get(q, 0.0)
            x[1] += 1
            x[2] += seat[q] if q < len(seat) else 0
    phases = sorted(ph_close)
    name = lambda ph: f'{first + ph * phase_len}-{first + (ph + 1) * phase_len - 1}'
    print('\nBY PHASE: closeness (last / winner per game, averaged) and balance (spread of win rates from par, '
          'cards with 30+ buys or keeps; >2SE = cards more than 2 SE from par); strategy balance (win % of players '
          f'with {100 * cut:g}%+ of their points from outside franchising / the rest)')
    print(f'  {"games":14} {"n":>5} {"last/w":>7}  {"business SD":>11} {">2SE":>5}  {"starter SD":>10} {">2SE":>5}  '
          f'{"heavy/rest win %":>17}  seats: win % (money)')
    for ph in phases:
        cells = []
        for kind in ('business', 'starting'):
            pw, pn = ph_par[(ph, kind)]
            par = pw / pn if pn else 0.25
            rows = [(w / k, k) for (p_, c), (w, k) in ph_own.items() if p_ == ph and info[c][0] == kind and k >= 30]
            n_ = sum(k for _, k in rows)
            sd = math.sqrt(sum(k * (m - par) ** 2 for m, k in rows) / n_) if n_ else None
            off = sum(1 for m, k in rows if abs(m - par) > 2 * math.sqrt(max(m * (1 - m), 0.01) / k))
            cells.append((sd, off))
        seats = ' '.join(f'{_pct(ph_seat[(ph, q)][0] / ph_seat[(ph, q)][1])}'
                         f'({ph_seat[(ph, q)][2] / ph_seat[(ph, q)][1]:+.1f})'
                         for q in range(4) if ph_seat[(ph, q)][1])
        r = ph_close[ph]
        y = ph_style[ph]
        sty = f'{_pct(y[0] / y[1])}/{_pct(y[2] / y[3])}' if y[1] and y[3] else '-'
        print(f'  {name(ph):14} {len(r):>5} {sum(r) / len(r):7.3f}  {_pct(cells[0][0]):>11} {cells[0][1]:>5}  '
              f'{_pct(cells[1][0]):>10} {cells[1][1]:>5}  {sty:>17}  {seats}')

    latest = log.get('latest')
    if not latest:
        print('\n(no choices made yet: the first batch is still being played)')
        return
    nums, centers = latest['numbers'], {c: tuple(v) for c, v in latest['centers'].items()}
    moves = defaultdict(int)
    last_move = {}
    for b in log['batches']:
        for c, m in b['moves'].items():
            moves[c] += 1
            last_move[c] = b['from_seed']
    print(f'\nSLOPES (from the random nudges, as the choice before seed {latest["from_seed"]} saw them): win rate '
          f'points per ★ and per $1 of cost')
    for tier, sl in nums['slopes'].items():
        if tier == 'rpts':
            print(f'  Recall ★ (cards whose conversions make ★): per +1 ★ a conversion {100 * sl["pts"]:+.2f}')
            continue
        print(f'  {tier:6} per ★ {100 * sl["pts"]:+.2f}   per $1 {100 * sl["cost"]:+.2f}')
    print(f'  pars: business buyers {_pct(nums["par"]["business"])}%, starting card owners '
          f'{_pct(nums["par"]["starting"])}%; average last / winner {nums["closeness"]:.3f}')
    sty = nums.get('style')
    if sty:
        print(f'  strategy balance: players with {100 * cut:g}%+ of their points outside franchising '
              f'({_pct(sty["heavy"], 0)}% of players) win {_pct(sty["wr_heavy"])}%, the rest {_pct(sty["wr_rest"])}%: '
              f'gap {100 * sty["gap"]:+.1f} ± {100 * sty["gap_se"]:.1f} points (the tune aims for 0)')

    print('\nCARDS (center = the cost/★ the tune would print now; wr at the center ± SE (effective n); close/★ and '
          'close/$ = change in last / winner x1000 per step when bought (t); style/★ = change in the strategy gap, '
          'points per ★ when bought (t); bought = share of games)')
    print(f'  {"card":18} {"tier":5} {"printed":>9} {"center":>9}  {"wr ± SE":>11} {"(n)":>7} {"vs par":>7}  '
          f'{"close/★ (t)":>12} {"close/$ (t)":>12} {"style/★ (t)":>12} {"bought":>6} {"moves":>5}')
    out = []
    spaces = [c for c in info if info[c][0] == 'space']
    for c in sorted((c for c in info if info[c][0] != 'space'), key=lambda c: (info[c][1], c)):
        kind, tier, cost, pts = info[c][:4]
        lv = info[c][4] if len(info[c]) > 4 else None
        row = nums['cards'].get(c, {})
        cc, cp, cl = (tuple(centers.get(c, ())) + (0, 0, 0))[:3]
        pr = f'${cost} ★{pts:g}' if kind == 'business' else f'★{pts:g}'
        ce = f'${cost + cc} ★{pts + cp:g}' if kind == 'business' else f'★{pts + cp:g}'
        if cl:
            ce += f' {lv}{cl * tn.UNIT[lv]:+d}'
        if not row.get('n'):
            print(f'  {c:18.18} {tier:5} {pr:>9} {ce:>9}  {"no buys":>11}')
            continue
        par = nums['par'][kind]

        def ct(lv):
            e, se = row[f'close_{lv}'], row[f'close_{lv}_se']
            return f'{1000 * e:+5.1f} ({e / se:+.1f})' if se and se != float('inf') else '-'

        def stt():
            e, se = row.get('style_pts', 0.0), row.get('style_pts_se', float('inf'))
            return f'{100 * e:+5.1f} ({e / se:+.1f})' if se and se != float('inf') else '-'
        print(f'  {c:18.18} {tier:5} {pr:>9} {ce:>9}  {_pct(row["wr"]):>5}±{_pct(row["se"]):>4} ({row["n"]:5.0f}) '
              f'{100 * (row["wr"] - par):+7.1f}  {ct("pts"):>12} {ct("cost") if kind == "business" else "":>12} '
              f'{stt():>12} {_pct(row["rate"], 0):>5}% {moves.get(c, 0):>5}')
        out.append({'card': c, 'kind': kind, 'tier': tier, 'printed_cost': cost, 'printed_pts': pts,
                    'center_cost': cost + cc, 'center_pts': pts + cp, 'wr': round(row['wr'], 4),
                    'se': round(row['se'], 4), 'n_eff': round(row['n'], 1), 'vs_par': round(row['wr'] - par, 4),
                    'close_per_pt': row['close_pts'], 'close_per_cost': row['close_cost'],
                    'style_per_pt': row.get('style_pts'), 'style_per_cost': row.get('style_cost'),
                    'bought': round(row['rate'], 4),
                    'lever': lv, 'center_lever': cl * tn.UNIT[lv] if lv else None,
                    'close_per_lever': row.get('close_lever'), 'style_per_lever': row.get('style_lever'),
                    'moves': moves.get(c, 0), 'last_move_seed': last_move.get(c)})
    if spaces:
        print('\nPUBLIC SPACES (one lever each, moved only for closeness and strategy balance; per +1 step: change in '
              'last / winner x1000 (t), change in the strategy gap in points (t))')
        for c in sorted(spaces):
            lv, row = info[c][4], nums['cards'].get(c, {})
            cl = (tuple(centers.get(c, ())) + (0, 0, 0))[2]
            e, se = row.get('close_lever', 0.0), row.get('close_lever_se', float('inf'))
            e2, se2 = row.get('style_lever', 0.0), row.get('style_lever_se', float('inf'))
            ok = lambda x: x and x != float('inf')
            print(f'  {c:18.18} {lv:6} {tn.UNIT[lv]:+d} per step; center {cl * tn.UNIT[lv]:+d}   '
                  f'close {1000 * e:+5.1f} ({e / se if ok(se) else 0:+.1f})   style {100 * e2:+5.1f} '
                  f'({e2 / se2 if ok(se2) else 0:+.1f})   moves {moves.get(c, 0)}')
    with open(os.path.join(d, 'tunecards.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)

    print(f'\nSEATS (money center = $ on top of the config\'s; win rate at the center; slope '
          f'{100 * nums["seat_slope"]:+.2f} points per $1)')
    for q, x in enumerate(nums['seats']):
        if x.get('wr') is not None:
            print(f'  seat {q + 1}: money {latest["seat_centers"][q]:+d}, win {_pct(x["wr"])}% ± {_pct(x["se"])}')

    adj = tn.adjust_of(centers)
    print(f'\nCARD LIST: {len(adj)} cards and spaces off their printed version')
    from .overnight import adjust_text
    print('  card_adjust = ' + (adjust_text(tn.adjust_of(centers, info)) or '(none)'))
    lever_text = {'rpts': 'each conversion makes ★{:+d}', 'in$': 'price ${:+d}', 'ptsW': '★{:+d} per White',
                  'sellW': '${:+d} per White sold'}
    for c in sorted(adj):
        kind, tier, cost, pts = info[c][:4]
        cc, cp, cl = adj[c]
        bits = ([f'cost ${cost} -> ${cost + cc}'] if cc else []) + ([f'★{pts:g} -> ★{pts + cp:g}'] if cp else [])
        if cl:
            lv = info[c][4]
            bits.append(lever_text[lv].format(cl * tn.UNIT[lv]))
        print(f'  {c}: ' + ', '.join(bits))
    sc = latest['seat_centers']
    if any(sc):
        print('  seat money (on top of the config\'s): ' + '/'.join(str(x) for x in sc))
    print(f'\nwrote {os.path.join(d, "tunecards.csv")}')


if __name__ == '__main__':
    main()
