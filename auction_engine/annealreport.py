"""Annealing sweep report (Dec 19): how an --anneal run's choices and its cards' win rates moved over the run.

    python -m auction_engine.annealreport RUN_DIR [PHASE_GAMES]

The run is cut into phases by seed: the warmup, then blocks of PHASE_GAMES games (default: the warmup's length, or
1000). Win rates are the buyer's win rate for business cards and the owner's for starting cards (a tie shares the
win); pts = the card's own ★ per copy (ability + franchise + end). Sections:

choices   every batch where a card's current best changed: old -> new, with the numbers it was chosen from (all the
          games before that batch: win rate ± SE (n) of both versions, and the par then)
versions  each swept card's versions over the whole run: wr ± SE / pts, n, vs par; * marks the final best
by phase  - closeness: average score, winner, last, gap, last / winner
          - balance: the spread of win rates across cards (buy-weighted SD from par, cards with 30+ buys) and how
            many cards sit over 2 SE from par, for business and starting cards
          - each swept card's versions: wr (n) in each phase (# = that phase's best for most of its games)
          - every card: wr/pts in each phase (swept cards pool their versions)
A run started with --anneal-prior shows the earlier runs' games as the first phases, "prior 1", "prior 2", ..., and
counts them in the whole-run numbers, unweighted (a card an earlier run didn't sweep counts there as its default).
A run with decayed stats (--anneal W,B,K,MIN_N,HALF) also prints "now": every version's weighted numbers as the
latest choice saw them (win rate ± SE, effective n / raw n), which is what the run is steering by.
A run with --anneal-score (Dec 22) also prints SCORE: for the latest choice, each version's balance term (distance
from par less noise x SE), closeness (last / winner in the games it was in play) and strategy gap there, the gated
gains against the current best, and its score J (lower is better; a version takes over when it beats the current
best's J by the margin). Closeness by phase then also shows the strategy gap. With the evidence rules (rule=2,
explore=1) SCORE's balance is sqrt(distance^2 + SE^2), and p is the chance a version truly beats its card's best
(what its share of the off-best games follows).
Writes annealtrack.csv (phase, card, version, wr, se, pts, n) in RUN_DIR. Works mid-run.
"""
from __future__ import annotations

import csv
import json
import math
import os
import statistics as st
import sys
from collections import Counter, defaultdict

from .overnight import load


class Acc:
    def __init__(self):
        self.w, self.pts, self.n = [], 0.0, 0

    def add(self, share, pts):
        self.w.append(share)
        self.pts += pts
        self.n += 1

    def wr_se(self):
        n = len(self.w)
        if not n:
            return None, None
        m = sum(self.w) / n
        var = sum((x - m) ** 2 for x in self.w) / (n - 1) if n > 1 else 0.25
        return m, math.sqrt(var / n)

    def p(self):
        return self.pts / self.n if self.n else None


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
    if not meta.get('anneal'):
        raise SystemExit(f'{d} is not an --anneal run')
    log = json.load(open(os.path.join(d, 'anneal.json'), encoding='utf-8'))
    from .anneal import settings, prior_games
    warmup, batch, k_se, min_n, weighted, half = settings(meta["anneal"])
    prior = prior_games(meta.get('anneal_prior'), meta.get('anneal_prior_skip'))
    first, total = meta.get('first_seed', 0), meta['games']
    phase_len = int(args[1]) if len(args) > 1 else (warmup or 1000)
    vers = log['versions']
    batches = log['batches']
    games = sorted(load(os.path.join(d, 'games.jsonl')), key=lambda g: g['seed'])
    if not games:
        print(f'{d}: no games yet')
        return

    PRIOR = -100                                   # prior run i is phase PRIOR + i

    def phase_of(seed, g=None):
        if g is not None and g.get('_prior'):
            return PRIOR + int(g['_prior'])
        k = seed - first
        if k < warmup:
            return 0
        return 1 + (k - warmup) // phase_len

    def phase_name(ph):
        if ph < 0:
            return f'prior {ph - PRIOR}'
        if ph == 0 and warmup:
            return f'warmup 0-{warmup - 1}'
        a = warmup + (ph - 1) * phase_len
        return f'{a}-{min(a + phase_len, total) - 1}'
    phases = sorted({phase_of(g['seed'], g) for g in prior + games})
    best_at = {}                                   # seed -> that batch's best
    for b in batches:
        for s in range(b['from_seed'], b['to_seed'] + 1):
            best_at[s] = b['best']

    acc = defaultdict(Acc)                         # (phase or 'all', card, version or '*') -> Acc
    kind = {}
    close = defaultdict(list)
    style = defaultdict(lambda: [0.0, 0, 0.0, 0])     # phase -> [wins of heavy, heavy, wins of rest, rest]
    cut = (meta.get('anneal_score') or {}).get('cut', 0.4)
    for g in prior + games:
        ph = phase_of(g['seed'], g)
        tun = g.get('tunings') or {}
        win = {p: 1 / len(g['winners']) for p in g['winners']}
        pts = defaultdict(float)
        for x in g.get('card_pts', []):
            pts[(x[0], x[1])] += x[2] + x[3] + x[4]
        bought = Counter((b[0], b[1]) for b in g['buys'])
        own = [(b[0], b[1], 'business') for b in g['buys']]
        own += [(p, c, 'starting') for p, kept, *_ in g.get('starter_picks', []) for c in kept]
        for p, c, k in own:
            kind[c] = k
            share = win.get(p, 0.0)
            per = pts[(p, c)] / (bought[(p, c)] if k == 'business' else 1)
            v = (tun.get(c) or vers[c][0]) if c in vers else None
            if (c, v) in g.get('_skip', ()):
                v = None                           # an earlier run's version whose text has changed since
            for key in [(ph, c, '*'), ('all', c, '*')] + ([(ph, c, v), ('all', c, v)] if v else []):
                acc[key].add(share, per)
        tot = sorted(x['total'] for x in g['scores'])
        close[ph].append((st.mean(tot), tot[-1], tot[0]))
        for p, x in enumerate(g['scores']):
            h = (x.get('recall_pts', 0) + x.get('end', 0)) / max(1, x['total']) >= cut
            sty = style[ph]
            sty[0 if h else 2] += win.get(p, 0.0)
            sty[1 if h else 3] += 1

    def par(ph, k):
        rows = [a for (p_, c, v), a in acc.items() if p_ == ph and v == '*' and kind[c] == k]
        n = sum(a.n for a in rows)
        return sum(sum(a.w) for a in rows) / n if n else None

    score = meta.get('anneal_score')
    rule = (f'versions chosen by the tune score {score}, margin {k_se:g}, {min_n}+ buys/keeps/games' if score else
            f'a new version takes over when closer by {k_se:g} SE with {min_n}+ buys or keeps')
    print(f'{d}: {len(games)} of {total} games; warmup {warmup}, batches of {batch}, phases of {phase_len}; '
          f'{rule}'
          + (f'; off-best versions drawn by weight 1/(n+50)' if weighted else '')
          + (f'; a game\'s weight halves every {half:g} games played after it' if half else ''))
    if prior:
        print('  plus the games of earlier runs (phases "prior 1", ...): '
              + ', '.join(f'{x} (seeds below {s})' for x, s in meta['anneal_prior']) + f', {len(prior)} games'
              + (f'; their games of {meta["anneal_prior_skip"]} left out (changed since)'
                 if meta.get('anneal_prior_skip') else ''))
    from .anneal import added_map
    dropped = added_map(meta.get('anneal_dropped'))
    for f, x in meta.get('anneal_dropped') or []:
        print(f'  cut from game {f}: {x} (never drawn or chosen since; x in VERSIONS)')
    if score and score.get('new_n'):
        print(f'  newcomer weight from game {score.get("new_from", 0):.0f}: a version with under {score["new_n"]:g} '
              f'recent games is drawn off-best with p at least {score.get("new_w", 0.5):g} x (1 - n / '
              f'{score["new_n"]:g})')

    print('\nCHOICES (batches where a current best changed; numbers from all earlier games)')
    prev = None
    for b in batches:
        if prev is not None and b['changed']:
            nums = b.get('chosen_from') or {}
            for c, t in sorted(b['changed'].items()):
                old = prev.get(c, vers[c][0])
                vv = (nums.get('versions') or {}).get(c, {})
                pr = nums.get('par_starter') if kind.get(c) == 'starting' else nums.get('par_business')

                def f(x):
                    return '-' if not x or x[0] is None else f'{_pct(x[0])}±{_pct(x[1])} ({x[2]})'
                print(f'  seed {b["from_seed"]:>5}: {c:18} {old} -> {t}   {old} {f(vv.get(old)):>16}   '
                      f'{t} {f(vv.get(t)):>16}   par {_pct(pr)}')
        prev = b['best']
    final = batches[-1]['best'] if batches else {c: vs[0] for c, vs in vers.items()}
    done_b = [b for b in batches if b['from_seed'] <= games[-1]['seed']]
    now = done_b[-1]['best'] if done_b else final
    print(f'  best now (off default): ' + (', '.join(f'{c}={t}' for c, t in sorted(now.items()) if t != vers[c][0])
                                           or 'none'))

    latest = next((b for b in reversed(batches) if b.get('chosen_from')), None)
    if half and latest:
        nums = latest['chosen_from']
        print(f'\nNOW (decayed, as the choice before seed {latest["from_seed"]} saw them; par: business '
              f'{_pct(nums["par_business"])}%, starters {_pct(nums["par_starter"])}%; wr ± SE (effective n / raw n); '
              f'* = best from then)')
        for c in sorted(vers):
            pr = nums['par_starter'] if kind.get(c) == 'starting' else nums['par_business']
            for t in vers[c]:
                x = nums['versions'].get(c, {}).get(t)
                mark = '*' if latest['best'].get(c, vers[c][0]) == t else ' '
                if not x or x[0] is None:
                    print(f'  {c:18} {t:>3}{mark} ' + (f'{"public space":>16}  {x[2]:>7.1f} /{x[3]:>6}  (no win rate)'
                                                       if x and len(x) > 3 and x[2] else f'{"no games":>16}'))
                    continue
                raw = x[3] if len(x) > 3 else x[2]
                print(f'  {c:18} {t:>3}{mark} {_pct(x[0]):>6}±{_pct(x[1]):>4}  {x[2]:>7.1f} /{raw:>6}  '
                      f'{100 * (x[0] - pr):+6.1f}')

    if score and latest:
        nums = latest['chosen_from']
        sc = nums.get('score') or {}
        ex = nums.get('explore')
        balw = ('sqrt(distance from par^2 + SE^2)' if nums.get('rule') == 2
                else f'distance from par less {score["noise"]:g} SE')
        if score.get('rule', 1) >= 2 or score.get('explore'):
            print(f'\nEVIDENCE RULES from game {score.get("from", 0):.0f}: '
                  + ', '.join(x for x in ('rule 2 (balance = expected distance)' if score.get('rule', 1) >= 2 else '',
                                          f'off-best draws by evidence (floor {score.get("floor", 0.05):g})'
                                          if score.get('explore') else '') if x))
        print(f'\nSCORE (the choice before seed {latest["from_seed"]}; bal = {balw}, in win-rate points; close = last / winner where the version was in play; gap = '
              f'strategy gap there (40%+ players minus the rest, points); +close / +style = gated gains vs the current '
              f'best; J = score, lower is better; * = best from then'
              + ('; p = chance it truly beats the best, which its share of off-best games follows' if ex else '') + ')')
        print(f'  {"card":18} {"ver":>3}  {"n":>7} {"bal":>5} {"close ± SE":>14} {"gap ± SE":>12} {"+close":>7} '
              f'{"+style":>7} {"J":>7}' + (f' {"p":>6}' if ex else ''))
        for c in sorted(vers):
            for t in vers[c]:
                x = nums['versions'].get(c, {}).get(t) or []
                info = (sc.get(c) or {}).get(t)
                mark = '*' if latest['best'].get(c, vers[c][0]) == t else ' '
                n_ = x[2] if len(x) > 2 else 0
                cl = f'{x[4]:.3f}±{x[5]:.3f}' if len(x) > 5 and x[4] is not None else '-'
                gp = f'{100 * x[6]:+.1f}±{100 * x[7]:.1f}' if len(x) > 7 and x[6] is not None else '-'
                if info is None:
                    pv = (ex.get(c) or {}).get(t) if ex else None
                    print(f'  {c:18} {t:>3}{mark} {n_:>7.0f} {"-":>5} {cl:>14} {gp:>12}   too few to judge'
                          + (f'{"":>15} {pv:6.2f}' if pv is not None else ''))
                    continue
                bal = '-' if info[0] is None else f'{info[0]:.1f}'
                pv = (ex.get(c) or {}).get(t) if ex else None
                print(f'  {c:18} {t:>3}{mark} {n_:>7.0f} {bal:>5} {cl:>14} {gp:>12} {info[1]:+7.2f} {info[2]:+7.2f} '
                      f'{info[3]:7.2f}' + (f' {pv:6.2f}' if pv is not None else ''))

    pb, ps = par('all', 'business'), par('all', 'starting')
    print(f'\nVERSIONS (whole run{" with the prior games" if prior else ""}; par: business buyers {_pct(pb)}%, starter owners {_pct(ps)}%; * = best now, '
          f'first listed = v7 default' + (', x = cut' if dropped else '') + ')')
    print(f'  {"card":18} {"ver":>3}  {"wr ± SE / pts":>20} {"n":>6} {"vs par":>7}')
    out = []
    for c in sorted(vers):
        pr = ps if kind.get(c) == 'starting' else pb
        for t in vers[c]:
            a = acc.get(('all', c, t))
            mk = '*' if now.get(c, vers[c][0]) == t else 'x' if (c, t) in dropped else ' '
            if not a:
                print(f'  {c:18} {t:>3}{mk} {"no games":>20}')
                continue
            wr, se = a.wr_se()
            print(f'  {c:18} {t:>3}{mk} {_pct(wr):>6}±{_pct(se):>4} / {a.p():5.1f}  '
                  f'{a.n:>6} {100 * (wr - pr):+6.1f}')

    print('\nBY PHASE: closeness')
    print(f'  {"phase":18} {"games":>5} {"avg":>6} {"winner":>7} {"last":>6} {"gap":>5} {"last/w":>7}   '
          f'40%+ / rest win %')
    for ph in phases:
        rows = close[ph]
        a, w, l = (st.mean(r[i] for r in rows) for i in range(3))
        sty = style[ph]
        hr = (f'{100 * sty[0] / sty[1]:.1f} / {100 * sty[2] / sty[3]:.1f}' if sty[1] and sty[3] else '-')
        print(f'  {phase_name(ph):18} {len(rows):>5} {a:6.1f} {w:7.1f} {l:6.1f} {w - l:5.1f} '
              f'{st.mean(r[2] / r[1] for r in rows if r[1]):7.3f}   {hr}')

    print('\nBY PHASE: balance (cards with 30+ buys or keeps; SD = buy-weighted spread of win rates from par)')
    print(f'  {"phase":18} {"business SD":>11} {">2SE":>5} {"cards":>5}   {"starter SD":>10} {">2SE":>5} {"cards":>5}')
    for ph in phases:
        cells = []
        for k in ('business', 'starting'):
            pr = par(ph, k)
            rows = [a for (p_, c, v), a in acc.items() if p_ == ph and v == '*' and kind[c] == k and a.n >= 30]
            n = sum(a.n for a in rows)
            sd = math.sqrt(sum(a.n * (a.wr_se()[0] - pr) ** 2 for a in rows) / n) if n else None
            off = sum(1 for a in rows if abs(a.wr_se()[0] - pr) > 2 * a.wr_se()[1])
            cells.append((sd, off, len(rows)))
        (bs, bo, bn), (ss, so, sn) = cells
        print(f'  {phase_name(ph):18} {_pct(bs):>11} {bo:>5} {bn:>5}   {_pct(ss):>10} {so:>5} {sn:>5}')

    print('\nBY PHASE: swept cards, each version wr (n); # = the phase\'s best for most of its games')
    print(f'  {"card":18} {"ver":>3}  ' + ''.join(f'{phase_name(ph):>18}' for ph in phases))
    for c in sorted(vers):
        for t in vers[c]:
            cells = []
            for ph in phases:
                seeds = [g['seed'] for g in games if phase_of(g['seed'], g) == ph]
                top = Counter(best_at.get(s, {}).get(c) for s in seeds).most_common(1)
                mark = '#' if top and top[0][0] == t else ' '
                a = acc.get((ph, c, t))
                cells.append(f'{(_pct(a.wr_se()[0]) + " (" + str(a.n) + ")") if a else "-":>17}{mark}')
            print(f'  {c:18} {t:>3}  ' + ''.join(cells))

    for k in ('business', 'starting'):
        print(f'\nBY PHASE: every {k} card, wr/pts (par per phase in the first row)')
        print(f'  {"card":26} ' + ''.join(f'{phase_name(ph):>18}' for ph in phases))
        print(f'  {"(par)":26} ' + ''.join(f'{_pct(par(ph, k)):>18}' for ph in phases))
        for c in sorted(x for x in kind if kind[x] == k):
            cells = []
            for ph in phases:
                a = acc.get((ph, c, '*'))
                cells.append(f'{_pct(a.wr_se()[0]) + "/" + format(a.p(), ".1f") if a else "-":>18}')
            print(f'  {c + (" (swept)" if c in vers else ""):26.26} ' + ''.join(cells))

    for (ph, c, v), a in sorted(acc.items(), key=lambda kv: (str(kv[0][0]), kv[0][1], kv[0][2])):
        wr, se = a.wr_se()
        out.append({'phase': ph if ph == 'all' else phase_name(ph), 'card': c, 'kind': kind[c],
                    'version': '' if v == '*' else v, 'wr': round(wr, 4), 'se': round(se, 4),
                    'pts': round(a.p(), 2), 'n': a.n})
    with open(os.path.join(d, 'annealtrack.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(f'\nwrote {os.path.join(d, "annealtrack.csv")}')


if __name__ == '__main__':
    main()
