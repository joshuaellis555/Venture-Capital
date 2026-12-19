"""Annealing change sweep (Dec 19, anneal.py): draws, the switching rule, the batch schedule and a resumed run."""
import json
import os
import shutil
import tempfile

import pytest

from auction_engine import anneal as an

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERS = {'Kiln': ['E', 'G', 'H'], 'Museum': ['G', 'I'], 'Studio': ['A', 'B'], 'Salon': ['D', 'E']}


def test_draw_plays_best_except_n_cards_off_best():
    best = {'Kiln': 'G', 'Museum': 'G', 'Studio': 'A', 'Salon': 'E'}
    for seed in range(200):
        t = an.draw(seed, VERS, 2, best, {'Bakery': 'B', 'Kiln': 'E'})
        assert t['Bakery'] == 'B'                       # cards outside the list keep the config's version
        off = [c for c in VERS if t[c] != best[c]]
        assert len(off) == 2 and all(t[c] in VERS[c] for c in VERS)
        assert t == an.draw(seed, VERS, 2, best, {'Bakery': 'B', 'Kiln': 'E'})


def _game(seed, tun, buys, winners, picks=()):
    return {'seed': seed, 'tunings': tun, 'buys': [[p, c] for p, c in buys], 'winners': winners,
            'starter_picks': [[p, list(k), None] for p, k in picks]}


def test_choose_needs_data_and_a_margin():
    starters = {'Studio'}
    # Kiln E (default) wins every buy; G wins at par (half); H has too few buys to be judged
    games = []
    for i in range(200):
        v = 'E' if i < 100 else 'G'
        games.append(_game(i, {'Kiln': v}, [(0, 'Kiln'), (1, 'Bakery')], [0] if v == 'E' or i % 2 else [1]))
    games += [_game(300 + i, {'Kiln': 'H'}, [(0, 'Kiln')], [1]) for i in range(10)]
    shares, pb, ps = an.tally(games, VERS, starters)
    assert 0.3 < pb < 0.7
    new = an.choose({c: v[0] for c, v in VERS.items()}, shares, pb, ps, VERS, starters)
    assert new['Kiln'] == 'G' and new['Museum'] == 'G'
    # a version only a little closer than the current best (within its SE) doesn't take over
    shares = {('Kiln', 'E'): [1.0] * 30 + [0.0] * 30, ('Kiln', 'G'): [1.0] * 28 + [0.0] * 32}
    assert an.choose({'Kiln': 'E'}, shares, 0.45, 0.25, {'Kiln': VERS['Kiln']}, set())['Kiln'] == 'E'


def test_schedule_uses_only_earlier_games_and_stops_at_a_gap():
    games = {s: _game(s, {'Kiln': 'G' if s % 2 else 'E'}, [(0, 'Kiln'), (1, 'Bakery')], [0] if s % 2 == 0 else [s % 4 // 2])
             for s in range(300)}
    sched = an.schedule(games, VERS, set(), 0, 400, 100, 50)
    assert [(a, b) for a, b, _, _ in sched] == [(s, s + 50) for s in range(0, 350, 50)]    # 350 waits for 300-349
    assert all(n is None for a, _, _, n in sched if a < 100)
    assert sched[1][2]['Kiln'] == 'E' and sched[2][2]['Kiln'] == 'G'    # warmup kept the default, then G
    del games[120]
    short = an.schedule(games, VERS, set(), 0, 400, 100, 50)
    assert [a for a, *_ in short] == [0, 50, 100]                        # batch 150 waits for seed 120


def test_anneal_run_resumes_with_the_same_choices():
    """A small --anneal run with random bots in both engines' runner: stopping it part way and starting it again
    gives the same games, and anneal.json and the report are written."""
    from auction_engine import cardtext as ct, overnight
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    tmp = tempfile.mkdtemp()
    try:
        ch = 'Errand Office=C, Crucible=J|K, Consultancy=E|F|G|H, Trading Company=M|N|O'
        a, b = os.path.join(tmp, 'a'), os.path.join(tmp, 'b')
        args = ['--preset', 'v7', '--mode', 'mix', '--agents', 'random,random,random,random', '--workers', '2',
                '--set', 'num_players=4', '--set', 'random_starters=0.25', '--changes', ch, '--n', '2',
                '--anneal', '20,10', '--games', '60']
        overnight.main(args + ['--out', a])
        log = json.load(open(os.path.join(a, 'anneal.json')))
        assert len(log['batches']) == 6 and log['batches'][2]['chosen_from'] is not None
        lines = open(os.path.join(a, 'games.jsonl')).read().splitlines()
        os.makedirs(b)
        shutil.copy(os.path.join(a, 'meta.json'), b)
        keep = [l for l in lines if json.loads(l)['seed'] < 35 and json.loads(l)['seed'] != 12]
        open(os.path.join(b, 'games.jsonl'), 'w').write('\n'.join(keep) + '\n')
        overnight.main(['--out', b])
        ga = {json.loads(l)['seed']: json.loads(l) for l in lines}
        gb = {json.loads(l)['seed']: json.loads(l) for l in open(os.path.join(b, 'games.jsonl')).read().splitlines()}
        assert set(ga) == set(gb) == set(range(60))
        for s in ga:
            assert ga[s]['tunings'] == gb[s]['tunings'] and ga[s]['scores'] == gb[s]['scores'], s
        assert json.load(open(os.path.join(b, 'anneal.json'))) == log
        from auction_engine import annealreport
        annealreport.main([a, '20'])
        assert os.path.exists(os.path.join(a, 'annealtrack.csv'))
    finally:
        ct.DATA = saved
        shutil.rmtree(tmp)
