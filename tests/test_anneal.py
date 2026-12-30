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
        overnight.main(['--out', b, '--games', '70'])       # Dec 29: a larger --games extends a resumed run
        assert json.load(open(os.path.join(b, 'meta.json')))['games'] == 70
        assert len(open(os.path.join(b, 'games.jsonl')).read().splitlines()) == 70
        from auction_engine import annealreport
        annealreport.main([a, '20'])
        assert os.path.exists(os.path.join(a, 'annealtrack.csv'))
    finally:
        ct.DATA = saved
        shutil.rmtree(tmp)


def test_looser_margin_and_min_n():
    """Second sweep: K = 0.25 lets a version take over that is clearly closer but within one SE; min_n is a setting."""
    shares = {('Kiln', 'E'): [1.0] * 40 + [0.0] * 60,          # 40%, par 25%: 15 points off
              ('Kiln', 'G'): [1.0] * 9 + [0.0] * 21}            # 30%, SE ~8.5: closer, but not by a whole SE
    one = {'Kiln': VERS['Kiln']}
    assert an.choose({'Kiln': 'E'}, shares, 0.25, 0.25, one, set())['Kiln'] == 'E'
    assert an.choose({'Kiln': 'E'}, shares, 0.25, 0.25, one, set(), k=0.25, min_n=30)['Kiln'] == 'G'
    assert an.choose({'Kiln': 'E'}, shares, 0.25, 0.25, one, set(), k=0.25, min_n=31)['Kiln'] == 'E'
    assert an.settings([1000, 220]) == (1000, 220, 1.0, 40, False, None)
    assert an.settings([0, 220, 0.25, 30]) == (0, 220, 0.25, 30, True, None)
    assert an.settings([0, 220, 0.25, 30, 1500.0]) == (0, 220, 0.25, 30, True, 1500.0)


def test_weighted_draw_favours_versions_with_less_data():
    best = {'Kiln': 'E', 'Museum': 'G', 'Studio': 'A', 'Salon': 'D'}
    counts = {'Kiln': {'E': 900, 'G': 500, 'H': 0}}
    picks = [an.draw(s, VERS, 4, best, None, counts)['Kiln'] for s in range(600)]
    assert picks.count('H') > 3 * picks.count('G') and 'E' not in picks
    assert an.draw(7, VERS, 2, best, None, counts) == an.draw(7, VERS, 2, best, None, counts)


def test_tally_counts_a_missing_tuning_as_the_default():
    g = _game(0, {}, [(0, 'Kiln'), (1, 'Bakery')], [0], picks=[(2, ['Studio', 'Charter'])])
    shares, pb, ps = an.tally([g], VERS, {'Studio'})
    assert shares[('Kiln', 'E')] == [1.0] and shares[('Studio', 'A')] == [0.0] and ('Kiln', None) not in shares


def test_anneal_prior_runs_count_in_the_choices():
    """A second sweep with --anneal-prior: the earlier run's games count from the first batch, a resumed run makes
    the same choices, and the report shows the prior phase."""
    from auction_engine import cardtext as ct, overnight
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    tmp = tempfile.mkdtemp()
    try:
        common = ['--preset', 'v7', '--mode', 'mix', '--agents', 'random,random,random,random', '--workers', '2',
                  '--set', 'num_players=4', '--set', 'random_starters=0.25']
        a, b, c = (os.path.join(tmp, x) for x in 'abc')
        overnight.main(common + ['--changes', 'Crucible=J|K, Trading Company=M|N', '--n', '1',
                                 '--anneal', '20,10', '--games', '40', '--out', a])
        args = common + ['--changes', 'Crucible=J, Trading Company=M|O, Homestead=C|E', '--n', '2',
                         '--anneal', '0,10,0.25,5', '--anneal-prior', a, '--anneal-prior-skip', 'Trading Company=M',
                         '--games', '30']
        overnight.main(args + ['--out', b])
        meta = json.load(open(os.path.join(b, 'meta.json')))
        assert meta['anneal'] == [0, 10, 0.25, 5] and meta['anneal_prior'] == [[a, 40]]
        assert meta['anneal_prior_skip'] == 'Trading Company=M'
        log = json.load(open(os.path.join(b, 'anneal.json')))
        first = log['batches'][0]['chosen_from']['versions']
        assert first['Homestead']['D'][2] > 0 and first['Homestead']['C'][2] == 0     # the default, from the prior
        assert first['Trading Company']['O'][2] == 0                                   # not in the prior run
        assert first['Trading Company']['M'][2] == 0                                   # skipped: changed since
        lines = open(os.path.join(b, 'games.jsonl')).read().splitlines()
        os.makedirs(c)
        shutil.copy(os.path.join(b, 'meta.json'), c)
        open(os.path.join(c, 'games.jsonl'), 'w').write(
            '\n'.join(l for l in lines if json.loads(l)['seed'] < 15) + '\n')
        overnight.main(['--out', c])
        gb = {json.loads(l)['seed']: json.loads(l) for l in lines}
        gc = {json.loads(l)['seed']: json.loads(l) for l in open(os.path.join(c, 'games.jsonl')).read().splitlines()}
        assert set(gb) == set(gc) == set(range(30))
        assert all(gb[s]['tunings'] == gc[s]['tunings'] for s in gb)
        assert json.load(open(os.path.join(c, 'anneal.json'))) == log
        from auction_engine import annealreport
        annealreport.main([b, '10'])
    finally:
        ct.DATA = saved
        shutil.rmtree(tmp)


def test_decay_weights_and_weighted_stats():
    w = an.ages_weights(2, 100, 103, 2.0, [100, 101, 102])
    assert w == pytest.approx([0.5 ** 2, 0.5 ** 1.5, 0.5, 0.5 ** 0.5, 1.0])     # newest game 1, two games back 1/2
    m, se, n = an.stat([(1.0, 1.0), (0.0, 1.0), (1.0, 1.0), (0.0, 1.0)])
    assert (m, n) == (0.5, 4) and se == pytest.approx(an.stat([1.0, 0.0, 1.0, 0.0])[1])
    m, se, n = an.stat([(1.0, 1.0), (0.0, 0.25)])
    assert m == pytest.approx(0.8) and n == pytest.approx(1.25 ** 2 / 1.0625)


def test_decay_lets_recent_games_outweigh_old_ones():
    """Kiln E won every buy long ago and sits at par lately; G was at par long ago and wins every buy lately.
    Pooled, E looks far off and G looks fine; with decay, E is right and stays."""
    starters = set()
    def g(seed, v, kiln_wins):
        return _game(seed, {'Kiln': v}, [(0, 'Kiln'), (1, 'Bakery'), (2, 'Bakery'), (3, 'Bakery')],
                     [0] if kiln_wins else [1 + seed % 3])
    old = [g(i, 'E' if i % 2 else 'G', i % 2 == 1) for i in range(400)]                      # E 100%, G 0%
    for x in old:
        x['_prior'] = 1
    new = {s: g(s, 'E' if s % 2 else 'G', (s // 2) % 4 == 0 if s % 2 else True) for s in range(200)}  # E 25%, G 100%
    one = {'Kiln': VERS['Kiln']}
    pooled = an.schedule(new, one, starters, 0, 210, 0, 200, 0.25, 30, old)
    decayed = an.schedule(new, one, starters, 0, 210, 0, 200, 0.25, 30, old, half=50)
    assert pooled[1][2]['Kiln'] == 'G' and decayed[1][2]['Kiln'] == 'E'
    x = decayed[1][3]['versions']['Kiln']['E']
    assert len(x) == 4 and x[3] == 300 and x[2] < 150                     # effective n well under the raw count


def test_prior_skip_can_name_one_run():
    sets = an.skip_sets('1:Trading Company=N|O, Clearing House=F', 2)
    assert sets[0] == {('Trading Company', 'N'), ('Trading Company', 'O'), ('Clearing House', 'F')}
    assert sets[1] == {('Clearing House', 'F')}
    with pytest.raises(ValueError):
        an.skip_sets('3:Kiln=G', 2)


def test_decayed_run_with_two_prior_runs_resumes_the_same():
    from auction_engine import cardtext as ct, overnight
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    tmp = tempfile.mkdtemp()
    try:
        common = ['--preset', 'v7', '--mode', 'mix', '--agents', 'random,random,random,random', '--workers', '2',
                  '--set', 'num_players=4', '--set', 'random_starters=0.25']
        a, b, c, e = (os.path.join(tmp, x) for x in 'abce')
        overnight.main(common + ['--changes', 'Crucible=J|K, Trading Company=M|N', '--n', '1',
                                 '--anneal', '0,10,0.25,5', '--games', '20', '--out', a])
        overnight.main(common + ['--changes', 'Crucible=J, Homestead=C|E', '--n', '1',
                                 '--anneal', '0,10,0.25,5', '--games', '20', '--out', b])
        args = common + ['--changes', 'Crucible=J|K, Trading Company=M|N, Homestead=C|E', '--n', '2',
                         '--anneal', '0,10,0.25,5,15', '--anneal-prior', f'{a},{b}',
                         '--anneal-prior-skip', '1:Trading Company=N', '--games', '30']
        overnight.main(args + ['--out', c])
        meta = json.load(open(os.path.join(c, 'meta.json')))
        assert meta['anneal'] == [0, 10, 0.25, 5, 15.0] and meta['anneal_prior'] == [[a, 20], [b, 20]]
        log = json.load(open(os.path.join(c, 'anneal.json')))
        first = log['batches'][0]['chosen_from']['versions']
        assert first['Trading Company']['N'][3] == 0 and len(first['Crucible']['J']) == 4
        assert first['Homestead']['D'][2] < first['Homestead']['D'][3]   # decayed: effective n below raw
        lines = open(os.path.join(c, 'games.jsonl')).read().splitlines()
        os.makedirs(e)
        shutil.copy(os.path.join(c, 'meta.json'), e)
        open(os.path.join(e, 'games.jsonl'), 'w').write(
            '\n'.join(l for l in lines if json.loads(l)['seed'] < 12) + '\n')
        overnight.main(['--out', e])
        gc = {json.loads(l)['seed']: json.loads(l) for l in lines}
        ge = {json.loads(l)['seed']: json.loads(l) for l in open(os.path.join(e, 'games.jsonl')).read().splitlines()}
        assert set(gc) == set(ge) == set(range(30))
        assert all(gc[s]['tunings'] == ge[s]['tunings'] and gc[s]['scores'] == ge[s]['scores'] for s in gc)
        assert json.load(open(os.path.join(e, 'anneal.json'))) == log
        with pytest.raises(SystemExit):
            overnight.main(args[:-4] + ['--anneal-prior-skip', '3:Trading Company=N', '--games', '30',
                                        '--out', os.path.join(tmp, 'x')])
        from auction_engine import annealreport
        annealreport.main([c, '10'])
    finally:
        ct.DATA = saved
        shutil.rmtree(tmp)


def test_scored_choice_uses_balance_closeness_and_gates():
    """--anneal-score (Dec 22): a business card moves to its version nearest par (less 1 SE); a public space moves
    to a version whose games finish clearly closer (past 2 SE), but not on a small, noisy difference."""
    import random as _r
    rng = _r.Random(5)
    vers = {'Card': ['A', 'B'], 'Space': ['A', 'B'], 'Quiet': ['A', 'B']}
    shares = {('Card', 'A'): [1.0] * 132 + [0.0] * 268,           # 33%: too strong
              ('Card', 'B'): [1.0] * 104 + [0.0] * 296}           # 26%: at par
    gt = {}
    for c, (ma, mb) in {'Space': (0.70, 0.72), 'Quiet': (0.70, 0.7015)}.items():
        gt[(c, 'A')] = [(ma + rng.gauss(0, 0.1), 1.0) for _ in range(1000)]
        gt[(c, 'B')] = [(mb + rng.gauss(0, 0.1), 1.0) for _ in range(1000)]
        for t in 'AB':
            gt[('G', c, t)] = [(float(i % 3 == 0), float(i % 4 == 0), 1.0) for i in range(4000)]
    score = an.score_settings('close=0.5,style=0.5')
    best, info = an.choose_scored({c: 'A' for c in vers}, shares, 0.26, 0.25, vers, set(), {'Space', 'Quiet'}, gt,
                                  score, 0.25, 60)
    assert best == {'Card': 'B', 'Space': 'B', 'Quiet': 'A'}
    assert info['Space']['B'][1] > 0 and info['Quiet']['B'][1] == 0       # gated: a 0.15-point gain counts for 0
    assert info['Card']['A'][0] > 4 and info['Card']['B'][0] == 0           # balance in win-rate points
    with pytest.raises(ValueError):
        an.score_settings('closeness=1')


def test_evidence_rule_counts_uncertainty_against_a_version():
    """rule=2 (Dec 22): balance = sqrt(distance^2 + SE^2), so a version with few games no longer wins on its SE alone
    (rule 1 gave it a perfect 0); a clearly closer, well-measured version still takes over."""
    vers = {'Card': ['A', 'B'], 'Other': ['A', 'B']}
    shares = {('Card', 'A'): [1.0] * 230 + [0.0] * 770,            # 23.0%, n 1000: 3 points under par
              ('Card', 'B'): [1.0] * 15 + [0.0] * 55,              # 21.4%, n 70: further off, SE ~5
              ('Other', 'A'): [1.0] * 330 + [0.0] * 670,           # 33%: too strong
              ('Other', 'B'): [1.0] * 255 + [0.0] * 745}           # 25.5%, n 1000: near par
    score = an.score_settings('close=0.5,style=0.5')
    prev = {c: 'A' for c in vers}
    b1, _ = an.choose_scored(prev, shares, 0.26, 0.25, vers, set(), set(), {}, score, 0.25, 60, rule=1)
    b2, info = an.choose_scored(prev, shares, 0.26, 0.25, vers, set(), set(), {}, score, 0.25, 60, rule=2)
    assert b1['Card'] == 'B' and b2['Card'] == 'A'
    assert b1['Other'] == b2['Other'] == 'B'
    assert info['Card']['B'][0] > info['Card']['A'][0]


def test_evidence_draws_follow_the_chance_of_beating_the_best():
    """explore=1: a version that plausibly beats its card's best gets far more off-best games than one that clearly
    doesn't, but never fewer than the floor; cards whose versions are all settled are rarely taken off their best."""
    import random as _r
    rng = _r.Random(3)
    vers = {'Open': ['A', 'B', 'C'], 'Settled': ['A', 'B']}
    shares = {('Open', 'A'): [1.0] * 240 + [0.0] * 560,           # 30%, n 800: 4 points over par
              ('Open', 'B'): [1.0] * 21 + [0.0] * 59,             # 26%, n 80: plausibly at par
              ('Open', 'C'): [1.0] * 40 + [0.0] * 40,             # 50%: clearly too strong
              ('Settled', 'A'): [1.0] * 208 + [0.0] * 592,        # 26%: at par
              ('Settled', 'B'): [1.0] * 10 + [0.0] * 190}         # 5%: clearly too weak
    gt = {}
    for c, vs in vers.items():
        for t in vs:
            gt[(c, t)] = [(0.71 + rng.gauss(0, 0.1), 1.0) for _ in range(len(shares[(c, t)]))]
            gt[('G', c, t)] = [(float(i % 3 == 0), float(rng.random() < 0.25), 1.0)
                               for i in range(4 * len(shares[(c, t)]))]
    score = an.score_settings('close=0.5,style=0.5,rule=2,explore=1')
    best = {'Open': 'A', 'Settled': 'A'}
    ex = an.explore_probs('k', best, shares, 0.26, 0.25, vers, set(), set(), gt, score)
    assert ex['Open']['B'] > 0.4 and ex['Open']['C'] < 0.1 and ex['Settled']['B'] < 0.05
    assert ex == an.explore_probs('k', best, shares, 0.26, 0.25, vers, set(), set(), gt, score)   # repeatable
    picks = [an.draw(s, vers, 1, best, explore=ex, floor=0.05) for s in range(2000)]
    off = {c: sum(p[c] != 'A' for p in picks) for c in vers}
    assert off['Open'] > 4 * off['Settled'] > 0
    ob = [p['Open'] for p in picks if p['Open'] != 'A']
    assert ob.count('B') > 5 * ob.count('C') > 0


def test_anneal_update_applies_from_the_next_batch_on_resume():
    """--anneal-update on a resume switches the evidence rules on from the first batch not yet started: the
    batches before it replay exactly as they were played, and passing it again changes nothing."""
    from auction_engine import cardtext as ct, overnight
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    tmp = tempfile.mkdtemp()
    try:
        ch = 'Errand Office=C, Crucible=J|K, Consultancy=E|F|G|H'
        a = os.path.join(tmp, 'a')
        args = ['--preset', 'v7', '--mode', 'mix', '--agents', 'random,random,random,random', '--workers', '2',
                '--set', 'num_players=4', '--changes', ch, '--n', '2', '--anneal', '0,10,0.25,3,500',
                '--anneal-score', 'close=0.5,style=0.5', '--games', '30', '--out', a]
        overnight.main(args)
        before = json.load(open(os.path.join(a, 'anneal.json')))['batches']
        lines = open(os.path.join(a, 'games.jsonl')).read().splitlines()
        meta = json.load(open(os.path.join(a, 'meta.json')))
        meta['games'] = 50
        json.dump(meta, open(os.path.join(a, 'meta.json'), 'w'))
        open(os.path.join(a, 'games.jsonl'), 'w').write('\n'.join(lines[:25]) + '\n')    # stopped mid-batch
        overnight.main(['--out', a, '--anneal-update', 'rule=2,explore=1'])
        m2 = json.load(open(os.path.join(a, 'meta.json')))
        assert m2['anneal_score']['rule'] == 2 and m2['anneal_score']['from'] == 30
        after = json.load(open(os.path.join(a, 'anneal.json')))['batches']
        assert [b['best'] for b in after[:3]] == [b['best'] for b in before[:3]]
        assert 'explore' not in (after[2]['chosen_from'] or {}) and 'explore' in after[3]['chosen_from']
        overnight.main(['--out', a, '--anneal-update', 'rule=2,explore=1'])
        assert json.load(open(os.path.join(a, 'meta.json')))['anneal_score']['from'] == 30
        from auction_engine import annealreport
        annealreport.main([a, '10'])
    finally:
        ct.DATA = saved
        shutil.rmtree(tmp)


def test_anneal_add_puts_new_versions_in_from_the_next_batch():
    """--anneal-add on a resume adds versions to a running sweep from the first batch not yet started: earlier
    batches replay exactly (the new version is left out of them), later ones can draw it, and passing it again
    changes nothing."""
    from auction_engine import cardtext as ct, overnight
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    tmp = tempfile.mkdtemp()
    try:
        a = os.path.join(tmp, 'a')
        args = ['--preset', 'v7', '--mode', 'mix', '--agents', 'random,random,random,random', '--workers', '2',
                '--set', 'num_players=4', '--changes', 'Crucible=K, Consultancy=E|F', '--n', '2',
                '--anneal', '0,10,0.25,3,500', '--anneal-score', 'close=0.5,style=0.5,rule=2,explore=1',
                '--games', '30', '--out', a]
        overnight.main(args)
        before = json.load(open(os.path.join(a, 'anneal.json')))['batches']
        meta = json.load(open(os.path.join(a, 'meta.json')))
        meta['games'] = 60
        json.dump(meta, open(os.path.join(a, 'meta.json'), 'w'))
        overnight.main(['--out', a, '--anneal-add', 'Crucible=L|K, Consultancy=G'])
        m2 = json.load(open(os.path.join(a, 'meta.json')))
        assert m2['anneal_added'] == [[30, 'Consultancy=G, Crucible=L']]
        assert 'Crucible=K|L' in m2['changes'] and 'Consultancy=E|F|G' in m2['changes']
        log = json.load(open(os.path.join(a, 'anneal.json')))
        after = log['batches']
        assert [b['best'] for b in after[:3]] == [b['best'] for b in before[:3]]
        assert 'L' not in after[2]['chosen_from']['versions']['Crucible']
        assert 'L' in after[3]['chosen_from']['versions']['Crucible']
        games = [json.loads(l) for l in open(os.path.join(a, 'games.jsonl')).read().splitlines()]
        assert all(g['tunings'].get('Crucible') != 'L' for g in games if g['seed'] < 30)
        assert any(g['tunings'].get('Crucible') == 'L' or g['tunings'].get('Consultancy') == 'G'
                   for g in games if g['seed'] >= 30)
        overnight.main(['--out', a, '--anneal-add', 'Crucible=L, Consultancy=G'])
        assert json.load(open(os.path.join(a, 'meta.json')))['anneal_added'] == m2['anneal_added']
        from auction_engine import annealreport
        annealreport.main([a, '10'])
    finally:
        ct.DATA = saved
        shutil.rmtree(tmp)


def test_anneal_add_on_a_new_sweep_joins_its_changes():
    """--anneal-add on a new sweep (the bat passes it every start) just adds the versions to --changes."""
    from auction_engine import cardtext as ct, overnight
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    tmp = tempfile.mkdtemp()
    try:
        a = os.path.join(tmp, 'a')
        overnight.main(['--preset', 'v7', '--mode', 'mix', '--agents', 'random,random,random,random', '--workers',
                        '1', '--set', 'num_players=4', '--changes', 'Crucible=K', '--n', '1', '--anneal', '0,5',
                        '--anneal-add', 'Crucible=L, Consultancy=E', '--games', '5', '--out', a])
        m = json.load(open(os.path.join(a, 'meta.json')))
        assert m['changes'] == 'Crucible=K|L, Consultancy=E' and not m.get('anneal_added')
    finally:
        ct.DATA = saved
        shutil.rmtree(tmp)


def test_anneal_add_can_bring_a_card_new_to_the_sweep():
    """--anneal-add with a card the sweep had no alternates for: the card joins the sweep from the next batch
    (its best starts at the default version), and earlier batches replay exactly."""
    from auction_engine import cardtext as ct, overnight
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    tmp = tempfile.mkdtemp()
    try:
        a = os.path.join(tmp, 'a')
        args = ['--preset', 'v7', '--mode', 'mix', '--agents', 'random,random,random,random', '--workers', '2',
                '--set', 'num_players=4', '--changes', 'Crucible=K, Consultancy=E|F', '--n', '2',
                '--anneal', '0,10,0.25,3,500', '--anneal-score', 'close=0.5,style=0.5,rule=2,explore=1',
                '--games', '30', '--out', a]
        overnight.main(args)
        before = json.load(open(os.path.join(a, 'anneal.json')))['batches']
        meta = json.load(open(os.path.join(a, 'meta.json')))
        meta['games'] = 60
        json.dump(meta, open(os.path.join(a, 'meta.json'), 'w'))
        overnight.main(['--out', a, '--anneal-add', 'Hand Mill=B, Fence=B'])
        m2 = json.load(open(os.path.join(a, 'meta.json')))
        assert m2['anneal_added'] == [[30, 'Fence=B, Hand Mill=B']]
        after = json.load(open(os.path.join(a, 'anneal.json')))['batches']
        assert [b['best'] for b in after[:3]] == [b['best'] for b in before[:3]]
        games = [json.loads(l) for l in open(os.path.join(a, 'games.jsonl')).read().splitlines()]
        assert len(games) == 60
        assert all(g['tunings'].get('Hand Mill') != 'B' and g['tunings'].get('Fence') != 'B'
                   for g in games if g['seed'] < 30)
        assert any(g['tunings'].get('Hand Mill') == 'B' or g['tunings'].get('Fence') == 'B'
                   for g in games if g['seed'] >= 30)
    finally:
        ct.DATA = saved
        shutil.rmtree(tmp)


def test_anneal_drop_and_newcomer_weight_from_the_next_batch():
    """--anneal-drop on a resume: the cut versions (a default too) are never drawn or chosen from the next batch, a
    cut best gives way; --anneal-update new_n=... starts at new_from and leaves 'from' alone; earlier batches replay."""
    from auction_engine import cardtext as ct, overnight
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    tmp = tempfile.mkdtemp()
    try:
        a = os.path.join(tmp, 'a')
        args = ['--preset', 'v7', '--mode', 'mix', '--agents', 'random,random,random,random', '--workers', '2',
                '--set', 'num_players=4', '--changes', 'Crucible=K, Consultancy=E|F', '--n', '2',
                '--anneal', '0,10,0.25,3,500', '--anneal-score', 'close=0.5,style=0.5,rule=2,explore=1',
                '--games', '30', '--out', a]
        overnight.main(args)
        before = json.load(open(os.path.join(a, 'anneal.json')))['batches']
        meta = json.load(open(os.path.join(a, 'meta.json')))
        meta['games'] = 60
        json.dump(meta, open(os.path.join(a, 'meta.json'), 'w'))
        overnight.main(['--out', a, '--anneal-drop', 'Crucible=D, Consultancy=E', '--anneal-update', 'new_n=50'])
        m2 = json.load(open(os.path.join(a, 'meta.json')))
        assert m2['anneal_dropped'] == [[30, 'Consultancy=E, Crucible=D']]
        assert m2['anneal_score']['from'] == 0 and m2['anneal_score']['new_from'] == 30
        overnight.main(['--out', a, '--anneal-drop', 'Crucible=D', '--anneal-update', 'new_n=50'])   # safe again
        assert json.load(open(os.path.join(a, 'meta.json')))['anneal_dropped'] == m2['anneal_dropped']
        after = json.load(open(os.path.join(a, 'anneal.json')))['batches']
        assert [b['best'] for b in after[:3]] == [b['best'] for b in before[:3]]
        assert all(b['best']['Crucible'] == 'K' and b['best']['Consultancy'] != 'E' for b in after[3:])
        assert all(b['chosen_from'].get('newcomer') == [50, 0.5] for b in after[3:])
        assert not any(b['chosen_from'].get('newcomer') for b in after[:3])
        games = [json.loads(l) for l in open(os.path.join(a, 'games.jsonl')).read().splitlines()]
        assert len(games) == 60
        late = [g for g in games if g['seed'] >= 30]
        assert all(g['tunings']['Crucible'] == 'K' and g['tunings']['Consultancy'] != 'E' for g in late)
        assert any(g['tunings']['Crucible'] == 'D' for g in games if g['seed'] < 30)
    finally:
        ct.DATA = saved
        shutil.rmtree(tmp)


def test_drawable_keeps_the_best_and_every_card():
    vers = {'A': ['x', 'y', 'z'], 'B': ['p', 'q']}
    dropped = {('A', 'y'): 10, ('B', 'p'): 10, ('B', 'q'): 20}
    assert an.drawable(vers, {'A': 'x', 'B': 'q'}, dropped, 5) == vers
    assert an.drawable(vers, {'A': 'x', 'B': 'q'}, dropped, 10) == {'A': ['x', 'z'], 'B': ['q']}
    assert an.drawable(vers, {'A': 'y', 'B': 'q'}, dropped, 20) == {'A': ['x', 'y', 'z'], 'B': ['q']}


def test_anneal_n_changes_the_count_from_the_next_batch():
    """--anneal-n on a resume (Dec 28): earlier batches replay with the old count, later ones draw the new one;
    passing it again changes nothing."""
    from auction_engine import cardtext as ct, overnight
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    tmp = tempfile.mkdtemp()
    try:
        a = os.path.join(tmp, 'a')
        overnight.main(['--preset', 'v7', '--mode', 'mix', '--agents', 'random,random,random,random', '--workers',
                        '2', '--set', 'num_players=4', '--changes', 'Crucible=K, Consultancy=E, Salon=F, Gallery=E',
                        '--n', '1', '--anneal', '0,10', '--games', '10', '--out', a])
        meta = json.load(open(os.path.join(a, 'meta.json')))
        meta['games'] = 20
        json.dump(meta, open(os.path.join(a, 'meta.json'), 'w'))
        overnight.main(['--out', a, '--anneal-n', '3'])
        overnight.main(['--out', a, '--anneal-n', '3'])
        m2 = json.load(open(os.path.join(a, 'meta.json')))
        assert m2['anneal_n'] == [[10, 3]] and m2['n'] == 1
        games = [json.loads(l) for l in open(os.path.join(a, 'games.jsonl')).read().splitlines()]
        base = {'Crucible': 'D', 'Consultancy': 'I', 'Salon': 'D', 'Gallery': 'G'}
        off = {g['seed']: sum(g['tunings'].get(c) != v for c, v in base.items()) for g in games}
        assert all(off[s] == 1 for s in range(10)) and all(off[s] == 3 for s in range(10, 20))
    finally:
        ct.DATA = saved
        shutil.rmtree(tmp)
