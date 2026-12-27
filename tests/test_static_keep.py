"""Stock Exchange's keep-track ability as a Static (Dec 20, Josh; Rust engine 21): it works at every Recall,
whether or not the owner has a token on the card."""
import os

from auction_engine import cardtext as ct
from auction_engine import engine as E

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _recall_with(tuning, track=8, token=False):
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    try:
        s = E.new_game(E.GameConfig.preset('v7', card_tunings=f'Stock Exchange={tuning}', num_players=4), 1)
        uid = next(u for u, c in (s.cards.items() if isinstance(s.cards, dict) else enumerate(s.cards))
                   if c.name == 'Stock Exchange')
        pl = s.players[0]
        pl.tableau.append(uid)
        s.tokens.setdefault(uid, [0] * 4)
        if token:
            s.tokens[uid][0] = 1
            pl.supply -= 1
        pl.track = track
        s.stack.clear()
        E._recall(s, 0)
        return s, pl
    finally:
        ct.DATA = saved


def test_static_keep_track_parses():
    assert ct.statics('keep up to 7 track at Recall') == frozenset({'keep_track:7'})


def test_static_keep_works_without_a_token():
    s, pl = _recall_with('H')                                  # Static: keep up to 5
    assert s.stack[-1] == {'k': 'keep', 'p': 0, 'opts': [0, 1, 2, 3, 4, 5]}
    s, pl = _recall_with('H', track=3)
    assert s.stack[-1] == {'k': 'keep', 'p': 0, 'opts': [0, 1, 2, 3]}


def test_recall_version_still_needs_a_token():
    s, pl = _recall_with('E')                                  # Recall: keep up to 5, only with a token there
    assert pl.track == 0 and not any(f.get('k') == 'keep' for f in s.stack)
    s, pl = _recall_with('E', token=True)
    assert s.stack[-1] == {'k': 'keep', 'p': 0, 'opts': [0, 1, 2, 3, 4, 5]}


def test_stock_exchange_recall_stop_at_10():
    """Stock Exchange O (Dec 27): with recall_stops, its Static adds a stop at 10 for its owner."""
    assert ct.statics('Recall stop at 10') == frozenset({'track_stop:10'})
    saved = ct.DATA
    ct.DATA = os.path.join(ROOT, 'auction_engine', 'data', 'card_options_v7b.json')
    try:
        s = E.new_game(E.GameConfig.preset('v7', card_tunings='Stock Exchange=O', recall_stops='5', num_players=4), 1)
        uid = next(u for u, c in enumerate(s.cards) if c.name == 'Stock Exchange')
        pl = s.players[0]
        pl.track = 12
        s.stack.clear()
        E._recall(s, 0)
        assert s.stack[-1] == {'k': 'keep', 'p': 0, 'opts': [0, 5]}
        pl.tableau.append(uid)
        pl.track = 12
        s.stack.clear()
        E._recall(s, 0)
        assert s.stack[-1] == {'k': 'keep', 'p': 0, 'opts': [0, 5, 10]}
    finally:
        ct.DATA = saved
