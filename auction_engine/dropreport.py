"""Leave-out sweep report (Dec 17): what each card's absence does to the game.

    python -m auction_engine.dropreport RUN_DIR [RUN_DIR ...]      (runs are pooled; all must be leave-out sweeps)

A leave-out sweep (`overnight --drop N --drop-base ...`) leaves N random business and starting cards out of every
game, and scales up the ★ of the rest of each left-out card's type so the type keeps its franchise value. Every
card's effect is fitted at once (least squares, one out/in column per card), so each number is "this card out
minus this card in", with the other cards out held fixed:

    avg      average score               winner   winner's score
    last/w   last place's score / winner's (higher = closer games)
    gap      winner minus last place      sd       spread of the four scores
    fr%      franchise share of all points (type sets, untyped starting cards)

Every game leaves out the same number of cards, so a card's effect can only be measured against the other
cards': each number is this card out compared with the average card out (the columns sum to zero). The table
is sorted by last/w: cards at the top make the game closer by being gone (they widen the gap while in),
cards at the bottom keep it close. ±: one standard error. A t of 2 or more is marked *; with 60 cards, expect
about 3 of them by chance. `halves r` compares the estimates from even- and odd-seed games (near 1: the effects
are real; near 0: mostly noise). Then, for the clearest cases, which other cards' owners gain or lose when a card
is gone (|t| >= 3).
"""
from __future__ import annotations

import json
import os
import statistics as st
import sys
from collections import defaultdict

from . import cardtext, sampler


def load(path):
    """games.jsonl, skipping a last line still being written (the report can run while the sweep plays)."""
    rows = []
    if os.path.exists(path):
        with open(path) as fh:
            for line in fh:
                if line.strip():
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
    return rows

MEASURES = (('avg', 2), ('winner', 2), ('last_share', 4), ('gap', 2), ('score_sd', 2), ('franchise_share', 4))


def _game(r) -> dict:
    tot = [x['total'] for x in r['scores']]
    win, last = max(tot), min(tot)
    allpts = sum(tot)
    fr = sum(x['franchise'] + x.get('starter', 0) for x in r['scores'])
    return {'avg': st.mean(tot), 'winner': win, 'last_share': last / win if win else 0.0, 'gap': win - last,
            'score_sd': st.pstdev(tot), 'franchise_share': fr / allpts if allpts else 0.0}


def fit(rows: list, cards: list) -> dict:
    """{card: {measure: (effect, se)}} for leaving each card out, all fitted at once."""
    X = [[1.0] + [1.0 if (r.get('tunings') or {}).get(c) == cardtext.OUT else 0.0 for c in cards] for r in rows]
    gm = [_game(r) for r in rows]
    out = defaultdict(dict)
    for k, _ in MEASURES:
        b, se = sampler._ols(X, [g[k] for g in gm])
        if b is None:
            continue
        # every game leaves out the same number of cards, so the out/in columns add up to a constant and only the
        # differences between cards are measured: report each card against the average card (Dec 18)
        mean = sum(float(b[i + 1]) for i in range(len(cards))) / len(cards)
        for i, c in enumerate(cards):
            out[c][k] = (float(b[i + 1]) - mean, float(se[i + 1]))
    return out


def _corr(a, b):
    if len(a) < 3 or not st.pstdev(a) or not st.pstdev(b):
        return None
    ma, mb = st.mean(a), st.mean(b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / len(a) / st.pstdev(a) / st.pstdev(b)


def main(argv=None):
    dirs = (argv if argv is not None else sys.argv[1:])
    if not dirs:
        raise SystemExit(__doc__)
    rows, weights = [], ''
    for d in dirs:
        meta = json.load(open(os.path.join(d, 'meta.json'), encoding='utf-8'))
        if meta.get('sample') != 'drops':
            raise SystemExit(f'{d} is not a leave-out sweep')
        weights = weights or meta['config'].get('drop_weights', '')
        rows += [r for r in load(os.path.join(d, 'games.jsonl')) if r.get('tunings')]
    if not rows:
        raise SystemExit('no games yet')
    cards = sorted({c for r in rows for c, v in r['tunings'].items() if v == cardtext.OUT})
    defs = {d.name: d for grp in cardtext.card_set()[:2] for d in grp}
    w = cardtext.parse_drop_weights(weights)
    n_out = {c: sum(r['tunings'].get(c) == cardtext.OUT for r in rows) for c in cards}
    # how the card does when it is in: its owners' win rate (a tie counts as a share)
    own_games, own_wins = defaultdict(int), defaultdict(float)
    for r in rows:
        for nm, owners in sampler._owners(r).items():
            for p in owners:
                own_games[nm] += 1
                own_wins[nm] += 1 / len(r['winners']) if p in r['winners'] else 0.0
    eff = fit(rows, cards)
    halves = [fit([r for r in rows if r['seed'] % 2 == k], cards) for k in (0, 1)]
    a = [halves[0][c]['last_share'][0] for c in cards if 'last_share' in halves[0].get(c, {}) and 'last_share' in halves[1].get(c, {})]
    b = [halves[1][c]['last_share'][0] for c in cards if 'last_share' in halves[0].get(c, {}) and 'last_share' in halves[1].get(c, {})]
    base = [_game(r) for r in rows]
    print(f'{len(rows)} games, {", ".join(dirs)}; cards out per game: '
          f'{st.mean(sum(v == cardtext.OUT for v in r["tunings"].values()) for r in rows):.1f}')
    print('all games: ' + '  '.join(f'{k} {st.mean(g[k] for g in base):.{p}f}' for k, p in MEASURES))
    r = _corr(a, b)
    print(f'halves r (last/w effects, even vs odd seeds): {"-" if r is None else f"{r:.2f}"}\n')

    def f(c, k, p):
        if k not in eff[c]:
            return '-'
        e, s = eff[c][k]
        star = '*' if s and abs(e / s) >= 2 else ' '
        return f'{e:+.{p}f}±{s:.{p}f}{star}'
    print(f"{'card out':18} {'type':10} {'tier':>4} {'pts x':>5} {'out':>5} {'wr in':>6} "
          f"{'last/w':>16} {'gap':>12} {'avg':>12} {'winner':>12} {'sd':>12} {'fr%':>14}")
    for c in sorted(cards, key=lambda c: -eff[c].get('last_share', (0, 0))[0]):
        d = defs.get(c)
        typ = d.type if d else '?'
        tier = {-2: 'S', 1: '1', 2: '2', 3: '3'}.get(d.tier, '?') if d else '?'
        sc = cardtext.drop_scales({c}, w).get(typ)
        wr = own_wins[c] / own_games[c] if own_games[c] else None
        print(f"{c[:18]:18} {typ[:10]:10} {tier:>4} {'' if sc is None else f'{sc:.2f}':>5} {n_out[c]:5d} "
              f"{'-' if wr is None else f'{wr:.1%}':>6} {f(c, 'last_share', 4):>16} {f(c, 'gap', 2):>12} "
              f"{f(c, 'avg', 2):>12} {f(c, 'winner', 2):>12} {f(c, 'score_sd', 2):>12} "
              f"{'-' if 'franchise_share' not in eff[c] else format(eff[c]['franchise_share'][0], '+.2%'):>14}")
    print("\nEffects are against the average card (each column sums to zero): + means the game has more of it when "
          "this card is out than when an average card is out.")
    print("pts x: the points multiplier the rest of the card's type gets when only this card is out. "
          "wr in: its owners' win rate when it is in.")
    _, spill = sampler.regress(rows)
    strong = [s for s in sorted(spill, key=lambda s: -abs(s['t'] or 0)) if s['t'] is not None and abs(s['t']) >= 3]
    if strong:
        print('\nWhen a card is out, other cards\' owners (score vs table), |t| >= 3:')
        for s in strong[:30]:
            print(f"  {s['change'].split('=')[0][:20]:20} out -> {s['card'][:20]:20} {s['effect']:+.2f} ±{s['se']:.2f}  (t {s['t']:+.1f})")


if __name__ == '__main__':
    main()
