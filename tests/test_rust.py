"""The Rust engine against the Python engine (skipped when the Rust engine isn't built).

Build it first: cargo build --release in rust_engine/ (build_rust.bat on Windows)."""
import json
import os
import random
import subprocess
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'rust_engine', 'tests_py'))

from auction_engine.config import GameConfig
from auction_engine.engine import new_game, apply_action, legal_actions
from auction_engine.overnight import play_one, rust_games, rust_binary, rust_config, RUST_DIR

from auction_engine.overnight import rust_binary_candidates
pytestmark = pytest.mark.skipif(not any(os.path.exists(p) for p in rust_binary_candidates()),
                                reason='Rust engine not built')


def _text(a):
    out = []
    for x in a:
        out.extend(x if isinstance(x, tuple) else [x])
    return ' '.join(str(x) for x in out)


def _trace(cfg, seed):
    from auction_engine import export
    tmp = tempfile.mkdtemp()
    comp, path = os.path.join(tmp, 'c.json'), os.path.join(tmp, 'cfg.json')
    json.dump(export.compiled(), open(comp, 'w'))
    json.dump(rust_config(cfg), open(path, 'w'))
    out = subprocess.run([rust_binary(), 'trace', comp, path, str(seed)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip().split('\n')


@pytest.mark.parametrize('kw', [{}, {'num_players': 3, 'hold_limit': 12}, {'no_use_bought': True}, {'free_franchise': False},
                                {'place_track': 0}, {'place_track': 0, 'turn_start_track': 1},
                                {'place_track': 0, 'event_track': 1}])
def test_rules_match_python(kw):
    cfg = GameConfig.preset('v6', **kw)
    for seed in range(3):
        s = new_game(cfg, seed)
        rng = random.Random(seed)
        lines = []
        while not s.done:
            opts = legal_actions(s)
            a = rng.choice(opts)
            lines.append(','.join(_text(o) for o in opts) + '|' + _text(a))
            apply_action(s, a)
        rs = _trace(cfg, seed)
        assert lines == rs[:-1], f'seed {seed}'
        assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]


def test_records_match_python():
    cfg = GameConfig.preset('v6')
    names = ['mcts:20:2:own:fer'] * 2 + ['greedy', 'mcts:20:1']
    rs = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(2)], 2)}
    for seed in range(2):
        py = json.loads(json.dumps(play_one(seed, cfg, names)))
        r = json.loads(json.dumps(rs[seed]))
        for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
            py.pop(k, None), r.pop(k, None)
        assert py == r, f'seed {seed}'


def test_sampled_card_mixes_match_python():
    from auction_engine.overnight import _job, game_tunings
    cfg = GameConfig.preset('v6')
    names = ['mcts:15:2:own:fer'] * 2 + ['greedy'] * 2
    tun = game_tunings(cfg, [0, 1], 'cards')
    rs = {r['seed']: r for r in rust_games(cfg, [(s, names, tun[s]) for s in (0, 1)], 2)}
    for s in (0, 1):
        py = json.loads(json.dumps(_job((s, cfg, names, tun[s]))))
        r = json.loads(json.dumps(rs[s]))
        for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
            py.pop(k, None), r.pop(k, None)
        assert py == r, f'seed {s}'


def test_type_adjust_matches_python():
    """config.type_adjust (per-type cost and ★ changes) reaches Rust through the exported cards."""
    cfg = GameConfig.preset('v6', type_adjust='Agency pts+1, Gallery cost+1 pts-1, Bank cost+1 pts-1, Refinery pts-1')
    for seed in range(2):
        s = new_game(cfg, seed)
        rng = random.Random(seed)
        lines = []
        while not s.done:
            opts = legal_actions(s)
            a = rng.choice(opts)
            lines.append(','.join(_text(o) for o in opts) + '|' + _text(a))
            apply_action(s, a)
        from auction_engine import export
        tmp = tempfile.mkdtemp()
        comp, path = os.path.join(tmp, 'c.json'), os.path.join(tmp, 'cfg.json')
        json.dump(export.compiled(cfg.type_adjust), open(comp, 'w'))
        json.dump(rust_config(cfg), open(path, 'w'))
        out = subprocess.run([rust_binary(), 'trace', comp, path, str(seed)], capture_output=True, text=True)
        rs = out.stdout.strip().split('\n')
        assert lines == rs[:-1], f'seed {seed}'
        assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
    names = ['mcts:20:2:own:fer'] * 2 + ['greedy', 'mcts:20:1']
    rs = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(2)], 2)}
    for seed in range(2):
        py = json.loads(json.dumps(play_one(seed, cfg, names)))
        r = json.loads(json.dumps(rs[seed]))
        for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
            py.pop(k, None), r.pop(k, None)
        assert py == r, f'seed {seed}'


def test_claim_refill_matches_python():
    """v6 Talent Agency E / F: after refilling the market, the owner may put a token on the new card."""
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'tests', 'data', 'card_options_v6c2.json')
    try:
        claims = 0
        for tun in ('Talent Agency=E', 'Talent Agency=F'):
            cfg = GameConfig.preset('v6', card_tunings=tun)
            names = ['mcts:20:2:own:fer'] * 2 + ['greedy', 'mcts:20:1']
            seeds = range(3)
            rs = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in seeds], 2)}
            for seed in seeds:
                py = json.loads(json.dumps(play_one(seed, cfg, names)))
                r = json.loads(json.dumps(rs[seed]))
                for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
                    py.pop(k, None), r.pop(k, None)
                assert py == r, f'{tun} seed {seed}'
                claims += len(py['claims'])
        assert claims > 0            # the games reach the new claim
    finally:
        ct.DATA = saved


def test_card_adjust_matches_python():
    """config.card_adjust (per-card cost and ★ changes) reaches Rust through the exported cards."""
    cfg = GameConfig.preset('v6', card_adjust='General Store=pts+1, Exhibit Hall=pts+1, Agri Combine=pts+1')
    names = ['mcts:20:2:own:fer'] * 2 + ['greedy', 'mcts:20:1']
    rs = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(2)], 2)}
    for seed in range(2):
        py = json.loads(json.dumps(play_one(seed, cfg, names)))
        r = json.loads(json.dumps(rs[seed]))
        for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
            py.pop(k, None), r.pop(k, None)
        assert py == r, f'seed {seed}'


def test_rust_refuses_a_setting_it_does_not_know():
    """A config from newer Python code than the build (a setting the build doesn't know) is refused, not played
    without the new rule (Nov 29: v6f_freefran ran on a stale build and silently played the old rules)."""
    from auction_engine import export
    tmp = tempfile.mkdtemp()
    comp, path = os.path.join(tmp, 'c.json'), os.path.join(tmp, 'cfg.json')
    json.dump(export.compiled(), open(comp, 'w'))
    cfg = rust_config(GameConfig.preset('v6'))
    cfg['some_new_rule'] = True
    json.dump(cfg, open(path, 'w'))
    out = subprocess.run([rust_binary(), 'trace', comp, path, '0'], capture_output=True, text=True)
    assert out.returncode != 0 and 'some_new_rule' in out.stderr and 'build_rust.bat' in out.stderr


C6_TUNINGS = ('Curio Shop=C, Exhibit Hall=D, Sketch Studio=C, Studio=D, Ticker Office=D, Assay Office=B, '
              'Showroom=F, Farm Co-op=D, Estate Farm=E, Messenger=B, Smelter=E')
C6_ADJUST = 'Holding Company=pts-1'


def _c6_data():
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'tests', 'data', 'card_options_v6c6.json')
    return ct, saved


def test_cycle6_cards_match_python():
    """The Nov 30 test cards (Showroom F's new Static among them) play the same in both engines."""
    ct, saved = _c6_data()
    try:
        cfg = GameConfig.preset('v6dec5', card_tunings=C6_TUNINGS, card_adjust=C6_ADJUST)
        bonus = 0
        for seed in range(12):                          # seed 10 has a Showroom F bonus
            s = new_game(cfg, seed)
            rng = random.Random(seed)
            lines = []
            while not s.done:
                opts = legal_actions(s)
                a = rng.choice(opts)
                lines.append(','.join(_text(o) for o in opts) + '|' + _text(a))
                apply_action(s, a)
            bonus += sum(1 for e in s.events if e[0] == 'bonus')
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
        assert bonus > 0
        names = ['mcts:20:2:own:fer'] * 2 + ['greedy', 'mcts:20:1']
        rs = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(3)], 2)}
        for seed in range(3):
            py = json.loads(json.dumps(play_one(seed, cfg, names)))
            r = json.loads(json.dumps(rs[seed]))
            for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
                py.pop(k, None), r.pop(k, None)
            assert py == r, f'seed {seed}'
    finally:
        ct.DATA = saved


def _c8_data():
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'tests', 'data', 'card_options_v6c8.json')
    return ct, saved


@pytest.mark.parametrize('tunings', ['Messenger=C, Middleman=C, Farm Co-op=F', 'Farm Co-op=E, Middleman=C'])
def test_cycle8_cards_match_python(tunings):
    """The Dec 1 rules (choose one, return up to two from other cards, the owned-and-franchised count, a card
    that counts twice for its set) play the same in both engines."""
    ct, saved = _c8_data()
    try:
        cfg = GameConfig.preset('v6', card_tunings=tunings)
        seen = set()
        for seed in range(30):
            s = new_game(cfg, seed)
            rng = random.Random(seed)
            lines = []
            while not s.done:
                opts = legal_actions(s)
                a = rng.choice(opts)
                seen.add(a[0])
                if s.stack[-1]['k'] == 'rtn':
                    seen.add('rtn')
                lines.append(','.join(_text(o) for o in opts) + '|' + _text(a))
                apply_action(s, a)
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
        assert 'rtn' in seen and ('choose' in seen or 'Messenger=C' not in tunings)
        names = ['mcts:20:2:own:fer', 'greedy'] * 2
        rs = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(3)], 2)}
        for seed in range(3):
            py = json.loads(json.dumps(play_one(seed, cfg, names)))
            r = json.loads(json.dumps(rs[seed]))
            for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
                py.pop(k, None), r.pop(k, None)
            assert py == r, f'seed {seed}'
    finally:
        ct.DATA = saved


@pytest.mark.parametrize('players', [2, 4])
def test_lockout_bot_matches_python(players):
    """The lockout test bot (Dec 1) plays the same in both engines, and only Recalls when it must."""
    cfg = GameConfig.preset('v6', num_players=players)
    names = ['lock-mcts:20:2:own:ferg'] + ['mcts:20:2:own:ferg'] * (players - 1)
    rs = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(3)], 2)}
    for seed in range(3):
        py = json.loads(json.dumps(play_one(seed, cfg, names)))
        r = json.loads(json.dumps(rs[seed]))
        for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
            py.pop(k, None), r.pop(k, None)
        assert py == r, f'seed {seed}'
        assert 0 in py['mcts_seats']


@pytest.mark.parametrize('players', [2, 4])
@pytest.mark.parametrize('tuning,fee', [('B', 0), ('C', 2), ('D', 0)])
def test_antitrust_court_matches_python(players, tuning, fee):
    """Antitrust Court (Dec 1) plays the same in both engines: random playouts that use it, then bot games.
    B: the token is freed when another player places; C: it comes back at Recall; fee: config.court_fee."""
    ct, saved = _c8_data()
    try:
        cfg = GameConfig.preset('v6', card_tunings=f'Antitrust Court={tuning}', num_players=players, court_fee=fee)
        used = 0
        for seed in range(12):
            s = new_game(cfg, seed)
            rng = random.Random(seed)
            lines = []
            while not s.done:
                opts = legal_actions(s)
                a = rng.choice(opts)
                used += a[0] == 'cbuy'
                lines.append(','.join(_text(o) for o in opts) + '|' + _text(a))
                apply_action(s, a)
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
        assert used > 0
        names = ['mcts:20:2:own:ferg'] * players
        rs = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(3)], 2)}
        for seed in range(3):
            py = json.loads(json.dumps(play_one(seed, cfg, names)))
            r = json.loads(json.dumps(rs[seed]))
            for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
                py.pop(k, None), r.pop(k, None)
            assert py == r, f'seed {seed}'
    finally:
        ct.DATA = saved


def _c9_data():
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'tests', 'data', 'card_options_v6c9.json')
    return ct, saved


@pytest.mark.parametrize('tunings', ['Interest Office=D, Assay Office=D, Kiln=C, Glassworks=D, Refinery=D, '
                                     'Smelting Trust=E, Central Bank=D, Museum=F, Head Office=B, Fixer=D',
                                     'Assay Office=C, Smelter=D, Estate Farm=E, Glassworks=C, Smelting Trust=D'])
def test_cycle9_cards_match_python(tunings):
    """Cycle 9 (Dec 3): ★ with White, ★ per $5 held, ↑2 per franchise, and court D as the default play the
    same in both engines."""
    ct, saved = _c9_data()
    try:
        cfg = GameConfig.preset('v6', card_tunings=tunings)
        for seed in range(20):
            s = new_game(cfg, seed)
            rng = random.Random(seed)
            lines = []
            while not s.done:
                opts = legal_actions(s)
                a = rng.choice(opts)
                lines.append(','.join(_text(o) for o in opts) + '|' + _text(a))
                apply_action(s, a)
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
        names = ['mcts:20:2:own:ferg', 'greedy'] * 2
        rs = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(3)], 2)}
        for seed in range(3):
            py = json.loads(json.dumps(play_one(seed, cfg, names)))
            r = json.loads(json.dumps(rs[seed]))
            for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
                py.pop(k, None), r.pop(k, None)
            assert py == r, f'seed {seed}'
    finally:
        ct.DATA = saved


def _c10_data():
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'tests', 'data', 'card_options_v6c10.json')
    return ct, saved


@pytest.mark.parametrize('tunings', ['Showroom=G, Kiln=D, Smelting Trust=F, Grange=C, Agri Combine=D, Curio Shop=C, '
                                     'Fixer=E, Gristmill=B, Wholesaler=E',
                                     'Showroom=H, Kiln=E, Smelting Trust=G, Grange=D, Agri Combine=E, Estate Farm=H, '
                                     'Truck Garden=D, Cannery=F, Farm Co-op=G, Guild Hall=E'])
def test_cycle10_cards_match_python(tunings):
    """Cycle 10 (Dec 3): Showroom G and H (only after an ability that made ★2 or more) and the trims play the
    same in both engines."""
    ct, saved = _c10_data()
    try:
        cfg = GameConfig.preset('v6', card_tunings=tunings)
        for seed in range(20):
            s = new_game(cfg, seed)
            rng = random.Random(seed)
            lines = []
            while not s.done:
                opts = legal_actions(s)
                a = rng.choice(opts)
                lines.append(','.join(_text(o) for o in opts) + '|' + _text(a))
                apply_action(s, a)
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
        names = ['mcts:20:2:own:ferg', 'greedy'] * 2
        rs = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(4)], 2)}
        for seed in range(4):
            py = json.loads(json.dumps(play_one(seed, cfg, names)))
            r = json.loads(json.dumps(rs[seed]))
            for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
                py.pop(k, None), r.pop(k, None)
            assert py == r, f'seed {seed}'
    finally:
        ct.DATA = saved


@pytest.mark.parametrize('tunings', ['Kiln=F, Brewery=F, Smelter=G, Sketch Studio=D, Showroom=I, Floor Exchange=D, '
                                     'Smelting Trust=H, Mill Trust=D',
                                     'Kiln=B, Brewery=D, Textile Mill=C, Fixer=F, Ticker Office=G, Agri Combine=F, '
                                     'Bakery=B, Market Stall=D'])
def test_cycle11_cards_match_python(tunings):
    """Cycle 11 (Dec 4): capped conversions, ★ and cost rows on the rev 718 card file play the same in both engines."""
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'tests', 'data', 'card_options_v6c11.json')
    try:
        cfg = GameConfig.preset('v6', card_tunings=tunings)
        for seed in range(20):
            s = new_game(cfg, seed)
            rng = random.Random(seed)
            lines = []
            while not s.done:
                opts = legal_actions(s)
                a = rng.choice(opts)
                lines.append(','.join(_text(o) for o in opts) + '|' + _text(a))
                apply_action(s, a)
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
        names = ['mcts:20:2:own:ferg', 'greedy'] * 2
        rs = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(3)], 2)}
        for seed in range(3):
            py = json.loads(json.dumps(play_one(seed, cfg, names)))
            r = json.loads(json.dumps(rs[seed]))
            for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
                py.pop(k, None), r.pop(k, None)
            assert py == r, f'seed {seed}'
    finally:
        ct.DATA = saved


def _c13_data():
    from auction_engine import cardtext as ct
    return ct, os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v6c13.json')


def _random_game(cfg, seed):
    s = new_game(cfg, seed)
    rng = random.Random(seed)
    lines = []
    while not s.done:
        opts = legal_actions(s)
        a = rng.choice(opts)
        lines.append(','.join(_text(o) for o in opts) + '|' + _text(a))
        apply_action(s, a)
    return s, lines


@pytest.mark.parametrize('players', [2, 3, 4])
def test_start_on_two_is_the_same_game(players):
    """v12 (Dec 4): starting on track 2 with seeding giving Actions only plays exactly the old game
    (start on 0, each seeded card moves its owner up 1), in Python and in Rust."""
    new = GameConfig.preset('v6dec5', num_players=players)
    old = GameConfig.preset('v6dec5', num_players=players, start_track=0, seed_track=True)
    assert new.start_track == 2 and not new.seed_track
    for seed in range(6):
        a, la = _random_game(new, seed)
        b, lb = _random_game(old, seed)
        assert la == lb, f'seed {seed}'
        assert a.result['scores'] == b.result['scores']
    names = ['mcts:20:2:own:ferg', 'greedy', 'mcts:20:2:own:ferg', 'greedy'][:players]
    ra = {r['seed']: r for r in rust_games(new, [(seed, names) for seed in range(3)], 2)}
    rb = {r['seed']: r for r in rust_games(old, [(seed, names) for seed in range(3)], 2)}
    for seed in range(3):
        for r in (ra[seed], rb[seed]):
            for k in ('seconds', 'mcts_seconds', 'engine'):
                r.pop(k, None)
        assert ra[seed] == rb[seed], f'seed {seed}'


@pytest.mark.parametrize('players,kw', [
    (2, {'seat_track': '0/1'}), (2, {'seat_money': '0,4', 'seat_track': '0/2'}),
    (3, {'seat_track': '0/0/1', 'seat_money': '0/1/2'}), (3, {'seat_red': '0/0/1', 'seat_green': '1/0/0'}),
    (4, {'seat_money': '0/0/1/1'}),
    (2, {'seat_track': '2:0/1', 'seat_money': '2:0/2 3:0/1/2', 'seat_points': '2:0/3'}),
    (3, {'seat_points': '0/2/4', 'seat_money': '2:0/5'})])
def test_seat_bonuses_match_python(players, kw):
    """Per-seat starting track, $, Red and Green (v12) play the same in both engines, on the c13 cards."""
    ct, path = _c13_data()
    saved = ct.DATA
    ct.DATA = path
    try:
        cfg = GameConfig.preset('v6', num_players=players, **kw)
        s0 = new_game(cfg, 0)
        for p, pl in enumerate(s0.players):
            assert pl.money == 6 + cfg.seat_extra('seat_money', p)
        for seed in range(8):
            s, lines = _random_game(cfg, seed)
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
        names = ['mcts:20:2:own:ferg', 'greedy'] * 2
        names = names[:players]
        rs = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(2)], 2)}
        for seed in range(2):
            py = json.loads(json.dumps(play_one(seed, cfg, names)))
            r = json.loads(json.dumps(rs[seed]))
            for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
                py.pop(k, None), r.pop(k, None)
            assert py == r, f'seed {seed}'
    finally:
        ct.DATA = saved


def test_seat_track_starts_higher():
    cfg = GameConfig.preset('v6dec5', num_players=3, seat_track='0/1/2', seat_money='0/0/3')   # replaces the preset's
    s = new_game(cfg, 1)
    assert [p.track for p in s.players] == [2, 3, 4]
    assert [p.money for p in s.players] == [6, 6, 9]
    with pytest.raises(ValueError):
        new_game(GameConfig.preset('v6dec5', num_players=2, seat_track='0/1/1'), 0)


def test_seat_settings_by_player_count():
    """v13 (Dec 5): '3:0/1/2' applies only at 3 players; the v6 preset gives $6/$7/$8 at 3 players and nothing
    extra at 2 or 4; seat_points starts a seat with ★ that count in its final score."""
    from auction_engine.config import seat_list
    assert seat_list('3:0/1/2', 3) == [0, 1, 2] and seat_list('3:0/1/2', 2) == [0, 0]
    assert seat_list('2:0/2 3p:0/1/2', 2) == [0, 2] and seat_list('2:0/2;3:0/1/2', 3) == [0, 1, 2]
    assert seat_list('0,1', 3) == [0, 1, 0]
    for n, money, track, pts in ((2, [6, 8], [2, 3], [0, 2]), (3, [6, 7, 8], [2, 2, 2], [0, 0, 0]),
                                 (4, [6] * 4, [2] * 4, [0] * 4)):   # v6 final (Dec 5)
        ps = new_game(GameConfig.preset('v6dec5', num_players=n), 0).players
        assert ([p.money for p in ps], [p.track for p in ps], [p.pts for p in ps]) == (money, track, pts)
        ps = new_game(GameConfig.preset('v6', num_players=n), 0).players       # Dec 16: the same, 3 spaces up
        assert ([p.money for p in ps], [p.track for p in ps], [p.pts for p in ps]) == (money, [t + 3 for t in track], pts)
    cfg = GameConfig.preset('v6', num_players=2, seat_points='0/3')
    s, _ = _random_game(cfg, 1)
    assert [p.pts for p in new_game(cfg, 1).players] == [0, 3]
    assert s.result['scores'][1]['recall_pts'] >= 3


@pytest.mark.parametrize('tunings', ['Business Registry=D, Antitrust Court=A', 'Business Registry=C',
                                     'Civic Fund=G', 'Surplus sale=B, Processing deal=B, Harvest=C, Good season=C',
                                     'Market rally=B', 'Surplus sale=B, Processing deal=B, Steady growth=B',
                                     "Civic Fund=G, Assayer's Yard=D, Wholesaler=F, Department Store=F"])
def test_dec15_cards_match_python(tunings):
    """The Dec 15 test rows (Business Registry, Civic Fund White rates, the event swaps) play the same in both
    engines, and the Registry's reveal (and its claim) actually happens."""
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v6c13_dec15.json')
    try:
        cfg = GameConfig.preset('v6', card_tunings=tunings)
        seen = set()
        for seed in range(12):
            s = new_game(cfg, seed)
            rng = random.Random(seed)
            lines = []
            while not s.done:
                opts = legal_actions(s)
                a = rng.choice(opts)
                seen.add(a[0])
                lines.append(','.join(_text(o) for o in opts) + '|' + _text(a))
                apply_action(s, a)
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
        if 'Registry' in tunings:
            assert 'launch' in seen
        if 'Registry=D' in tunings:
            assert 'claim' in seen
        names = ['mcts:20:2:own:fer', 'greedy'] * 2
        rs = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(3)], 2)}
        for seed in range(3):
            py = json.loads(json.dumps(play_one(seed, cfg, names)))
            r = json.loads(json.dumps(rs[seed]))
            for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
                py.pop(k, None), r.pop(k, None)
            assert py == r, f'seed {seed}'
    finally:
        ct.DATA = saved


def test_dec15_file_keeps_the_final_game():
    """With no tunings, the Dec 15 card file plays exactly the Dec 5 v6 final game (its test rows are all off)."""
    from auction_engine import cardtext as ct
    cfg = GameConfig.preset('v6dec5')
    names = ['greedy'] * 4
    saved = ct.DATA
    try:
        ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v6c13.json')
        base = [json.dumps(play_one(seed, cfg, names)['scores']) for seed in range(4)]
        ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v6c13_dec15.json')
        assert [json.dumps(play_one(seed, cfg, names)['scores']) for seed in range(4)] == base
    finally:
        ct.DATA = saved


LEAP_S5B = ("Civic Fund=G, Assayer's Yard=D, Wholesaler=F, Department Store=F, Surplus sale=B, Processing deal=B, "
            "Steady growth=B, Messenger=D, Ticker Office=H, Refinery=F, Estate Farm=I, Investment House=C, "
            "Trading Company=H, General Store=B, Museum=G, Salon=D, Curio Shop=F")


def test_v6_final_is_leap_s5b():
    """Dec 16: the new v6 final (preset v6, card_options_v6c14.json) plays exactly leap_s5b, the run it was picked
    from (the Dec 15 card file with the leap_s5b tunings, no ↑1 for placing, start on 5), in Python and in Rust."""
    from auction_engine import cardtext as ct
    new = GameConfig.preset('v6')
    assert os.path.basename(ct.DATA) == 'card_options_v6c14.json' and new.place_track == 0 and new.start_track == 5
    old = GameConfig.preset('v6dec5', place_track=0, start_track=5, card_tunings=LEAP_S5B)
    names = ['greedy', 'mcts:20:2:own:ferg', 'greedy', 'mcts:20:2:own:ferg']
    a = [json.dumps(play_one(seed, new, names)['scores']) for seed in range(3)]
    ra = {r['seed']: r['scores'] for r in rust_games(new, [(seed, names) for seed in range(3)], 2)}
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v6c13_dec15.json')
    try:
        assert [json.dumps(play_one(seed, old, names)['scores']) for seed in range(3)] == a
        rb = {r['seed']: r['scores'] for r in rust_games(old, [(seed, names) for seed in range(3)], 2)}
    finally:
        ct.DATA = saved
    assert ra == rb
    assert [[float(x['total']) for x in ra[s]] for s in range(3)] == [[float(x['total']) for x in json.loads(t)] for t in a]


@pytest.mark.parametrize('mult', [1.0, 0.7])
def test_v7_six_types_match_python(mult):
    """v7 (Dec 17, test): the six-type card file plays the same in both engines, with the franchise points scaled."""
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7.json')
    try:
        cfg = GameConfig.preset('v7types', franchise_points_mult=mult)
        assert {d.type for d in ct.card_set()[0]} == {'Bank', 'Brokerage', 'Farm', 'Gallery', 'Refinery', 'Shop'}
        for seed in range(8):
            s, lines = _random_game(cfg, seed)
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
    finally:
        ct.DATA = saved


def test_leave_out_cards_match_python():
    """Leave-out sweep (Dec 17): cards with tuning OUT are not in the game, the rest of their type get ★ scaled
    (drop_weights), and a starting card left out shortens a random seat's hand; both engines play the same."""
    from auction_engine import cardtext as ct, sampler
    weights = ('Glassworks=Refinery:2.5, Kiln=Refinery:0.7, Smelter=Refinery:0.8, Studio=Gallery:3.0, '
               'Museum=Gallery:1.5, Teller Window=Bank:1.0, Interest Office=Bank:1.7')
    cands, starters = sampler.drop_candidates(GameConfig.preset('v6'))
    for seed in range(6):
        t = sampler.draw_drops(seed, cands, 4, starters)
        if seed < 3:                                   # make sure some games leave out a starting card
            t = {**t, 'Studio': ct.OUT, 'Kiln': ct.OUT}
        text = ', '.join(f'{c}={v}' for c, v in sorted(t.items()))
        cfg = GameConfig.preset('v6', card_tunings=text, drop_weights=weights)
        s, lines = _random_game(cfg, seed)
        names = [d.name for d in s.cards]
        assert not any(c in names for c, v in t.items() if v == ct.OUT)
        if seed < 3:
            museum = next(d for d in s.cards if d.name == 'Museum')
            plain = next(d for d in ct.card_set()[0] if d.name == 'Museum')
            assert museum.points == plain.points * 3.0       # Gallery: 4.5 / (4.5 - 3.0) with Studio out
            hands = [e[2] for e in s.events if e[0] == 'sdeal']
            gone = sum(t.get(c) == ct.OUT for c in starters)
            assert sorted(len(h) for h in hands) == [2] * gone + [3] * (4 - gone)
        rs = _trace(cfg, seed)
        assert lines == rs[:-1], f'seed {seed}'
        assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]


@pytest.mark.parametrize('blocks,commit', [('2,1,1', False), ('1,1,1', False), ('4', False), ('3', False),
                                           ('2,1,1', True), ('4', True)])
def test_v7_blocks_match_python(blocks, commit):
    """v7 Blocks (Dec 18): Admin is wild, franchised cards score in their best Blocks; Shadow Broker's free
    Antitrust Court; both engines play the same random games and give every card the same share."""
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    try:
        cfg = GameConfig.preset('v7', franchise_blocks=blocks, franchise_commit=commit)
        assert cfg.wild_type == 'Admin'
        for seed in range(10):
            s, lines = _random_game(cfg, seed)
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
    finally:
        ct.DATA = saved


@pytest.mark.parametrize('blocks,commit', [('2,1,1', False), ('4', False), ('2,1,1', True)])
def test_v7_blocks_bots_match_python(blocks, commit):
    """v7 Blocks: the search bots (franchise estimate on Blocks) play the same game in both engines."""
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    try:
        cfg = GameConfig.preset('v7', franchise_blocks=blocks, franchise_commit=commit)
        names = ['mcts:60:2:own:ferg'] * 4
        py = [play_one(seed, cfg, names) for seed in range(2)]
        ru = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(2)], 2)}
        for seed, r in enumerate(py):
            assert [x['total'] for x in r['scores']] == [x['total'] for x in ru[seed]['scores']], f'seed {seed}'
            assert r['card_pts'] == ru[seed]['card_pts']
            assert r['franchised'] == ru[seed]['franchised']
    finally:
        ct.DATA = saved


def test_random_starters_match_python():
    """Random starting keeps (Dec 19, random_starters): about 1 player in 4 keeps a random 2 of the 3 dealt cards;
    both engines draw the same players and cards, play the same games, and the record lists the random keepers."""
    from auction_engine import cardtext as ct
    from auction_engine.engine import new_game
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    try:
        cfg = GameConfig.preset('v7', random_starters=0.25)
        n_random = 0
        for seed in range(40):
            ev = new_game(cfg, seed, record=True).events
            n_random += sum(e[0] == 'srandom' for e in ev)
        assert 25 <= n_random <= 55                     # 160 players at 1 in 4: about 40
        for seed in range(10):
            s, lines = _random_game(cfg, seed)
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
        names = ['mcts:60:2:own:ferg'] * 4
        cfg = GameConfig.preset('v7', random_starters=0.5)
        py = [play_one(seed, cfg, names) for seed in range(3)]
        ru = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(3)], 2)}
        assert any(r['random_keeps'] for r in py)
        for seed, r in enumerate(py):
            assert r['random_keeps'] == ru[seed]['random_keeps'], f'seed {seed}'
            assert r['starter_picks'] == ru[seed]['starter_picks'], f'seed {seed}'
            assert [x['total'] for x in r['scores']] == [x['total'] for x in ru[seed]['scores']], f'seed {seed}'
            for p in r['random_keeps']:                 # a random keeper keeps 2 of their own 3 dealt cards
                dealt = next(c for q, c in r['starter_deals'] if q == p)
                kept = next(c for q, c, _ in r['starter_picks'] if q == p)
                assert len(kept) == 2 and set(kept) <= set(dealt)
    finally:
        ct.DATA = saved


SPACE_RECALLS = "Assayer's Yard=G, Back Room Deal=B, Grain Cart=C, Smallholding=C"


def test_space_recalls_match_python():
    """Public spaces with a Recall ability (Dec 21, engine 25): at your Recall every space with your token fires
    (both Back Room Deal copies pay); plain gains fire on their own. Both engines play the same games."""
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    try:
        cfg = GameConfig.preset('v7', card_tunings=SPACE_RECALLS)
        s = new_game(cfg, 3)
        rng = random.Random(3)
        while True:                                    # a player about to Recall in round 2+
            opts = legal_actions(s)
            if ('recall',) in opts and s.round >= 2:
                break
            apply_action(s, rng.choice([o for o in opts if o != ('recall',)] or opts))
        p = s.stack[-1]['p']
        pl = s.players[p]
        spaces = [u for u, d in enumerate(s.cards) if d.tier == 0 and d.recall]
        assert sorted(s.cards[u].name for u in spaces) == ["Assayer's Yard", 'Back Room Deal', 'Back Room Deal',
                                                           'Grain Cart', 'Smallholding']
        for u in s.tokens:                             # tokens only on the four spaces (both Back Room Deals)
            s.tokens[u][p] = 1 if u in spaces else 0
        before = (pl.R, pl.G, pl.pts)
        apply_action(s, ('recall',))
        legal_actions(s)                               # the plain gains fire on their own, no order to choose
        assert not any(f['k'] == 'rorder' for f in s.stack)
        assert (pl.R, pl.G, pl.pts, pl.track) == (before[0] + 1, before[1] + 1, before[2] + 1, 2)
        for seed in range(10):
            s, lines = _random_game(cfg, seed)
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
        names = ['mcts:60:2:own:fergk'] * 4
        py = [play_one(seed, cfg, names) for seed in range(2)]
        ru = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(2)], 2)}
        for seed, r in enumerate(py):
            assert [x['total'] for x in r['scores']] == [x['total'] for x in ru[seed]['scores']], f'seed {seed}'
            assert r['card_pts'] == ru[seed]['card_pts']
    finally:
        ct.DATA = saved


@pytest.mark.parametrize('kw', [{'recall_stops': '5', 'card_tunings': 'Stock Exchange=O'}, {'recall_stops': '3'},
                                {'recall_pick': True}, {'recall_pick': True, 'recall_stops': '5',
                                                        'card_tunings': 'Stock Exchange=O'}])
def test_recall_stops_and_pick_match_python(kw):
    """Recall stops and partial Recall (Dec 27, engine 26): both engines play the same random games and the same
    search-bot games."""
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    try:
        cfg = GameConfig.preset('v7', **kw)
        kinds = set()
        for seed in range(8):
            s, lines = _random_game(cfg, seed)
            kinds |= {x.split()[0] for ln in lines for x in ln.split('|')[0].split(',')}
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
        assert ('rtake' in kinds) == bool(kw.get('recall_pick'))
        assert ('keep' in kinds) == bool(kw.get('recall_stops'))
        names = ['mcts:60:2:own:fergk'] * 4
        py = [play_one(seed, cfg, names) for seed in range(2)]
        ru = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(2)], 2)}
        for seed, r in enumerate(py):
            assert [x['total'] for x in r['scores']] == [x['total'] for x in ru[seed]['scores']], f'seed {seed}'
            assert r['card_pts'] == ru[seed]['card_pts']
            assert r['recall_keeps'] == ru[seed]['recall_keeps'] and r['recall_picks'] == ru[seed]['recall_picks']
    finally:
        ct.DATA = saved


SWEEP5_BASE = "Back Room Deal=D, Broker's Desk=B, Business Meeting=B, Referral=C"


@pytest.mark.parametrize('kw', [{'return_pay': True, 'card_tunings': 'Errand Office=D, Middleman=G'},
                                {'recall_stay_below': 5},
                                {'return_pay': True, 'recall_stay_below': 5,
                                 'card_tunings': 'Errand Office=D, Middleman=G'}])
def test_return_pay_and_stay_below_match_python(kw):
    """Dec 28 rules (engine 29): $1 for every stake token that comes home, and "stay if below 5" at Recall; both
    engines play the same random games and search-bot games under pick_stops5 rules."""
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    try:
        cfg = GameConfig.preset('v7', recall_pick=True, recall_stops='5', **kw)
        base = GameConfig.preset('v7', recall_pick=True, recall_stops='5',
                                 card_tunings=kw.get('card_tunings', ''))
        differ = 0
        for seed in range(10):
            s, lines = _random_game(cfg, seed)
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
            differ += _random_game(base, seed)[1] != lines
        assert differ >= 5                             # the rule changes the game
        names = ['mcts:60:2:own:fergk'] * 4
        py = [play_one(seed, cfg, names) for seed in range(2)]
        ru = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(2)], 2)}
        for seed, r in enumerate(py):
            assert [x['total'] for x in r['scores']] == [x['total'] for x in ru[seed]['scores']], f'seed {seed}'
            assert r['card_pts'] == ru[seed]['card_pts']
            assert r['recall_keeps'] == ru[seed]['recall_keeps']
    finally:
        ct.DATA = saved


@pytest.mark.parametrize('tun', [
    "Salon=F, Central Bank=I, Agri Combine=L, Stock Exchange=P",
    "Salon=G, Central Bank=J, Agri Combine=M, Stock Exchange=R",
    "Salon=H, Central Bank=K, Agri Combine=N, Stock Exchange=T, Broker's Desk=C, Referral=B",
    "Business Meeting=A, Referral=E, Back Room Deal=E",
    "Referral=D",
    "Wholesaler=I, Assayer's Yard=H",
])
def test_sweep5_cards_match_python(tun):
    """Sweep 5 (Dec 28, engine 27): entry fees, Business Meeting's placement with the Action, Referral, a capped
    hold count; both engines play the same random games and search-bot games under pick_stops5 rules."""
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    try:
        cfg = GameConfig.preset('v7', recall_pick=True, recall_stops='5', card_tunings=SWEEP5_BASE + ', ' + tun)
        kinds = set()
        for seed in range(12):
            s, lines = _random_game(cfg, seed)
            kinds |= {x.split()[0] for ln in lines for x in ln.split('|')[0].split(',')}
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
        if 'Business Meeting=A' not in tun:
            assert 'pact' in kinds
        names = ['mcts:60:2:own:fergk'] * 4
        py = [play_one(seed, cfg, names) for seed in range(2)]
        ru = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(2)], 2)}
        for seed, r in enumerate(py):
            assert [x['total'] for x in r['scores']] == [x['total'] for x in ru[seed]['scores']], f'seed {seed}'
            assert r['card_pts'] == ru[seed]['card_pts']
    finally:
        ct.DATA = saved


def test_entry_fee_gates_placement():
    """Broker's Desk B ("Pay $3, ..."): no token goes there from a player with less than $3."""
    from auction_engine import cardtext as ct
    from auction_engine.engine import _options
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    try:
        cfg = GameConfig.preset('v7', card_tunings=SWEEP5_BASE)
        s = new_game(cfg, 0)
        while not any(f['k'] == 'main' for f in s.stack[-1:]):
            apply_action(s, legal_actions(s)[0])
        p = s.stack[-1]['p']
        desk = next(u for u in s.market if s.cards[u].name == "Broker's Desk")
        for money, ok in ((2, False), (3, True)):
            s.players[p].money = money
            assert (('place', desk) in _options(s, s.stack[-1])) == ok
    finally:
        ct.DATA = saved


CAPPED_SET = ("Agri Combine=O, Assay Office=G, Assayer's Yard=H, Back Room Deal=E, Brewery=N, Broker's Desk=B, "
              "Business Meeting=B, Catalog House=D, Central Bank=I, Consultancy=J, Estate Farm=L, Farm Co-op=H, "
              "Fence=H, Fixer=C, Floor Exchange=G, Gallery=D, Interest Office=G, Investment House=F, Kiln=I, "
              "Lobbying Firm=G, Messenger=I, Museum=M, Pawnbroker=G, Referral=F, Runner=H, Salon=I, Savings & Loan=G, "
              "Sketch Studio=F, Stock Exchange=S, Talent Admin=L, Trading Company=L, Trust Company=I, Wholesaler=Q, "
              "Civic Fund=L, Crucible=O, Smelter=L, Mill Trust=I, Textile Mill=K, Smelting Trust=N, Curio Shop=K, "
              "Refinery=N")


@pytest.mark.parametrize('extra', ['', ', Civic Fund=K'])
def test_capped_set_matches_python(extra):
    """Engine 30 (Dec 30): Wholesaler Q's cap per kind, Civic Fund K/L's (Nx) per kind, and the solo-test limits;
    both engines play the same random games and search-bot games under pick_stops5 rules."""
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    try:
        cfg = GameConfig.preset('v7', recall_pick=True, recall_stops='5', card_tunings=CAPPED_SET + extra)
        for seed in range(12):
            s, lines = _random_game(cfg, seed)
            rs = _trace(cfg, seed)
            assert lines == rs[:-1], f'seed {seed}'
            assert [float(x['total']) for x in s.result['scores']] == [float(x) for x in rs[-1].split()[1:]]
        names = ['mcts:60:2:own:fergk'] * 4
        py = [play_one(seed, cfg, names) for seed in range(2)]
        ru = {r['seed']: r for r in rust_games(cfg, [(seed, names) for seed in range(2)], 2)}
        for seed, r in enumerate(py):
            assert [x['total'] for x in r['scores']] == [x['total'] for x in ru[seed]['scores']], f'seed {seed}'
            assert r['card_pts'] == ru[seed]['card_pts']
    finally:
        ct.DATA = saved


def test_wholesaler_and_civic_caps():
    """Wholesaler Q sells at most 2 White and Civic Fund L converts at most 3 Green in one visit (both engines read
    the same card text; this checks the Python side directly)."""
    from auction_engine import cardtext as ct
    e = ct.abilities('Sell goods of one kind, at most 6 Red, 4 Green or 2 White (sell all of them if you have '
                     'fewer): Red $2 each, Green $5 each, White $20 each')[0]
    assert e == ('sell_all', {'R': 2, 'G': 5, 'W': 20}, {'R': 6, 'G': 4, 'W': 2})
    e = ct.abilities('$5 → ★1 (3x), 3 Red → ★1 (3x), 1 Green → ★1 (3x), 1 White → ★5 (3x)')[0]
    assert e[0] == 'pts_all' and e[3] == {'$': 3, 'R': 3, 'G': 3, 'W': 3}
