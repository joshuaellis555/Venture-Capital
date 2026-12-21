"""Block-aware playouts (MCTS flag k, Dec 20): the greedy rollout bot values cards by what they add to the best v7
Block arrangement, and the Rust engine plays the same games as Python."""
import json
import os

import pytest

from auction_engine import cardtext as ct
from auction_engine.agents import GreedyAgent, _types_of, block_gain, bot_points
from auction_engine.config import GameConfig
from auction_engine.engine import new_game

import test_rust as tr

V7 = os.path.join(os.path.dirname(ct.__file__), 'data', 'card_options_v7b.json')


@pytest.fixture(autouse=True)
def v7_cards(monkeypatch):
    monkeypatch.setattr(ct, 'DATA', V7)


def test_block_gain_counts_the_block():
    s = new_game(GameConfig.preset('v7', num_players=4), 3)
    cards = [u for u in range(len(s.cards)) if s.cards[u].tier == 1 and s.cards[u].type not in ('—', 'Admin')]
    a = cards[0]
    same = next(u for u in cards[1:] if s.cards[u].type == s.cards[a].type)
    other = next(u for u in cards[1:] if s.cards[u].type != s.cards[a].type)
    s.players[0].franchised.append(a)
    bt = _types_of(s, 0, False)
    pa, ps, po = (s.cards[u].points for u in (a, same, other))
    assert block_gain(s, bt, s.cards[other]) == pytest.approx(bot_points(s, s.cards[other]))     # a new Block: its ★
    assert block_gain(s, bt, s.cards[same]) == pytest.approx((2 * (pa + ps) - pa) / 1.5)          # joins a's Block
    assert block_gain(s, bt, s.cards[same]) > bot_points(s, s.cards[same])
    s6 = new_game(GameConfig.preset('v7', num_players=4, franchise_blocks=''), 3)
    assert block_gain(s6, {}, s6.cards[same]) == bot_points(s6, s6.cards[same])


def test_flag_k_turns_on_block_playouts():
    from auction_engine.mcts import MCTSAgent
    assert MCTSAgent(1, iters=10, flags='fergk').policy.blocks
    assert not MCTSAgent(1, iters=10, flags='ferg').policy.blocks
    assert not GreedyAgent(1).blocks


@pytest.mark.parametrize('n,names', [(4, ['mcts:30:3:own:fergk', 'mcts:30:2:own:ferg'] * 2),
                                     (2, ['mcts:30:2:own:fergk'] * 2)])
def test_rust_plays_the_same_games(n, names):
    if not any(os.path.exists(p) for p in tr.rust_binary_candidates()):
        pytest.skip('no Rust binary')
    cfg = tr.GameConfig.preset('v7', num_players=n, random_starters=0.25)
    rs = {r['seed']: r for r in tr.rust_games(cfg, [(seed, names) for seed in range(2)], 2)}
    for seed in range(2):
        py = json.loads(json.dumps(tr.play_one(seed, cfg, names)))
        r = json.loads(json.dumps(rs[seed]))
        for k in ('seconds', 'mcts_seconds', 'mix', 'engine'):
            py.pop(k, None), r.pop(k, None)
        assert py == r, seed
