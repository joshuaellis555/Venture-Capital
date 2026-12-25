"""How close the finishes are (Dec 18, v7 Blocks): runs side by side on the measures of the v7 goal.

    python -m auction_engine.closereport RUN_DIR [RUN_DIR ...]

For each run: the score spread (winner, last, gap, last/winner, SD within a game), where the points come from
(franchise share; winner against last in franchise and in-game points), whether points-heavy players (40% or
more of their points outside franchising) win their share, how often the points-so-far leader after rounds 8,
15 and 18 goes on to win, the win rate of players by number of buys, and the Admin cards (the Agency cards in a
v6 run): how many each player franchises and how players who franchise two or more do. Ties for the win count
as a share. ± is one standard error.
"""
import json
import os
import statistics as st
import sys

ADMIN = {'Fixer', 'Middleman', 'Scout', 'Fence', 'Consultancy', 'Talent Admin', 'Talent Agency', 'Lobbying Firm',
         'Holding Company', 'Shadow Broker', 'Errand Office'}


def load(d):
    rows = []
    with open(os.path.join(d, 'games.jsonl'), encoding='utf-8') as fh:
        for line in fh:
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:            # a half-written last line while the run is going
                pass
    return rows


def label(d):
    try:
        cfg = json.load(open(os.path.join(d, 'meta.json'), encoding='utf-8'))['config']
        blk = cfg.get('franchise_blocks') or ''
        if blk and cfg.get('franchise_commit'):
            blk += ' committed'
        return f"{os.path.basename(os.path.normpath(d))} ({'blocks ' + blk if blk else 'sets'})"
    except (OSError, KeyError, ValueError):
        return os.path.basename(os.path.normpath(d))


def mean_se(xs):
    xs = list(xs)
    if not xs:
        return None
    m = st.mean(xs)
    return m, (st.stdev(xs) / len(xs) ** 0.5 if len(xs) > 1 else 0.0)


def summarize(rows):
    out = {}
    G = len(rows)
    win, last, gap, ratio, sd, fshare = [], [], [], [], [], []
    w_fr, l_fr, w_in, l_in = [], [], [], []
    heavy_players = heavy_wins = 0.0
    leader = {8: [], 15: [], 18: []}
    buys = {'0-3': [0, 0.0], '4-6': [0, 0.0], '7+': [0, 0.0]}
    adm_per, adm2 = [], [0, 0.0]
    players = 0
    for r in rows:
        sc = r['scores']
        n = len(sc)
        tot = [x['total'] for x in sc]
        share = {q: 1 / len(r['winners']) for q in r['winners']}
        hi, lo = max(tot), min(tot)
        win.append(hi)
        last.append(lo)
        gap.append(hi - lo)
        ratio.append(lo / hi if hi else 0.0)
        sd.append(st.pstdev(tot))
        fr = [x['franchise'] + x['starter'] for x in sc]
        fshare.append(sum(fr) / sum(tot) if sum(tot) else 0.0)
        wq = max(range(n), key=lambda q: tot[q])
        lq = min(range(n), key=lambda q: tot[q])
        w_fr.append(fr[wq])
        l_fr.append(fr[lq])
        w_in.append(tot[wq] - fr[wq])
        l_in.append(tot[lq] - fr[lq])
        nb = [0] * n
        for b in r['buys']:
            nb[b[0]] += 1
        adm = [0] * n
        for f in r['franchised']:
            if f[1] in ADMIN:
                adm[f[0]] += 1
        for q in range(n):
            players += 1
            w = share.get(q, 0.0)
            if tot[q] and (tot[q] - fr[q]) / tot[q] >= 0.4:
                heavy_players += 1
                heavy_wins += w
            k = '0-3' if nb[q] <= 3 else '4-6' if nb[q] <= 6 else '7+'
            buys[k][0] += 1
            buys[k][1] += w
            adm_per.append(adm[q])
            if adm[q] >= 2:
                adm2[0] += 1
                adm2[1] += w
        br = r.get('by_round') or []
        for R in leader:
            if len(br) >= R:
                pts = [sum(x) for x in br[R - 1]]
                top = max(pts)
                lead = [q for q in range(n) if pts[q] == top]
                leader[R].append(sum(share.get(q, 0.0) for q in lead) / len(lead))
    out['games'] = (G, None)
    out['avg score'] = mean_se(st.mean(x['total'] for x in r['scores']) for r in rows)
    out['winner'] = mean_se(win)
    out['last'] = mean_se(last)
    out['gap (winner - last)'] = mean_se(gap)
    out['last / winner'] = mean_se(ratio)
    out['score SD in a game'] = mean_se(sd)
    out['franchise share of points'] = mean_se(fshare)
    out['winner franchise pts'] = mean_se(w_fr)
    out['last franchise pts'] = mean_se(l_fr)
    out['winner in-game pts'] = mean_se(w_in)
    out['last in-game pts'] = mean_se(l_in)
    out['40%+ outside franchising: share of players'] = (heavy_players / players, None) if players else None
    out['40%+ outside franchising: share of wins'] = (heavy_wins / G, None) if G else None
    for R, xs in leader.items():
        out[f'leader after R{R} wins'] = mean_se(xs)
    for k, (cnt, w) in buys.items():
        out[f'{k} buys: share of players'] = (cnt / players, None) if players else None
        out[f'{k} buys: win rate'] = (w / cnt, None) if cnt else None
    out['Admins franchised per player'] = mean_se(adm_per)
    out['2+ Admins: share of players'] = (adm2[0] / players, None) if players else None
    out['2+ Admins: win rate'] = (adm2[1] / adm2[0], None) if adm2[0] else None
    return out


PCT = ('share', 'last / winner', 'wins', 'win rate')


def fmt(k, v):
    if v is None:
        return '-'
    m, se = v
    if any(p in k for p in PCT):
        return f'{m:.1%}' + (f' ±{se:.1%}' if se is not None else '')
    if k == 'games':
        return str(m)
    return f'{m:.2f}' + (f' ±{se:.2f}' if se is not None else '')


def main(argv):
    dirs = [d for d in argv if os.path.exists(os.path.join(d, 'games.jsonl'))]
    for d in argv:
        if d not in dirs:
            print(f'(no games in {d})')
    if not dirs:
        return
    sums = [summarize(load(d)) for d in dirs]
    labels = [label(d) for d in dirs]
    w = max(len(k) for k in sums[0])
    cw = max(22, max(len(x) for x in labels) + 2)
    print(' ' * w + ''.join(f'{x:>{cw}}' for x in labels))
    for k in sums[0]:
        print(f'{k:<{w}}' + ''.join(f'{fmt(k, s.get(k)):>{cw}}' for s in sums))
    print('\nAdmins in a v6 run are its Agency cards (and Errand Office). 40%+ outside franchising: players with 40% or '
          'more of their points from anything but franchising (Actions, spaces, Recall, End); they win their fair share '
          'when their share of wins matches their share of players. (The sweeps\' strategy gap uses a narrower test: '
          '40% or more from Recall and End abilities only.)')


if __name__ == '__main__':
    main(sys.argv[1:])
