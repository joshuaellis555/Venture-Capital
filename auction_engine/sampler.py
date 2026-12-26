"""v6 step 5: random card mixes (the wide sweep) and their analysis.

Sampling (`overnight --sample cards`): every game draws, for each card concept that has alternates in the
Card Options sheet, one of its tunings at random (all tunings equally likely, the default included), on top of
the config's own card_tunings (which win where they name a concept, e.g. the chosen event deck). Business cards
and starting cards are sampled; `--sample cards+spaces` samples the public spaces too; events never are. Rows
marked Dropped or Idea are left out. The draw depends only on the game's seed, so a run resumes and both engines
play the same mixes.

Analysis (`python -m auction_engine.sampler RESULTS_DIR`): because every concept's tuning is drawn
independently, comparing the games (or the owners) with tuning B against those with the default tuning of the
same concept (usually A; see cardtext.defaults) measures B's effect, averaged over everything else. The `_vs_A`
columns are against that default, named in the `default` column. Writes tunings.csv next to games.jsonl.

Change sweeps (Nov 30, `overnight --changes "Curio Shop=C, ..." --n none`): a list of m changes, each game turning
on exactly n of them (or, with --n none, a count drawn uniformly from 1 to m), the rest at their defaults; the
no-change baseline is its own run. The analysis also fits every change at once (regress): each change's effect on
its own card's owner (own effect), on the game (winner's score, last place's share, spread, ability and franchise
points) and on every other card's owner (spillovers). Writes changes.csv and spillovers.csv as well.
"""
from __future__ import annotations

import csv
import json
import math
import os
import random
import statistics as st
import sys
from collections import defaultdict

from . import cardtext

SAMPLED_POOLS_EXCLUDED = ('Events', 'Public spaces')
NOT_SAMPLED = ('Dropped', 'Idea')                 # statuses never sampled
SAMPLE_MODES = {'cards': ('Events', 'Public spaces'), 'cards+spaces': ('Events',)}


def options(rows=None, mode: str = 'cards') -> dict:
    """{concept: [tunings]} for every sampled concept with more than one tuning, in sheet order."""
    rows = rows if rows is not None else cardtext.load()
    excluded = SAMPLE_MODES[mode]
    out = {}
    for r in rows:
        if r['pool'] in excluded or (r['status'] or '').strip() in NOT_SAMPLED:
            continue
        out.setdefault(r['concept'], [])
        if r['tuning'] not in out[r['concept']]:
            out[r['concept']].append(r['tuning'])
    return {c: t for c, t in out.items() if len(t) > 1}


def draw(seed: int, opts: dict, base: dict | None = None) -> dict:
    """The tunings for game `seed`: base's choices, plus a uniform draw for every other concept in opts."""
    rng = random.Random(f'v6 sample {seed}')
    out = dict(base or {})
    for c in sorted(opts):
        t = rng.choice(opts[c])                    # always drawn, so a base choice doesn't shift the others
        out.setdefault(c, t)
    return out


def parse_n(text) -> int | None:
    """--n: a whole number of changes per game, or none (each game draws how many, uniformly from 1 to m)."""
    if text in (None, '', 'none', 'None'):
        return None
    n = int(text)
    if n < 1:
        raise ValueError('--n must be 1 or more, or none')
    return n


def draw_changes(seed: int, changes: dict, n: int | None, base: dict | None = None) -> dict:
    """The tunings for game `seed` of a change sweep (Nov 30): `changes` = {concept: test tuning} (m of them);
    the game turns on exactly n of them (n=None: a count drawn uniformly from 1 to m), chosen uniformly at random,
    and every other concept in the list stays at the config's choice for it, or else its default (cardtext.defaults). base's choices (the config's
    card_tunings) are kept for concepts outside the list. The baseline (no changes) is run on its own.
    A concept may list several options, 'Exhibit Hall=E|F' (Dec 1): when it's on, the game takes one of them,
    each equally likely, so the options are measured side by side."""
    rng = random.Random(f'v6 changes {seed}')
    pick = random.Random(f'v6 change options {seed}')   # its own stream: single-option sweeps draw as before
    names = sorted(changes)
    m = len(names)
    k = rng.randint(1, m) if n is None else min(n, m)
    on = set(rng.sample(names, k))
    dflt = cardtext.defaults()
    out = {c: t for c, t in (base or {}).items() if c not in changes}
    for c in names:
        opts = options_of(changes[c])
        # off: the config's own choice for it when it has one (Dec 16: sweeps on top of the leap rows), else the default
        out[c] = (pick.choice(opts) if len(opts) > 1 else opts[0]) if c in on else (base or {}).get(c, dflt.get(c, 'A'))
    return out


def draw_drops(seed: int, candidates: list, n: int, starters, base: dict | None = None, max_starters: int = 1) -> dict:
    """The tunings for game `seed` of a leave-out sweep (Dec 17): n of the candidate concepts are left out (tuning
    cardtext.OUT), every set of n equally likely among those with at most max_starters starting cards (each one
    left out shortens a random seat's starting hand). Everything else keeps base's tuning or its default."""
    rng = random.Random(f'v6 drops {seed}')
    names = sorted(candidates)
    starters = set(starters)
    while True:
        out_ = rng.sample(names, min(n, len(names)))
        if sum(c in starters for c in out_) <= max_starters:
            break
    dflt = cardtext.defaults()
    t = dict(base or {})
    for c in names:
        t[c] = cardtext.OUT if c in out_ else (base or {}).get(c, dflt.get(c, 'A'))
    return t


def drop_candidates(cfg):
    """(every business and starting card in the config's card set, the starting ones): a leave-out sweep's list."""
    business, starting, _, _ = cardtext.card_set(cardtext.parse_tunings(cfg.card_tunings))
    return [d.name for d in business] + [d.name for d in starting], [d.name for d in starting]


def drop_weights_from(dirs, cfg) -> str:
    """config.drop_weights from baseline runs: for every typed business or starting card, its ★ (in the config's
    card set) x its franchise rate (the share of the baseline games in which anyone franchised it)."""
    from .overnight import load
    games, fran = 0, defaultdict(int)
    for d in dirs:
        for r in load(os.path.join(d, 'games.jsonl')):
            games += 1
            for nm in {f[1] for f in r.get('franchised', [])}:
                fran[nm] += 1
    if not games:
        raise SystemExit(f'no baseline games in {", ".join(dirs)}')
    business, starting, _, _ = cardtext.card_set(cardtext.parse_tunings(cfg.card_tunings))
    parts = [f'{d.name}={d.type}:{d.points * fran[d.name] / games:.4f}'
             for d in business + starting if d.type not in ('—', '', None)]
    return ', '.join(parts)


def options_of(text: str) -> list:
    """'E|F' -> ['E', 'F'] (a change sweep's options for one concept)."""
    return [t.strip() for t in str(text).split('|') if t.strip()]


def tunings_text(t: dict) -> str:
    return ', '.join(f'{c}={v}' for c, v in sorted(t.items()))


# ---------------------------------------------------------------- analysis

def _mean_se(xs):
    if not xs:
        return None, None
    m = st.mean(xs)
    se = st.stdev(xs) / math.sqrt(len(xs)) if len(xs) > 1 else None
    return m, se


def _owners(r):
    """{card name: [players who owned it]}: buyers of business cards, keepers of starting cards."""
    own = defaultdict(list)
    for b in r.get('buys', []):
        own[b[1]].append(b[0])
    for p, names, _ in r.get('starter_picks', []):
        for nm in names:
            own[nm].append(p)
    return own


SE_MEASURES = ('winner', 'last_share', 'score_sd', 'spread')   # game measures given with a standard error


def analyze(rows: list) -> list:
    """One row per (concept, tuning): how often it appeared, what it did for its owner, and the games it was in."""
    def game_measures(r):
        tot = [x['total'] for x in r['scores']]
        ab = [x['recall_pts'] for x in r['scores']]
        fr = [x['franchise'] + x['starter'] for x in r['scores']]
        win = max(tot)
        return {'winner': win, 'avg': st.mean(tot), 'last_share': min(tot) / win if win else 0.0,
                'score_sd': st.pstdev(tot), 'spread': win - min(tot),
                'ability_avg': st.mean(ab), 'franchise_avg': st.mean(fr)}
    acc = defaultdict(lambda: {'games': 0, 'owned': [], 'owner_wins': 0, 'measures': defaultdict(list)})
    for r in rows:
        t = r.get('tunings')
        if not t:
            continue
        tot = [x['total'] for x in r['scores']]
        avg = st.mean(tot)
        own = _owners(r)
        gm = game_measures(r)
        for c, tun in t.items():
            a = acc[(c, tun)]
            a['games'] += 1
            for k, v in gm.items():
                a['measures'][k].append(v)
            for p in own.get(c, []):
                a['owned'].append(tot[p] - avg)
                a['owner_wins'] += p in r['winners']
    out = []
    for (c, tun), a in sorted(acc.items()):
        m, se = _mean_se(a['owned'])
        row = {'concept': c, 'tuning': tun, 'games': a['games'],
               'owned_per_game': round(len(a['owned']) / a['games'], 3),
               'owner_vs_table': None if m is None else round(m, 2),
               'owner_vs_table_se': None if se is None else round(se, 2),
               'owner_win_rate': round(a['owner_wins'] / len(a['owned']), 3) if a['owned'] else None}
        for k, xs in a['measures'].items():
            row[k] = round(st.mean(xs), 3 if k == 'last_share' else 2)
            if k in SE_MEASURES:
                row[k + '_se'] = round(st.stdev(xs) / math.sqrt(len(xs)), 4 if k == 'last_share' else 2) if len(xs) > 1 else None
        out.append(row)
    # differences from the default tuning of the same concept (usually A), the effect estimates
    dflt = cardtext.defaults()
    base = {r['concept']: r for r in out if r['tuning'] == dflt.get(r['concept'], 'A')}
    for r in out:
        r['default'] = dflt.get(r['concept'], 'A')
        b = base.get(r['concept'])
        if b is None or r['tuning'] == r['default']:
            continue
        if r['owner_vs_table'] is not None and b['owner_vs_table'] is not None:
            r['owner_vs_A'] = round(r['owner_vs_table'] - b['owner_vs_table'], 2)
            if r['owner_vs_table_se'] is not None and b['owner_vs_table_se'] is not None:
                r['owner_vs_A_se'] = round(math.hypot(r['owner_vs_table_se'], b['owner_vs_table_se']), 2)
        for k in ('winner', 'avg', 'last_share', 'score_sd', 'spread', 'ability_avg', 'franchise_avg'):
            if k in r and k in b:
                r[k + '_vs_A'] = round(r[k] - b[k], 3 if k == 'last_share' else 2)
            if k in SE_MEASURES and r.get(k + '_se') and b.get(k + '_se'):
                r[k + '_vs_A_se'] = round(math.hypot(r[k + '_se'], b[k + '_se']), 4 if k == 'last_share' else 2)
    return out


def with_halves(rows: list) -> list:
    """analyze(), plus each tuning's owner effect measured separately on even- and odd-seed games
    (owner_vs_A_even / _odd): where the halves disagree, the estimate is mostly noise."""
    res = analyze(rows)
    halves = [{(r['concept'], r['tuning']): r.get('owner_vs_A') for r in analyze([g for g in rows if g['seed'] % 2 == k])}
              for k in (0, 1)]
    for r in res:
        key = (r['concept'], r['tuning'])
        if 'owner_vs_A' in r:
            r['owner_vs_A_even'], r['owner_vs_A_odd'] = halves[0].get(key), halves[1].get(key)
    return res


def halves_agreement(res: list):
    """Correlation of the two halves' owner effects across tunings (None with fewer than 3)."""
    pairs = [(r['owner_vs_A_even'], r['owner_vs_A_odd']) for r in res
             if r.get('owner_vs_A_even') is not None and r.get('owner_vs_A_odd') is not None]
    if len(pairs) < 3:
        return None
    a, b = zip(*pairs)
    sa, sb = st.pstdev(a), st.pstdev(b)
    if not sa or not sb:
        return None
    ma, mb = st.mean(a), st.mean(b)
    return round(sum((x - ma) * (y - mb) for x, y in pairs) / len(pairs) / sa / sb, 2)


# ---------------------------------------------------------------- every change at once (regression, Nov 30)

GAME_MEASURES = ('winner', 'last_share', 'score_sd', 'ability_avg', 'franchise_avg')


def _ols(X, y):
    """Least squares with an intercept column already in X: (coefficients, standard errors)."""
    import numpy as np
    X, y = np.asarray(X, float), np.asarray(y, float)
    n, k = X.shape
    if n <= k:
        return None, None
    xtx_inv = np.linalg.pinv(X.T @ X)
    b = xtx_inv @ X.T @ y
    resid = y - X @ b
    s2 = float(resid @ resid) / (n - k)
    return b, np.sqrt(np.maximum(np.diag(xtx_inv) * s2, 0.0))


def regress(rows: list):
    """Every tested tuning's effect estimated at once, with the others held fixed (a regression on one on/off
    column per tuning that differs from its concept's default). Returns (per-change rows, spillover rows):
      own effect   the changed card's owner score vs table, among games where someone owned it
      game effects winner's score, last place's share of it, score spread, average ability and franchise points
      spillovers   each change's effect on every other card's owner score vs table
    Needs numpy; returns ([], []) without it or without varied tunings."""
    try:
        import numpy  # noqa: F401
    except ImportError:
        return [], []
    dflt = cardtext.defaults()
    cols = sorted({(c, t) for r in rows for c, t in (r.get('tunings') or {}).items() if t != dflt.get(c, 'A')})
    if not cols:
        return [], []
    games = [r for r in rows if r.get('tunings')]
    cols = [(c, v) for c, v in cols if 0 < sum(r['tunings'].get(c) == v for r in games) < len(games)]
    if not cols:
        return [], []

    def x_of(r):
        t = r['tunings']
        return [1.0] + [1.0 if t.get(c) == v else 0.0 for c, v in cols]
    X = [x_of(r) for r in games]
    out = [{'change': f'{c}={t}', 'games_on': int(sum(x[i + 1] for x in X))} for i, (c, t) in enumerate(cols)]
    # game-level measures
    meas = {k: [] for k in GAME_MEASURES}
    for r in games:
        tot = [x['total'] for x in r['scores']]
        win = max(tot)
        meas['winner'].append(win)
        meas['last_share'].append(min(tot) / win if win else 0.0)
        meas['score_sd'].append(st.pstdev(tot))
        meas['ability_avg'].append(st.mean(x['recall_pts'] for x in r['scores']))
        meas['franchise_avg'].append(st.mean(x['franchise'] + x['starter'] for x in r['scores']))
    for k, ys in meas.items():
        b, se = _ols(X, ys)
        if b is None:
            continue
        for i, row in enumerate(out):
            row[k] = round(float(b[i + 1]), 4 if k == 'last_share' else 2)
            row[k + '_se'] = round(float(se[i + 1]), 4 if k == 'last_share' else 2)
    # owner-level: one regression per card, on the games where someone owned it
    per_card = defaultdict(lambda: ([], []))
    for r, x in zip(games, X):
        tot = [s['total'] for s in r['scores']]
        avg = st.mean(tot)
        for name, owners in _owners(r).items():
            for p in owners:
                per_card[name][0].append(x)
                per_card[name][1].append(tot[p] - avg)
    spill = []
    for name, (xs, ys) in sorted(per_card.items()):
        b, se = _ols(xs, ys)
        if b is None:
            continue
        for i, (c, t) in enumerate(cols):
            on = sum(x[i + 1] for x in xs)
            if on == 0 or on == len(xs):
                continue
            eff, err = float(b[i + 1]), float(se[i + 1])
            if c == name:
                out[i]['own_effect'], out[i]['own_effect_se'] = round(eff, 2), round(err, 2)
                out[i]['owned_games'] = len(xs)
            else:
                spill.append({'change': f'{c}={t}', 'card': name, 'effect': round(eff, 2), 'se': round(err, 2),
                              't': round(eff / err, 2) if err else None})
    return out, spill


def write_changes(out_dir: str, rows: list):
    """changes.csv and spillovers.csv (regress); prints the per-change table and the clearest spillovers."""
    res, spill = regress(rows)
    if not res:
        return res, spill
    keys = ['change', 'games_on', 'owned_games', 'own_effect', 'own_effect_se']
    for k in GAME_MEASURES:
        keys += [k, k + '_se']
    with open(os.path.join(out_dir, 'changes.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=keys, extrasaction='ignore')
        w.writeheader()
        w.writerows(res)
    with open(os.path.join(out_dir, 'spillovers.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=['change', 'card', 'effect', 'se', 't'])
        w.writeheader()
        w.writerows(sorted(spill, key=lambda r: -abs(r['t'] or 0)))
    return res, spill


def print_changes(res, spill, top: int = 15):
    f = lambda r, k, fmt: (format(r[k], fmt) + ' ±' + format(r[k + '_se'], fmt.lstrip('+'))) if r.get(k) is not None else '-'
    print(f"{'change':24} {'on':>5} {'own effect':>14} {'winner':>13} {'last share':>17} {'ability':>13} {'franchise':>13}")
    for r in sorted(res, key=lambda r: r['change']):
        print(f"{r['change'][:24]:24} {r['games_on']:5d} {f(r, 'own_effect', '+.2f'):>14} {f(r, 'winner', '+.2f'):>13} "
              f"{f(r, 'last_share', '+.4f'):>17} {f(r, 'ability_avg', '+.2f'):>13} {f(r, 'franchise_avg', '+.2f'):>13}")
    strong = [s for s in sorted(spill, key=lambda s: -abs(s['t'] or 0)) if s['t'] is not None and abs(s['t']) >= 2.5]
    if strong:
        print(f'\nSpillovers with |t| >= 2.5 (a change moving another card\'s owner score vs table), top {top}:')
        for s in strong[:top]:
            print(f"  {s['change'][:24]:24} -> {s['card'][:20]:20} {s['effect']:+.2f} ±{s['se']:.2f}  (t {s['t']:+.1f})")
        print('  With many card-change pairs, expect a few at |t| 2.5-3 by chance.')


def write(out_dir: str, rows: list) -> list:
    write_changes(out_dir, rows)
    res = with_halves(rows)
    if res:
        first = ['concept', 'tuning', 'default', 'games', 'owned_per_game', 'owner_vs_table', 'owner_vs_table_se', 'owner_vs_A',
                 'owner_vs_A_se', 'owner_vs_A_even', 'owner_vs_A_odd', 'owner_win_rate', 'last_share', 'last_share_vs_A', 'last_share_vs_A_se', 'score_sd', 'score_sd_vs_A',
                 'score_sd_vs_A_se', 'spread', 'spread_vs_A', 'spread_vs_A_se', 'winner', 'winner_vs_A', 'winner_vs_A_se']
        keys = list(first)
        for r in res:
            keys += [k for k in r if k not in keys]
        with open(os.path.join(out_dir, 'tunings.csv'), 'w', newline='', encoding='utf-8') as fh:
            w = csv.DictWriter(fh, fieldnames=keys)
            w.writeheader()
            w.writerows(res)
    return res


def main():
    from .overnight import load
    d = sys.argv[1]
    rows = load(os.path.join(d, 'games.jsonl'))
    res = write(d, rows)
    print(f'{len(res)} tunings written to {os.path.join(d, "tunings.csv")}')
    ch, sp = regress(rows)
    if ch:
        print(f'\nEvery change at once (changes.csv, spillovers.csv in {d}):')
        print_changes(ch, sp)
    r = halves_agreement(res)
    if r is not None:
        print(f'owner effect, even-seed vs odd-seed games: r = {r} (near 1: the estimates are real; near 0: mostly noise)')


if __name__ == '__main__':
    main()
