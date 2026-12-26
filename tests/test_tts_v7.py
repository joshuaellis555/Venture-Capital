"""The v7 TTS module (auction_engine/tts_v7, Dec 19): the v7 final card set (Dec 20 Kept rows) and Josh's sheet
names, centred board snap points, token snap points under every market card and public space and on each mat, and
the 2-player setup (7 tokens each, second seat +$1 only), run against the v6 tests' mock of the TTS scripting API."""
import json
import math
import os
import tempfile

import pytest

pytest.importorskip('lupa')
pytest.importorskip('PIL')

from auction_engine.tts_v7 import build, images as im, layout  # noqa: E402
from test_tts import table  # noqa: E402


@pytest.fixture(scope='module')
def save():
    with tempfile.TemporaryDirectory() as d:
        build.main(['--saves', d])
        with open(os.path.join(d, build.SAVE_NAME + '.json'), encoding='utf-8') as f:
            yield json.load(f)


def _cards(save):
    return {c['Nickname']: c['Description'] for o in save['ObjectStates'] if o['Name'] == 'Deck'
            for c in o['ContainedObjects']}


def test_v7_cards(save):
    decks = {o['Nickname']: len(o['ContainedObjects']) for o in save['ObjectStates'] if o['Name'] == 'Deck'}
    assert decks == {'Tier I deck': 25, 'Tier II deck': 17, 'Tier III deck': 9, 'Starting cards': 12,
                     'Event deck': 22}
    names = [o['Name'] for o in save['ObjectStates']]
    assert names.count('Card') == 10 and names.count('Custom_Token') == 32
    cards = _cards(save)
    assert {'Pit Broker', 'Curator', 'Recruiter', 'Fixer', 'Watchmaker', 'Good Harvest', 'Savings Bank'} <= set(cards)
    assert not {'Floor Exchange', 'Fence', 'Talent Admin', "Assayer's Yard", 'Grain Cart', 'Harvest', 'Strongbox'} & set(cards)
    assert cards['Curator'].startswith('Administration · cost $2 · ★2 · incorporate 2 Red 1 Green')  # Fence
    assert cards['Savings & Loan'].startswith('Bank · cost $3 · ★3') and '$1 ↑1' in cards['Savings & Loan']  # Teller Window
    assert cards['Craft Brewery'].startswith('Factory') and cards['Watchmaker'].startswith('Atelier')
    assert '★9' in cards['Department Store'] and 'Inc.: ★2 per incorporated type' in cards['Holding Company']
    assert cards['Errand Office'].startswith('Administration · ★2') and 'Administration' in cards['Consultancy']
    assert 'cost $9' in cards['Estate Farm'] and 'per $5' in cards['Central Bank']        # v7 final (Dec 20)
    assert '★7' in cards['Stock Exchange'] and 'Static: keep up to 7 track at Recall' in cards['Stock Exchange']
    assert '★8' in cards['Trading Company']                     # v7 (Dec 26): M
    assert save['LuaScript'].startswith('-- Venture Capital v7: setup helper.')
    assert 'Venture Capital v7' in save['XmlUI'] and save['SaveName'] == 'Venture Capital v7'


def test_every_pick_is_a_test_row():
    from auction_engine import cardtext
    rows = cardtext.load(build.DEFAULT_CARDS)
    for c, t in build.V7_PICKS.items():
        assert any(r['concept'] == c and r['tuning'] == t for r in rows), c   # v7 final (Dec 20) made some of them the defaults


def test_board_snaps_are_centred(save):
    board = next(o for o in save['ObjectStates'] if o['Name'] == 'Custom_Board')
    snaps = [(p['Position']['x'], p['Position']['z']) for p in board['AttachedSnapPoints']]
    assert len(snaps) == 10 + 7 + 80
    v6_board = next(o for o in json.load(open(layout.V6_LAYOUT))['ObjectStates'] if o['Name'] == 'Custom_Board')
    m = build.fit_board(v6_board)                       # the board's frame, fitted to Josh's v6 snap points
    for i in range(10):                     # market slot centres, and 4 token places under each card and space
        cx = im.ROW_X + i * im.ROW_STEP + im.SLOT_W / 2
        want = build.board_local(m, cx, im.MARKET_Y + im.SLOT_H / 2)
        assert (want[0], want[2]) in snaps
        for y in (im.SPACE_TOKEN_Y, im.MARKET_TOKEN_Y):
            row = [build.board_local(m, cx + dx, y) for dx in im.TOKEN_DX]
            assert all((p[0], p[2]) in snaps for p in row)


def test_out_pile_and_track_on_their_spots(save):
    """The setup script's board spots (Dec 19 fix: the board fit had matched the token snap points to slots)."""
    board = next(o for o in save['ObjectStates'] if o['Name'] == 'Custom_Board')
    m = build.fit_board(board)
    lua = save['LuaScript']
    out = build.board_local(m, im.DECK_SLOTS['out'][0] + im.SLOT_W / 2, im.DECK_SLOTS['out'][1] + im.SLOT_H / 2)
    assert 'OUT_LOCAL = {%r, %r, %r}' % tuple(out) in lua
    assert abs(m['x0'] - 8.352) < 0.01 and abs(m['xu'] + 16.754) < 0.01 and abs(m['zv'] - 16.716) < 0.01


def test_spaces_and_tokens_sit_on_their_places(save):
    objs = save['ObjectStates']
    spaces = sorted((o['Transform']['posX'], o['Transform']['posZ']) for o in objs if build._is_space(o))
    gaps = [b[0] - a[0] for a, b in zip(spaces, spaces[1:])]
    assert len(spaces) == 10 and max(gaps) - min(gaps) < 0.002 and len({z for _, z in spaces}) == 1
    for o in objs:
        nick = o.get('Nickname', '')
        if o['Name'] == 'Custom_Tile' and nick.endswith(' mat'):
            assert len(o['AttachedSnapPoints']) == 23
            color = nick.split()[0]
            places = [layout.to_world(o, layout.mat_local(*c)) for c in im.token_cells()]
            toks = [(t['Transform']['posX'], t['Transform']['posZ']) for t in objs
                    if t['Name'] == 'Custom_Token' and t['Nickname'] == f'{color} token']
            assert sorted(toks) == sorted(places)


@pytest.mark.parametrize('n', [2, 3, 4])
def test_setup(save, n):
    seats = {2: ['Orange', 'Blue'], 3: ['Orange', 'Teal', 'Blue'], 4: ['Orange', 'Teal', 'Purple', 'Blue']}[n]
    L, objs = table(save)
    g = L.globals()
    g.onLoad(save['LuaScriptState'])
    g.setupGame(n)
    log = g.LOG
    for c in ('Orange', 'Teal', 'Purple', 'Blue'):
        p = g.SEAT[c]
        gone = sum(1 for t in p.tokens.values() if t in log.destroyed)
        if c in seats:
            i = seats.index(c)
            assert objs[p.money].value == {2: [6, 7], 3: [6, 7, 8], 4: [6] * 4}[n][i]
            assert objs[p.stars].value == 0
            assert gone == (1 if n == 2 else 0)          # 2 players: 7 tokens each
        else:
            assert gone == 8
    if n == 2:                                          # no track step for the second seat: both on space 5
        a, b = objs[g.SEAT.Orange.pawn].pos, objs[g.SEAT.Blue.pawn].pos
        assert math.dist((a.x, a.z), (b.x, b.z)) < 1.0


def test_tune_build(tmp_path):
    """--tune RUN_DIR (Dec 20): a balance tune's latest cost/★ centers on the cards, its 4-player seat money in the
    setup, --adjust on top, --picks swaps rows."""
    run = tmp_path / 'run'
    run.mkdir()
    (run / 'tune.json').write_text(json.dumps({'batches': [
        {'centers': {'Kiln': [1, 0]}, 'seat_centers': [0, 0, 0, 0]},
        {'centers': {'Department Store': [-1, 1], 'Crucible': [1, -1], 'Floor Exchange': [0, 2]},
         'seat_centers': [0, 1, 1, 2]}]}))
    d = tmp_path / 'saves'
    build.main(['--saves', str(d), '--tune', str(run), '--adjust', 'Central Bank=cost+2, Crucible=pts+2',
                '--picks', 'Stock Exchange=J'])
    with open(d / (build.SAVE_NAME + '.json'), encoding='utf-8') as f:
        save = json.load(f)
    cards = _cards(save)
    assert 'cost $5 · ★10' in cards['Department Store']           # K: $6 ★9
    assert cards["Artisan's Shop"].startswith('Atelier · ★2')  # Crucible, starting card: ★ only (D ★1 -1 +2)
    assert 'cost $11' in cards['Central Bank']
    assert 'cost $6 · ★8' in cards['Pit Broker']                     # file name Floor Exchange, ★6 +2
    assert 'keep up to 3 track' in cards['Stock Exchange']
    assert 'SEAT_MONEY_4 = {0, 1, 1, 2}' in save['LuaScript'] and '$6 / $7 / $7 / $8' in save['Note']
    L, objs = table(save)
    g = L.globals()
    g.onLoad(save['LuaScriptState'])
    g.setupGame(4)
    assert [objs[g.SEAT[c].money].value for c in ('Orange', 'Teal', 'Purple', 'Blue')] == [6, 7, 7, 8]


OLD_PICKS = ('Errand Office=C, Crucible=K, Middleman=F, Consultancy=F, Holding Company=J, Investment House=D, '
             'Trust Company=E, Central Bank=G, Market Garden=F, Estate Farm=E, Agri Combine=I, Pawnbroker=C, '
             'Department Store=J, Trading Company=M, Stock Exchange=E, Refinery=F, Messenger=D')   # + Dec 19/20 Kept rows


def test_update_dec19_save_to_v7_final(tmp_path, save):
    """update_tts_v7.bat (Dec 20): a save built with the Dec 19 picks gets the v7 final cards; only changed cards
    move to placeholder images, everything else (positions, scripts, other cards' images) stays as it was."""
    from auction_engine.tts_v7 import update
    d = tmp_path / 'saves'
    build.main(['--saves', str(d), '--picks', OLD_PICKS])
    path = d / (build.SAVE_NAME + '.json')
    old = json.loads(path.read_text(encoding='utf-8'))
    old['ObjectStates'][0]['Transform']['posX'] += 0.5           # Josh moved something in TTS
    path.write_text(json.dumps(old), encoding='utf-8')
    update.main(['--save', str(path)])
    new = json.loads(path.read_text(encoding='utf-8'))
    assert _cards(new) == _cards(save)                            # same texts as a fresh v7 final build
    assert new['ObjectStates'][0]['Transform'] == old['ObjectStates'][0]['Transform']
    assert new['LuaScript'] == old['LuaScript']
    changed = {c['Nickname'] for o in new['ObjectStates'] if o['Name'] == 'Deck' for c in o['ContainedObjects']
               if next(iter(c['CustomDeck'].values()))['FaceURL'].startswith('update_link_')}
    assert {"Artisan's Shop", 'Stock Exchange', 'Holding Company', 'Dispatch Office'} <= changed
    assert 'Central Bank' not in changed and 'Pit Broker' not in changed     # Central Bank G both times
    assert 'v7 cards of Dec 26' in new['Note'] and new['Note'].count('6. When you Recall') == 1
    assert len(list((d / (build.SAVE_NAME + ' backups')).iterdir())) == 1
    pngs = {p.name.split('_patch_')[0] for p in (d / (build.SAVE_NAME + ' updates')).glob('*.png')}
    assert pngs == {'tier1', 'tier2', 'tier3', 'starting'}
    update.main(['--save', str(path)])                            # again: nothing left to change
    assert _cards(json.loads(path.read_text(encoding='utf-8'))) == _cards(save)


def test_update_with_tune_seat_money(tmp_path):
    from auction_engine.tts_v7 import update
    run = tmp_path / 'run'
    run.mkdir()
    (run / 'tune.json').write_text(json.dumps({'batches': [
        {'centers': {'Department Store': [-1, 1]}, 'seat_centers': [0, 1, 1, 2]}]}))
    d = tmp_path / 'saves'
    build.main(['--saves', str(d)])
    path = d / (build.SAVE_NAME + '.json')
    update.main(['--save', str(path), '--tune', str(run)])
    s = json.loads(path.read_text(encoding='utf-8'))
    assert 'cost $5 · ★10' in _cards(s)['Department Store'] and '$6 / $7 / $7 / $8' in s['Note']
    L, objs = table(s)
    g = L.globals()
    g.onLoad(s['LuaScriptState'])
    g.setupGame(4)
    assert [objs[g.SEAT[c].money].value for c in ('Orange', 'Teal', 'Purple', 'Blue')] == [6, 7, 7, 8]
    (run / 'tune.json').write_text(json.dumps({'batches': [{'centers': {}, 'seat_centers': [0, 0, 0, 0]}]}))
    update.main(['--save', str(path), '--tune', str(run)])        # tune back at the printed cards: seat money gone
    s = json.loads(path.read_text(encoding='utf-8'))
    assert 'SEAT_MONEY_4' not in s['LuaScript'].split('local SEATS')[0] and 'balance tune), the seats' not in s['Note']
    assert 'cost $6 · ★9' in _cards(s)['Department Store']


def test_lever_text():
    """The tune's effect levers written into card text (Dec 21)."""
    lt = build.lever_text
    assert lt('1 White $3 → *7', (2, 0, 0, 0)) == '1 White $3 → *9'
    assert lt('1 Green 1 Red → $2 *2, 1 White $1 → *8', (-1, 0, 0, 0)) == '1 Green 1 Red → $2 *1, 1 White $1 → *7'
    assert lt('1 Green $10 → 1 White', (0, -2, 0, 0)) == '1 Green $8 → 1 White'
    assert lt('$10 → ★2, 6 Red → ★2, 3 Green → ★2, 1 White → ★5', (0, 0, 1, 0)) == \
        '$10 → ★2, 6 Red → ★2, 3 Green → ★2, 1 White → ★6'
    assert lt('sell all your goods of one kind (6 at most): Red $2 each, Green $4 each, White $20 each',
              (0, 0, 0, -2)).endswith('White $18 each')
    assert lt(None, (1, 0, 0, 0)) is None
