"""Annealing card sweep (Dec 19, Josh's idea): a change sweep whose defaults move toward balance as it runs.

    overnight ... --changes "Consultancy=E|F|G, ..." --n 4 --anneal 1000,220
    overnight ... --changes "..." --n 6 --anneal 0,220,0.25,30 --anneal-prior results\v7anneal_4p_4000

The run is played in batches of B games (seeds in order). For each listed card, its versions are the listed test
tunings plus the config's own (its v7 default). Every game plays each listed card at its *current best* version,
except n cards, picked at random, which play a random version other than their current best. Until the warmup is
over (seeds below W) the current best is the card's default, which is the ordinary change sweep.

From then on, before each batch, every card's current best is re-chosen from all the games played so far: the
version whose win rate is closest to the average. Business cards are judged by their buyers' win rate (a tie shares
the win) against the average over every business card bought; starting cards by their owners' win rate against the
average over every starting card kept. A version needs MIN_N buys (or keeps) to be judged, and a new version takes
over from the current best only when it is closer to the average by more than its own standard error, so noise
doesn't flip the choice back and forth. Every batch's choice depends only on games with lower seeds, so a stopped
run resumes with the same choices, and both engines play the same games.

Second sweep (Dec 19 evening, Josh asked for a looser rule): --anneal W,B,K,MIN_N. A new version takes over when it
is closer to the average by more than K of its standard errors (the first sweep: K = 1, MIN_N = 40; it switched only
twice in 1,200 games, because an alternate with 50-150 buys has an SE of 4-7 points while the gaps being fixed are
2-6). A small K lets a promising version take over early; it then plays most games, so a lucky streak soon shows and
the old version takes back over. With a K given, the off-best version a game plays is drawn with weight
1 / (its buys + keeps so far + 50) instead of evenly, so new versions catch up on data.
--anneal-prior DIR[,DIR] adds the games of earlier sweeps with the same rules to every choice (all of their games
below the first missing seed when this run started, so a resumed run makes the same choices). A card that an earlier
run didn't sweep counts there as its default. --anneal-prior-skip "Card=V|W, ..." leaves out the earlier games' buys
and keeps of versions whose text has changed since (they still count in the averages).

Third sweep (Dec 20, Josh asked for a slow decay of old statistics): --anneal W,B,K,MIN_N,HALF. Every card's
numbers drift as the other cards change (round 2 found defaults whose win rates had moved 2-3.5 SE since round 1),
so pooled old games anchor a card to how it did in an older game. With HALF, each game counts with weight
0.5 ** (age / HALF), its age being how many games were played after it (the prior runs' games in the order the runs
are listed, each by seed, then this run's). Win rates and both averages are weighted means; a version's SE and its
count (for MIN_N and the weighted draws) use its effective number of games, (sum of weights)^2 / sum of squares.
Nothing is ever dropped, so a version that a choice overshoots can come back. In anneal.json each version's numbers
are then [win rate, SE, effective n, raw n]. --anneal-prior-skip entries may start with "N:" to apply to the Nth
prior run only.

Fourth sweep (Dec 22, Josh: the tune's objectives, but choosing among alternate versions instead of nudging
numbers): --anneal-score "close=0.5,style=0.5,noise=1,gain_t=2,cut=0.4". Each version gets the tune's score
J = balance / bspread - close x closeness gain / cspread - style x strategy gain / sspread, lower is better:
  balance     its win rate's distance from par less noise x its SE, never below 0 (public spaces: 0, they have no
              win rate of their own);
  closeness   last / winner in the games where the version was in play (bought or kept; a public space: every game
              it was on the table), against the card's current best; counted only past gain_t of its SEs, x
              (1 - (gain_t / t)^2), like the tune's noise gate;
  strategy    the strategy gap (win rate of players with cut or more of their points from Recall-type abilities and
              End abilities, minus the rest's) in those games: how much closer to 0 it is than with the current
              best, with the same gate.
The spreads are the RMS of each term over the versions judged, so the weights mean what they mean in the tune.
A version takes over when its J is lower than the current best's by more than K (the margin, 0.25 in the tune).

Evidence rules (Dec 22, Josh: steer which versions get played by what is still unknown, without biasing what is
learned): two more --anneal-score settings, also switched on mid-run with --anneal-update on a resume (they then
apply from the next whole batch, so earlier batches replay exactly as they were played):
  rule=2      balance = sqrt(distance from par^2 + (noise x SE)^2), the expected distance, instead of distance less
              noise x SE: being unmeasured now counts against a version, so a version with few games can't take over
              on its uncertainty alone (rule 1 favoured it, and flipped back once its SE shrank).
  explore=1   the off-best draws follow the evidence: before each batch, for every version, p = the chance it truly
              beats its card's current best on the score (ungated terms; true values drawn from each estimate's
              normal, 400 draws). The 12 cards off their best are drawn by weight 1 - prod(1 - p) (the chance any of
              its versions beats the best), and each card's version by weight p, both never below floor (0.05), so
              nothing is abandoned. A game's versions are still drawn before it is played, never from how it goes,
              so every version's numbers stay fair estimates; only the number of games each gets changes.

anneal.json in the run folder lists each batch's choices; annealreport.py prints them with every version's numbers.
"""
from __future__ import annotations

import json
import math
import os
import random
from collections import defaultdict

from . import cardtext
from .sampler import options_of

MIN_N = 40            # buys (or keeps) a version needs before it can be judged (first sweep; --anneal can set it)
K = 1.0               # SEs a new version must beat the current best by (first sweep; --anneal can set it)
SPREAD = 50           # with weighted draws: an off-best version's weight is 1 / (its count + SPREAD)


def settings(anneal) -> tuple:
    """(warmup, batch, k, min_n, weighted draws, half-life or None) from meta's anneal list: [W, B] (first sweep),
    [W, B, K, MIN_N] (second) or [W, B, K, MIN_N, HALF] (third: old games' weights decay)."""
    w, b = int(anneal[0]), int(anneal[1])
    k = float(anneal[2]) if len(anneal) > 2 else K
    mn = int(anneal[3]) if len(anneal) > 3 else MIN_N
    half = float(anneal[4]) if len(anneal) > 4 and anneal[4] else None
    return w, b, k, mn, len(anneal) > 2, half


def versions(changes: dict, base: dict) -> dict:
    """{card: [versions]}: the card's own tuning in the config (or its default) first, then the listed ones."""
    dflt = cardtext.defaults()
    out = {}
    for c in sorted(changes):
        own = (base or {}).get(c, dflt.get(c, 'A'))
        out[c] = [own] + [t for t in options_of(changes[c]) if t != own]
    return out


def draw(seed: int, vers: dict, n: int, best: dict, base: dict | None = None, counts: dict | None = None,
         explore: dict | None = None, floor: float = 0.05) -> dict:
    """The tunings for game `seed`: every listed card at its current best, except n random cards, each at a random
    version other than its best (evenly, or with counts = {card: {version: n so far}} by weight 1 / (n + SPREAD)).
    base's choices are kept for cards outside the list. explore = {card: {version: p}} (the evidence rule): cards
    and versions drawn by weight instead (see the docstring), never below floor."""
    rng = random.Random(f'v7 anneal {seed}')
    names = sorted(vers)
    if explore is None:
        on = set(rng.sample(names, min(n, len(names))))
    else:
        cw = {}
        for c in names:
            ps = [explore.get(c, {}).get(t, 0.5) for t in vers[c] if t != best[c]]
            cw[c] = max(1 - math.prod(1 - p for p in ps), floor) if ps else 0.0
        on, pool = set(), [c for c in names if cw[c] > 0]
        while pool and len(on) < n:
            c = rng.choices(pool, [cw[x] for x in pool])[0]
            on.add(c)
            pool.remove(c)
    out = {c: t for c, t in (base or {}).items() if c not in vers}
    for c in names:
        others = [t for t in vers[c] if t != best[c]]
        if c in on and others:
            if explore is not None:
                ex = explore.get(c, {})
                out[c] = rng.choices(others, [max(ex.get(t, 0.5), floor) for t in others])[0]
            elif counts is None:
                out[c] = rng.choice(others)
            else:
                cc = counts.get(c, {})
                out[c] = rng.choices(others, [1 / (cc.get(t, 0) + SPREAD) for t in others])[0]
        else:
            out[c] = best[c]
    return out


def tally(games, vers: dict, starters: set, weights=None):
    """({(card, version): [win shares]}, business par, starter par) over the given games. A listed card with no
    tuning in a game's record (an earlier run that didn't sweep it) counts as its default, vers[card][0].
    weights = one weight per game (decayed stats): each share is then a (share, weight) pair and the pars are
    weighted means."""
    shares = defaultdict(list)
    biz, sta = [], []
    for i, g in enumerate(games):
        tun = g.get('tunings') or {}
        win = {p: 1 / len(g['winners']) for p in g['winners']}
        wt = None if weights is None else weights[i]
        for b in g.get('buys', []):
            w = win.get(b[0], 0.0)
            x = w if wt is None else (w, wt)
            biz.append(x)
            if b[1] in vers:
                key = (b[1], tun.get(b[1]) or vers[b[1]][0])
                if key not in g.get('_skip', ()):
                    shares[key].append(x)
        for p, kept, *_ in g.get('starter_picks', []):
            w = win.get(p, 0.0)
            x = w if wt is None else (w, wt)
            for c in kept:
                sta.append(x)
                if c in vers:
                    key = (c, tun.get(c) or vers[c][0])
                    if key not in g.get('_skip', ()):
                        shares[key].append(x)

    def mean(xs):
        if not xs:
            return 0.25
        if weights is None:
            return sum(xs) / len(xs)
        tw = sum(w for _, w in xs)
        return sum(x * w for x, w in xs) / tw if tw > 0 else 0.25
    return shares, mean(biz), mean(sta)


def stat(xs):
    """(mean, standard error, n). xs = shares, or (share, weight) pairs: then a weighted mean, and n is the
    effective number, (sum of weights)^2 / sum of squared weights."""
    if xs and isinstance(xs[0], tuple):
        return wstat(xs)
    n = len(xs)
    if n == 0:
        return float('nan'), float('nan'), 0
    m = sum(xs) / n
    var = sum((x - m) ** 2 for x in xs) / (n - 1) if n > 1 else 0.25
    return m, math.sqrt(var / n), n


def wstat(pairs):
    """stat() of (share, weight) pairs: (weighted mean, SE from the effective n, effective n)."""
    tw = sum(w for _, w in pairs)
    t2 = sum(w * w for _, w in pairs)
    if not pairs or tw <= 0:
        return float('nan'), float('nan'), 0
    m = sum(x * w for x, w in pairs) / tw
    ne = tw * tw / t2
    var = sum(w * (x - m) ** 2 for x, w in pairs) / tw * ne / (ne - 1) if ne > 1.000001 else 0.25
    return m, math.sqrt(var / ne), ne


def _rounded(msn, raw=None):
    m, se, n = msn
    out = [None if n == 0 else round(m, 4), None if n == 0 else round(se, 4), n if raw is None else round(n, 1)]
    return out if raw is None else out + [raw]


def ages_weights(n_prior: int, first_seed: int, start: int, half: float, before_seeds) -> list:
    """Weights of the prior games (positions 0..n_prior-1) then this run's games before `start` (seed s sits at
    n_prior + s - first_seed), for the choice made before game `start`: 0.5 ** (games played after it / half)."""
    now = n_prior + start - first_seed
    pos = list(range(n_prior)) + [n_prior + s - first_seed for s in before_seeds]
    return [0.5 ** ((now - 1 - p) / half) for p in pos]


SCORE_DEFAULTS = {'close': 0.5, 'style': 0.5, 'noise': 1.0, 'gain_t': 2.0, 'cut': 0.4,
                  'rule': 1.0, 'explore': 0.0, 'floor': 0.05, 'from': 0.0,
                  'new_n': 0.0, 'new_w': 0.5, 'new_from': 0.0}
NEW_KEYS = ('new_n', 'new_w')          # the newcomer weight's settings: they start at 'new_from', not 'from'
EXPLORE_DRAWS = 400


def score_settings(text) -> dict | None:
    """--anneal-score "close=0.5,..." (or meta's dict) -> settings with defaults filled; None/'' -> None."""
    if text is None or text == '':
        return None
    if isinstance(text, dict):
        return {**SCORE_DEFAULTS, **text}
    out = dict(SCORE_DEFAULTS)
    for part in str(text).split(','):
        if not part.strip():
            continue
        k, _, v = part.partition('=')
        k = k.strip()
        if k not in SCORE_DEFAULTS:
            raise ValueError(f'--anneal-score: unknown setting {k} (known: {", ".join(SCORE_DEFAULTS)})')
        out[k] = float(v)
    return out


def space_names() -> set:
    return {r['concept'] for r in cardtext.load() if r['pool'] == 'Public spaces'}


def game_tally(games, vers: dict, starters: set, spaces: set, cut: float, weights=None) -> dict:
    """{(card, version): [(last/winner, weight), ...], ('G', card, version): [(heavy, win, weight), ...]} over the
    games where the version was in play: a business card bought by anyone, a starting card kept by anyone, a public
    space in every game. heavy = the player's share of points from Recall-type and End abilities is cut or more."""
    out = defaultdict(list)
    for i, g in enumerate(games):
        tun = g.get('tunings') or {}
        tot = [x['total'] for x in g['scores']]
        if not tot or max(tot) <= 0:
            continue
        close = min(tot) / max(tot)
        wt = 1.0 if weights is None else weights[i]
        win = {p: 1 / len(g['winners']) for p in g['winners']}
        pl = [(1.0 if (x.get('recall_pts', 0) + x.get('end', 0)) / max(1, x['total']) >= cut else 0.0,
               win.get(p, 0.0)) for p, x in enumerate(g['scores'])]
        inplay = set(c for c in vers if c in spaces)
        inplay |= {b[1] for b in g.get('buys', []) if b[1] in vers}
        inplay |= {c for _, kept, *_ in g.get('starter_picks', []) for c in kept if c in vers}
        for c in inplay:
            key = (c, tun.get(c) or vers[c][0])
            if key in g.get('_skip', ()):
                continue
            out[key].append((close, wt))
            out[('G',) + key].extend((h, w, wt) for h, w in pl)
    return out


def close_stat(xs):
    """(mean last/winner, SE, effective n) of [(value, weight)]."""
    return wstat(xs) if xs else (float('nan'), float('nan'), 0)


def gap_stat(xs):
    """(strategy gap, SE) of [(heavy, win, weight)]: weighted win rate of heavy players minus the rest's."""
    def part(sel):
        ws = [(w, wt) for h, w, wt in xs if h == sel]
        tw = sum(wt for _, wt in ws)
        if tw <= 0:
            return None
        m = sum(w * wt for w, wt in ws) / tw
        ne = tw * tw / sum(wt * wt for _, wt in ws)
        return m, max(m * (1 - m), 0.01) / ne
    a, b = part(1.0), part(0.0)
    if a is None or b is None:
        return float('nan'), float('nan')
    return a[0] - b[0], math.sqrt(a[1] + b[1])


def _gate(d, se, gt):
    """d counted only past gt of its SEs, x (1 - (gt / t)^2) (the tune's gain_t gate)."""
    if not se or se != se or d != d:
        return 0.0
    t = d / se
    return d * max(0.0, 1 - (gt / t) ** 2) if t else 0.0


def choose_scored(prev: dict, shares, par_b: float, par_s: float, vers: dict, starters: set, spaces: set, gt_: dict,
                  score: dict, margin: float, min_n: int, rule: int = 1, spreads: dict | None = None,
                  dropped: set | None = None):
    """Each card's new best by the tune's score J (see the docstring); returns (best, {card: {version: info}}) with
    info = [balance, close gain, strategy gain, J] in win-rate points (None when not judged). rule 2: balance =
    sqrt(distance^2 + (noise x SE)^2) (the evidence rule). spreads (a dict) receives the three spreads. dropped =
    {(card, version)} cut from the sweep (--anneal-drop): never chosen; a best that is dropped gives way to the
    card's lowest-J version that isn't (or its first version that isn't, when none is judged yet)."""
    dropped = dropped or set()
    rows = {}
    for c, vs in vers.items():
        par = par_s if c in starters else par_b
        cur = prev[c]
        cc = close_stat(gt_.get((c, cur), []))
        cg = gap_stat(gt_.get(('G', c, cur), []))
        for t in vs:
            if c in spaces:
                n_ = close_stat(gt_.get((c, t), []))[2]
                bal = 0.0
            else:
                m, se, n_ = stat(shares.get((c, t), []))
                if not n_:
                    bal = None
                elif rule >= 2:
                    bal = math.hypot(m - par, score['noise'] * se)
                else:
                    bal = max(abs(m - par) - score['noise'] * se, 0.0)
            if n_ < min_n:
                rows[(c, t)] = None
                continue
            if t == cur:
                rows[(c, t)] = (bal, 0.0, 0.0)
                continue
            tc = close_stat(gt_.get((c, t), []))
            gain = _gate(tc[0] - cc[0], math.hypot(tc[1], cc[1]), score['gain_t']) if cc[2] else 0.0
            tg = gap_stat(gt_.get(('G', c, t), []))
            sg = 0.0
            if cg[0] == cg[0] and tg[0] == tg[0]:
                sg = _gate(abs(cg[0]) - abs(tg[0]), math.hypot(tg[1], cg[1]), score['gain_t'])
            rows[(c, t)] = (bal, gain, sg)
    judged = [r for r in rows.values() if r is not None]

    def rms(xs, floor):
        xs = [x for x in xs if x]
        return max(math.sqrt(sum(x * x for x in xs) / len(xs)), floor) if xs else floor
    bsp = rms([r[0] for r in judged if r[0] is not None], 0.005)
    csp = rms([r[1] for r in judged], 0.002)
    ssp = rms([r[2] for r in judged], 0.005)
    if spreads is not None:
        spreads.update(b=bsp, c=csp, s=ssp)
    best, info = {}, {}
    for c, vs in vers.items():
        cur = prev[c]
        js = {}
        for t in vs:
            r = rows[(c, t)]
            if r is None:
                continue
            js[t] = ((r[0] or 0.0) / bsp - score['close'] * r[1] / csp - score['style'] * r[2] / ssp)
        info[c] = {t: (None if rows[(c, t)] is None else
                       [None if rows[(c, t)][0] is None else round(100 * rows[(c, t)][0], 2),
                        round(100 * rows[(c, t)][1], 2), round(100 * rows[(c, t)][2], 2), round(js[t], 3)])
                   for t in vs}
        pick = cur
        js = {t: j for t, j in js.items() if (c, t) not in dropped}
        if (c, cur) in dropped:
            pick = (min(js, key=js.get) if js else
                    next((t for t in vs if (c, t) not in dropped), cur))
        elif js:
            t_best = min(js, key=js.get)
            j_cur = js.get(cur, float('inf'))
            if t_best != cur and js[t_best] < j_cur - margin:
                pick = t_best
        best[c] = pick
    return best, info


def explore_probs(key: str, best: dict, shares, par_b: float, par_s: float, vers: dict, starters: set, spaces: set,
                  gt_: dict, score: dict) -> dict:
    """{card: {version: p}} for every version off its card's best: the chance it truly beats the best on the score,
    with ungated terms, J = |win rate - par| / b - close x last/winner / c + style x |gap| / s, and each true value
    drawn from its estimate's normal (EXPLORE_DRAWS draws, seeded by key). b, c, s are the RMS over all versions of
    |win rate - par|, of the closeness difference from the card's best and of the |gap| difference from it, so each
    term weighs what it weighs in the choice. 0.5 when a version or its best has too few games to say."""
    ests = {}
    for c, vs in vers.items():
        par = par_s if c in starters else par_b
        sp = c in spaces
        for t in vs:
            m, se, n_ = (float('nan'), float('nan'), 0) if sp else stat(shares.get((c, t), []))
            cs = close_stat(gt_.get((c, t), []))
            g = gap_stat(gt_.get(('G', c, t), []))
            need = cs[2] if sp else n_
            if need < 5 or any(x != x for x in (cs[0], cs[1], g[0], g[1])) or (not sp and se != se):
                continue
            ests[(c, t)] = (None if sp else (m - par, se), (cs[0], cs[1]), g)

    def rms(xs, floor):
        return max(math.sqrt(sum(x * x for x in xs) / len(xs)), floor) if xs else floor
    sb = rms([e[0][0] for e in ests.values() if e[0] is not None], 0.005)
    pairs = [(ests[(c, t)], ests[(c, best[c])]) for c, vs in vers.items() for t in vs
             if t != best[c] and (c, t) in ests and (c, best[c]) in ests]
    sc = rms([a[1][0] - b[1][0] for a, b in pairs], 0.002)
    ss = rms([abs(b[2][0]) - abs(a[2][0]) for a, b in pairs], 0.005)
    out = {}
    for c, vs in vers.items():
        b = best[c]
        eb = ests.get((c, b))
        rng = random.Random(f'{key} {c}')
        out[c] = {}
        for t in vs:
            if t == b:
                continue
            et = ests.get((c, t))
            if et is None or eb is None:
                out[c][t] = 0.5
                continue
            wins = 0
            for _ in range(EXPLORE_DRAWS):
                j = []
                for e in (et, eb):
                    v = 0.0
                    if e[0] is not None:
                        v += abs(rng.gauss(*e[0])) / sb
                    v -= score['close'] * rng.gauss(*e[1]) / sc
                    v += score['style'] * abs(rng.gauss(*e[2])) / ss
                    j.append(v)
                wins += j[0] < j[1]
            out[c][t] = round(wins / EXPLORE_DRAWS, 3)
    return out


def choose(prev: dict, shares, par_b: float, par_s: float, vers: dict, starters: set, k: float = K,
           min_n: int = MIN_N) -> dict:
    """Each card's new best: the version closest to its par, if it beats the current best by more than k of its own
    standard errors (and has min_n buys or keeps); otherwise the current best stays."""
    out = {}
    for c, vs in vers.items():
        par = par_s if c in starters else par_b
        cur = prev[c]
        mc, sc, nc = stat(shares.get((c, cur), []))
        cur_dev = abs(mc - par) if nc >= min_n else float('inf')
        best, best_dev = cur, cur_dev
        for t in vs:
            if t == cur:
                continue
            m, se, n_ = stat(shares.get((c, t), []))
            if n_ < min_n:
                continue
            dev = abs(m - par)
            if dev + k * se < cur_dev and dev < best_dev:
                best, best_dev = t, dev
        out[c] = best
    return out


def schedule(games_by_seed: dict, vers: dict, starters: set, first_seed: int, total: int, warmup: int, batch: int,
             k: float = K, min_n: int = MIN_N, prior=(), half: float | None = None, score: dict | None = None,
             spaces: set | None = None, added: dict | None = None, dropped: dict | None = None):
    """[(batch start, batch end, best, numbers)] for every batch, replayed from the games already played (a batch's
    choice uses only lower seeds, plus the prior games of earlier runs; numbers = the pars and each version's
    [win rate, SE, n] it was chosen from, or None in the warmup). Stops at the first batch whose earlier games aren't
    all done. half: the half-life in games of a game's weight (None: every game counts fully); prior must then be
    in play order (prior_games gives it so). added = {(card, version): first batch seed}: versions put in mid-run
    (--anneal-add), left out of every batch before that seed, so earlier batches replay exactly. dropped = {(card,
    version): first batch seed}: versions cut mid-run (--anneal-drop), never chosen or drawn from that seed on (their
    games still count). score's new_n > 0 (from new_from on): a version with under new_n recent games (effective n)
    is drawn off-best with weight at least new_w x (1 - n / new_n), the newcomer weight."""
    dropped = dropped or {}
    prior = list(prior)
    all_vers = vers
    best = {c: vs[0] for c, vs in vers.items()}
    out, start = [], first_seed
    end_all = first_seed + total
    while start < end_all:
        end = min(start + batch, end_all)
        vers = active(all_vers, added, start)
        best = {c: best.get(c, vs[0]) for c, vs in vers.items()}   # a card joining mid-run starts at its default
        nums = None
        if start - first_seed >= warmup:
            seeds = [s for s in range(first_seed, start) if s in games_by_seed]
            if len(seeds) < start - first_seed:
                break                                   # earlier games missing: they must be played first
            before = [games_by_seed[s] for s in seeds]
            wts = None if half is None else ages_weights(len(prior), first_seed, start, half, seeds)
            shares, pb, ps = tally(prior + before, vers, starters, wts)
            info = None
            if score:
                sp = spaces if spaces is not None else space_names()
                gt_ = game_tally(prior + before, vers, starters, sp, score['cut'], wts)
                late = start >= score.get('from', 0)
                dnow = {key for key, f in dropped.items() if f <= start}
                best, info = choose_scored(best, shares, pb, ps, vers, starters, sp, gt_, score, k, min_n,
                                           int(score.get('rule', 1)) if late else 1, dropped=dnow)
                expl = (explore_probs(f'explore {start}', best, shares, pb, ps, vers, starters, sp, gt_, score)
                        if late and score.get('explore') else None)
                if expl is not None and dnow:
                    expl = {c: {t: p for t, p in ps_.items() if (c, t) not in dnow} for c, ps_ in expl.items()}
            else:
                best = choose(best, shares, pb, ps, vers, starters, k, min_n)
            nums = {'par_business': round(pb, 4), 'par_starter': round(ps, 4),
                    'versions': {c: {t: _rounded(stat(shares.get((c, t), [])),
                                                 None if half is None else len(shares.get((c, t), [])))
                                     for t in vs} for c, vs in vers.items()}}
            if score:
                sp = spaces if spaces is not None else space_names()
                for c, vs in vers.items():
                    for t in vs:
                        cs = close_stat(gt_.get((c, t), []))
                        gs = gap_stat(gt_.get(('G', c, t), []))
                        if c in sp:                       # a space's count is its games on the table
                            nums['versions'][c][t] = [None, None, round(cs[2], 1), len(gt_.get((c, t), []))]
                        v = list(nums['versions'][c][t])
                        if len(v) == 3:                   # without decay: raw n = n
                            v.append(v[2])
                        nums['versions'][c][t] = v + [
                            None if not cs[2] else round(cs[0], 4), None if not cs[2] else round(cs[1], 4),
                            None if gs[0] != gs[0] else round(gs[0], 4), None if gs[1] != gs[1] else round(gs[1], 4)]
                nums['score'] = info
                if late and score.get('rule', 1) >= 2:
                    nums['rule'] = 2
                if expl is not None and score.get('new_n', 0) > 0 and start >= score.get('new_from', 0):
                    nn, nw = score['new_n'], score.get('new_w', 0.5)
                    for c, ps_ in expl.items():
                        for t in ps_:
                            n_ = nums['versions'][c][t][2] or 0
                            if n_ < nn:
                                ps_[t] = max(ps_[t], round(nw * (1 - n_ / nn), 3))
                    nums['newcomer'] = [nn, nw]
                if expl is not None:
                    nums['explore'] = expl
        out.append((start, end, dict(best), nums))
        start = end
    return out


def active(vers: dict, added: dict | None, start: int) -> dict:
    """vers without the versions added mid-run at a later batch (added = {(card, version): from seed}). A card left
    with only its default (all its alternates added later) is left out until then, so earlier batches are unchanged."""
    if not added:
        return vers
    out = {c: [t for t in vs if added.get((c, t), -1) <= start] for c, vs in vers.items()}
    return {c: vs for c, vs in out.items() if len(vs) > 1}


def drawable(vers: dict, best: dict, dropped: dict | None, start: int) -> dict:
    """The versions a batch from seed `start` can draw: vers without the ones dropped by then (each card keeps its
    best, so a card with nothing left to draw still plays its best)."""
    if not dropped:
        return vers
    return {c: [t for t in vs if t == best.get(c) or dropped.get((c, t), start + 1) > start]
            for c, vs in vers.items()}


def added_map(meta_added) -> dict:
    """meta.json's anneal_added, [[from seed, "Card=V|W, ..."], ...] -> {(card, version): from seed}."""
    from .cardtext import parse_tunings
    out = {}
    for frm, text in meta_added or []:
        for c, t in parse_tunings(text).items():
            for v in options_of(t):
                out.setdefault((c, v), int(frm))
    return out


def starter_names() -> set:
    return {r['concept'] for r in cardtext.load() if r['pool'] == 'Starting cards'}


def write_log(out_dir: str, sched, vers: dict):
    rows = [{'from_seed': a, 'to_seed': b - 1, 'best': best,
             'changed': {c: t for c, t in best.items() if i == 0 or sched[i - 1][2].get(c, vers[c][0]) != t},
             'chosen_from': nums}
            for i, (a, b, best, nums) in enumerate(sched)]
    with open(os.path.join(out_dir, 'anneal.json'), 'w') as fh:
        json.dump({'versions': vers, 'batches': rows}, fh, indent=1)


def counts_of(nums) -> dict | None:
    """{card: {version: n}} from a batch's numbers (None in the warmup)."""
    if not nums:
        return None
    return {c: {t: x[2] for t, x in vs.items()} for c, vs in nums['versions'].items()}


def skip_sets(skip: str | None, n_dirs: int) -> list:
    """[set of (card, version)] per prior run from "Card=V|W, 2:Card=X, ...": an entry starting "N:" is for the Nth
    prior run only, the rest for all of them."""
    import re
    from .cardtext import parse_tunings
    out = [set() for _ in range(n_dirs)]
    for part in (skip or '').split(','):
        if not part.strip():
            continue
        m = re.match(r'\s*(\d+)\s*:(.*)$', part)
        idx = [int(m.group(1)) - 1] if m else range(n_dirs)
        body = m.group(2) if m else part
        for c, ts in parse_tunings(body).items():
            for i in idx:
                if not 0 <= i < n_dirs:
                    raise ValueError(f'--anneal-prior-skip: there is no prior run {i + 1}')
                out[i] |= {(c, t) for t in options_of(ts)}
    return out


def prior_games(dirs_seeds, skip: str | None = None) -> list:
    """The games of earlier runs: [[dir, seeds_below], ...] -> every game with seed < seeds_below in each, in play
    order (the runs as listed, each by seed). skip = "Card=V|W, N:Card=X, ...": versions whose text changed since
    (N: in the Nth run only); each game carries them as '_skip' for tally to leave out, and '_prior' = its run's
    number (1, 2, ...)."""
    from .overnight import load
    dirs_seeds = dirs_seeds or []
    gone = skip_sets(skip, len(dirs_seeds))
    out = []
    for i, (d, below) in enumerate(dirs_seeds):
        for g in sorted((g for g in load(os.path.join(d, 'games.jsonl')) if g['seed'] < below),
                        key=lambda g: g['seed']):
            g['_skip'] = gone[i]
            g['_prior'] = i + 1
            out.append(g)
    return out


def seeds_below(d: str) -> int:
    """The first seed missing from run d (its games below that are all done)."""
    from .overnight import load
    have = {g['seed'] for g in load(os.path.join(d, 'games.jsonl'))}
    s = 0
    while s in have:
        s += 1
    return s
