"""Annealing card sweep (Dec 19, Josh's idea): a change sweep whose defaults move toward balance as it runs.

    overnight ... --changes "Consultancy=E|F|G, ..." --n 4 --anneal 1000,220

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

MIN_N = 40            # buys (or keeps) a version needs before it can be judged


def versions(changes: dict, base: dict) -> dict:
    """{card: [versions]}: the card's own tuning in the config (or its default) first, then the listed ones."""
    dflt = cardtext.defaults()
    out = {}
    for c in sorted(changes):
        own = (base or {}).get(c, dflt.get(c, 'A'))
        out[c] = [own] + [t for t in options_of(changes[c]) if t != own]
    return out


def draw(seed: int, vers: dict, n: int, best: dict, base: dict | None = None) -> dict:
    """The tunings for game `seed`: every listed card at its current best, except n random cards, each at a random
    version other than its best. base's choices are kept for cards outside the list."""
    rng = random.Random(f'v7 anneal {seed}')
    names = sorted(vers)
    on = set(rng.sample(names, min(n, len(names))))
    out = {c: t for c, t in (base or {}).items() if c not in vers}
    for c in names:
        others = [t for t in vers[c] if t != best[c]]
        out[c] = rng.choice(others) if c in on and others else best[c]
    return out


def tally(games, vers: dict, starters: set):
    """({(card, version): [win shares]}, business par, starter par) over the given games."""
    shares = defaultdict(list)
    biz, sta = [], []
    for g in games:
        tun = g.get('tunings') or {}
        win = {p: 1 / len(g['winners']) for p in g['winners']}
        for b in g.get('buys', []):
            w = win.get(b[0], 0.0)
            biz.append(w)
            if b[1] in vers:
                shares[(b[1], tun.get(b[1]))].append(w)
        for p, kept, *_ in g.get('starter_picks', []):
            w = win.get(p, 0.0)
            for c in kept:
                sta.append(w)
                if c in vers:
                    shares[(c, tun.get(c))].append(w)
    mean = lambda xs: sum(xs) / len(xs) if xs else 0.25
    return shares, mean(biz), mean(sta)


def stat(xs):
    """(mean, standard error, n)."""
    n = len(xs)
    if n == 0:
        return float('nan'), float('nan'), 0
    m = sum(xs) / n
    var = sum((x - m) ** 2 for x in xs) / (n - 1) if n > 1 else 0.25
    return m, math.sqrt(var / n), n


def _rounded(msn):
    m, se, n = msn
    return [None if n == 0 else round(m, 4), None if n == 0 else round(se, 4), n]


def choose(prev: dict, shares, par_b: float, par_s: float, vers: dict, starters: set) -> dict:
    """Each card's new best: the version closest to its par, if it beats the current best by more than its own
    standard error (and has MIN_N buys or keeps); otherwise the current best stays."""
    out = {}
    for c, vs in vers.items():
        par = par_s if c in starters else par_b
        cur = prev[c]
        mc, sc, nc = stat(shares.get((c, cur), []))
        cur_dev = abs(mc - par) if nc >= MIN_N else float('inf')
        best, best_dev = cur, cur_dev
        for t in vs:
            if t == cur:
                continue
            m, se, k = stat(shares.get((c, t), []))
            if k < MIN_N:
                continue
            dev = abs(m - par)
            if dev + se < cur_dev and dev < best_dev:
                best, best_dev = t, dev
        out[c] = best
    return out


def schedule(games_by_seed: dict, vers: dict, starters: set, first_seed: int, total: int, warmup: int, batch: int):
    """[(batch start, batch end, best, numbers)] for every batch, replayed from the games already played (a batch's
    choice uses only lower seeds; numbers = the pars and each version's [win rate, SE, n] it was chosen from, or None
    in the warmup). Stops at the first batch whose earlier games aren't all done."""
    best = {c: vs[0] for c, vs in vers.items()}
    out, start = [], first_seed
    end_all = first_seed + total
    while start < end_all:
        end = min(start + batch, end_all)
        nums = None
        if start - first_seed >= warmup:
            before = [games_by_seed[s] for s in range(first_seed, start) if s in games_by_seed]
            if len(before) < start - first_seed:
                break                                   # earlier games missing: they must be played first
            shares, pb, ps = tally(before, vers, starters)
            best = choose(best, shares, pb, ps, vers, starters)
            nums = {'par_business': round(pb, 4), 'par_starter': round(ps, 4),
                    'versions': {c: {t: _rounded(stat(shares.get((c, t), []))) for t in vs} for c, vs in vers.items()}}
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
