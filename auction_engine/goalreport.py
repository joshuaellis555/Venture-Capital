"""Josh's Dec 28 goals for v7, measured on finished runs (python -m auction_engine.goalreport DIR [DIR ...]).

1. Strategy mix of the winners: of the games' winners, the share whose points are 40%+ from abilities (anything
   but incorporation: Actions, spaces, Recall, End). Josh's target: about 53% (Dec 28: down 5 from sweep 5's 57.7%).
2. Distance from the median: per game, the sum over players of |score - median| divided by the median (with 4
   players this is (winner - last) + (2nd - 3rd), over the median); lower = closer. Shown next to last / winner,
   with how many SEs apart a typical change would need to be for each (signal to noise).
3. Win rate by a player's peak track (every game records it).
4. Win rate by the number of rounds a player ends a turn at track 20+ (games from engine 28 on: the end-of-turn
   'held' record carries the track).
Each section by 1000-game phase too, so a running sweep shows its drift.
"""
import math
import os
import statistics as st
import sys

from .overnight import load

HEAVY_CUT = 0.4
WIN_TARGET = 0.53
HIGH_TRACK = 20
PEAK_BINS = ((0, 9, 'under 10'), (10, 14, '10-14'), (15, 19, '15-19'), (20, 24, '20-24'), (25, 999, '25+'))
HELD_BINS = ((0, 0, '0 rounds'), (1, 2, '1-2'), (3, 5, '3-5'), (6, 99, '6+'))


def _mean_se(xs):
    xs = list(xs)
    if not xs:
        return None, None
    m = st.mean(xs)
    return m, (st.stdev(xs) / math.sqrt(len(xs)) if len(xs) > 1 else None)


def median_spread(scores) -> float:
    tot = [x['total'] for x in scores]
    med = st.median(tot)
    return sum(abs(t - med) for t in tot) / med if med else 0.0


def game_numbers(r) -> dict:
    sc = r['scores']
    n = len(sc)
    tot = [x['total'] for x in sc]
    share = {q: 1 / len(r['winners']) for q in r['winners']}
    fr = [x['franchise'] + x.get('starter', 0) for x in sc]
    heavy = [bool(tot[q]) and (tot[q] - fr[q]) / tot[q] >= HEAVY_CUT for q in range(n)]
    hi, lo = max(tot), min(tot)
    held = r.get('held') or []
    rounds20 = None
    if held and len(held[0]) >= 7:
        rounds20 = [len({h[5] for h in held if h[0] == q and h[6] >= HIGH_TRACK}) for q in range(n)]
    return {'n': n, 'share': share, 'heavy': heavy,
            'heavy_win': sum(share.get(q, 0.0) for q in range(n) if heavy[q]),
            'spread': median_spread(sc), 'lw': lo / hi if hi else 0.0,
            'peak': [x.get('max_track') for x in sc], 'rounds20': rounds20}


def _bins(rows, value, bins):
    out = {lab: [0, 0.0] for _, _, lab in bins}
    for g in rows:
        vals = value(g)
        if vals is None:
            continue
        for q in range(g['n']):
            v = vals[q]
            if v is None:
                continue
            for lo, hi, lab in bins:
                if lo <= v <= hi:
                    out[lab][0] += 1
                    out[lab][1] += g['share'].get(q, 0.0)
    return out


def section(name, rows) -> list:
    G = len(rows)
    lines = [f'== {name}: {G} games']
    if not G:
        return lines
    hw = sum(g['heavy_win'] for g in rows) / G
    hp = sum(sum(g['heavy']) for g in rows) / sum(g['n'] for g in rows)
    se = math.sqrt(hw * (1 - hw) / G)
    lines.append(f'  1. winners 40%+ from abilities   {100 * hw:5.1f}% ±{100 * se:.1f}  (target {100 * WIN_TARGET:.0f}%; '
                 f'{100 * hp:.1f}% of players are ability-heavy)')
    hn = sum(sum(g['heavy']) for g in rows)
    rn = sum(g['n'] - sum(g['heavy']) for g in rows)
    if hn and rn:
        lines.append(f'     per-player win rate: ability-heavy {100 * hw * G / hn:.1f}%, incorporation-heavy '
                     f'{100 * (1 - hw) * G / rn:.1f}%')
    sp, sps = _mean_se(g['spread'] for g in rows)
    lw, lws = _mean_se(g['lw'] for g in rows)
    sd_sp = st.pstdev([g['spread'] for g in rows]) if G > 1 else 0
    sd_lw = st.pstdev([g['lw'] for g in rows]) if G > 1 else 0
    lines.append(f'  2. distance from the median     {sp:.3f} ±{(sps or 0):.3f}   (per-game SD {sd_sp:.3f}; '
                 f'last / winner {lw:.3f} ±{(lws or 0):.3f}, SD {sd_lw:.3f})')
    if G > 2 and sd_sp and sd_lw:
        xs, ys = [g['spread'] for g in rows], [g['lw'] for g in rows]
        mx, my = st.mean(xs), st.mean(ys)
        cov = sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / G
        lines.append(f'     correlation with last / winner {cov / (sd_sp * sd_lw):+.2f}; relative noise (SD / mean): '
                     f'median distance {sd_sp / sp:.2f}, gap (1 - last / winner) {sd_lw / (1 - lw):.2f}')
    pk = _bins(rows, lambda g: g['peak'] if g['peak'] and g['peak'][0] is not None else None, PEAK_BINS)
    tot_p = sum(c for c, _ in pk.values())
    if tot_p:
        lines.append('  3. win rate by peak track        '
                     + '   '.join(f'{lab}: {100 * w / c:.1f}% ({100 * c / tot_p:.0f}%)' for lab, (c, w) in pk.items()
                                  if c))
    hb = _bins(rows, lambda g: g['rounds20'], HELD_BINS)
    tot_h = sum(c for c, _ in hb.values())
    if tot_h:
        lines.append(f'  4. win rate by rounds at track {HIGH_TRACK}+  '
                     + '   '.join(f'{lab}: {100 * w / c:.1f}% ({100 * c / tot_h:.0f}%)' for lab, (c, w) in hb.items()
                                  if c))
    else:
        lines.append(f'  4. rounds at track {HIGH_TRACK}+: not recorded (games from engine 28 on carry it)')
    return lines


def report(path: str) -> list:
    rows = load(os.path.join(path, 'games.jsonl'))
    rows.sort(key=lambda r: r['seed'])
    gs = [game_numbers(r) for r in rows]
    out = section(os.path.basename(os.path.normpath(path)), gs)
    if len(gs) > 1000:
        seeds = [r['seed'] for r in rows]
        lo = min(seeds) // 1000 * 1000
        while lo <= max(seeds):
            part = [g for g, s in zip(gs, seeds) if lo <= s < lo + 1000]
            if part:
                out += ['  ' + x for x in section(f'games {lo}-{lo + 999}', part)]
            lo += 1000
    return out


def main(argv=None):
    for path in (argv if argv is not None else sys.argv[1:]):
        if os.path.exists(os.path.join(path, 'games.jsonl')):
            print('\n'.join(report(path)) + '\n')


if __name__ == '__main__':
    main()
