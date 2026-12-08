"""The TTS module: the build writes a sane save, and its Global script lays out and sets up the table against a
small mock of the TTS scripting API (the real TTS can still differ: model sizes, which way images face)."""
import copy
import json
import math
import os
import re
import tempfile

import pytest

lupa = pytest.importorskip('lupa')
pytest.importorskip('PIL')

from auction_engine.tts import build  # noqa: E402

MOCK = r'''
local V = {}
V.__index = V
V.__add = function(a, b) return Vector(a.x + b.x, a.y + b.y, a.z + b.z) end
function Vector(x, y, z) return setmetatable({x = x, y = y, z = z}, V) end
OBJ, LOG = {}, {deals = {}, taken = {}, destroyed = {}, broadcasts = 0}
local function new(o)
  o.pos = o.pos or Vector(0, 1, 0); o.rot = o.rot or Vector(0, 180, 0); o.scale = o.scale or Vector(1, 1, 1)
  o.getPosition = function() return Vector(o.pos.x, o.pos.y, o.pos.z) end
  o.setPosition = function(p) o.pos = Vector(p.x, p.y, p.z) end
  o.getRotation = function() return Vector(o.rot.x, o.rot.y, o.rot.z) end
  o.setRotation = function(r) o.rot = Vector(r.x, r.y, r.z) end
  o.getScale = function() return Vector(o.scale.x, o.scale.y, o.scale.z) end
  o.setScale = function(s) o.scale = Vector(s.x, s.y, s.z) end
  o.setLock = function(b) o.locked = b end
  o.getBoundsNormalized = function()
    return {size = Vector(o.base[1] * o.scale.x, o.base[2] * o.scale.y, o.base[3] * o.scale.z)}
  end
  o.positionToWorld = function(v)
    local x, z = v.x * o.scale.x, v.z * o.scale.z
    local a = math.rad(o.rot.y)
    return Vector(o.pos.x + x * math.cos(a) + z * math.sin(a), o.pos.y + v.y * o.scale.y,
                  o.pos.z - x * math.sin(a) + z * math.cos(a))
  end
  o.setSnapPoints = function(p) o.snaps = p end
  o.getSnapPoints = function() return o.snaplist end
  o.shuffle = function() o.shuffled = true end
  o.deal = function(n, c) o.count = o.count - n; LOG.deals[c] = (LOG.deals[c] or 0) + n
    assert(o.count >= 0, 'dealt more cards than the deck has') end
  o.takeObject = function(t) if o.count then o.count = o.count - 1; assert(o.count >= 0) end
    local c = new({base = {1, 1, 1}})
    table.insert(LOG.taken, {from = o.guid, pos = t.position, obj = c})
    if t.callback_function then t.callback_function(c) end
    return c end
  o.getGUID = function() return o.guid end
  o.destruct = function() OBJ[o.guid] = nil; LOG.destroyed[o.guid] = true end
  o.Counter = {setValue = function(v) o.value = v end}
  if o.guid then OBJ[o.guid] = o end
  return o
end
MAKE = new
function getObjectFromGUID(g) return OBJ[g] end
Wait = {frames = function(f, n) f() end,
        condition = function(f, cond, timeout, tf) assert(cond() ~= nil); for i = 1, 100 do if cond() then f() return end end
                                                   error('never settled') end,
        time = function(f, t) end}
UI = {hide = function(id) LOG.hidden = id end}
JSON = {encode = function(t) return 'done=' .. tostring(t.done) end,
        decode = function(s) return {done = (s:find('done=true') or s:find('"done": true')) ~= nil} end}
function broadcastToAll(msg, c) LOG.broadcasts = LOG.broadcasts + 1 end
SEATED = {}
TABLE_SIZE = nil
Tables = {getTableObject = function()
  if not TABLE_SIZE then error('no table') end
  return {getBoundsNormalized = function() return {size = Vector(TABLE_SIZE[1], 1, TABLE_SIZE[2])} end}
end}
Player = {}
for _, c in ipairs({'Orange', 'Teal', 'Purple', 'Blue', 'White', 'Red'}) do
  Player[c] = {seated = false, setHandTransform = function(t) LOG['hand_' .. c] = t end}
  Player[c].changeColor = function(to)
    assert(Player[c].seated and not Player[to].seated, 'bad move ' .. c .. ' to ' .. to)
    Player[c].seated = false; Player[to].seated = true
    LOG.moves = (LOG.moves or '') .. c .. '>' .. to .. ' '
  end
end
function getSeatedPlayers()
  local out = {}
  for _, c in ipairs({'White', 'Orange', 'Teal', 'Purple', 'Blue', 'Red'}) do
    if Player[c].seated then table.insert(out, c) end
  end
  return out
end
'''

BASE = {'Custom_Board': (20, 0.2, 11.5), 'BlockSquare': (1, 1, 1), 'Deck': (2.2, 0.5, 3.1), 'Card': (2.2, 0.01, 3.1),
        'Custom_Tile': (2, 0.1, 1.11), 'Custom_Token': (1, 0.1, 1), 'Counter': (2.4, 0.3, 1.2),
        'PlayerPawn': (0.9, 1.5, 0.9), 'Infinite_Bag': (2, 2, 2), 'HandTrigger': (1, 1, 1)}


FINAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'card_options_v6final.json')


@pytest.fixture(scope='module')
def save():
    with tempfile.TemporaryDirectory() as d:
        build.main(['--saves', d, '--cards', FINAL])
        with open(os.path.join(d, build.SAVE_NAME + '.json'), encoding='utf-8') as f:
            yield json.load(f)


def table(save, seated=()):
    L = lupa.LuaRuntime(unpack_returned_tuples=True)
    L.execute(MOCK)
    make = L.globals().MAKE
    objs = {}
    for o in save['ObjectStates']:
        t = o['Transform']
        n = len(o.get('ContainedObjects', [])) if o['Name'] == 'Deck' else None
        snaps = [L.table_from({'position': L.eval(f"Vector({p['Position']['x']}, {p['Position']['y']}, {p['Position']['z']})")})
                 for p in o.get('AttachedSnapPoints', [])]
        lo = make(L.table_from({'guid': o['GUID'], 'base': L.table_from(BASE[o['Name']]), 'count': n,
                                'name': o['Name'], 'snaplist': L.table_from(snaps),
                                'pos': L.eval(f"Vector({t['posX']}, {t['posY']}, {t['posZ']})"),
                                'rot': L.eval(f"Vector(0, {t['rotY']}, {t['rotZ']})"),
                                'scale': L.eval(f"Vector({t['scaleX']}, {t['scaleY']}, {t['scaleZ']})")}))
        objs[o['GUID']] = lo
    for c in seated:
        L.globals().Player[c].seated = True
    L.execute(save['LuaScript'])
    return L, objs


def test_save_keeps_the_layout_template(play_save):
    save = play_save
    tpl = build.load_json(build.TEMPLATE)
    guids = [o['GUID'] for o in tpl['ObjectStates']]
    t = {o['GUID']: o for o in tpl['ObjectStates'] if guids.count(o['GUID']) == 1}   # a repeat gets a fresh GUID
    s = {o['GUID']: o for o in save['ObjectStates']}
    assert set(t) <= set(s) and len(s) == len(guids)
    for g, o in t.items():
        assert s[g]['Transform'] == o['Transform'], o.get('Nickname')
        assert s[g].get('Locked') == o.get('Locked')
        assert s[g].get('AttachedSnapPoints') == o.get('AttachedSnapPoints')
    urls = {}
    for o in save['ObjectStates']:
        urls.update(build.image_urls(o))
    manifest = build.load_manifest()
    for name, url in urls.items():
        if manifest.get(name, {}).get('pinned'):          # Josh's own board (Dec 3) always keeps its address
            assert url == manifest[name]['url'], name
        elif name in manifest:                             # unchanged since upload: cloud; redrawn: this PC
            assert url == manifest[name]['url'] or url.startswith('file:///'), name
        else:
            assert url.startswith('file:///'), name
    assert urls['spaces'] != urls['starting']


def test_save_contents(play_save):
    save = play_save
    names = [o['Name'] for o in save['ObjectStates']]
    decks = {o['Nickname']: len(o['ContainedObjects']) for o in save['ObjectStates'] if o['Name'] == 'Deck'}
    assert decks == {'Tier I deck': 24, 'Tier II deck': 16, 'Tier III deck': 8, 'Starting cards': 12, 'Event deck': 22}
    assert names.count('Card') == 10 and names.count('Custom_Token') == 32 and names.count('Counter') == 8
    assert names.count('HandTrigger') == 4
    events = [c['Nickname'] for o in save['ObjectStates'] if o['Nickname'] == 'Event deck' for c in o['ContainedObjects']]
    assert events.count('Quiet round') == 8 and events.count('Market dip') == 4
    ids = [c['CardID'] for o in save['ObjectStates'] if o['Name'] == 'Deck' for c in o['ContainedObjects']]
    assert len(ids) == len(set(ids))
    guids = [o['GUID'] for o in save['ObjectStates']]
    assert len(guids) == len(set(guids))
    assert json.loads(save['LuaScriptState']) == {'done': False}


def test_board_fit_matches_the_snap_points():
    tpl = build.load_json(build.TEMPLATE)
    board = next(o for o in tpl['ObjectStates'] if o['Name'] == 'Custom_Board')
    m = build.fit_board(board)
    x, y, z = build.board_local(m, build.im.DECK_SLOTS['out'][0] + build.im.SLOT_W / 2,
                                build.im.DECK_SLOTS['out'][1] + build.im.SLOT_H / 2)
    near = min(board['AttachedSnapPoints'], key=lambda p: (p['Position']['x'] - x) ** 2 + (p['Position']['z'] - z) ** 2)
    assert abs(near['Position']['x'] - x) < 0.1 and abs(near['Position']['z'] - z) < 0.1


@pytest.fixture(scope='module')
def play_save():
    """The default build: the v6 final set on the current layout template (Josh's adopted save)."""
    with tempfile.TemporaryDirectory() as d:
        build.main(['--saves', d])
        with open(os.path.join(d, build.SAVE_NAME + '.json'), encoding='utf-8') as f:
            yield json.load(f)


def test_play_save_guids_are_unique(play_save):
    seen = []
    for o in play_save['ObjectStates']:
        seen += [x['GUID'] for x in build._walk(o)]
    assert len(seen) == len(set(seen))
    assert play_save['LuaScript'].startswith('-- Venture Capital v6: setup helper.')


SEATS = {2: ['Orange', 'Blue'], 3: ['Orange', 'Teal', 'Blue'], 4: ['Orange', 'Teal', 'Purple', 'Blue']}


@pytest.fixture(scope='module')
def josh_patched():
    """Josh's own save after tts.update's setup edits (v12 markers on 2, v13 $6/$7/$8 at 3 players)."""
    from auction_engine.tts import update
    s = _josh_save()
    update.patch_setup(s)
    return s


@pytest.mark.parametrize('which', ['save', 'play_save', 'josh_patched'])
@pytest.mark.parametrize('n,seated', [(4, ()), (3, ('Orange', 'Purple', 'Blue')), (2, ()), (2, ('White', 'Teal')),
                                      (3, ('Orange', 'Teal', 'Blue'))])
def test_setup(request, which, n, seated):
    save = request.getfixturevalue(which)
    L, objs = table(save, seated)
    g = L.globals()
    g.onLoad(save['LuaScriptState'])
    g.setupGame(n)
    log = g.LOG
    players = SEATS[n]                   # Dec 3: fixed seats by count; anyone elsewhere is moved in
    now = {c for c in ('Orange', 'Teal', 'Purple', 'Blue', 'White', 'Red') if g.Player[c].seated}
    assert now == (set(players) if seated else set())
    assert dict(log.deals.items()) == {c: 7 for c in players}
    assert objs[g.CARD_DECKS.tier1].count == 24 - 2 * n - 2 * (4 - n)
    assert objs[g.CARD_DECKS.tier2].count == 16 - 2 * n - 2 * (4 - n)
    assert objs[g.CARD_DECKS.starting].count == 12 - 3 * n
    for c in ('Orange', 'Teal', 'Purple', 'Blue'):
        p = g.SEAT[c]
        assert (p.mat in log.destroyed) == (c not in players)
        assert (p.zone in log.destroyed) == (c not in players)
        if c in players:                 # Dec 5 (v6 final): 3 players $6/$7/$8; 2 players seat 2 $8 and ★2
            i = players.index(c)
            assert objs[p.money].value == {2: [6, 8], 3: [6, 7, 8], 4: [6] * 4}[n][i]
            assert objs[p.stars].value == (2 if (n, i) == (2, 1) else 0)
    cubes = [t for t in log.taken.values() if t['from'] in (g.RED, g.GREEN)]
    assert len(cubes) == 4 * n
    for t in cubes:
        assert t['obj'].getBoundsNormalized().size.x == pytest.approx(g.CUBE_SIZE)
        mats = [objs[g.SEAT[c].mat] for c in players]
        assert min(math.dist((t['pos'].x, t['pos'].z), (m.pos.x, m.pos.z)) for m in mats) < 2.5
    board = objs[g.BOARD]
    for c in players:                    # markers on track space 0: the board's top left, as Orange sees it
        pawn = objs[g.SEAT[c].pawn]
        assert pawn.pos.x < board.pos.x and pawn.pos.z > board.pos.z
    if n == 2:                           # seat 2 starts one space further along (space 3), same row
        a, b = objs[g.SEAT[players[0]].pawn].pos, objs[g.SEAT[players[1]].pawn].pos
        assert math.dist((a.x, a.z), (b.x, b.z)) > 0.1
    outs = [t for t in log.taken.values() if t['from'] in (g.CARD_DECKS.tier1, g.CARD_DECKS.tier2)]
    assert len(outs) == 2 * 2 * (4 - n)
    assert log.hidden == 'vcSetup'
    assert 'done=true' in g.onSave()
    before = log.broadcasts
    g.setupGame(n)                      # a second press does nothing
    assert log.broadcasts == before + 1


def test_retidy_puts_pieces_back(save):
    L, objs = table(save)
    g = L.globals()
    g.onLoad(save['LuaScriptState'])
    mat = objs[g.SEAT.Orange.mat]
    home = (mat.pos.x, mat.pos.z)
    mat.setPosition(L.eval('Vector(40, 1, 40)'))
    g.relayout()
    assert (mat.pos.x, mat.pos.z) == pytest.approx(home)


def test_reload_after_setup_keeps_buttons_hidden(save):
    L, objs = table(save)
    g = L.globals()
    g.onLoad('done=true')
    assert g.LOG.hidden == 'vcSetup'


def test_playtest_set_places_the_extra_space_and_keeps_the_board():
    """The Dec 3 playtest set has a tenth public space (Antitrust Court): it goes one step past the template's
    last space, in line with the row. Josh's own board keeps its cloud address."""
    cards = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'card_options_v6play.json')
    with tempfile.TemporaryDirectory() as d:
        build.main(['--saves', d, '--cards', cards])
        with open(os.path.join(d, build.SAVE_NAME + '.json'), encoding='utf-8') as f:
            s = json.load(f)
    spaces = sorted((o for o in s['ObjectStates'] if build._is_space(o)), key=lambda o: o['Transform']['posX'])
    assert len(spaces) == 10 and spaces[-1]['Nickname'] == 'Antitrust Court'
    a, b, c = (o['Transform'] for o in spaces[-3:])
    assert abs((c['posX'] - b['posX']) - (b['posX'] - a['posX'])) < 0.3
    assert c['posZ'] == b['posZ'] and c['rotY'] == b['rotY'] and c['scaleX'] == b['scaleX']
    assert not any('_placed' in o for o in s['ObjectStates'])
    board = next(o for o in s['ObjectStates'] if o['Name'] == 'Custom_Board')
    assert board['CustomImage']['ImageURL'] == build.load_manifest()['board']['url']
    assert 'GUID' in spaces[-1] and spaces[-1]['GUID'] in s['LuaScript']


def _josh_save():
    """A copy of the module as Josh last saved it in TTS (Dec 4): his board, card sizes and cloud images."""
    return build.load_json(build.TEMPLATE)


def test_update_changes_only_the_changed_cards():
    """tts.update (Dec 4): cards whose text matches keep their objects and images; changed cards point at one
    patch image per deck through an update_link_ placeholder; nothing else in the save moves."""
    from auction_engine.tts import update
    before = _josh_save()
    save = copy.deepcopy(before)
    cards = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'card_options_v6c12.json')
    with tempfile.TemporaryDirectory() as d:
        report = update.update(save, build.final_rows(cards), d, '0000_0000')
        assert update.drop_retidy(save) and 'relayout' not in save['XmlUI'] and 'setup2' in save['XmlUI']
        for deck, fname, holder, names in report:
            assert fname and os.path.exists(os.path.join(d, fname)) and holder == 'update_link_' + fname[:-4]
            assert re.fullmatch(r'\w+', holder)                 # one double click selects all of it
        A = {o['GUID']: o for o in before['ObjectStates']}
        B = {o['GUID']: o for o in save['ObjectStates']}
        assert set(A) == set(B)
        changed = set()
        for g, a in A.items():
            b = B[g]
            assert a['Transform'] == b['Transform'] and a.get('CustomImage') == b.get('CustomImage')
            for x, y in zip(a.get('ContainedObjects', []), b.get('ContainedObjects', [])):
                assert x['GUID'] == y['GUID'] and x['Transform'] == y['Transform']
                if x != y:
                    changed.add(y['Nickname'])
                    url = next(iter(y['CustomDeck'].values()))['FaceURL']
                    assert url.startswith('update_link_')
            if b.get('Name') == 'Deck':
                ids = [c['CardID'] for c in b['ContainedObjects']]
                assert b['DeckIDs'] == ids
                assert set(b['CustomDeck']) == {str(i // 100) for i in ids}
        assert changed == {n for _, f, _, names in report if f for n in names}
        # running it again on the updated save changes nothing
        again = copy.deepcopy(save)
        assert update.update(again, build.final_rows(cards), d, '0000_0001') == [] and again == save


def test_update_puts_track_markers_on_two():
    """v12 (Dec 4): the update edits Josh's setup script so the markers start on space 2 (the same spots a fresh
    build computes from the board), fixes the step-3 broadcast and the rules note, and touches nothing else."""
    from auction_engine.tts import update, images
    before = _josh_save()
    save = copy.deepcopy(before)
    done = update.patch_setup(save)
    assert done and update.patch_setup(copy.deepcopy(save)) == []
    assert {k for k in save if save[k] != before[k]} <= {'LuaScript', 'Note'}
    lua = save['LuaScript']
    assert 'local t, k = TRACK_START_LOCAL[i], extra(n, "track", i)' in lua and 'move up 1 on the track' not in lua
    assert '[2] = {money = {0, 2}, stars = {0, 2}, track = {0, 1}}' in lua and lua.count('local SEAT_EXTRA') == 1
    step = [float(x) for x in re.search(r'^TRACK_STEP_LOCAL = \{(.*)\}$', lua, flags=re.M).group(1).split(',')]
    got = [[float(x) for x in g.split(',')] for g in
           re.findall(r'\{([^{}]+)\}', re.search(r'^TRACK_START_LOCAL = (.*)$', lua, flags=re.M).group(1))]
    board = next(o for o in save['ObjectStates'] if o['GUID'] == '29406a')
    m = build.fit_board(board)
    sx, sy = images.track_cell(2)
    want = [build.board_local(m, sx + 50 + (i % 2) * 70, sy + 80 + (i // 2) * 60) for i in range(4)]
    for g, w in zip(got, want):
        assert all(abs(a - b) < 0.001 for a, b in zip(g, w))
    s0, s1 = build.board_local(m, sx + 50, sy + 80), build.board_local(m, sx + 50 + images.CELL, sy + 80)
    assert all(abs((b - a) - c) < 0.001 for a, b, c in zip(s0, s1, step))
    assert 'on 2 for each player' in save['Note'] and 'second seat starts\n   with $8, ★2' in save['Note']
