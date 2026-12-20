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


def draw(seed: int, vers: dict, n: int, best: dict, base: dict | None = None, counts: dict | None = None) -> dict:
    """The tunings for game `seed`: every listed card at its current best, except n random cards, each at a random
    version other than its best (evenly, or with counts = {card: {version: n so far}} by weight 1 / (n + SPREAD)).
    base's choices are kept for cards outside the list."""
    rng = random.Random(f'v7 anneal {seed}')
    names = sorted(vers)
    on = set(rng.sample(names, min(n, len(names))))
    out = {c: t for c, t in (base or {}).items() if c not in vers}
    for c in names:
        others = [t for t in vers[c] if t != best[c]]
        if c in on and others:
            if counts is None:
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
             k: float = K, min_n: int = MIN_N, prior=(), half: float | None = None):
    """[(batch start, batch end, best, numbers)] for every batch, replayed from the games already played (a batch's
    choice uses only lower seeds, plus the prior games of earlier runs; numbers = the pars and each version's
    [win rate, SE, n] it was chosen from, or None in the warmup). Stops at the first batch whose earlier games aren't
    all done. half: the half-life in games of a game's weight (None: every game counts fully); prior must then be
    in play order (prior_games gives it so)."""
    prior = list(prior)
    best = {c: vs[0] for c, vs in vers.items()}
    out, start = [], first_seed
    end_all = first_seed + total
    while start < end_all:
        end = min(start + batch, end_all)
        nums = None
        if start - first_seed >= warmup:
            seeds = [s for s in range(first_seed, start) if s in games_by_seed]
            if len(seeds) < start - first_seed:
                break                                   # earlier games missing: they must be played first
            before = [games_by_seed[s] for s in seeds]
            wts = None if half is None else ages_weights(len(prior), first_seed, start, half, seeds)
            shares, pb, ps = tally(prior + before, vers, starters, wts)
            best = choose(best, shares, pb, ps, vers, starters, k, min_n)
            nums = {'par_business': round(pb, 4), 'par_starter': round(ps, 4),
                    'versions': {c: {t: _rounded(stat(shares.get((c, t), [])),
                                                 None if half is None else len(shares.get((c, t), [])))
                                     for t in vs} for c, vs in vers.items()}}
        out.append((start, end, dict(best), nums))
        start = end
    return out


def starter_names() -> set:
    return {r['concept'] for r in cardtext.load() if r['pool'] == 'Starting cards'}


def write_log(out_dir: str, sched, vers: dict):
    rows = [{'from_seed': a, 'to_seed': b - 1, 'best': best,
             'changed': {c: t for c, t in best.items() if i == 0 or sched[i - 1][2][c] != t},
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
