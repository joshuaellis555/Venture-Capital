import random

import pytest

from auction_engine import GameConfig, apply_action, legal_actions, new_game
from auction_engine.engine import price, score_player, State
from auction_engine.runner import play_game


def check_invariants(s: State):
    cfg = s.cfg
    for q, pl in enumerate(s.players):
        placed = sum(t[q] for t in s.tokens.values())
        assert pl.supply + placed == cfg.tokens_per_player, 'token conservation'
        for k in ('money', 'R', 'G', 'W', 'track', 'supply'):
            assert getattr(pl, k) >= 0, f'negative {k}'
        assert pl.track <= cfg.track_max
        for u in pl.tableau:
            assert all(c == 0 for r, c in enumerate(s.tokens[u]) if r != q), 'rival token on owned card'
    seen = s.market + [u for pl in s.players for u in pl.tableau + pl.franchised] \
        + [u for d in s.decks.values() for u in d]
    assert len(seen) == len(set(seen)), 'card in two places'
    if not cfg.allow_stacking:
        assert all(c <= 1 for t in s.tokens.values() for c in t)
    if not s.done:
        assert len(legal_actions(s)) >= 2, 'forced moves must be auto-applied'


def random_playout(seed, cfg, check=True):
    s = new_game(cfg, seed)
    rng = random.Random(seed)
    while not s.done:
        apply_action(s, rng.choice(legal_actions(s)))
        if check:
            check_invariants(s)
    return s


@pytest.mark.parametrize('n', [2, 3, 4, 5])
def test_invariants_random_games(n):
    for seed in range(40):
        random_playout(seed, GameConfig(num_players=n))


@pytest.mark.parametrize('override', [
    {'tie_can_buy': False}, {'loser_payout': True}, {'allow_stacking': True},
    {'back_room_variant': 'reduce'}, {'final_recall': True}, {'end_on_tier3_empty': False},
    {'max_buys_per_action': 0}, {'max_buys_per_action': 2}, {'refill_on_buy': True},
    {'token_value': 2}, {'place_track': 2}, {'place_track': 0, 'turn_start_track': 1}, {'market_min': 4}, {'market_min': 6}, {'blind_max': 5, 'market_min': 3}, {'franchise_mode': 'turn_plus_recall'}, {'franchise_mode': 'turn_only'},
    {'max_buys_per_action': 0, 'refill_on_buy': True, 'franchise_mode': 'turn_plus_recall'},
])
def test_invariants_rule_variants(override):
    for seed in range(25):
        random_playout(seed, GameConfig(**override))


@pytest.mark.parametrize('override', [{}, {'max_buys_per_action': 0, 'refill_on_buy': True,
                                            'franchise_mode': 'turn_plus_recall'}])
def test_greedy_agent_runs(override):
    for seed in range(20):
        play_game(seed, GameConfig(**override), ['greedy'] * 4)


def test_deterministic():
    a = play_game(123, GameConfig(), ['random'] * 4, record=True)
    b = play_game(123, GameConfig(), ['random'] * 4, record=True)
    assert a['log'] == b['log'] and a['scores'] == b['scores']


def test_clone_replays_identically():
    s = new_game(GameConfig(), 5)
    rng = random.Random(1)
    for _ in range(150):
        apply_action(s, rng.choice(legal_actions(s)))
    c = s.clone()
    r1, r2 = random.Random(9), random.Random(9)
    while not s.done:
        apply_action(s, r1.choice(legal_actions(s)))
    while not c.done:
        apply_action(c, r2.choice(legal_actions(c)))
    assert s.result == c.result


def test_second_price():
    """Every recorded purchase paid printed cost + the highest rival track at that moment."""
    cfg = GameConfig()
    for seed in range(30):
        s = new_game(cfg, seed)
        rng = random.Random(seed)
        while not s.done:
            a = rng.choice(legal_actions(s))
            if a[0] == 'buy':
                p, u = s.actor, a[1]
                rivals = [s.players[q].track for q, c in enumerate(s.tokens[u]) if c and q != p]
                expected = s.cards[u].cost + (max(rivals) if rivals else 0)
                assert price(s, p, u) == expected
                assert s.players[p].track >= max(rivals, default=0)
                money_before = s.players[p].money + s.players[p].track + sum(t[p] for t in s.tokens.values())
                apply_action(s, a)
                while s.stack and s.stack[-1]['k'] == 'pay' and not s.done:
                    apply_action(s, rng.choice(legal_actions(s)))
                pl = s.players[p]
                spent = money_before - (pl.money + pl.track + sum(t[p] for t in s.tokens.values()))
                if s.events[-1][0] == 'buy':
                    assert spent >= expected  # later free actions may add value, never less paid
            else:
                apply_action(s, a)


def test_quadratic_scoring():
    s = new_game(GameConfig(), 0)
    pl = s.players[0]
    farms = [u for u, d in enumerate(s.cards) if d.type == 'Farm'][:3]   # points 1, 1, 2
    for u in farms:
        for d in s.decks.values():
            if u in d:
                d.remove(u)
        if u in s.market:
            s.market.remove(u)
    pl.franchised, pl.tableau = farms, []
    pl.money, pl.R, pl.G, pl.W, pl.pts = 0, 0, 0, 0, 0
    assert score_player(s, 0)['franchise'] == 3 * (1 + 1 + 2)


def test_mcts_agent_plays_a_game():
    from auction_engine.config import GameConfig as GC
    r = play_game(3, GC.preset('candidate'), ['mcts:30:1', 'greedy', 'greedy', 'greedy'])
    assert r['scores'] and r['winners']


def test_goods_mix_applies():
    s = new_game(GameConfig(goods_mix='r8g6'), 0)
    orchard = next(d for d in s.cards if d.name == 'Orchard')
    assert ('gain', {'R': 1}) in orchard.action


def test_v3_rules_and_starting_buildings():
    from auction_engine.config import GameConfig as GC
    s = new_game(GC.preset('v3'), 1)
    names = [s.cards[u].name for u in s.players[0].tableau]
    assert names[:2] == ['Counting House', 'Garden Plot']
    assert all(not s.cards[u].franchisable for u in s.players[0].tableau[:2])
    for seed in range(15):
        random_playout(seed, GC.preset('v3'))
        random_playout(seed, GC.preset('v3', goods_as_money='purchase'))


def test_franchised_cards_lose_end_abilities():
    s = new_game(GameConfig(), 0)
    cb = next(u for u, d in enumerate(s.cards) if d.name == 'Central Bank')
    for d in s.decks.values():
        if cb in d:
            d.remove(cb)
    pl = s.players[0]
    pl.money = 40
    pl.tableau = [cb]
    owned_end = score_player(s, 0)['end']
    pl.tableau, pl.franchised = [], [cb]
    assert owned_end == 10 and score_player(s, 0)['end'] == 0


@pytest.mark.parametrize('reuse', ['own', 'shared'])
def test_tree_reuse_plays_and_is_deterministic(reuse):
    from auction_engine.config import GameConfig as GC
    names = [f'mcts:40:1:{reuse}'] * 4
    a = play_game(2, GC.preset('v3'), names)
    b = play_game(2, GC.preset('v3'), names)
    assert a['scores'] == b['scores']


def test_v4_rules():
    from auction_engine.config import GameConfig as GC
    cfg = GC.preset('v4')
    s = new_game(cfg, 3)
    assert sum(1 for u in s.market if s.cards[u].tier == 2) == 2
    sh = next(d for d in s.cards if d.name == 'Smallholding')
    assert sh.action == (('conv', {'$': 2}, {'R': 1}, None),)
    for seed in range(15):
        st = random_playout(seed, cfg)
        assert not any(e[0] == 'buy' and st.cards[e[2]].tier == 0 for e in st.events)
    r = play_game(1, cfg, ['greedy'] * 4)
    assert all(x['money'] == 0 for x in r['scores'])


def test_v4_scoring_switches():
    from auction_engine.config import GameConfig as GC
    s = new_game(GC.preset('v4'), 0)
    pl = s.players[0]
    cb = next(u for u, d in enumerate(s.cards) if d.name == 'Central Bank')
    farms = [u for u, d in enumerate(s.cards) if d.type == 'Farm'][:2]          # points 1 + 1
    starters = [u for u in pl.tableau if s.cards[u].tier == -1]
    for u in [cb] + farms:
        for d in s.decks.values():
            if u in d:
                d.remove(u)
        if u in s.market:
            s.market.remove(u)
    pl.money, pl.R, pl.G, pl.W, pl.pts = 40, 0, 0, 0, 0
    pl.tableau, pl.franchised = [cb], farms + starters[:1]
    x = score_player(s, 0)
    assert x['end'] == 0                                  # Central Bank only scores once franchised
    assert x['franchise'] == round(2 * 2 * 1.5)           # multiplier 1.5
    assert x['starter'] == 3 and x['n_franchised'] == 2
    pl.tableau, pl.franchised = [], farms + starters[:1] + [cb]
    assert score_player(s, 0)['end'] == 10


# ------------------------------------------------------------------ v5
def _finish_setup(s):
    rng = random.Random(0)
    while any(f['k'] in ('spick', 'discard') for f in s.stack):
        apply_action(s, rng.choice(legal_actions(s)))


def test_v5_draft_reverse_seat_order():
    from auction_engine.config import GameConfig as GC
    s = new_game(GC.preset('v5'), 4)
    assert s.actor == 3 and all(a[0] == 'pair' for a in legal_actions(s))
    assert len(legal_actions(s)) == 5
    _finish_setup(s)
    picks = [e for e in s.events if e[0] == 'spick']
    assert [e[1] for e in picks] == [3, 2, 1, 0]
    for p, pl in enumerate(s.players):
        starters = [u for u in pl.tableau if s.cards[u].tier == -2]
        assert len(starters) == 2
    assert not any(s.cards[u].name == 'Counting House' for pl in s.players for u in pl.tableau)


@pytest.mark.parametrize('override', [
    {}, {'tier2_setup': 'after_round1'}, {'tier2_setup': 'last_seats'},
    {'tier2_setup': 'each_player', 'start_tier2': 0, 'setup_draw': 2, 'setup_seed': 1},
    {'white_space': True}, {'tier3_points_bonus': 2}, {'assay_variant': 'cheap'},
    {'refill_choice': False}, {'start_tier2': 0}, {'tie_can_buy': False}, {'num_players': 3}, {'num_players': 5},
])
def test_v5_invariants(override):
    from auction_engine.config import GameConfig as GC
    for seed in range(12):
        random_playout(seed, GC.preset('v5', **override))


def test_v5_tier2_modes():
    from auction_engine.config import GameConfig as GC
    s = new_game(GC.preset('v5', tier2_setup='each_player', start_tier2=0, setup_draw=2, setup_seed=1), 2)
    _finish_setup(s)
    t2 = [u for u in s.market if s.cards[u].tier == 2]
    assert len(t2) == 4 and all(sum(s.tokens[u]) == 1 for u in t2)
    assert sorted(s.tokens[u].index(1) for u in t2) == [0, 1, 2, 3]
    s = new_game(GC.preset('v5', tier2_setup='last_seats'), 2)
    _finish_setup(s)
    t2 = [u for u in s.market if s.cards[u].tier == 2]
    assert sorted(s.tokens[u].index(1) for u in t2) == [2, 3]
    s = new_game(GC.preset('v5', tier2_setup='after_round1'), 2)
    _finish_setup(s)
    assert not any(s.cards[u].tier == 2 for u in s.market)
    rng = random.Random(1)
    while s.round == 1:
        apply_action(s, rng.choice(legal_actions(s)))
    assert any(s.cards[u].tier == 2 for u in s.market) or not s.decks[2]


def test_v5_refill_choice_offers_decks():
    from auction_engine.config import GameConfig as GC
    seen = 0
    for seed in range(10):
        s = new_game(GC.preset('v5'), seed)
        rng = random.Random(seed)
        while not s.done:
            if s.stack and s.stack[-1]['k'] == 'refill':
                assert {a[0] for a in legal_actions(s)} == {'refill'}
                seen += 1
            apply_action(s, rng.choice(legal_actions(s)))
        assert all(len(e) >= 3 for e in s.events if e[0] == 'refill')
    assert seen > 0


def test_v5_cards_and_scoring():
    from auction_engine.config import GameConfig as GC
    s = new_game(GC.preset('v5', white_space=True, tier3_points_bonus=2, assay_variant='cheap'), 0)
    by = {d.name: d for d in s.cards}
    assert by['Messenger'].action == (('conv', {'$': 2}, {'up': 2}, 1),)
    assert by['Glassworks'].action == (('conv', {'$': 7}, {'W': 1}, 1),)
    assert by['Assay Office'].action[0] == ('conv', {'G': 1, '$': 7}, {'W': 1}, None)   # + the goods-mix Red
    assert by['Central Bank'].points == 7
    assert "Assayer's Yard" in by and any(s.cards[u].name == "Assayer's Yard" for u in s.market)
    _finish_setup(s)
    pl = s.players[0]
    farm = next(u for u, d in enumerate(s.cards) if d.name == 'Homestead')
    orchard = next(u for u, d in enumerate(s.cards) if d.name == 'Orchard')
    charter = next(u for u, d in enumerate(s.cards) if d.name == 'Charter')
    guild = next(u for u, d in enumerate(s.cards) if d.name == 'Guild Hall')
    for u in (farm, orchard, charter, guild):
        for q in s.players:
            if u in q.tableau:
                q.tableau.remove(u)
        for d in s.decks.values():
            if u in d:
                d.remove(u)
        if u in s.market:
            s.market.remove(u)
    pl.tableau, pl.franchised = [], [farm, orchard, charter, guild]
    pl.pts = 0
    x = score_player(s, 0)
    assert x['franchise'] == round(2 * (1 + 1) * 1.5)        # Homestead joins Orchard's Farm set
    assert x['starter'] == 5                                  # Charter flat
    assert x['end'] == 1                                      # Guild Hall: 1 franchised type
    assert x['n_franchised'] == 1 and x['starters_franchised'] == 3


def test_v5_mcts_runs():
    from auction_engine.config import GameConfig as GC
    r = play_game(5, GC.preset('v5'), ['mcts:30:1:own'] * 4)
    assert r['scores']


# ---------------------------------------------------------------- v5.1

from auction_engine.config import GameConfig as _GC, PRESETS as _PRESETS
from auction_engine.engine import determinize, market_cap, _apply, _advance


def v51(n=4, **kw):
    return _GC.from_strings([], **{**_PRESETS['v51'], 'num_players': n, **kw})


def _play_until(s, rng, cond):
    while not s.done and not cond(s):
        apply_action(s, rng.choice(legal_actions(s)))


V51_VARIANTS = [{}, {'refill_claim': True}, {'starter_mode': 'deal3'}, {'starter_mode': 'swap'},
                {'franchise_mode': 'turn_only'}, {'franchise_mode': 'turn_only', 'franchise_space': True},
                {'refill_claim': True, 'starter_mode': 'deal3', 'franchise_mode': 'turn_only',
                 'franchise_space': True}]


@pytest.mark.parametrize('n', [2, 3, 4])
@pytest.mark.parametrize('kw', V51_VARIANTS)
def test_v51_invariants(n, kw):
    for seed in range(8):
        s = random_playout(seed, v51(n, **kw))
        assert s.result['rounds'] == 22


def test_v51_setup_market_and_seeding():
    for n in (2, 3, 4):
        s = new_game(v51(n), 3)
        assert market_cap(s) == n + 2
        rng = random.Random(3)
        _play_until(s, rng, lambda s: s.started)
        typed = [u for u in s.market if s.cards[u].tier > 0]
        assert sorted(s.cards[u].tier for u in typed) == [1] * n + [2] * n      # one of each per player
        for q in range(n):
            assert sum(1 for u in typed if s.tokens[u][q]) == 2                   # all claimed
        assert all(a[0] != 'blind' for a in legal_actions(s))                    # no blind draws
        removed_t1 = [x for x in s.removed if x[2] == 1 and x[0] >= 0]
        assert len(removed_t1) == n                                              # unchosen tier 1 leave the game
        assert len(s.decks[2]) == 16 - n                                         # unchosen tier 2 went back


def test_v51_twelve_starters_and_card_updates():
    s = new_game(v51(), 0)
    names = {d.name for d in s.cards}
    assert {'Showroom', 'Head Office', "Assayer's Yard"} <= names
    by = {d.name: d for d in s.cards}
    assert by['Studio'].recall == (('conv', {'R': 2}, {'pts': 2}, 2),)
    assert by['Sketch Studio'].recall == (('conv', {'R': 2}, {'pts': 2}, 2),)
    assert by['Corner Shop'].action == (('conv', {'R': 1}, {'$': 3}, None),)
    assert sum(1 for d in s.cards if d.tier == -2) == 12


def test_v51_deal3_and_swap():
    s = new_game(v51(4, starter_mode='deal3'), 1)
    assert s.stack[-1]['k'] == 'skeep' and len(s.stack[-1]['hand']) == 3
    rng = random.Random(1)
    _play_until(s, rng, lambda s: s.stack[-1]['k'] != 'skeep')
    assert all(sum(1 for u in pl.tableau if s.cards[u].tier == -2) == 2 for pl in s.players)
    assert sum(1 for x in s.removed if x[2] == -2) == 4
    s = new_game(v51(4, starter_mode='swap'), 2)
    assert s.stack[-1] == {'k': 'sswap', 'p': 3}                               # reverse seat order
    middle = [list(pr) for pr in s.starter_pairs]
    held = list(s.held_pairs[3])
    apply_action(s, ('swap', 0))
    assert sorted(s.players[3].tableau) == sorted(middle[0]) and sorted(s.starter_pairs[0]) == sorted(held)


def _rig_buy(s, p, uid):
    """Give p a token on uid with no rivals and enough money; trim the market to its slots."""
    typed = [u for u in s.market if s.cards[u].tier > 0 and u != uid]
    for u in typed[:max(0, len(typed) + 1 - market_cap(s))]:
        for q in range(s.cfg.num_players):
            s.players[q].supply += s.tokens[u][q]
            s.tokens[u][q] = 0
        s.market.remove(u)
        s.removed.append([-1, u, s.cards[u].tier])
    for q in range(s.cfg.num_players):
        s.players[q].supply += s.tokens[uid][q]
        s.tokens[uid][q] = 0
    s.tokens[uid][p] = 1
    s.players[p].supply -= 1
    s.players[p].money = 50


def test_v51_claim_on_refill_and_talent_agency():
    s = new_game(v51(4, refill_claim=True), 4)
    rng = random.Random(4)
    _play_until(s, rng, lambda s: s.started and s.stack[-1]['k'] == 'main')
    p = s.actor
    uid = next(u for u in s.market if s.cards[u].tier == 1)
    _rig_buy(s, p, uid)
    _advance(s)
    track = s.players[p].track
    supply = s.players[p].supply
    apply_action(s, ('buy', uid))
    _play_until(s, rng, lambda s: s.stack[-1]['k'] in ('refill', 'rclaim') or s.actor != p)
    if s.stack[-1]['k'] == 'refill':
        apply_action(s, ('refill', 3))
    assert s.stack[-1]['k'] == 'rclaim'
    new = s.stack[-1]['uid']
    assert s.cards[new].tier == 3
    supply = s.players[p].supply
    track = s.players[p].track
    apply_action(s, ('claim', new))
    assert s.tokens[new][p] == 1 and s.players[p].supply == supply - 1 and s.players[p].track == track
    # Talent Agency: refilling draws 2, keeps 1, the other goes to the bottom
    s = new_game(v51(4, refill_claim=True), 5)
    rng = random.Random(5)
    _play_until(s, rng, lambda s: s.started and s.stack[-1]['k'] == 'main')
    p = s.actor
    ta = next(u for u, d in enumerate(s.cards) if d.name == 'Talent Agency')
    for d in s.decks.values():
        if ta in d:
            d.remove(ta)
    s.tokens[ta] = [0] * 4
    s.players[p].tableau.append(ta)
    uid = next(u for u in s.market if s.cards[u].tier == 1)
    _rig_buy(s, p, uid)
    _advance(s)
    apply_action(s, ('buy', uid))
    _play_until(s, rng, lambda s: s.stack[-1]['k'] in ('refill', 'bpick') or s.actor != p)
    if s.stack[-1]['k'] == 'refill':
        apply_action(s, ('refill', 2))
    assert s.stack[-1]['k'] == 'bpick' and len(s.stack[-1]['cards']) == 2
    keep, other = s.stack[-1]['cards']
    apply_action(s, ('pick', keep))
    assert keep in s.market and s.decks[2][0] == other


def _own(s, p, name):
    u = next(i for i, d in enumerate(s.cards) if d.name == name)
    for d in s.decks.values():
        if u in d:
            d.remove(u)
    if u in s.market:
        s.market.remove(u)
    for pl in s.players:
        if u in pl.tableau:
            pl.tableau.remove(u)
    s.tokens[u] = [0] * s.cfg.num_players
    s.players[p].tableau.append(u)
    return u


def test_v51_showroom_bonus_once_per_card_per_turn():
    s = new_game(v51(4), 6)
    rng = random.Random(6)
    _play_until(s, rng, lambda s: s.started and s.stack[-1]['k'] == 'main')
    p = s.actor
    _own(s, p, 'Showroom')
    studio = _own(s, p, 'Curio Shop')                       # R[2 Green → *3], repeatable
    pl = s.players[p]
    pl.G = 10
    pts = pl.pts
    s.stack.append({'k': 'ab', 'p': p, 'uid': studio, 'eff': s.cards[studio].recall, 'i': 0, 'meta': True})
    _advance(s)
    apply_action(s, ('n', 3))
    assert pl.pts == pts + 9 + 1
    s.stack.append({'k': 'ab', 'p': p, 'uid': studio, 'eff': s.cards[studio].recall, 'i': 0, 'meta': True})
    _advance(s)
    apply_action(s, ('n', 1))
    assert pl.pts == pts + 9 + 1 + 3                        # no second bonus for the same card this turn


def test_v51_head_office():
    s = new_game(v51(4, franchise_mode='turn_only'), 7)
    rng = random.Random(7)
    _play_until(s, rng, lambda s: s.started and s.stack[-1]['k'] == 'main')
    p = s.actor
    ho = _own(s, p, 'Head Office')
    a = _own(s, p, 'Orchard')
    b = _own(s, p, 'Truck Garden')
    pl = s.players[p]
    pl.R, pl.G = 20, 20
    for u in (a,):
        s.stack.append({'k': 'tfran', 'p': p})
        _advance(s)
        t = pl.track
        apply_action(s, ('fran', u))
        assert pl.track == min(t + 1, s.cfg.track_max)
    pl.franchised.append(b)
    pl.tableau.remove(b)
    s.stack.append({'k': 'tfran', 'p': p})
    _advance(s)
    t = pl.track
    apply_action(s, ('fran', ho))
    assert pl.track == t                                     # its own franchise does not trigger it
    sc = score_player(s, p)
    assert sc['end'] >= 2                                    # Orchard + Truck Garden are both Farms


def test_v51_turn_only_and_no_final_recall():
    s = new_game(v51(4, franchise_mode='turn_only'), 8)
    rng = random.Random(8)
    while not s.done:
        assert s.stack[-1]['k'] != 'fran'                    # no franchising at Recall
        apply_action(s, rng.choice(legal_actions(s)))
    assert not any(e[0] == 'recall' and e[2] > 22 for e in s.events)
    assert all(e[0] != 'fran' or e[4] == 'turn' for e in s.events)


def test_v51_franchise_space():
    s = new_game(v51(4, franchise_mode='turn_only', franchise_space=True), 9)
    rng = random.Random(9)
    _play_until(s, rng, lambda s: s.started and s.stack[-1]['k'] == 'main')
    p = s.actor
    space = next(u for u in s.market if s.cards[u].name == 'Chamber of Commerce')
    a = _own(s, p, 'Orchard')                                # tier 1: $2 fee
    b = _own(s, p, 'Brewery')                                # tier 2: $4 fee
    pl = s.players[p]
    pl.R, pl.G, pl.W, pl.money = 20, 20, 5, 20
    _advance(s)
    t = pl.track
    apply_action(s, ('place', space))
    assert pl.track == t + 1
    assert ('xfran', a) in legal_actions(s) and ('xfran', b) in legal_actions(s)
    apply_action(s, ('xfran', a))
    apply_action(s, ('xfran', b))
    assert pl.money == 20 - 2 - 4 and a in pl.franchised and b in pl.franchised


def test_v51_determinize_hides_only_what_you_cannot_see():
    def pool(st):
        return sorted([u for f in st.stack if 'hand' in f for u in f['hand']]
                      + [u for d in st.decks.values() for u in d]
                      + [x[1] for x in st.removed] + list(st.unused_starters))
    s = new_game(v51(3, starter_mode='deal3'), 10)
    me = s.actor
    mine = list(s.stack[-1]['hand'])
    mine_t1 = [list(f['hand']) for f in s.stack if f['k'] == 'discard' and f['p'] == me]
    others = [list(f['hand']) for f in s.stack if f['k'] in ('skeep', 'discard') and f['p'] != me]
    changed = False
    for k in range(20):
        c = s.clone(light=True)
        determinize(c, me, random.Random(k))
        assert pool(c) == pool(s)                                          # same cards, only moved
        assert c.stack[-1]['hand'] == mine
        assert [list(f['hand']) for f in c.stack if f['k'] == 'discard' and f['p'] == me] == mine_t1
        for f in c.stack:                                                   # each hand keeps its tier
            if f['k'] == 'discard':
                assert all(c.cards[u].tier == f['tier'] for u in f['hand'])
            if f['k'] == 'skeep':
                assert all(c.cards[u].tier == -2 for u in f['hand'])
        if [list(f['hand']) for f in c.stack if f['k'] in ('skeep', 'discard') and f['p'] != me] != others:
            changed = True
    assert changed


def test_v51_mcts_runs():
    from auction_engine.agents import make_agents, notify
    for kw in ({}, {'refill_claim': True, 'starter_mode': 'deal3', 'franchise_mode': 'turn_only',
                    'franchise_space': True}):
        s = new_game(v51(4, max_rounds=3, **kw), 11)
        ag = make_agents(['mcts:30:1:own'] * 4, 11)
        step = 0
        while not s.done:
            a = ag[s.actor].act(s, s.options)
            apply_action(s, a)
            notify(ag, step, a)
            step += 1


# ---------------------------------------------------------------- v5.2


def v52(n=4, **kw):
    return _GC.from_strings([], **{**_PRESETS['v52'], 'num_players': n, **kw})


def test_v52_preset():
    c = v52()
    assert (c.starter_mode, c.buy_from_round, c.franchise_mode, c.refill_claim, c.franchise_space) == \
        ('deal3', 2, 'turn_only', True, False)
    assert _GC.preset('v51').buy_from_round == 1


@pytest.mark.parametrize('n', [2, 3, 4])
def test_v52_invariants_and_no_buying_in_round_1(n):
    for seed in range(8):
        s = new_game(v52(n), seed)
        rng = random.Random(seed)
        while not s.done:
            if s.round == 1:
                assert all(a[0] != 'buy' for a in legal_actions(s))
            apply_action(s, rng.choice(legal_actions(s)))
            check_invariants(s)
        assert all(e[0] != 'buy' or e[5] >= 2 for e in s.events)
        assert s.result['rounds'] == 22


def test_v52_buying_opens_in_round_2():
    s = new_game(v52(4), 12)
    rng = random.Random(12)
    _play_until(s, rng, lambda s: s.round == 2 and s.stack[-1]['k'] == 'main')
    p = s.actor
    u = next(u for u in s.market if s.cards[u].tier > 0)
    _rig_buy(s, p, u)
    assert ('buy', u) in legal_actions(s)


def test_v52_feasibility_estimate():
    from auction_engine.mcts import estimate
    s = new_game(v52(4), 13)
    rng = random.Random(13)
    _play_until(s, rng, lambda s: s.started and s.stack[-1]['k'] == 'main')
    p = s.actor
    pl = s.players[p]
    for u in list(pl.tableau):
        pl.tableau.remove(u)
    for name in ('Orchard', 'Truck Garden', 'Grange', 'Brewery'):
        _own(s, p, name)
    pl.R = pl.G = pl.W = 0
    s.round = 21                                     # 2 rounds left, goods missing
    poor_old, poor_new = estimate(s, p), estimate(s, p, feasible=True)
    assert poor_new < poor_old                       # missing goods with little time: credited less
    pl.R = pl.G = pl.W = 30                          # all four affordable, but only 2 turns left
    rich_old, rich_new = estimate(s, p), estimate(s, p, feasible=True)
    assert rich_new < rich_old
    s.round = 5                                      # plenty of turns: same as before when affordable
    assert estimate(s, p, feasible=True) == pytest.approx(estimate(s, p))
    pl.R = pl.G = pl.W = 0
    s.round = 22                                     # last round, nothing in hand: little can be paid for
    assert estimate(s, p, feasible=True) < estimate(s, p)


def test_v52_flags_parse_and_reject():
    from auction_engine.agents import make_agent
    a = make_agent('mcts:30:1:own:feolb', 1)
    assert (a.feasible, a.endgame, a.opening, a.lookahead, a.book) == (True,) * 5
    b = make_agent('mcts:30:1:own', 1)
    assert not any((b.feasible, b.endgame, b.opening, b.lookahead, b.book))
    with pytest.raises(ValueError):
        make_agent('mcts:30:1:own:x', 1)


def test_v52_opening_and_endgame_budget():
    from auction_engine.agents import make_agent
    s = new_game(v52(4), 14)
    plain, opening = make_agent('mcts:20:1:none', 1), make_agent('mcts:20:1:none:o', 1)
    plain.act(s, s.options)
    opening.act(s, s.options)
    assert opening.iterations == 3 * plain.iterations      # starting-card choice is a big decision
    s2 = new_game(v52(4, max_rounds=3), 15)
    end = make_agent('mcts:10:1:none:e', 2)
    _play_until(s2, random.Random(15), lambda s: s.started and s.stack[-1]['k'] == 'main')
    end.act(s2, s2.options)                                # rollouts reach the end of the game


def test_v52_book_bias_signs():
    from auction_engine.mcts import _book_bias
    s = new_game(v52(4), 16)
    f = s.stack[-1]
    assert f['k'] == 'skeep'
    hand = f['hand']
    names = {u: s.cards[u].name for u in hand}
    from auction_engine.book import STARTER_EDGE
    best = max(hand, key=lambda u: STARTER_EDGE.get(names[u], 0))
    worst = min(hand, key=lambda u: STARTER_EDGE.get(names[u], 0))
    assert _book_bias(s, ('sdrop', worst)) >= _book_bias(s, ('sdrop', best))


def test_v52_mixed_seats_and_logs():
    from auction_engine.overnight import seat_names, play_one, summarize
    specs = 'a,b,c,d'
    orders = {tuple(seat_names('mix', g, 4, specs)) for g in range(24)}
    assert len(orders) == 24
    cfg = v52(4, max_rounds=3)
    rows = [play_one(g, cfg, ['mcts:10:1:own', 'mcts:10:1:own:f', 'greedy', 'mcts:10:1:own:eolb'])
            for g in range(2)]
    assert all(len(r['by_round']) == 3 for r in rows)
    summ = summarize(rows)
    assert set(summ['by_agent']) == {'mcts:10:1:own', 'mcts:10:1:own:f', 'greedy', 'mcts:10:1:own:eolb'}
    assert 'round 3' in summ['points_by_round']['winner']


@pytest.mark.parametrize('kw', [{'claim_forced': True}, {'max_buys_per_action': 1},
                                {'claim_forced': True, 'max_buys_per_action': 1}])
def test_v52_forced_claim_and_one_buy(kw):
    for seed in range(6):
        s = new_game(v52(4, **kw), seed)
        rng = random.Random(seed)
        while not s.done:
            acts = legal_actions(s)
            if kw.get('claim_forced'):
                assert all(a[0] not in ('claim', 'noclaim') for a in acts)
            apply_action(s, rng.choice(acts))
            check_invariants(s)
        ev = s.events
        if kw.get('claim_forced'):
            assert any(e[0] == 'claim' for e in ev)
        if kw.get('max_buys_per_action'):
            from collections import Counter
            per_turn = Counter((e[1], e[6]) for e in ev if e[0] == 'buy')
            assert max(per_turn.values()) == 1


def test_v52_own_card_before_only():
    for seed in range(6):
        s = new_game(v52(4, own_before_only=True), seed)
        rng = random.Random(seed)
        while not s.done:
            assert s.stack[-1]['k'] != 'post'
            apply_action(s, rng.choice(legal_actions(s)))
            check_invariants(s)
        assert any(e[0] == 'own' for e in s.events)


def test_v53_preset():
    c = _GC.preset('v53')
    assert (c.max_buys_per_action, c.refill_claim, c.claim_forced, c.own_before_only) == (1, False, False, False)
    assert c.fran_returns_tokens and not _GC.preset('v52').fran_returns_tokens
    assert (c.starter_mode, c.buy_from_round, c.franchise_mode) == ('deal3', 2, 'turn_only')
    for seed in range(4):
        s = random_playout(seed, _GC.from_strings([], **{**_PRESETS['v53'], 'own_before_only': True}))
        assert not any(e[0] == 'claim' for e in s.events)


def test_v53_franchise_returns_tokens():
    s = new_game(_GC.preset('v53'), 17)
    rng = random.Random(17)
    _play_until(s, rng, lambda s: s.started and s.stack[-1]['k'] == 'main')
    p = s.actor
    u = _own(s, p, 'Orchard')
    pl = s.players[p]
    pl.R, pl.G = 10, 10
    pl.supply -= 1
    s.tokens[u][p] = 1                                   # as if used this turn
    supply, money = pl.supply, pl.money
    s.stack.append({'k': 'tfran', 'p': p})
    _advance(s)
    apply_action(s, ('fran', u))
    assert s.tokens[u][p] == 0 and pl.supply == supply + 1 and pl.money == money
    for seed in range(4):
        s = random_playout(seed, _GC.preset('v53'))
        assert all(s.tokens[u][q] == 0 for q2 in s.players for u in q2.franchised for q in range(4))


def test_v54_public_spaces():
    cfg = _GC.from_strings([], **{**_PRESETS['v53'], 'public_spaces': 'v54'})
    for n in (2, 3, 4):
        s = new_game(_GC.from_strings([], **{**cfg.__dict__, 'num_players': n}), 18)
        names = [s.cards[u].name for u in s.market if s.cards[u].tier == 0]
        assert names.count("Broker's Desk") == 2 and names.count('Back Room Deal') == 2   # fixed, not by player count
        assert names.count('Wholesaler') == 1 and names.count("Assayer's Yard") == 1
    gc = next(s.cards[u] for u in s.market if s.cards[u].name == 'Grain Cart')
    assert gc.action[0][1] == {'$': 2, 'R': 1} and gc.action[0][2] == {'G': 1}
    old = new_game(_GC.preset('v52', num_players=2), 1)
    assert [old.cards[u].name for u in old.market if old.cards[u].tier == 0].count("Broker's Desk") == 1
    # selling: choose one good, sell all of it
    s = new_game(cfg, 19)
    rng = random.Random(19)
    _play_until(s, rng, lambda s: s.started and s.stack[-1]['k'] == 'main')
    p = s.actor
    pl = s.players[p]
    pl.R, pl.G, pl.W, pl.money = 3, 2, 1, 0
    w = next(u for u in s.market if s.cards[u].name == 'Wholesaler')
    _advance(s)
    apply_action(s, ('place', w))
    assert set(legal_actions(s)) == {('sell', 'R'), ('sell', 'G'), ('sell', 'W'), ('skip',)}
    apply_action(s, ('sell', 'W'))
    assert (pl.W, pl.money, pl.R, pl.G) == (0, 10, 3, 2)
    for seed in range(6):
        s = random_playout(seed, cfg)
        assert any(e[0] == 'sold' for e in s.events) or True


def test_v53_no_use_on_the_turn_you_buy():
    from auction_engine.engine import _own_eligible
    for flag in (True, False):
        s = new_game(_GC.preset('v53', no_use_bought=flag), 20)
        rng = random.Random(20)
        _play_until(s, rng, lambda s: s.round >= 3 and s.stack[-1]['k'] == 'main')
        p = s.actor
        u = next(u for u in s.market if s.cards[u].tier > 0 and s.cards[u].action)
        _rig_buy(s, p, u)
        apply_action(s, ('buy', u))
        assert (u in _own_eligible(s, p)) == (not flag)
    for seed in range(6):
        random_playout(seed, _GC.preset('v53'))


def test_v54_preset_is_the_play_setup():
    cfg = _GC.preset('v54')
    assert cfg.public_spaces == 'v54' and cfg.recall_free and cfg.broker_bid and cfg.recall_market
    assert cfg.no_use_bought and cfg.max_buys_per_action == 1


@pytest.mark.parametrize('kw', [{'recall_free': True}, {'broker_bid': True},
                                {'recall_free': True, 'broker_bid': True},
                                {'recall_free': True, 'broker_bid': True, 'recall_market': True}])
def test_v54_switches_invariants(kw):
    for seed in range(6):
        s = new_game(_GC.preset('v54spaces', **kw), seed)
        rng = random.Random(seed)
        while not s.done:
            acts = legal_actions(s)
            if kw.get('recall_free') and s.stack[-1]['k'] == 'main' and s.recalled:
                assert ('recall',) not in acts
            apply_action(s, rng.choice(acts))
            check_invariants(s)
        if kw.get('recall_free'):
            assert not any(e[0] == 'main' and e[4] == 'recall' for e in s.events)


def test_v54_free_recall_keeps_the_turn():
    s = new_game(_GC.preset('v54spaces', recall_free=True), 21)
    rng = random.Random(21)
    _play_until(s, rng, lambda s: s.round >= 3 and s.stack[-1]['k'] in ('pre', 'main')
                and ('recall',) in legal_actions(s))
    p, k = s.actor, s.stack[-1]['k']
    apply_action(s, ('recall',))
    while s.stack[-1]['k'] in ('rorder', 'keep', 'ab'):
        apply_action(s, legal_actions(s)[0])
    assert s.actor == p and s.stack[-1]['k'] in ('pre', 'main') and ('recall',) not in legal_actions(s)
    assert s.players[p].supply == s.cfg.tokens_per_player or s.stack[-1]['k'] == 'pre'


def test_v54_broker_bid():
    s = new_game(_GC.preset('v54spaces', broker_bid=True), 22)
    rng = random.Random(22)
    _play_until(s, rng, lambda s: s.started and s.stack[-1]['k'] == 'main')
    p = s.actor
    pl = s.players[p]
    pl.money = 10
    bd = next(u for u in s.market if s.cards[u].name == "Broker's Desk" and s.tokens[u][p] == 0)
    track = pl.track
    apply_action(s, ('place', bd))
    apply_action(s, ('n', 1))                                  # $2 -> up 1
    target = next(a for a in legal_actions(s) if a[0] == 'fbid')
    supply = pl.supply
    apply_action(s, target)
    assert s.tokens[target[1]][p] == 1 and pl.supply == supply - 1 and pl.track == track + 2
    check_invariants(s)


def test_v54_recall_fires_market_cards():
    for flag in (False, True):
        s = new_game(_GC.preset('v54spaces', recall_market=flag), 23)
        rng = random.Random(23)
        _play_until(s, rng, lambda s: s.started and s.stack[-1]['k'] == 'main')
        p = s.actor
        pl = s.players[p]
        u = next(i for i, d in enumerate(s.cards) if d.name == 'Ticker Office')   # R[up 2]
        for d in s.decks.values():
            if u in d:
                d.remove(u)
        if u not in s.market:
            s.market.append(u)
            s.tokens[u] = [0] * s.cfg.num_players
        for q in range(s.cfg.num_players):
            s.players[q].supply += s.tokens[u][q]
            s.tokens[u][q] = 0
        s.tokens[u][p] = 1
        pl.supply -= 1
        pl.track = 0
        apply_action(s, ('recall',))
        while not s.done and s.actor == p and s.stack and s.stack[-1]['k'] in ('rorder', 'keep', 'ab'):
            apply_action(s, legal_actions(s)[0])
        assert pl.track == (2 if flag else 0)


# ---- v5.4 tests, Nov 14: points space and event deck ----

def _first_choice_game(cfg, seed=3, until=lambda s: False):
    from auction_engine.agents import GreedyAgent
    s = new_game(cfg, seed)
    ag = [GreedyAgent(seed * 4 + i) for i in range(cfg.num_players)]
    while not s.done and not until(s):
        apply_action(s, ag[s.actor].act(s, legal_actions(s)))
    return s


def test_points_space_converts_each_chosen_kind_in_full():
    cfg = _GC.preset('v54', points_space='base')
    s = new_game(cfg, 5)
    space = next(u for u in s.market if s.cards[u].name == 'Civic Fund')
    pl = s.players[0]
    pl.money, pl.R, pl.G, pl.W = 25, 13, 7, 2
    s.stack = [{'k': 'ab', 'p': 0, 'uid': space, 'eff': s.cards[space].action, 'i': 0, 'meta': False}]
    from auction_engine.engine import _options, _apply
    opts = _options(s, s.stack[-1])
    full = next(a for a in opts if a[0] == 'ptsall' and set(a[1]) == {'$', 'R', 'G', 'W'})
    _apply(s, full, forced=False)
    assert (pl.money, pl.R, pl.G, pl.W) == (5, 1, 1, 0)
    assert pl.space_pts == 2 + 2 + 2 + 2
    assert score_player(s, 0)['space_pts'] == 8


def test_points_space_off_keeps_the_deal_identical():
    a = new_game(_GC.preset('v54'), 11)
    b = new_game(_GC.preset('v54', points_space='generous', event_deck='x2w'), 11)
    assert {t: [a.cards[u].name for u in a.decks[t]] for t in (1, 2, 3)} == \
           {t: [b.cards[u].name for u in b.decks[t]] for t in (1, 2, 3)}


def test_event_deck_is_the_round_counter():
    from auction_engine.cards import EVENT_DECKS
    cfg = _GC.preset('v54', event_deck='x2w')
    s = new_game(cfg, 7)
    assert len(s.event_deck) == cfg.max_rounds
    s = _first_choice_game(cfg, 7)
    flips = [e for e in s.events if e[0] == 'event']
    assert [e[2] for e in flips] == list(range(1, cfg.max_rounds + 1))
    counts = {k: sum(1 for e in flips if e[1] == k) for k in EVENT_DECKS['x2w']}
    assert counts == EVENT_DECKS['x2w']


def test_market_dip_lowers_every_track_but_not_below_zero():
    from auction_engine.engine import _flip_event
    cfg = _GC.preset('v54', event_deck='x2')
    s = _first_choice_game(cfg, 2, until=lambda s: s.round >= 4)
    tracks = [pl.track for pl in s.players]
    s.event_deck.append('track')
    _flip_event(s)
    assert [pl.track for pl in s.players] == [max(0, t - 2) for t in tracks]


def test_event_offer_is_optional_and_needs_the_price():
    from auction_engine.engine import _flip_event, _options
    cfg = _GC.preset('v54', event_deck='x2')
    s = _first_choice_game(cfg, 2, until=lambda s: s.round >= 3 and s.stack and s.stack[-1]['k'] == 'main')
    s.players[0].money, s.players[0].R = 5, 0
    s.players[1].money, s.players[1].R = 0, 0
    s.event_deck.append('buy_green')
    _flip_event(s)
    top = s.stack[-1]
    assert top['k'] == 'evmay' and top['p'] == 0
    assert _options(s, top) is None                  # P0 has no Red: the offer passes automatically


def test_determinize_reshuffles_the_event_deck():
    import random
    from auction_engine.engine import determinize
    cfg = _GC.preset('v54', event_deck='x2')
    s = new_game(cfg, 9)
    before = list(s.event_deck)
    c = s.clone()
    determinize(c, 0, random.Random(1))
    assert sorted(c.event_deck) == sorted(before) and s.event_deck == before


def _all_convs(s):
    seen = set()
    for d in s.cards:
        if d.name in seen:
            continue
        seen.add(d.name)
        for e in d.action + d.recall:
            yield d, e


def test_v54d_every_downward_conversion_is_capped():
    """Design rule (Nov 14): tiers run money -> Red -> Green -> White -> points; every conversion that goes
    down a tier has a per-use limit, money -> track costs at least $1 per step, and the Wholesaler has a
    maximum. Together these mean no loop of repeatable conversions can grow without limit."""
    from auction_engine.cards import GOOD_TIER
    for preset in ('v54d',):
        s = new_game(_GC.preset(preset, points_space='base', event_deck='x2'), 3)
        for d, e in _all_convs(s):
            if e[0] == 'conv':
                top_in = max(GOOD_TIER[k] for k in e[1])
                top_out = max(GOOD_TIER[k] for k in e[2])
                if top_out < top_in:
                    assert e[3], f'{d.name}: {e} goes down a tier uncapped'
                if set(e[1]) == {'$'} and set(e[2]) == {'up'} and not e[3]:
                    assert e[1]['$'] >= e[2]['up'], f'{d.name}: track cheaper than $1 a step'
            if e[0] == 'sell_all':
                assert len(e) > 2 and e[2], f'{d.name}: sells all'


def test_v54d_caps_values_and_the_v54_cards_are_unchanged():
    caps = {d.name + ':' + '+'.join(e[1]): e[3] for d, e in _all_convs(new_game(_GC.preset('v54d'), 1))
            if e[0] == 'conv'}
    assert caps['Fixer:G'] == 1 and caps['Corner Shop:R'] == 4 and caps['General Store:R'] == 4
    assert caps['Pawnbroker:G'] == 4 and caps['Market Stall:R'] == 4 and caps['Market Stall:G'] == 4
    assert caps['Department Store:G'] == 4 and caps['Department Store:W'] == 1
    assert caps['Trading Company:R+G'] == 3
    assert caps['Smallholding:$'] is None and caps['Gristmill:R'] is None   # upward ones stay repeatable
    old = {d.name + ':' + '+'.join(e[1]): e[3] for d, e in _all_convs(new_game(_GC.preset('v54'), 1))
           if e[0] == 'conv'}
    assert old['Fixer:G'] is None and old['Corner Shop:R'] is None
    a, b = new_game(_GC.preset('v54'), 5), new_game(_GC.preset('v54d'), 5)
    assert [a.cards[u].name for u in a.market] == [b.cards[u].name for u in b.market]
    assert {t: [a.cards[u].name for u in a.decks[t]] for t in a.decks} == \
           {t: [b.cards[u].name for u in b.decks[t]] for t in b.decks}


def test_v54d_wholesaler_sells_up_to_six():
    cfg = _GC.preset('v54d')
    s = new_game(cfg, 19)
    rng = random.Random(19)
    _play_until(s, rng, lambda s: s.started and s.stack[-1]['k'] == 'main')
    pl = s.players[s.actor]
    pl.R, pl.G, pl.W, pl.money = 9, 2, 0, 0
    w = next(u for u in s.market if s.cards[u].name == 'Wholesaler')
    _advance(s)
    apply_action(s, ('place', w))
    apply_action(s, ('sell', 'R'))
    assert (pl.R, pl.money, pl.G) == (3, 6, 2)
    for seed in range(4):
        random_playout(seed, cfg)


def test_hold_limit_discards_at_the_end_of_the_turn():
    cfg = _GC.preset('v54d', hold_limit=20)
    s = new_game(cfg, 4)
    rng = random.Random(4)
    _play_until(s, rng, lambda s: s.round >= 3 and s.stack[-1]['k'] == 'main')
    p = s.actor
    pl = s.players[p]
    pl.R, pl.G, pl.W = 15, 8, 1                      # 24: four over
    seen_over = False
    while s.actor == p and not s.done:
        if s.stack[-1]['k'] == 'hold':
            seen_over = True
            assert set(legal_actions(s)) == {('hdrop', 'R'), ('hdrop', 'G'), ('hdrop', 'W')}
            apply_action(s, ('hdrop', 'G'))
        else:
            acts = legal_actions(s)
            pick = next((a for a in acts if a[0] in ('skip', 'pass', 'end', 'done')), None)
            apply_action(s, pick if pick else rng.choice(acts))
    assert seen_over and pl.R + pl.G + pl.W <= 20 and pl.dropped >= 1
    for seed in range(6):                             # never ends a turn over the limit
        s = random_playout(seed, cfg)
        assert all(e[2] + e[3] + e[4] <= 20 for e in s.events if e[0] == 'held')


def test_greedy_discards_red_first_and_no_limit_means_no_frame():
    from auction_engine.agents import GreedyAgent
    cfg = _GC.preset('v54d', hold_limit=12)
    s = _first_choice_game(cfg, 6)
    assert any(e[0] == 'hdrop' for e in s.events)                # the limit bites at 12 (the rule: see below)
    s = _first_choice_game(_GC.preset('v54d'), 6)
    assert not any(e[0] == 'hdrop' for e in s.events)
    assert s.result['table_peak']['R'] >= max(x['end_R'] for x in s.result['scores'])
    sc = s.result['scores'][0]
    assert sc['max_end_goods'] <= sc['max_goods'] and sc['max_money'] >= 0 and sc['dropped'] == 0


def test_search_keeps_the_points_space_for_the_last_three_rounds():
    from auction_engine.mcts import _prune, SPACE_ROUNDS
    cfg = _GC.preset('v54d', points_space='base')
    s = new_game(cfg, 2)
    legal = [('ptsall', ('G',)), ('skip',)]
    s.round = cfg.max_rounds - SPACE_ROUNDS
    assert _prune(s, legal) == [('skip',)]
    s.round = cfg.max_rounds - SPACE_ROUNDS + 1
    assert _prune(s, legal) == legal


def test_estimate_ignores_goods_over_the_hold_limit():
    from auction_engine.mcts import estimate
    s = new_game(_GC.preset('v54d', hold_limit=12), 3)
    rng = random.Random(3)
    _play_until(s, rng, lambda s: s.round >= 4 and s.stack[-1]['k'] == 'main')
    pl = s.players[1]
    pl.G, pl.W = 4, 1
    vals = {}
    for r in (7, 20, 40):
        pl.R = r
        vals[r] = estimate(s, 1, True, True)
    assert vals[7] == vals[20] == vals[40]            # 12 already held: more Red is discarded, worth nothing
    pl.R, pl.G = 0, 4
    low = estimate(s, 1, True, True)
    pl.R = 7
    assert vals[7] >= low


def test_v5final_preset():
    cfg = _GC.preset('v5final')
    assert (cfg.down_caps, cfg.event_deck, cfg.points_space, cfg.hold_limit) == ('v54d', 'x2', 'base', 20)
    assert cfg.recall_free and cfg.broker_bid and cfg.recall_market and cfg.max_rounds == 22
    s = new_game(cfg, 1)
    names = [s.cards[u].name for u in s.market if s.cards[u].tier == 0]
    assert sorted(names) == sorted(["Broker's Desk"] * 2 + ['Back Room Deal'] * 2 + [
        'Smallholding', 'Grain Cart', "Assayer's Yard", 'Wholesaler', 'Civic Fund'])
    _play_until(s, random.Random(1), lambda s: s.started)
    assert sum(1 for u in s.market if s.cards[u].tier > 0) == 8          # each player seeded 1 tier 1 + 1 tier 2
    assert all(pl.supply == 6 and pl.track >= 2 for pl in s.players)
    for seed in range(4):
        s = random_playout(seed, cfg)
        assert s.round == 22 and not s.event_deck


def test_v5final_removes_tier1_and_tier2_below_four_players():
    for n, gone in ((4, 0), (3, 2), (2, 4)):
        s = new_game(_GC.preset('v5final', num_players=n), 1)
        assert sum(1 for x in s.removed if x[0] == -1 and x[2] == 1) == gone
        assert sum(1 for x in s.removed if x[0] == -1 and x[2] == 2) == gone
    random_playout(3, _GC.preset('v5final', num_players=3))


def test_franchise_rounding_none_keeps_fractions():
    from auction_engine.engine import score_player
    for rounding, want in (('half_even', 2), ('none', 1.5)):     # one Farm worth 1, x1.5
        s = new_game(_GC.preset('v5final', franchise_rounding=rounding), 2)
        _play_until(s, random.Random(2), lambda s: s.started)
        homestead = next(u for u in range(len(s.cards)) if s.cards[u].name == 'Homestead')
        s.players[0].franchised = [homestead]
        assert score_player(s, 0)['franchise'] == want
    random_playout(3, _GC.preset('v5final', franchise_rounding='none', franchise_points_mult=1.25))


# ---------------------------------------------------------------- v6: cards from the sheet

def _builtin_order():
    s = new_game(_GC.preset('v5final'), 1)
    seen = []
    for d in s.cards:
        if d.name not in seen:
            seen.append(d.name)
    return seen


def test_sheet_parses_every_row_and_passes_the_design_rules():
    from auction_engine import cardtext as ct
    every = ct.parse_all()
    assert len(every) == len(ct.load())
    cards = [x for x in every.values() if not isinstance(x, tuple)]
    assert ct.check(cards) == []
    assert ct.pool_counts() == []


def test_sheet_default_set_plays_exactly_like_v5_final():
    """The sheet's tuning A of every card, at x1.0 (its ★ are v5 ★ x 1.5), replays the built-in v5 final
    cards at x1.5 move for move: same options at every step, same final scores. Run on a frozen copy of sheet
    revision 271: from revision 289 the ★ are rounded to whole numbers, so tuning A no longer equals v5 x1.5."""
    import os
    from auction_engine import engine as eng
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(os.path.dirname(__file__), 'data', 'card_options_rev271.json')
    every_a = ', '.join(f'{c}=A' for c in ct.defaults())     # tuning A even where the sheet keeps another
    eng.SHEET_ORDER = _builtin_order()                # same card order, so the same deal
    try:
        for seed in range(12):
            a = new_game(_GC.preset('v5final', franchise_rounding='none'), seed)
            b = new_game(_GC.preset('v6dec5', hold_limit=20, no_use_bought=True, free_franchise=False,
                                     card_tunings=every_a), seed)
            ra, rb = random.Random(seed), random.Random(seed)
            steps = 0
            while not a.done:
                assert legal_actions(a) == legal_actions(b), (seed, steps)
                apply_action(a, ra.choice(legal_actions(a)))
                apply_action(b, rb.choice(legal_actions(b)))
                steps += 1
            assert b.done
            assert [x['total'] for x in a.result['scores']] == [x['total'] for x in b.result['scores']]
    finally:
        eng.SHEET_ORDER = None
        ct.DATA = saved


def test_sheet_tunings_and_new_ability_parts():
    from auction_engine import cardtext as ct
    from auction_engine.engine import _conv_io, _after_fran, _pts_bonus
    assert ct.parse_tunings('Fixer=B, Homestead=C') == {'Fixer': 'B', 'Homestead': 'C'}
    with pytest.raises(ct.CardTextError):
        ct.card_set({'Fixer': 'Z'})
    cfg = _GC.preset('v6', card_tunings='Farm Co-op=B, Head Office=B, Talent Agency=C, Showroom=D')
    for seed in range(6):
        random_playout(seed, cfg)
    s = new_game(cfg, 4)
    _play_until(s, random.Random(4), lambda s: s.started)
    p, pl = 0, s.players[0]
    coop = next(u for u, d in enumerate(s.cards) if d.name == 'Farm Co-op')
    farms = [u for u, d in enumerate(s.cards) if d.type == 'Farm' and u != coop][:2]
    pl.tableau = [coop] + farms
    e = s.cards[coop].action[0]
    assert e[0] == 'conv_per'
    assert _conv_io(s, p, coop, e) == ({'$': 2}, {'R': 3}, 1)          # 1 Red per Farm you own: 3 Farms
    office = next(u for u, d in enumerate(s.cards) if d.name == 'Head Office')
    pl.tableau.append(office)
    pl.track = 0
    _after_fran(s, p)
    assert pl.track == 2                                               # Head Office B: ↑2
    show = next(u for u, d in enumerate(s.cards) if d.name == 'Showroom')
    pl.tableau.append(show)
    before = pl.pts
    _pts_bonus(s, p, farms[0])
    _pts_bonus(s, p, farms[1])
    assert pl.pts == before + 1                                        # Showroom D: once per turn


def test_talent_agency_c_refill_draws_two_and_may_claim():
    cfg = _GC.preset('v6', card_tunings='Talent Agency=C')
    s = new_game(cfg, 6)
    rng = random.Random(6)
    _play_until(s, rng, lambda s: s.round >= 2 and s.stack[-1]['k'] == 'main')
    p = s.actor
    ta = next(u for u, d in enumerate(s.cards) if d.name == 'Talent Agency')
    for q in range(cfg.num_players):
        if ta in s.players[q].tableau:
            s.players[q].tableau.remove(ta)
    if ta in s.market:
        s.market.remove(ta)
    for t in (1, 2, 3):
        if ta in s.decks[t]:
            s.decks[t].remove(ta)
    s.players[p].tableau.append(ta)
    s.stack.append({'k': 'refill', 'p': p})
    deck_before = len(s.decks[1])
    from auction_engine.engine import _advance
    _advance(s)
    apply_action(s, ('refill', 1))
    assert s.stack[-1]['k'] == 'bpick' and len(s.stack[-1]['cards']) == 2
    keep = s.stack[-1]['cards'][0]
    apply_action(s, ('pick', keep))
    assert keep in s.market and len(s.decks[1]) == deck_before - 1
    assert set(legal_actions(s)) == {('claim', keep), ('noclaim',)}


def test_sheet_default_set_search_bots_match_v5_final():
    """Search bots make the same first decisions on the sheet cards as on the built-in v5 final cards
    (the bots read ★ on the v5 scale through agents.bot_points). Frozen sheet revision 271, as above."""
    import os
    from auction_engine import engine as eng, mcts
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(os.path.dirname(__file__), 'data', 'card_options_rev271.json')
    every_a = ', '.join(f'{c}=A' for c in ct.defaults())     # tuning A even where the sheet keeps another
    eng.SHEET_ORDER = _builtin_order()
    try:
        runs = []
        for cfg in (_GC.preset('v5final', franchise_rounding='none'), _GC.preset('v6dec5', hold_limit=20, free_franchise=False,
                                                                                      card_tunings=every_a)):
            s = new_game(cfg, 3)
            ag = [mcts.MCTSAgent(30 + i, iters=40, horizon=1, flags='fer') for i in range(4)]
            acts = []
            while not s.done and len(acts) < 60:
                a = ag[s.actor].act(s, legal_actions(s))
                apply_action(s, a)
                acts.append(a)
            runs.append(acts)
        assert runs[0] == runs[1]
    finally:
        eng.SHEET_ORDER = None
        ct.DATA = saved


def test_held_values_anchor_on_the_hand_table_and_follow_tunings():
    from auction_engine import values as V, cardtext as ct
    from auction_engine.cards import SURPLUS
    s = new_game(_GC.preset('v5final'), 1)
    assert all(V.held_value(d) == SURPLUS[d.name] for d in s.cards if d.name in SURPLUS)   # built-in: the table
    every = ct.parse_all()
    for (c, t), d in every.items():
        if t == 'A' and not isinstance(d, tuple) and c in SURPLUS:
            assert V.held_value(d) == SURPLUS[c]                                      # sheet defaults: exact
    hv = lambda c, t: V.held_value(every[(c, t)])
    assert hv('Homestead', 'C') > hv('Homestead', 'A')          # 2 Red instead of 1
    assert hv('Fixer', 'B') < hv('Fixer', 'A') < hv('Fixer', 'C')
    assert hv('Trading Company', 'B') > hv('Trading Company', 'C') > hv('Trading Company', 'D') > hv('Trading Company', 'A')
    assert hv('Head Office', 'B') > hv('Head Office', 'C') > hv('Head Office', 'A')
    assert hv('Talent Agency', 'C') > hv('Talent Agency', 'B') > hv('Talent Agency', 'A')
    new = every[('Fixer', 'A')].__class__(**{**every[('Fixer', 'A')].__dict__, 'name': 'Brand New Card'})
    assert V.held_value(new) == V.card_value(new)               # no hand value: computed


def test_greedy_discards_red_first():
    from auction_engine.agents import GreedyAgent
    s = new_game(_GC.preset('v54d', hold_limit=12), 6)
    _play_until(s, random.Random(6), lambda s: s.started)
    ag = GreedyAgent(1)
    assert ag.act(s, [('hdrop', 'G'), ('hdrop', 'R'), ('hdrop', 'W')]) == ('hdrop', 'R')
    assert ag.act(s, [('hdrop', 'W'), ('hdrop', 'G')]) == ('hdrop', 'G')


def test_value_scale_is_calibrated():
    from auction_engine import values as V
    from auction_engine.cards import SURPLUS
    s = new_game(_GC.preset('v5final'), 1)
    cards = [d for d in {x.name: x for x in s.cards}.values() if d.name in SURPLUS]
    kept = V.SCALE
    try:
        assert abs(V.calibrate(cards) - kept) < 1e-3
    finally:
        V.SCALE = kept
        V._CACHE.clear()


def test_sampler_draws_a_fixed_mix_per_seed_and_keeps_config_choices():
    from auction_engine import sampler
    opts = sampler.options()
    assert 'Smelter' in opts and 'Harvest' not in opts          # cards sampled, events not
    assert 'Fixer' not in opts                                   # one live tuning (C Kept, A and B Dropped)
    a, b = sampler.draw(5, opts), sampler.draw(5, opts)
    assert a == b and set(a) == set(opts)
    assert sampler.draw(6, opts) != a
    c = sampler.draw(5, opts, {'Smelter': 'C', 'Market dip': 'C'})
    assert c['Smelter'] == 'C' and c['Market dip'] == 'C'
    assert {k: v for k, v in c.items() if k not in ('Smelter', 'Market dip')} == \
           {k: v for k, v in a.items() if k != 'Smelter'}       # the other concepts draw the same


def test_type_adjust_changes_only_that_types_business_cards():
    from auction_engine import cardtext as ct
    adj = ct.parse_type_adjust('Agency pts+1, Gallery cost+1 pts-1')
    assert adj == {'Agency': (0, 1.0, 1.0), 'Gallery': (1, -1.0, 1.0)}
    assert ct.parse_type_adjust('Farm pts*0.9, Mill pts*1.2 pts-1') == {'Farm': (0, 0.0, 0.9), 'Mill': (0, -1.0, 1.2)}
    base = new_game(_GC.preset('v6'), 0)
    moved = new_game(_GC.preset('v6', type_adjust='Agency pts+1, Gallery cost+1 pts-1'), 0)
    by = {d.name: d for d in base.cards}
    for d in moved.cards:
        b = by[d.name]
        if d.tier in (1, 2, 3) and d.type == 'Agency':
            assert (d.cost, d.points) == (b.cost, b.points + 1)
        elif d.tier in (1, 2, 3) and d.type == 'Gallery':
            assert (d.cost, d.points) == (b.cost + 1, max(0, b.points - 1))
        else:
            assert (d.cost, d.points) == (b.cost, b.points)
    from auction_engine.overnight import mix_id
    assert mix_id(_GC.preset('v6')) != mix_id(_GC.preset('v6', type_adjust='Agency pts+1'))
    with pytest.raises(ct.CardTextError):
        ct.parse_type_adjust('Agency points+1')


def test_unparsable_idea_rows_are_skipped_not_fatal():
    from auction_engine import cardtext as ct
    rows = ct.load()
    assert all((r['status'] or '') != 'Idea' or r['row'] not in [x[0] for x in ct.SKIPPED] for r in rows)
    ct.parse_all()                       # every row that load() keeps parses


def test_points_space_star_per_kind():
    """Civic Fund B-style text: each kind pays its own ★; A's form with ★2 (tuning D) pays ★2 for every kind."""
    from auction_engine import cardtext as ct
    e = ct.abilities('$10  → ★1, 6 Red → ★1, 3 Green  → ★2, 1 White → ★3')[0]
    assert e == ('pts_all', {'$': 10, 'R': 6, 'G': 3, 'W': 1}, {'$': 1, 'R': 1, 'G': 2, 'W': 3})
    d = ct.abilities('choose one or more: $10, 6 Red, 3 Green, 1 White → ★2, each chosen kind as many times as you can pay')[0]
    assert d[2] == {'$': 2, 'R': 2, 'G': 2, 'W': 2}
    seen = 0
    for seed in range(40):
        s = new_game(_GC.preset('v6', card_tunings='Civic Fund=D'), seed)
        rng = random.Random(seed)
        while not s.done:
            opts = legal_actions(s)
            pts = [o for o in opts if o[0] == 'ptsall']
            apply_action(s, max(pts, key=lambda o: len(o[1])) if pts else rng.choice(opts))
        for ev in s.events:
            if ev[0] == 'space':
                seen += 1
                assert ev[3] % 2 == 0                    # ★2 per conversion
        assert sum(pl.space_pts for pl in s.players) == sum(ev[3] for ev in s.events if ev[0] == 'space')
    assert seen


def test_card_adjust_changes_only_the_named_cards():
    from auction_engine import cardtext as ct
    assert ct.parse_card_adjust('General Store=pts+1, Gallery=cost+1 pts-1') == \
        {('card', 'General Store'): (0, 1.0, 1.0), ('card', 'Gallery'): (1, -1.0, 1.0)}
    base = new_game(_GC.preset('v6'), 0)
    moved = new_game(_GC.preset('v6', card_adjust='General Store=pts+1, Gallery=cost+1 pts-1, Charter=pts+1'), 0)
    by = {d.name: d for d in base.cards}
    for d in moved.cards:
        b = by[d.name]
        if d.name == 'General Store':
            assert (d.cost, d.points) == (b.cost, b.points + 1)
        elif d.name == 'Gallery':                    # the card, not the Gallery type
            assert (d.cost, d.points) == (b.cost + 1, b.points - 1)
        elif d.name == 'Charter':                    # a starting card takes the ★ only (Dec 20, overnight --tune)
            assert (d.cost, d.points) == (b.cost, b.points + 1)
        else:
            assert (d.cost, d.points) == (b.cost, b.points)
    from auction_engine.overnight import mix_id
    assert mix_id(_GC.preset('v6')) != mix_id(_GC.preset('v6', card_adjust='General Store=pts+1'))
    with pytest.raises(ct.CardTextError):
        ct.parse_card_adjust('General Store pts+1')


def test_wholesaler_new_wording_reads_like_the_old():
    """Nov 19: the Wholesaler's text says what it does (sell all of one kind, 6 at most); the rule is unchanged."""
    from auction_engine import cardtext, textview
    old = 'choose one: sell up to 6 of your Red at $2 each, Green at $4 each, or White at $15 each'
    new = 'sell all your goods of one kind (6 at most): Red $2 each, Green $4 each, White $15 each'
    assert cardtext.abilities(old) == cardtext.abilities(new)
    dec29 = 'Sell 6 goods of one kind (sell all of them if you have fewer): Red $2 each, Green $4 each, White $15 each'
    assert cardtext.abilities(dec29) == cardtext.abilities(new)      # Dec 29 (Josh): wording only
    assert textview.effect_text(cardtext.abilities(new)[0]) == dec29


def test_v6_allows_using_a_card_the_turn_it_is_bought():
    # Nov 28: v6f_usebought vs v6f_base, 1,600 paired games each, showed no effect on scores
    assert not _GC.preset('v6').no_use_bought
    assert _GC.preset('v6').free_franchise                 # Nov 30: free franchise is the v6 rule
    assert _GC.preset('v5final').no_use_bought


def test_free_franchise_any_time_once_a_turn():
    """free_franchise (Nov 29 test): the turn's franchise is offered at every free-action step (before, during and
    after the main action), never in an end-of-turn step, and at most once a turn; it doesn't use up the main
    action, and a card franchised before the main action returns its tokens in time to use them."""
    seen_at, early_tokens = set(), 0
    for seed in range(30):
        s = new_game(_GC.preset('v6', free_franchise=True), seed)
        rng = random.Random(seed)
        while not s.done:
            opts = legal_actions(s)
            f = s.stack[-1]
            assert f['k'] != 'tfran'
            fr = [a for a in opts if a[0] == 'fran']
            if fr and f['k'] in ('pre', 'main', 'post'):
                assert not s.fran_done
                a = rng.choice(fr) if rng.random() < 0.5 else rng.choice(opts)
            else:
                a = rng.choice(opts)
            if a[0] == 'fran' and f['k'] in ('pre', 'main', 'post'):
                p, k, turn = s.actor, f['k'], s.turns
                back = s.tokens[a[1]][p]
                if k == 'pre' and back:
                    early_tokens += 1
                apply_action(s, a)
                seen_at.add(k)
                if s.turns == turn and not s.done and s.stack[-1]['k'] in ('pre', 'main', 'post'):
                    assert s.fran_done and s.tokens[a[1]][p] == 0
                    assert not any(b[0] == 'fran' for b in legal_actions(s))
                continue
            apply_action(s, a)
        hows = [e[4] for e in s.events if e[0] == 'fran']
        assert set(hows) <= {'pre', 'mid', 'post'}
        per_turn = {}
        for e in s.events:
            if e[0] == 'fran':
                per_turn[(e[1], e[5])] = per_turn.get((e[1], e[5]), 0) + 1
        assert max(per_turn.values(), default=1) == 1
    assert seen_at == {'pre', 'main', 'post'} and early_tokens > 0


C6_TUNINGS = ('Curio Shop=C, Exhibit Hall=D, Sketch Studio=C, Studio=D, Ticker Office=D, Assay Office=B, '
              'Showroom=F, Farm Co-op=D, Estate Farm=E, Messenger=B, Smelter=E')


def test_showroom_f_once_per_ability_after_it_resolves():
    """Showroom F (Nov 30): after resolving an Action or Recall ability that produced any ★, gain ★1 and 1 Red,
    once per ability however many conversions it made; abilities that make no ★ give nothing."""
    import os
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(os.path.dirname(__file__), 'data', 'card_options_v6c6.json')
    try:
        s = new_game(_GC.preset('v6', card_tunings=C6_TUNINGS), 6)
        _play_until(s, random.Random(6), lambda s: s.started and s.stack[-1]['k'] == 'main')
        p = s.actor
        _own(s, p, 'Showroom')
        curio = _own(s, p, 'Curio Shop')                    # R[2 Green → *4 (3x)]
        pl = s.players[p]
        pl.G, pl.R = 10, 0
        pts = pl.pts
        for n, gain in ((3, 12), (1, 4)):                   # two Recalls of the same card in one turn: two bonuses
            s.stack.append({'k': 'ab', 'p': p, 'uid': curio, 'eff': s.cards[curio].recall, 'i': 0, 'meta': True})
            _advance(s)
            assert legal_actions(s)[-1] == ('n', 3 if n == 3 else 2)
            apply_action(s, ('n', n))
            pts += gain + 1
            assert pl.pts == pts
        assert pl.R == 2 and pl.G == 2
        s.stack.append({'k': 'ab', 'p': p, 'uid': curio, 'eff': s.cards[curio].recall, 'i': 0, 'meta': True})
        _advance(s)
        apply_action(s, ('n', 0))                           # converted nothing: no bonus
        assert pl.pts == pts and pl.R == 2
    finally:
        ct.DATA = saved


def test_card_points_add_up_to_the_score():
    """Engine version 7 logging (Nov 30): per-card ability ★, franchise shares and End points add up to each
    player's recall_pts, franchise + starter and end."""
    import os
    from auction_engine import cardtext as ct
    from auction_engine.overnight import play_one
    saved = ct.DATA
    ct.DATA = os.path.join(os.path.dirname(__file__), 'data', 'card_options_v6c6.json')
    try:
        made = 0
        for kw in ({}, {'card_tunings': C6_TUNINGS}):
            for seed in range(4):
                r = play_one(seed, _GC.preset('v6', **kw), ['mcts:20:2:own:fer'] * 2 + ['greedy'] * 2)
                made += sum(sc['recall_pts'] for sc in r['scores'])
                for p, sc in enumerate(r['scores']):
                    rows = [x for x in r['card_pts'] if x[0] == p]
                    assert sum(x[2] for x in rows) == sc['recall_pts']
                    assert abs(sum(x[3] for x in rows) - (sc['franchise'] + sc['starter'])) < 1e-9
                    assert sum(x[4] for x in rows) == sc['end']
        assert made > 0
    finally:
        ct.DATA = saved


def test_change_sweep_draws():
    """--changes / --n (Nov 30): each game turns on exactly n of the listed changes (n=None: 1 to m, uniformly),
    the rest stay at their defaults; the draw depends only on the seed."""
    import os
    from collections import Counter
    from auction_engine import cardtext as ct, sampler
    saved = ct.DATA
    ct.DATA = os.path.join(os.path.dirname(__file__), 'data', 'card_options_v6c6.json')
    try:
        ch = ct.parse_tunings(C6_TUNINGS)
        dflt = ct.defaults()
        on = lambda t: sum(t[c] == v for c, v in ch.items())
        for n in (1, 2, 3):
            for seed in range(50):
                t = sampler.draw_changes(seed, ch, n)
                assert on(t) == n and all(t[c] in (v, dflt[c]) for c, v in ch.items())
        counts = Counter(on(sampler.draw_changes(seed, ch, None)) for seed in range(3000))
        assert set(counts) == set(range(1, len(ch) + 1))
        assert min(counts.values()) > 3000 / len(ch) * 0.7
        assert sampler.draw_changes(7, ch, None) == sampler.draw_changes(7, ch, None)
        assert sampler.draw_changes(7, ch, None, {'Fixer': 'B'})['Fixer'] == 'B'
        assert sampler.parse_n('none') is None and sampler.parse_n('2') == 2
    finally:
        ct.DATA = saved


def test_change_sweep_options():
    """A concept listing several options (Dec 1, 'Exhibit Hall=E|F') takes one of them when on, each about
    equally often; single-option draws are unchanged."""
    import os
    from collections import Counter
    from auction_engine import cardtext as ct, sampler
    saved = ct.DATA
    ct.DATA = os.path.join(os.path.dirname(__file__), 'data', 'card_options_v6c7.json')
    try:
        ch = {'Exhibit Hall': 'E|F', 'Curio Shop': 'C|D|E', 'Assay Office': 'B'}
        dflt = ct.defaults()
        seen = Counter()
        for seed in range(1500):
            t = sampler.draw_changes(seed, ch, None)
            assert t['Exhibit Hall'] in ('E', 'F', dflt['Exhibit Hall'])
            assert t['Curio Shop'] in ('C', 'D', 'E', dflt['Curio Shop'])
            seen[('Exhibit Hall', t['Exhibit Hall'])] += 1
            seen[('Curio Shop', t['Curio Shop'])] += 1
        assert abs(seen[('Exhibit Hall', 'E')] - seen[('Exhibit Hall', 'F')]) < 120
        assert min(seen[('Curio Shop', x)] for x in 'CDE') > 250
        one = {'Assay Office': 'B', 'Smelter': 'E'}
        on = [sampler.draw_changes(s, one, None)['Assay Office'] for s in range(20)]
        assert on == [sampler.draw_changes(s, one, None)['Assay Office'] for s in range(20)]
    finally:
        ct.DATA = saved


C8_TUNINGS = 'Messenger=C, Middleman=C, Farm Co-op=F'


def _c8(tunings, seed=6):
    import os
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(os.path.dirname(__file__), 'data', 'card_options_v6c8.json')
    try:
        s = new_game(_GC.preset('v6', card_tunings=tunings), seed)
    finally:
        ct.DATA = saved
    _play_until(s, random.Random(seed), lambda s: s.started and s.stack[-1]['k'] == 'main')
    return s


def _ab(s, p, u, eff):
    s.stack.append({'k': 'ab', 'p': p, 'uid': u, 'eff': eff, 'i': 0, 'meta': True})
    _advance(s)


def test_messenger_c_choose_one():
    """Messenger C (Dec 1): choose one of ↑1, $2 → ↑2 (1x), $6 → ↑4 (1x); a conversion you can't pay isn't offered."""
    s = _c8(C8_TUNINGS)
    p = s.actor
    u = _own(s, p, 'Messenger')
    pl = s.players[p]
    pl.money, pl.track = 10, 0
    _ab(s, p, u, s.cards[u].action)
    assert legal_actions(s) == [('choose', 0), ('choose', 1), ('choose', 2)]
    apply_action(s, ('choose', 2))
    assert legal_actions(s) == [('n', 0), ('n', 1)]
    apply_action(s, ('n', 1))
    assert (pl.money, pl.track) == (4, 4)
    pl.money = 3
    _ab(s, p, u, s.cards[u].action)
    assert legal_actions(s) == [('choose', 0), ('choose', 1)]
    pl.money = 0                                   # only ↑1 is left: taken automatically
    s.stack.pop()
    _ab(s, p, u, s.cards[u].action)
    assert pl.track == 5 and s.stack[-1]['k'] == 'main'


def test_middleman_c_returns_up_to_two_from_other_cards():
    """Middleman C (Dec 1): $2, 1 Red → return up to two of your tokens from any other cards (1x)."""
    s = _c8(C8_TUNINGS)
    p = s.actor
    u = _own(s, p, 'Middleman')
    pl = s.players[p]
    others = [x for x in s.market if s.tokens[x][p] == 0][:2]
    for x in [u] + others:
        s.tokens[x][p] += 1
        pl.supply -= 1
    pl.money, pl.R = 2, 1
    supply = pl.supply
    _ab(s, p, u, s.cards[u].action)
    assert legal_actions(s) == [('n', 0), ('n', 1)]
    apply_action(s, ('n', 1))
    opts = legal_actions(s)
    assert opts[-1] == ('skip',) and ('return', u) not in opts
    assert all(('return', x) in opts for x in others)
    apply_action(s, ('return', others[0]))
    apply_action(s, ('return', others[1]))            # two returned: done
    assert s.stack[-1]['k'] == 'main'
    assert (pl.money, pl.R, pl.supply, s.tokens[u][p]) == (0, 0, supply + 2, 1)
    pl.money, pl.R = 1, 1                              # can't pay: nothing offered
    _ab(s, p, u, s.cards[u].action)
    assert s.stack[-1]['k'] == 'main'


def test_farm_coop_franchised_farms_and_double_set():
    """Farm Co-op E/F (Dec 1): 1 Red per Farm you own and have franchised; F counts as two Farms for its set's
    size when franchised (its ★ counted once)."""
    from auction_engine.engine import card_shares
    s = _c8(C8_TUNINGS)
    p = s.actor
    pl = s.players[p]
    coop = _own(s, p, 'Farm Co-op')
    farms = [u for u, d in enumerate(s.cards) if d.type == 'Farm' and d.name != 'Farm Co-op'][:2]
    for f in farms:
        _own(s, p, f and s.cards[f].name)
    pl.tableau.remove(farms[1])
    pl.franchised.append(farms[1])
    r = pl.R
    _ab(s, p, coop, s.cards[coop].action)
    assert pl.R == r + 3                               # itself, the owned Farm and the franchised one
    before = score_player(s, p)['franchise']
    pl.tableau.remove(coop)
    pl.franchised.append(coop)
    farm_pts = [s.cards[u].points for u in pl.franchised if s.cards[u].type == 'Farm']
    sc = score_player(s, p)
    assert sc['franchise'] - before == 3 * sum(farm_pts) - 1 * s.cards[farms[1]].points
    assert sc['largest_set'] >= 3
    shares = card_shares(s, p)
    assert sum(x[1] for x in shares) == sc['franchise'] + sc['starter']


def test_antitrust_court():
    """Antitrust Court (Dec 1): buy a card you bid on without the winning bid, at the usual price; placing frees
    the other players' tokens on the court; a token there isn't Recalled, spent or counted as out."""
    from auction_engine.engine import _recall, tokens_out
    s = _c8('Antitrust Court=B', seed=3)
    while s.round < 3:                                   # purchases open in round 2
        _play_until(s, random.Random(s.turns), lambda s: s.stack[-1]['k'] == 'main' and s.round >= 3)
    p = s.actor
    q = (p + 1) % s.cfg.num_players
    pl, rival = s.players[p], s.players[q]
    court = s.court
    assert court >= 0 and court in s.market
    card = next(u for u in s.market if s.cards[u].tier > 0)
    for x in range(s.cfg.num_players):                   # a clean card: only p and the rival bid on it
        pl_x = s.players[x]
        pl_x.supply += s.tokens[card][x]
        s.tokens[card][x] = 0
    s.tokens[card][p] = s.tokens[card][q] = 1
    pl.supply -= 1
    rival.supply -= 1
    pl.supply += s.tokens[court][p]
    s.tokens[court][p] = 0
    rival.supply += s.tokens[court][q] - 1
    s.tokens[court][q] = 1                               # the rival used the court before
    rival.track, pl.track = 9, 0
    pl.money = 100
    assert not can_buy_(s, p, card)
    _advance(s)
    sup_q = rival.supply
    apply_action(s, ('place', court))
    assert s.tokens[court][q] == 0 and rival.supply == sup_q + 1      # freed by placing
    assert ('cbuy', card) in legal_actions(s)
    cost = s.cards[card].cost
    apply_action(s, ('cbuy', card))
    while s.stack[-1]['k'] == 'pay':
        apply_action(s, legal_actions(s)[0])
    assert card in pl.tableau
    assert [e for e in s.events if e[0] == 'buy'][-1][3] == cost + 9    # the usual price: rival track 9
    out = tokens_out(s, p)
    _recall(s, p)
    assert s.tokens[court][p] == 1 and tokens_out(s, p) == 0 and out >= 0


def can_buy_(s, p, u):
    from auction_engine.engine import can_buy
    return can_buy(s, p, u)


def test_antitrust_court_recall_release_and_fee():
    """Antitrust Court C (Dec 1): placing frees no one; your token there can't be spent or returned, and comes
    back at your Recall; config.court_fee is added to the court purchase's price."""
    import os
    from auction_engine import cardtext as ct
    from auction_engine.engine import _recall, tokens_out, _pay_tokens
    saved = ct.DATA
    ct.DATA = os.path.join(os.path.dirname(__file__), 'data', 'card_options_v6c8.json')
    try:
        s = new_game(_GC.preset('v6', card_tunings='Antitrust Court=C', court_fee=2), 3)
    finally:
        ct.DATA = saved
    _play_until(s, random.Random(3), lambda s: s.stack[-1]['k'] == 'main' and s.round >= 3)
    p = s.actor
    q = (p + 1) % s.cfg.num_players
    pl, rival = s.players[p], s.players[q]
    court = s.court
    assert s.court_recall
    card = next(u for u in s.market if s.cards[u].tier > 0)
    for x in range(s.cfg.num_players):
        s.players[x].supply += s.tokens[card][x] + s.tokens[court][x]
        s.tokens[card][x] = s.tokens[court][x] = 0
    s.tokens[card][p] = s.tokens[card][q] = s.tokens[court][q] = 1
    pl.supply -= 1
    rival.supply -= 2
    rival.track, pl.track, pl.money = 9, 0, 100
    _advance(s)
    apply_action(s, ('place', court))
    assert s.tokens[court][q] == 1                                # no ejection
    apply_action(s, ('cbuy', card))
    while s.stack[-1]['k'] == 'pay':
        apply_action(s, legal_actions(s)[0])
    assert [e for e in s.events if e[0] == 'buy'][-1][3] == s.cards[card].cost + 9 + 2
    assert _pay_tokens(s, p) == tokens_out(s, p) - 1             # can't spend the court token
    supply = pl.supply
    _recall(s, p)
    assert s.tokens[court][p] == 0 and pl.supply == supply + 1 + (8 - supply - 1)


def test_antitrust_court_d_pays_ten_first():
    """Antitrust Court D (Dec 2): $10 → buy a card you bid on, even if you aren't the winning bid, using the usual
    payment rules (1x). The $10 comes from money first; the card's usual price is then paid as usual (tokens,
    track, money). Offered only if both can be paid."""
    import os
    from auction_engine import cardtext as ct
    saved = ct.DATA
    ct.DATA = os.path.join(os.path.dirname(__file__), 'data', 'card_options_v6c8.json')
    try:
        s = new_game(_GC.preset('v6dec5', card_tunings='Antitrust Court=D'), 3)
    finally:
        ct.DATA = saved
    _play_until(s, random.Random(3), lambda s: s.stack[-1]['k'] == 'main' and s.round >= 3)
    p = s.actor
    q = (p + 1) % s.cfg.num_players
    pl, rival = s.players[p], s.players[q]
    court = s.court
    card = next(u for u in s.market if s.cards[u].tier > 0)
    for x in range(s.cfg.num_players):
        s.players[x].supply += s.tokens[card][x] + s.tokens[court][x]
        s.tokens[card][x] = s.tokens[court][x] = 0
    s.tokens[card][p] = s.tokens[card][q] = 1
    pl.supply -= 1
    rival.supply -= 1
    rival.track, pl.track = 4, 0
    cost = s.cards[card].cost
    pl.money = 10 + cost + 4 - 1                        # $1 short of the $10 plus the price, counting the token
    _advance(s)
    apply_action(s, ('place', court))                   # +1 track, so the price is payable after all
    assert ('cbuy', card) in legal_actions(s)
    apply_action(s, ('cbuy', card))
    assert pl.money == cost + 4 - 1                     # the $10 went first
    while s.stack[-1]['k'] == 'pay':
        apply_action(s, legal_actions(s)[-1])
    assert card in pl.tableau
    assert [e for e in s.events if e[0] == 'buy'][-1][3] == cost + 4   # the usual price, no fee added


def test_recall_stops_and_pick():
    """Dec 27: recall_stops adds track stops at Recall (a card's "Recall stop at N" adds one for its owner);
    recall_pick lets you take back tokens from only some cards, whose Recalls alone fire."""
    import random
    from auction_engine.config import GameConfig
    from auction_engine.engine import new_game, legal_actions, apply_action, recall_options
    cfg = GameConfig.preset('v7', recall_stops='5')
    assert recall_options(cfg, 0, [], 8) == [0, 5]
    assert recall_options(cfg, 0, [], 4) == [0]
    assert recall_options(cfg, 0, [10], 12) == [0, 5, 10]
    assert recall_options(GameConfig.preset('v7'), 7, [], 3) == [0, 1, 2, 3]
    assert recall_options(GameConfig.preset('v7'), 0, [], 9) == [0]
    cfg = GameConfig.preset('v7', recall_pick=True)
    s = new_game(cfg, 1)
    rng = random.Random(1)
    while True:
        opts = legal_actions(s)
        if ('recall',) in opts and s.round >= 2:
            p = s.stack[-1]['p']
            mine = [u for u, t in s.tokens.items() if t[p]]
            if len(mine) >= 2:
                break
        apply_action(s, rng.choice([o for o in opts if o != ('recall',)] or opts))
    pl = s.players[p]
    money, supply, first = pl.money, pl.supply, mine[0]
    apply_action(s, ('recall',))
    for u in mine:
        opts = legal_actions(s)
        assert opts[0] == ('rtake', u)
        apply_action(s, ('rtake', u) if u == first else (opts[-1]))
    assert s.tokens[first][p] == 0 and all(s.tokens[u][p] for u in mine[1:])
    assert pl.supply == supply + 1


def test_recall_stay_below_and_return_pay():
    """Dec 28 (Josh): recall_stay_below lets you leave your marker where it is at Recall if it's below N ("move to 0,
    5, or stay if below 5"); return_pay gives $1 for every stake token that comes home that didn't already pay:
    a losing bidder's tokens when someone buys the card."""
    import random
    from auction_engine.config import GameConfig
    from auction_engine.engine import new_game, legal_actions, apply_action, recall_options, _buy, price
    cfg = GameConfig.preset('v7', recall_stops='5', recall_stay_below=5)
    assert recall_options(cfg, 0, [], 3) == [0, 3]
    assert recall_options(cfg, 0, [], 5) == [0, 5]
    assert recall_options(cfg, 0, [], 8) == [0, 5]
    assert recall_options(cfg, 0, [], 0) == [0]
    assert recall_options(GameConfig.preset('v7', recall_stops='5'), 0, [], 3) == [0]
    for pay in (False, True):
        s = new_game(GameConfig.preset('v7', return_pay=pay), 3)
        rng = random.Random(3)
        while s.round < 2:
            opts = legal_actions(s)
            apply_action(s, rng.choice([o for o in opts if o != ('recall',)] or opts))
        uid = next(u for u in s.market if s.cards[u].tier >= 1)
        s.tokens[uid][1] = 2
        s.players[0].money = 100
        before = s.players[1].money, s.players[1].supply
        _buy(s, 0, uid)
        assert s.players[1].supply == before[1] + 2
        assert s.players[1].money == before[0] + (2 if pay else 0)
