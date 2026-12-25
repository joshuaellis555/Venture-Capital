"""Balance-and-closeness tune (Dec 20, tune.py): nudges, the slope and center arithmetic, and a short run in both
engines (identical games, and a stopped run resumes the same)."""
import json
import os
import shutil
import tempfile

import pytest

from auction_engine import tune as tn

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_settings():
    s = tn.settings('batch=200, close=0')
    assert s['batch'] == 200 and s['close'] == 0.0 and s['half'] == tn.DEFAULTS['half']
    assert tn.settings(s) == s
    with pytest.raises(ValueError):
        tn.settings('bach=200')


def test_draw_is_seeded_and_floored():
    info = {'Kiln': ('business', 'T1', 0, 1.0, 'rpts', 0), 'Studio': ('starting', 'Start', 0, 0.0, None, 0),
            'Civic Fund': ('space', 'Space', 0, 0.0, 'ptsW', -4)}
    centers = {'Kiln': (0, -1, 0), 'Studio': (0, 0, 0), 'Civic Fund': (0, 0, -4)}
    for seed in range(50):
        off, jit, money, mj = tn.draw(seed, info, centers, [0, 1, 0, 0], [0, 0, 0, 0], True)
        assert (off, jit, money, mj) == tn.draw(seed, info, centers, [0, 1, 0, 0], [0, 0, 0, 0], True)
        oc, op, ol = off.get('Kiln', (0, 0, 0))
        assert oc >= 0 and op >= -1 and ol >= 0         # cost $0 can't go lower; ★1 can't go below 0; ★1 Recall
        assert off.get('Civic Fund', (0, 0, -4))[:2] == [0, 0] or 'Civic Fund' not in off
        assert off['Civic Fund'][2] >= -4               # ★5 per White can't go below ★1
        assert off.get('Studio', (0, 0))[0] == 0 and off.get('Studio', (0, 0))[1] >= 0
        assert money[0] == 0 and money[1] in (0, 1, 2) and mj[0] == 0


def _g(seed, jp, share_win, ratio=0.7):
    """A compact game: player 0 bought Kiln with ★ nudge jp; player 0 wins alone, shares a 2-way tie, or loses."""
    winners = [0] if share_win == 1 else [0, 1] if share_win == 0.5 else [1]
    return (seed, winners, [(0, 'Kiln'), (2, 'Bakery')], [], ratio, {'Kiln': (0, jp, 0, jp)} if jp else {},
            (0, 0, 0, 0), (0, 0, 0, 0), 4)


def test_slope_and_move():
    """Kiln's buyer wins 25% / 50% / 75% with ★ nudge -1 / 0 / +1: 25 points per ★. Par is 25% (Bakery's buyer
    never wins), so its center moves one ★ down, onto par; a step that overshoots as far as it fixes would not."""
    info = {'Kiln': ('business', 'T1', 3, 3.0, None, 0)}
    share = lambda s: {0: (0.5, 0), 1: (0.5, 0.5), 2: (1, 0.5)}[s % 3][(s // 3) % 2]
    games = {s: _g(s, (s % 3) - 1, share(s)) for s in range(300)}
    cfg = tn.settings('batch=150,min_n=30,half=100000')
    sched = tn.schedule(games, info, 0, 450, cfg, [0, 0, 0, 0])
    nums = sched[1][6]
    assert nums['slopes']['T1']['pts'] == pytest.approx(0.25, abs=0.01)
    assert nums['cards']['Kiln']['wr'] == pytest.approx(0.5, abs=0.01) and nums['par']['business'] == pytest.approx(0.25, abs=0.001)
    assert list(sched[1][4]) == ['Kiln'] and sched[1][4]['Kiln'][:2] == [0, -1]
    assert sched[1][2]['Kiln'] == (0, -1, 0)
    assert sched[2][4] == {}                                    # cooling down
    assert len(sched) == 3                                      # the batch from 300 waits for its games


def test_closeness_effect_and_shrink():
    """last/winner rises 0.1 per ★ nudge of Kiln when bought: the effect is found, and noise-free it isn't shrunk."""
    info = {'Kiln': ('business', 'T1', 3, 3.0, None, 0)}
    games = {s: _g(s, (s % 3) - 1, 0.5, ratio=0.7 + 0.1 * ((s % 3) - 1) + 0.01 * (s % 7 - 3)) for s in range(600)}
    sched = tn.schedule(games, info, 0, 700, tn.settings('batch=600,min_n=30,half=100000'), [0, 0, 0, 0])
    row = sched[1][6]['cards']['Kiln']
    assert row['close_pts'] == pytest.approx(0.1, abs=0.005) and row['gain_pts'] == pytest.approx(0.1, abs=0.01)


def test_starter_adjust_takes_points_only():
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    try:
        adj = ct.parse_adjust('', 'Charter=pts+1 cost+2, Kiln=cost+1 pts-1')
        b, s, _, _ = ct.card_set({}, adjust=adj)
        b0, s0, _, _ = ct.card_set({})
        ch, ch0 = next(d for d in s if d.name == 'Charter'), next(d for d in s0 if d.name == 'Charter')
        k, k0 = next(d for d in b if d.name == 'Kiln'), next(d for d in b0 if d.name == 'Kiln')
        assert ch.points == ch0.points + 1 and ch.cost == ch0.cost
        assert k.cost == k0.cost + 1 and k.points == k0.points - 1
    finally:
        ct.DATA = saved
    from auction_engine.overnight import adjust_text
    assert adjust_text({'Kiln': [1, -1], 'Charter': [0, 1], 'Bakery': [0, 0]}) == 'Charter=pts+1, Kiln=cost+1 pts-1'


def test_tune_run_both_engines_and_resume():
    from auction_engine import cardtext as ct, overnight
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    tmp = tempfile.mkdtemp()
    try:
        common = ['--preset', 'v7', '--mode', 'mix', '--agents', 'mcts:10:2:own:ferg,greedy,random,greedy',
                  '--workers', '2', '--set', 'num_players=4', '--set', 'random_starters=0.25',
                  '--tune', 'batch=8,min_n=2,half=40', '--games', '24']
        py, rs, re_ = (os.path.join(tmp, x) for x in ('py', 'rs', 're'))
        overnight.main(common + ['--out', py])
        overnight.main(common + ['--engine', 'rust', '--out', rs])
        load = lambda d: {json.loads(l)['seed']: json.loads(l) for l in open(os.path.join(d, 'games.jsonl'))}
        a, b = load(py), load(rs)
        assert set(a) == set(b) == set(range(24))
        for s in a:
            assert a[s]['tune'] == b[s]['tune'] and a[s]['scores'] == b[s]['scores'] and a[s]['buys'] == b[s]['buys']
        log = json.load(open(os.path.join(rs, 'tune.json')))
        assert any(x['moves'] for x in log['batches'])
        assert json.load(open(os.path.join(py, 'tune.json')))['batches'] == log['batches']
        os.makedirs(re_)
        meta = json.load(open(os.path.join(rs, 'meta.json')))
        for k in ('noise', 'gain_t'):                  # a run started before these settings resumes with their defaults
            del meta['tune'][k]
        json.dump(meta, open(os.path.join(re_, 'meta.json'), 'w'))
        lines = open(os.path.join(rs, 'games.jsonl')).read().splitlines()
        open(os.path.join(re_, 'games.jsonl'), 'w').write(
            '\n'.join(l for l in lines if json.loads(l)['seed'] < 13 and json.loads(l)['seed'] != 5) + '\n')
        overnight.main(['--out', re_])
        c = load(re_)
        assert set(c) == set(range(24)) and all(c[s]['tune'] == b[s]['tune'] and c[s]['scores'] == b[s]['scores']
                                               for s in c)
        assert json.load(open(os.path.join(re_, 'tune.json')))['batches'] == log['batches']
        from auction_engine import tunereport
        tunereport.main([rs, '8'])
        assert os.path.exists(os.path.join(rs, 'tunecards.csv'))
    finally:
        ct.DATA = saved
        shutil.rmtree(tmp)


def test_strategy_balance_gap_and_card_effect():
    """Strategy balance (Dec 21): player 0 scores half its points outside franchising (heavy), the others 10%.
    Kiln's ★ nudge decides whether player 0 wins (+1), ties (0) or loses (-1): G and Kiln's effect on it are found,
    and a step that brings |G| toward 0 scores better on the style term."""
    info = {'Kiln': ('business', 'T1', 3, 3.0, None, 0), 'Bakery': ('business', 'T1', 3, 3.0, None, 0)}
    shares = (0.5, 0.1, 0.1, 0.1)
    games = {}
    for s in range(600):
        jp = (s % 3) - 1
        games[s] = _g(s, jp, {-1: 0, 0: 0.5, 1: 1}[jp]) + (shares,)
    cfg = tn.settings('batch=300,min_n=30,half=100000')
    sched = tn.schedule(games, info, 0, 900, cfg, [0, 0, 0, 0])
    nums = sched[1][6]
    sty = nums['style']
    # heavy wins 1/2 of games (1 + 0.5 + 0) / 3; the rest share 1/2 over 3 players
    assert sty['wr_heavy'] == pytest.approx(0.5, abs=0.01) and sty['wr_rest'] == pytest.approx(0.5 / 3, abs=0.01)
    assert sty['gap'] == pytest.approx(0.5 - 0.5 / 3, abs=0.01) and sty['heavy'] == pytest.approx(0.25)
    row = nums['cards']['Kiln']
    assert row['style_pts'] > 0.3 and row['sgain_pts'] > 0           # ★ up: the heavy player wins more
    assert nums['cards']['Bakery']['sgain_pts'] == 0.0                # Bakery's nudges are all 0 here
    rec = tn.compact({'seed': 1, 'winners': [0], 'scores': [{'total': 100, 'recall_pts': 30, 'end': 10},
                                                             {'total': 50, 'recall_pts': 5, 'end': 0}]})
    assert rec[9] == (0.4, 0.1)


def test_levers_found_and_applied():
    """Effect levers (Dec 21): cards whose conversions make ★ get 'rpts'; the five baseline public spaces get their
    own lever; the engines' adjust carries lever steps x UNIT; card_adjust text applies them (floors kept)."""
    from auction_engine import cardtext as ct
    from auction_engine.config import GameConfig
    from auction_engine.overnight import adjust_text
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    try:
        info = tn.card_info(GameConfig.preset('v7'))
        lev = {c: v[4] for c, v in info.items() if v[4]}
        assert lev['Gallery'] == 'rpts' and lev['Studio'] == 'rpts' and lev['Civic Fund'] == 'ptsW'
        assert lev['Wholesaler'] == 'sellW' and lev["Assayer's Yard"] == 'in$' and 'Fixer' not in lev
        assert sum(v[0] == 'space' for v in info.values()) == 5
        assert len(tn.card_info(GameConfig.preset('v7'), levers=False)) == 63
        adj = tn.engine_adjust({'Gallery': [0, 1, 2], 'Wholesaler': [0, 0, -1], 'Fixer': [1, 0, 0]}, info)
        assert adj == {'Gallery': [0, 1, 2, 0, 0, 0], 'Wholesaler': [0, 0, 0, 0, 0, -2], 'Fixer': [1, 0]}
        assert adjust_text(adj) == 'Fixer=cost+1, Gallery=pts+1 rpts+2, Wholesaler=sellW-2'
        b, s, sp, _ = ct.card_set({}, adjust=ct.parse_adjust('', adjust_text(adj) + ', Kiln=rpts-3, Civic Fund=ptsW+1'))
        by = {d.name: d for d in list(b) + list(s) + list(sp)}
        assert by['Gallery'].recall[0][2] == {'pts': 9} and by['Gallery'].points == 6
        assert by['Wholesaler'].action[0][1]['W'] == 18 and by['Civic Fund'].action[0][2]['W'] == 6
        assert by['Kiln'].recall[0][2] == {'W': 1, 'pts': 1}           # never below ★1
    finally:
        ct.DATA = saved


def test_space_lever_moves_for_strategy_balance():
    """A space has no balance term: Civic Fund's lever moves when its nudge clearly closes the strategy gap."""
    info = {'Kiln': ('business', 'T1', 3, 3.0, None, 0), 'Civic Fund': ('space', 'Space', 0, 0.0, 'ptsW', -4)}
    games = {}
    for s in range(900):
        jl = (s % 3) - 1                     # Civic Fund ★ per White -1 / 0 / +1: the heavy player 0 wins 1/3 more
        won = {-1: 0, 0: 0.5, 1: 1}[jl] if s % 2 else 0.5
        g = list(_g(s, 0, won))
        g[5] = {'Civic Fund': (0, 0, 0, 0, jl, jl)} if jl else {}
        games[s] = tuple(g) + ((0.5, 0.1, 0.1, 0.1),)
    sched = tn.schedule(games, info, 0, 1200, tn.settings('batch=900,min_n=30,half=100000'), [0, 0, 0, 0])
    nums = sched[1][6]
    assert nums['style']['gap'] > 0.2 and nums['cards']['Civic Fund']['style_lever'] > 0.1
    assert sched[1][4].get('Civic Fund', [None] * 3)[:3] == [0, 0, -1]          # ★ per White down: heavy wins less
    assert sched[1][2]['Civic Fund'] == (0, 0, -1)


def test_noise_gates():
    """Dec 21 noise gates: a card within its SE of par doesn't move for balance (noise = 1), and a closeness effect
    below gain_t SEs counts for nothing; noise = 0, gain_t = 1 (the first night's rule) moves both."""
    info = {c: ('business', 'T1', 3, 3.0, None, 0) for c in ('Near', 'Far', 'Weak')}
    row = lambda wr, se, **k: dict({'wr': wr, 'se': se, 'n': 300.0, 'rate': 0.3}, **k)
    nums = {'par': {'business': 0.25, 'starting': 0.25},
            'slopes': {'T1': {'pts': 0.015, 'cost': -0.01}, 'rpts': {'pts': 0.0, 'cost': 0.0}},
            'cards': {'Near': row(0.27, 0.03), 'Far': row(0.33, 0.02),
                      'Weak': row(0.24, 0.02, close_pts=0.01, close_pts_se=0.007)},
            'style': None, 'seat_slope': 0.0}
    centers = {c: (0, 0, 0) for c in info}
    old = tn.settings('noise=0,gain_t=1')
    _, _, moves, _ = tn.choose(nums, info, centers, [0] * 4, {}, old)
    assert sorted(moves) == ['Far', 'Near', 'Weak']
    _, _, moves, _ = tn.choose(nums, info, centers, [0] * 4, {}, tn.settings(''))
    assert sorted(moves) == ['Far'] and moves['Far'][:3] == [0, -1, 0]
