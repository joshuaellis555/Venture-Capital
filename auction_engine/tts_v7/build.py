"""Build the Tabletop Simulator module for Venture Capital v7 (Dec 19; v7 final cards Dec 20).

    python -m auction_engine.tts_v7.build [--saves DIR] [--images DIR] [--cards FILE] [--template SAVE]
                                          [--picks "Card=X,..."] [--tune RUN_DIR] [--adjust "Card=cost+1 pts-1,..."]
    python -m auction_engine.tts_v7.build --adopt [SAVE]

A copy of the v6 module's build (auction_engine/tts, which stays as it was) for v7, the working version "c70":
committed b4 franchise Blocks with Admin wild and tier 3 ★ x0.7. Draws every card, the board, the player mats, the
franchise tiles and the bid tokens from card_options_v7b.json (its Kept rows, with the alternates in V7_PICKS) and
writes a TTS save of its own:

  <saves>/Venture Capital v7.json         the save (shows up under Games > Save & Load)
  <saves>/Venture Capital v7.png          its thumbnail
  <images>/*.png                          the card sheets, board, mats, tiles and tokens
  <images>/backups/                       the save this build replaced, if any

The table layout comes from tts_v7/layout_v7.json: Josh's v6 table with the snap points centred and token snap
points added (layout.py). Images are linked as file:/// paths until uploaded: load the save, Modding > Cloud
Manager > Upload all loaded files, save, then run with --adopt (adopt_tts_v7.bat), which takes the saved game as the
new layout template and records its cloud addresses (tts_v7/uploaded_v7.json), so later builds keep both.

Options: --picks "Card=Letter,..." swaps in other rows; --tune DIR applies a balance tune's latest cost and ★ centers
(DIR/tune.json from overnight --tune) and its 4-player seat money; --adjust "Card=cost+1 pts-1, ..." applies
card_adjust text by hand (the same text tunereport.py prints).

v7 table changes: card names as in Josh's v7 cards sheet (V7_NAMES); with 2 players each player has 7 bid tokens
(one is removed at setup) and the second seat starts with only $1 extra (no ★, no track step).

The Global script puts Setup 2/3/4 buttons on screen. Setup shuffles, removes cards for missing players, deals each
hand and sets $6 and 2 Red 2 Green per player. Everything after that is played by hand.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import shutil
import sys
import time

from .. import cardtext
from . import images as im
from . import names
from . import names as printed

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CARDS = os.path.join(os.path.dirname(HERE), 'data', 'card_options_v7b.json')    # v7 final (Dec 20)
SAVE_NAME = 'Venture Capital v7'
TEMPLATE = os.path.join(HERE, 'layout_v7.json')
MANIFEST = os.path.join(HERE, 'uploaded_v7.json')
# Alternates on top of the card file's Kept rows. Empty since v7 final (Dec 20): the Kept rows are the v7 final picks
# (closest to par in the round 3 sweep, Josh's Stock Exchange G). The Dec 19 guesses were Errand Office C, Crucible K,
# Middleman F, Consultancy F, Holding Company J, Investment House D, Trust Company E, Central Bank G, Market Garden F,
# Estate Farm E, Agri Combine I, Pawnbroker C, Department Store J and Trading Company M.
V7_PICKS: dict = {}
# Josh's names in the v7 cards sheet where the card file still has the old ones.
V7_NAMES = names.NAMES          # Dec 26: Josh's printed names for every renamed card (names.py)
TOKENS = 8
TOKENS_2P = 7                       # Dec 19 (Josh): 7 bid tokens each with 2 players (not tested yet)
SEATS = ('Orange', 'Teal', 'Purple', 'Blue')
EVENT_DECK = 22
START_MONEY = 6
START_TRACK = 5                     # every track marker starts here (Dec 4: 2; Dec 16 v6 final: 5); seeding gives Actions only

_rng = random.Random(6)
_used = set()


def guid() -> str:
    while True:
        g = '%06x' % _rng.randrange(1 << 24)
        if g not in _used:
            _used.add(g)
            return g


def documents_dir() -> str:
    """The real Documents folder (it may be redirected to OneDrive on Windows)."""
    if sys.platform == 'win32':
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:
                return buf.value
        except Exception:
            pass
    return os.path.join(os.path.expanduser('~'), 'Documents')


def default_saves() -> str:
    """Tabletop Simulator's Saves folder on this computer."""
    if sys.platform == 'darwin':
        return os.path.join(os.path.expanduser('~'), 'Library', 'Tabletop Simulator', 'Saves')
    if sys.platform.startswith('linux'):
        return os.path.join(os.path.expanduser('~'), '.local', 'share', 'Tabletop Simulator', 'Saves')
    return os.path.join(documents_dir(), 'My Games', 'Tabletop Simulator', 'Saves')


# ---------------------------------------------------------------- the card set

def final_rows(path: str, picks: dict | None = None, adjust: dict | None = None) -> dict:
    """The rows of the v7 set, by group: business by tier, starting, spaces (with copies), events (with copies). Each
    card's Kept row, or its V7_PICKS alternate; names from V7_NAMES. adjust {name (card file name): (cost +, ★ +)}
    moves printed cost and ★ (never below 0; starting cards take ★ only), as the engines' card_adjust does."""
    with open(path, encoding='utf-8') as f:
        raw = json.load(f)['rows']
    rows = cardtext.load(path)
    chosen = dict(cardtext.defaults(rows))
    have = {(r['concept'], r['tuning']) for r in rows}
    for c, t in (picks if picks is not None else V7_PICKS).items():
        if (c, t) not in have:
            raise ValueError(f'{c} {t} is not in {path}')
        chosen[c] = t
    keep = {(r['concept'], r['tuning']) for r in rows if chosen[r['concept']] == r['tuning']}
    out = {'tier1': [], 'tier2': [], 'tier3': [], 'starting': [], 'spaces': [], 'events': []}
    seen = set()
    for r in raw:
        key = (r[2], r[3])
        if key not in keep or key in seen:
            continue
        seen.add(key)
        if adjust and r[2] in adjust:
            dc, dp, *ops = tuple(adjust[r[2]]) + (0, 0, 0, 0)
            r = list(r)
            if str(r[6] or '') not in ('Start', '0', 'Space', ''):
                r[7] = max(0, int(r[7] or 0) + int(dc))
            if r[8] not in (None, ''):
                r[8] = _num(max(0, float(r[8] or 0) + float(dp)))
            if any(ops[:4]):
                r[10], r[11] = lever_text(r[10], ops[:4]), lever_text(r[11], ops[:4])
        r = list(r)                                  # the printed names (names.py, Dec 26)
        r[2], r[5] = V7_NAMES.get(r[2], r[2]), names.type_name(r[5])
        r[10:14] = [names.words(t) for t in r[10:14]]
        pool, tier, copies = r[0] or '', str(r[6] or ''), r[14]
        if pool == 'Events':                         # Josh, Dec 26: events say "gets", never "gains"
            r[10] = re.sub(r'\bgain(s?)\b', r'get\1', r[10] or '')
            out['events'].append((r, int(copies or 0)))
        elif 'spaces' in pool:
            n = 1 if copies in (None, '') else int(copies)      # 0 copies: not in the game (Business Registry A)
            if n:
                out['spaces'].append((r, n))
        elif tier == 'Start':
            out['starting'].append(r)
        elif tier in ('T1', 'T2', 'T3'):
            out['tier' + tier[1]].append(r)
        else:
            raise ValueError(f'row {r[:4]}: no deck for it')
    return out


def _num(x):
    return int(x) if float(x) == int(x) else float(x)


def parse_picks(text: str) -> dict:
    """'Stock Exchange=J, Refinery=G' -> {card: letter}."""
    out = {}
    for part in filter(None, (x.strip() for x in (text or '').split(','))):
        name, _, letter = part.partition('=')
        if not letter.strip():
            raise ValueError(f'--picks: {part!r} needs Card=Letter')
        out[name.strip()] = letter.strip()
    return out


def lever_text(text, ops):
    """A card's Action or Recall text with the effect levers (cardtext.LEVERS amounts: rpts, in$, ptsW, sellW)
    written in, as the engines apply them: rpts adds to the ★ a conversion makes (never below 1), in$ to the $ price
    of a conversion that makes goods (never below 0), ptsW to the points space's ★ per White, sellW to the
    Wholesaler's $ per White."""
    if not text:
        return text
    r, i, w, sw = ops
    star = r'([*★])(\d+)'
    parts = []
    for part in str(text).split(', '):
        if '→' in part:
            left, right = part.split('→', 1)
            if r and re.search(star, right):
                right = re.sub(star, lambda m: f'{m.group(1)}{max(1, int(m.group(2)) + r)}', right)
            if i and re.search(r'\b(Red|Green|White)\b', right) and '$' in left:
                left = re.sub(r'\$(\d+)', lambda m: f'${max(0, int(m.group(1)) + i)}', left)
            if w and left.strip().endswith('White'):
                right = re.sub(star, lambda m: f'{m.group(1)}{max(1, int(m.group(2)) + w)}', right)
            part = left + '→' + right
        if sw:
            part = re.sub(r'White \$(\d+) each', lambda m: f'White ${max(1, int(m.group(1)) + sw)} each', part)
        parts.append(part)
    return ', '.join(parts)


def merge_adjust(a: dict, b: dict) -> dict:
    """Two adjusts {name: [cost +, ★ +, rpts, in$, ptsW, sellW]} added together."""
    out = {c: list(v) + [0] * (6 - len(v)) for c, v in a.items()}
    for c, v in b.items():
        x = out.setdefault(c, [0] * 6)
        for k, y in enumerate(list(v) + [0] * (6 - len(v))):
            x[k] += y
    return out


def parse_adjust(text: str) -> dict:
    """card_adjust text ('Kiln=cost+1 pts-1 rpts+1, Mill=pts+2') -> {name: [cost +, ★ +, rpts, in$, ptsW, sellW]}."""
    out = {}
    for (kind, name), a in cardtext.parse_card_adjust(text or '').items():
        if a[2] != 1:
            raise ValueError(f'--adjust: {name} has a ★ multiplier, which the module can\'t print')
        out[name] = [a[0], a[1]] + list(a[3] if len(a) > 3 else (0, 0, 0, 0))
    return out


def tune_result(run_dir: str) -> tuple:
    """A balance tune's current state (overnight --tune): ({name: [cost +, ★ +, rpts, in$, ptsW, sellW]}, seat money
    extras or None)."""
    path = run_dir if run_dir.endswith('.json') else os.path.join(run_dir, 'tune.json')
    with open(path, encoding='utf-8') as f:
        t = json.load(f)
    if not t.get('batches'):
        raise ValueError(f'{path} has no batches yet')
    last = t['batches'][-1]
    from .. import tune as tn
    info = {c: tuple(v) + (None, 0) * (len(v) < 6) for c, v in t.get('cards', {}).items()}   # older logs: no levers
    adjust = {c: [int(x) for x in v] + [0] * (6 - len(v))
              for c, v in tn.adjust_of(last['centers'], info).items()}
    seats = [int(x) for x in last.get('seat_centers') or []]
    return adjust, (seats if len(seats) == 4 and any(seats) else None)


def _txt(x) -> str:
    return im.clean(x) if x not in (None, '') else ''


def describe(r) -> str:
    """The card's text for TTS's hover tooltip."""
    _, _, name, _, _, typ, tier, cost, pts, fr, a, rc, s, e = r[:14]
    head = []
    if typ and typ != '(none)':
        head.append(str(typ))
    if cost not in (None, ''):
        head.append(f'cost ${cost}')
    if pts not in (None, ''):
        head.append(f'★{pts}')
    if fr:
        head.append(f'incorporate {fr}')
    lines = [' · '.join(head)] if head else []
    for label, t in (('Action', a), ('Recall', rc), ('Static', s), (names.END, e)):
        if t not in (None, ''):
            lines.append(f'{label}: {_txt(t)}')
    return '\n'.join(lines)


def event_cards(events: list) -> list:
    """[(name, effect)] for the 22-card deck: the counted events, padded with Quiet round."""
    out, blank = [], None
    for r, n in events:
        if r[2] == 'Quiet round':
            blank = r
            continue
        out += [(r[2], r[10])] * n
    if len(out) > EVENT_DECK:
        raise ValueError(f'{len(out)} events is more than the {EVENT_DECK} rounds')
    out += [('Quiet round', blank[10] if blank else 'nothing')] * (EVENT_DECK - len(out))
    return out


# ---------------------------------------------------------------- images

def image_inputs(groups: dict) -> dict:
    """What each image is drawn from: {image name: data}. Two builds with the same data and the same drawing code
    draw the same image, which is how a build knows an uploaded image is still current."""
    deck_data = {'tier1': groups['tier1'], 'tier2': groups['tier2'], 'tier3': groups['tier3'],
                 'starting': groups['starting'], 'spaces': [(r, n) for r, n in groups['spaces']],
                 'events': event_cards(groups['events'])}
    out = {}
    for k, v in deck_data.items():
        out[k] = v
        out[k + '_back'] = len(v) if k != 'spaces' else 'spaces'
    out['board'] = 'board'
    for c in SEATS:
        out['mat_' + c] = out['token_' + c] = out['zone_' + c] = c
    return out


def signatures(groups: dict) -> dict:
    with open(os.path.join(HERE, 'images.py'), 'rb') as f:
        code = f.read().replace(b'\r\n', b'\n')
    out = {}
    for name, data in image_inputs(groups).items():
        h = hashlib.sha256(code)
        h.update(name.encode())
        h.update(json.dumps(data, ensure_ascii=False, sort_keys=True, default=str).encode())
        out[name] = h.hexdigest()[:20]
    return out


def render(groups: dict, img_dir: str) -> dict:
    """Write every image; returns {image name: path} plus {deck name: (cols, rows)} under 'grid'."""
    os.makedirs(img_dir, exist_ok=True)
    out = {'grid': {}}

    def save(image, name):
        path = os.path.join(img_dir, name + '.png')
        image.save(path, optimize=True)
        out[name] = path

    def deck(name, faces, back):
        sheet, cols, rows = im.sheet(faces)
        save(sheet, name)
        save(back, name + '_back')
        out['grid'][name] = (cols, rows)

    tier_colors = {1: (93, 64, 55), 2: (55, 71, 79), 3: (26, 35, 126)}
    for t in (1, 2, 3):
        rows = groups[f'tier{t}']
        deck(f'tier{t}', [im.business_face(r) for r in rows],
             im.card_back(f'Tier {im.ROMAN[t]}', f'{len(rows)} business cards', tier_colors[t]))
    deck('starting', [im.starting_face(r) for r in groups['starting']],
         im.card_back('Starting', 'deal 3, keep 2', (69, 90, 100)))
    spaces = [r for r, n in groups['spaces'] for _ in range(n)]
    deck('spaces', [im.space_face(r) for r in spaces], im.card_back('Public space', '', im.SPACE))
    evs = event_cards(groups['events'])
    deck('events', [im.event_face(n, e) for n, e in evs], im.card_back('Event', 'one per round', im.EVENT))
    save(im.board_image(), 'board')
    for c in SEATS:
        save(im.mat_image(c), 'mat_' + c)
        save(im.token_image(c), 'token_' + c)
        save(im.zone_image(c), 'zone_' + c)
    return out


def file_url(path: str) -> str:
    p = os.path.abspath(path).replace('\\', '/')
    return 'file:///' + p.lstrip('/')


# ---------------------------------------------------------------- save objects

def transform(x=0.0, y=1.0, z=0.0, ry=180.0, rz=0.0, s=1.0, sy=None):
    return {'posX': x, 'posY': y, 'posZ': z, 'rotX': 0.0, 'rotY': ry, 'rotZ': rz,
            'scaleX': s, 'scaleY': s if sy is None else sy, 'scaleZ': s}


def base(name, nick, tf, desc='', color=(1, 1, 1), locked=False, **extra):
    o = {'GUID': guid(), 'Name': name, 'Transform': tf, 'Nickname': nick, 'Description': desc,
         'GMNotes': '', 'ColorDiffuse': {'r': color[0], 'g': color[1], 'b': color[2]},
         'Locked': locked, 'Grid': False, 'Snap': True, 'Autoraise': True, 'Sticky': True, 'Tooltip': True,
         'GridProjection': False, 'Hands': name == 'Card', 'XmlUI': '', 'LuaScript': '', 'LuaScriptState': ''}
    o.update(extra)
    return o


def custom_deck(key, face, back, cols, rows):
    return {str(key): {'FaceURL': face, 'BackURL': back, 'NumWidth': cols, 'NumHeight': rows,
                       'BackIsHidden': True, 'UniqueBack': False, 'Type': 0}}


def card_obj(key, idx, cd, name, desc, tf):
    return base('Card', name, tf, desc, CardID=key * 100 + idx, SidewaysCard=False, CustomDeck=cd)


def deck_obj(key, cd, cards, nick, tf):
    """cards: [(name, desc)] in sheet order."""
    contained = [card_obj(key, i, cd, n, d, transform()) for i, (n, d) in enumerate(cards)]
    return base('Deck', nick, tf, DeckIDs=[key * 100 + i for i in range(len(cards))], CustomDeck=cd,
                ContainedObjects=contained, SidewaysCard=False, Hands=False)


def rgb(c):
    return tuple(round(v / 255, 3) for v in c)


def build_objects(groups, files, U):
    """The save's objects at rough positions (the layout template places them); U(image name) gives an image's URL."""
    objs, cfg = [], {'CARD_DECKS': {}, 'SPACE_CARDS': [], 'SEAT': {}, 'SUPPLY': []}
    board = base('Custom_Board', 'Venture Capital board', transform(0, 1, 0, s=1.0), locked=True,
                 CustomImage={'ImageURL': U('board'), 'ImageSecondaryURL': '', 'ImageScalar': 1.0,
                              'WidthScale': 0.0})
    objs.append(board)
    cfg['BOARD'] = board['GUID']

    names = {'tier1': [(r[2], describe(r)) for r in groups['tier1']],
             'tier2': [(r[2], describe(r)) for r in groups['tier2']],
             'tier3': [(r[2], describe(r)) for r in groups['tier3']],
             'starting': [(r[2], describe(r)) for r in groups['starting']],
             'events': [(n, _txt(e)) for n, e in event_cards(groups['events'])]}
    nicks = {'tier1': 'Tier I deck', 'tier2': 'Tier II deck', 'tier3': 'Tier III deck',
             'starting': 'Starting cards', 'events': 'Event deck'}
    rough = {'tier1': (16, -4), 'tier2': (16, 0), 'tier3': (16, 4), 'starting': (-16, 7), 'events': (-13, 7)}
    for key, (k, nm) in enumerate(names.items(), start=1):
        cols, rows = files['grid'][k]
        cd = custom_deck(key, U(k), U(k + '_back'), cols, rows)
        x, z = rough[k]
        d = deck_obj(key, cd, nm, nicks[k], transform(x, 2, -z, rz=180, s=1.4))
        objs.append(d)
        cfg['CARD_DECKS'][k] = d['GUID']

    cols, rows = files['grid']['spaces']
    cd = custom_deck(6, U('spaces'), U('spaces_back'), cols, rows)
    spaces = [r for r, n in groups['spaces'] for _ in range(n)]
    for i, r in enumerate(spaces):
        c = card_obj(6, i, cd, r[2], describe(r), transform(-15 + i * 3.3, 2, -4, s=1.4))
        objs.append(c)
        cfg['SPACE_CARDS'].append(c['GUID'])

    for i, color in enumerate(SEATS):
        c = rgb(im.PLAYER_COLORS[color])
        north = color in ('Teal', 'Purple')
        x, z = (-9 if color in ('Orange', 'Teal') else 9), (16 if north else -16)
        ry = 0.0 if north else 180.0
        mat = base('Custom_Tile', f'{color} mat', transform(x, 1, z, ry=ry, s=7.0, sy=1.0), color=(1, 1, 1),
                   locked=True,
                   CustomImage={'ImageURL': U('mat_' + color), 'ImageSecondaryURL': U('mat_' + color),
                                'ImageScalar': 1.0, 'WidthScale': 0.0,
                                'CustomTile': {'Type': 0, 'Thickness': 0.1, 'Stackable': False, 'Stretch': True}})
        zone = base('Custom_Tile', f'{color} franchised cards', transform(x * 2.2, 1, z, ry=ry, s=4.0, sy=1.0),
                    locked=True,
                    CustomImage={'ImageURL': U('zone_' + color), 'ImageSecondaryURL': U('zone_' + color),
                                 'ImageScalar': 1.0, 'WidthScale': 0.0,
                                 'CustomTile': {'Type': 0, 'Thickness': 0.1, 'Stackable': False, 'Stretch': True}})
        tokens = []
        for t in range(TOKENS):
            tok = base('Custom_Token', f'{color} token', transform(x - 3 + t * 0.8, 2, z, ry=ry, s=0.35),
                       CustomImage={'ImageURL': U('token_' + color), 'ImageSecondaryURL': '',
                                    'ImageScalar': 1.0, 'WidthScale': 0.0,
                                    'CustomToken': {'Thickness': 0.2, 'MergeDistancePixels': 15.0,
                                                    'StandUp': False, 'Stackable': True}})
            tokens.append(tok)
        money = base('Counter', f'{color} money ($)', transform(x - 2, 2, z + (1 if north else -1), ry=ry), color=c,
                     Counter={'value': 0})
        stars = base('Counter', f'{color} ★ during play', transform(x + 2, 2, z + (1 if north else -1), ry=ry),
                     color=c, Counter={'value': 0})
        pawn = base('PlayerPawn', f'{color} track marker', transform(x + 5, 2, z, ry=ry, s=0.5), color=c)
        objs += [mat, zone, *tokens, money, stars, pawn]
        cfg['SEAT'][color] = {'mat': mat['GUID'], 'zone': zone['GUID'], 'tokens': [t['GUID'] for t in tokens], 'money': money['GUID'],
                              'stars': stars['GUID'], 'pawn': pawn['GUID']}

    for good, col in (('Red', (0.78, 0.16, 0.16)), ('Green', (0.18, 0.49, 0.2)), ('White', (0.94, 0.94, 0.94))):
        cube = base('BlockSquare', good, transform(s=0.3), color=col)
        bag = base('Infinite_Bag', f'{good} goods', transform(22, 1.5, 0, ry=0), color=col,
                   ContainedObjects=[cube], Bag={'Order': 0})
        objs.append(bag)
        cfg[good.upper()] = bag['GUID']
        cfg['SUPPLY'].append(bag['GUID'])
    return objs, cfg


# ---------------------------------------------------------------- Lua and UI

def lua_value(v, indent=''):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, (list, tuple)):
        return '{' + ', '.join(lua_value(x) for x in v) + '}'
    if isinstance(v, dict):
        inner = indent + '    '
        def key(k):
            return k if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', k) else '[' + json.dumps(k) + ']'
        return '{\n' + ',\n'.join(f'{inner}{key(k)} = {lua_value(x, inner)}' for k, x in v.items()) + '\n' + indent + '}'
    raise TypeError(type(v))


def lua_script(consts: dict) -> str:
    block = '\n'.join(f'{k} = {lua_value(v)}' for k, v in consts.items())
    with open(os.path.join(HERE, 'setup.lua'), encoding='utf-8') as f:
        src = f.read()
    return src.replace('--CONFIG--', block, 1)


XML_UI = """<Panel id="vcSetup" width="250" height="250" rectAlignment="UpperRight" offsetXY="-20 -90"
       color="#1E1E1EE6" padding="12 12 12 12">
  <VerticalLayout spacing="8" childForceExpandHeight="false">
    <Text fontSize="20" fontStyle="Bold" color="#FFFFFF" preferredHeight="30">Venture Capital v7</Text>
    <Text fontSize="13" color="#DDDDDD" preferredHeight="34">Pick the player count. 2: Orange, Blue. 3: adds Teal.</Text>
    <Button onClick="setup2" preferredHeight="34" fontSize="16">Set up 2 players</Button>
    <Button onClick="setup3" preferredHeight="34" fontSize="16">Set up 3 players</Button>
    <Button onClick="setup4" preferredHeight="34" fontSize="16">Set up 4 players</Button>
  </VerticalLayout>
</Panel>
"""

RULES = """Venture Capital v7 (prototype module; v7 cards of Dec 26)

1. Seats: 2 players use Orange and Blue (the side the board reads upright from), 3 players add Teal,
   4 players add Purple. Orange starts; play goes clockwise: Orange, Teal, Purple, Blue.
2. Press Set up 2/3/4 players (top right). It moves anyone sitting elsewhere into those seats, shuffles,
   removes cards for missing players, deals each hand, and sets $6, 2 Red, 2 Green and the investments
   track marker on 5 for each player. Seeding your two cards gives their Actions only; it doesn't move
   your marker.
   With 3 players, the second and third seats start with $7 and $8. With 2 players, each player has
   7 stake tokens (setup removes one) and the second seat starts with $7.
3. Finish setup by hand as the broadcast says, then play. Money and ★ are counters on your mat
   (left click +1, right click -1). Goods come from the bags beside the board.
4. Incorporating (v7): incorporated cards form Corporations on the tile beside your mat. A Corporation
   holds one type: up to 2 tier I (circle), 1 tier II (square) and 1 tier III (hexagon) cards; a typed
   starting card (S, circle) fills a tier I slot. A card you incorporate joins the Corporation of its
   type where it scores most (or starts a new one) and stays there. Administration cards are wild: at
   game end put each in any free slot of its tier, or in Corporations of their own.
   Each Corporation scores (cards in it) x (the sum of their ★). Untyped starting cards score their own ★.
5. Hover over a card for its full text. Drop tokens on the magnets: 4 under each market card and
   public space, 8 on your mat.
6. When you Recall, every card and public space with your token fires its Recall, in any order
   (two of your tokens on Back Room Deal pay twice). Then take your tokens back.
"""


# ---------------------------------------------------------------- the layout template

def obj_keys(objs: list) -> list:
    """(Name, Nickname, n) for each object: the n-th object with that name and nickname."""
    seen, out = {}, []
    for o in objs:
        k = (o['Name'], o.get('Nickname', ''))
        out.append(k + (seen.get(k, 0),))
        seen[k] = seen.get(k, 0) + 1
    return out


DECK_NICKS = {'Tier I deck': 'tier1', 'Tier II deck': 'tier2', 'Tier III deck': 'tier3',
              'Starting cards': 'starting', 'Event deck': 'events'}


def image_urls(o: dict) -> dict:
    """{image name: URL} that one saved object uses."""
    name, nick = o['Name'], o.get('Nickname', '')
    if name == 'Custom_Board':
        return {'board': o['CustomImage']['ImageURL']}
    if name == 'Deck' and nick in DECK_NICKS:
        cd = next(iter(o['CustomDeck'].values()))
        k = DECK_NICKS[nick]
        return {k: cd['FaceURL'], k + '_back': cd['BackURL']}
    if name == 'Card' and 'CustomDeck' in o and o['CustomDeck'].keys() == {'6'}:
        cd = o['CustomDeck']['6']
        return {'spaces': cd['FaceURL'], 'spaces_back': cd['BackURL']}
    if name in ('Custom_Tile', 'Custom_Token'):
        color = nick.split()[0] if nick else ''
        if color in SEATS:
            kind = 'token' if name == 'Custom_Token' else ('zone' if 'franchised' in nick else 'mat')
            return {f'{kind}_{color}': o['CustomImage']['ImageURL']}
    return {}


def fit_board(board: dict) -> dict:
    """How the board image maps onto the board's own frame (the one its snap points and positionToWorld use),
    fitted to the template's snap points: local x = x0 + xu*u, z = z0 + zv*v for image fractions u, v."""
    snaps = [(p['Position']['x'], p['Position']['y'], p['Position']['z']) for p in board.get('AttachedSnapPoints', [])]
    slots = [(im.ROW_X + i * im.ROW_STEP, im.SPACES_Y) for i in range(9)]
    slots += [(im.ROW_X + i * im.ROW_STEP, im.MARKET_Y) for i in range(10)]
    slots += list(im.DECK_SLOTS.values())
    uv = [((x + im.SLOT_W / 2) / im.BOARD_W, (y + im.SLOT_H / 2) / im.BOARD_H) for x, y in slots]
    # v7: the token snap points under the spaces and market cards (without them the fit matched those to the
    # slots and came out wrong: the Out of game pile and the track markers landed off their spots, Dec 19)
    uv += [((im.ROW_X + i * im.ROW_STEP + im.SLOT_W / 2 + dx) / im.BOARD_W, y / im.BOARD_H)
           for y in (im.SPACE_TOKEN_Y, im.MARKET_TOKEN_Y) for i in range(10) for dx in im.TOKEN_DX]
    m = {'x0': 8.35, 'xu': -16.75, 'z0': -8.34, 'zv': 16.72, 'y': 0.59}       # Josh's layout, Nov 23
    if len(snaps) < 4:
        return m
    for _ in range(5):                                       # match each snap to its slot, then refit
        pairs = []
        for x, y, z in snaps:
            u, v = min(uv, key=lambda t: (m['x0'] + m['xu'] * t[0] - x) ** 2 + (m['z0'] + m['zv'] * t[1] - z) ** 2)
            pairs.append((u, v, x, z))

        def line(ts, vs):
            n = len(ts)
            mt, mv = sum(ts) / n, sum(vs) / n
            var = sum((t - mt) ** 2 for t in ts)
            if var == 0:
                return None
            k = sum((t - mt) * (v - mv) for t, v in zip(ts, vs)) / var
            return mv - k * mt, k

        fx = line([p[0] for p in pairs], [p[2] for p in pairs])
        fz = line([p[1] for p in pairs], [p[3] for p in pairs])
        if not fx or not fz:
            break
        m.update({'x0': fx[0], 'xu': fx[1], 'z0': fz[0], 'zv': fz[1]})
    m['y'] = sum(p[1] for p in snaps) / len(snaps)
    return m


def board_local(m: dict, px: float, py: float) -> list:
    """A board image pixel in the board's own frame."""
    u, v = px / im.BOARD_W, py / im.BOARD_H
    return [round(m['x0'] + m['xu'] * u, 4), round(m['y'], 4), round(m['z0'] + m['zv'] * v, 4)]


def _is_space(o: dict) -> bool:
    return o.get('Name') == 'Card' and o.get('CustomDeck', {}).keys() == {'6'}


def _continue_row(objs: list, key: tuple, t_by_key: dict) -> bool:
    """A public space the template doesn't have (Antitrust Court, Dec 3) goes one step past the last space in
    the template's row, with the row's height, rotation and size. False if it isn't a space."""
    o = next(x for x, k in zip(objs, obj_keys(objs)) if k == key)
    row = sorted((t for t in t_by_key.values() if _is_space(t)), key=lambda t: t['Transform']['posX'])
    if not _is_space(o) or len(row) < 2:
        return False
    taken = [x['Transform']['posX'] for x in objs if _is_space(x) and x is not o and x.get('_placed')]
    xs = [t['Transform']['posX'] for t in row]
    gaps = sorted(b - a for a, b in zip(xs, xs[1:]))
    step = gaps[len(gaps) // 2]
    last = row[-1]['Transform']
    x = max([xs[-1]] + taken) + step
    o['Transform'] = dict(last, posX=x)
    o['Locked'] = row[-1].get('Locked', False)
    o['_placed'] = True
    return True


def _walk(o: dict):
    yield o
    for x in o.get('ContainedObjects', []):
        yield from _walk(x)


def fresh_guids(objs: list, extra: list, remap: dict, matched: set) -> None:
    """Every GUID in the save must be unique (Dec 3 fix). Objects the template doesn't have (a new space, the
    cards inside decks, the cube in each goods bag) keep their build GUIDs, which can repeat one the template
    gave another object: a card added to the build shifts the GUID sequence. Those get fresh GUIDs. Top-level
    ones are noted in remap so the setup script's references follow."""
    fixed = {o['GUID'] for o in objs if id(o) in matched}                    # top-level, from the template
    for t in extra:
        fixed |= {x['GUID'] for x in _walk(t)}
    _used.update(fixed)
    for o in objs:
        _used.update(x['GUID'] for x in _walk(o))
    seen = set(fixed)
    for o in objs:
        for x in _walk(o):
            if x is o and id(o) in matched:
                continue
            if x['GUID'] in seen:
                new = guid()
                if x is o:
                    remap[x['GUID']] = new
                x['GUID'] = new
            seen.add(x['GUID'])


def apply_template(objs: list, cfg: dict, tpl: dict) -> list:
    """Give the built objects the template's GUIDs, positions, sizes, locks and snap points. Template objects
    the build doesn't make (hand zones, anything added by hand) are kept as they are."""
    t_objs = tpl['ObjectStates']
    seen = set()                       # a template saved from a build with repeated GUIDs (Dec 3): first one keeps it
    for t in t_objs:
        _used.update(x['GUID'] for x in _walk(t))
    for t in t_objs:
        for x in _walk(t):
            if x['GUID'] in seen:
                x['GUID'] = guid()
            seen.add(x['GUID'])
    t_by_key = dict(zip(obj_keys(t_objs), t_objs))
    used, remap, missing, matched = set(), {}, [], set()
    old_name = {v: c for c, v in printed.NAMES.items() if v != c}
    for o, k in zip(objs, obj_keys(objs)):
        t = t_by_key.get(k)
        if t is None and k[1] in old_name:          # a renamed space (Dec 26) takes its old name's place
            t = t_by_key.get((k[0], old_name[k[1]], k[2]))
            if t is not None and id(t) in used:
                t = None
        if t is None:
            missing.append(k)
            continue
        used.add(id(t))
        matched.add(id(o))
        remap[o['GUID']] = t['GUID']
        o['GUID'] = t['GUID']
        o['Transform'] = dict(t['Transform'])
        o['Locked'] = t.get('Locked', False)
        if t.get('AttachedSnapPoints'):
            o['AttachedSnapPoints'] = t['AttachedSnapPoints']
        for f in ('ImageScalar', 'WidthScale'):
            if 'CustomImage' in o and f in t.get('CustomImage', {}):
                o['CustomImage'][f] = t['CustomImage'][f]
    rough = [k for k in missing if not _continue_row(objs, k, t_by_key)]
    if rough:
        print('Not in the layout template (left at a rough spot): ' + ', '.join(f'{k[1] or k[0]}' for k in rough))
    placed = [k for k in missing if k not in rough]
    if placed:
        print('Not in the layout template (placed at the end of the space row): ' +
              ', '.join(f'{k[1] or k[0]}' for k in placed))
    extra = [t for t in t_objs if id(t) not in used]
    fresh_guids(objs, extra, remap, matched)
    names = sorted({t['Name'] for t in extra if t['Name'] != 'HandTrigger'})
    if names:
        print('Kept from the layout template as they are: ' + ', '.join(names))

    def swap(v):
        if isinstance(v, str):
            return remap.get(v, v)
        if isinstance(v, list):
            return [swap(x) for x in v]
        if isinstance(v, dict):
            return {k: swap(x) for k, x in v.items()}
        return v

    cfg.update(swap(cfg))
    for o in objs:
        o.pop('_placed', None)
    return objs + extra


def load_json(path: str):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def load_manifest() -> dict:
    return load_json(MANIFEST) if os.path.exists(MANIFEST) else {}


def adopt(path: str, groups: dict) -> None:
    """Take a save made in TTS as the layout template, and record its cloud image addresses as current."""
    save = load_json(path)
    try:
        if json.loads(save.get('LuaScriptState') or '{}').get('done'):
            sys.exit('That save is after Setup was pressed. Adopt one saved before setup (load the module, arrange, '
                     'save, then adopt).')
    except ValueError:
        pass
    sigs = signatures(groups)
    found, owner, clash = {}, {}, set()
    for o in save['ObjectStates']:
        for name, url in image_urls(o).items():
            if url.startswith('file:') or not url:
                continue
            if url in owner and owner[url] != name:
                if name not in clash:
                    print(f'  {name} uses the same address as {owner[url]}: left out, it needs uploading')
                clash.add(name)
                continue
            owner.setdefault(url, name)
            found[name] = url
    manifest = {n: {'sig': sigs[n], 'url': u} for n, u in sorted(found.items()) if n in sigs}
    for n, e in load_manifest().items():           # images Josh made himself stay pinned (Dec 3: his board)
        if e.get('pinned') and n in manifest:
            manifest[n]['pinned'] = True
    if os.path.abspath(path) != os.path.abspath(TEMPLATE):
        shutil.copyfile(path, TEMPLATE)
    with open(MANIFEST, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=1)
    left = sorted(set(sigs) - set(manifest))
    print(f'Layout template: {TEMPLATE}')
    print(f'Cloud images recorded: {len(manifest)} of {len(sigs)}' + (f' (not on the cloud: {", ".join(left)})' if left else ''))


def save_json(objs, consts, tpl, seat4=None) -> dict:
    note = RULES
    if seat4:
        note = RULES.replace('   7 stake tokens (setup removes one) and the second seat starts with $7.\n',
                             '   7 stake tokens (setup removes one) and the second seat starts with $7.\n'
                             '   With 4 players (balance tune), the seats start with ' +
                             ' / '.join(f'${START_MONEY + m}' for m in seat4) + '.\n', 1)
    out = {'SaveName': SAVE_NAME, 'EpochTime': 0, 'Date': '', 'VersionNumber': 'v13.2.2',
           'GameMode': SAVE_NAME, 'GameType': 'Game', 'GameComplexity': '', 'Tags': [], 'Gravity': 0.5,
           'PlayArea': 1.0, 'Table': 'Table_RPG', 'Sky': 'Sky_Museum', 'Note': note, 'Rules': '',
           'TabStates': {}, 'Grid': {'Type': 0, 'Lines': False, 'Snapping': False, 'Offset': False},
           'Hands': {'Enable': True, 'DisableUnused': False, 'Hiding': 0}}
    for k in ('VersionNumber', 'Gravity', 'PlayArea', 'Table', 'TableURL', 'Sky', 'SkyURL', 'TabStates', 'Grid',
              'Lighting', 'Hands', 'ComponentTags', 'Turns', 'DecalPallet', 'MusicPlayer'):
        if k in tpl:
            out[k] = tpl[k]
    out.update({'LuaScript': lua_script(consts), 'LuaScriptState': json.dumps({'done': False}), 'XmlUI': XML_UI,
                'ObjectStates': objs})
    return out


def lua_constants(objs: list, cfg: dict, tpl: dict) -> dict:
    by_guid = {o['GUID']: o for o in objs}
    board = by_guid[cfg['BOARD']]
    m = fit_board(board)
    out_x, out_y = im.DECK_SLOTS['out']
    cx, cy = im.track_cell(0)
    track0 = [board_local(m, cx + 50 + (i % 2) * 70, cy + 80 + (i // 2) * 60) for i in range(4)]
    sx, sy = im.track_cell(START_TRACK)
    track_start = [board_local(m, sx + 50 + (i % 2) * 70, sy + 80 + (i // 2) * 60) for i in range(4)]
    s0, s1 = board_local(m, sx + 50, sy + 80), board_local(m, sx + 50 + im.CELL, sy + 80)
    track_step = [round(b - a, 4) for a, b in zip(s0, s1)]          # one track space along the first row
    home_ids = [cfg['BOARD'], *cfg['CARD_DECKS'].values(), *cfg['SPACE_CARDS'], *cfg['SUPPLY']]
    for p in cfg['SEAT'].values():
        home_ids += [p['mat'], p['zone'], *p['tokens'], p['money'], p['stars'], p['pawn']]
    home = {}
    for g in home_ids:
        t = by_guid[g]['Transform']
        home[g] = {'pos': [t['posX'], t['posY'], t['posZ']], 'rot': [t['rotX'], t['rotY'], t['rotZ']],
                   'scale': [t['scaleX'], t['scaleY'], t['scaleZ']]}
    try:
        cube = json.loads(tpl.get('LuaScriptState') or '{}').get('cubeSize')
    except ValueError:
        cube = None
    consts = dict(cfg)
    consts.update({'START_MONEY': START_MONEY, 'CUBE_SIZE': cube or 0.24, 'TOKENS_2P': TOKENS_2P,
                   'OUT_LOCAL': board_local(m, out_x + im.SLOT_W / 2, out_y + im.SLOT_H / 2),
                   'TRACK0_LOCAL': track0, 'TRACK_START_LOCAL': track_start, 'TRACK_STEP_LOCAL': track_step,
                   'HOME': home})
    return consts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--saves', help='TTS Saves folder (default: TTS\'s Saves folder on this computer)')
    ap.add_argument('--images', help='folder for the images (default: a folder inside the Saves folder)')
    ap.add_argument('--cards', default=DEFAULT_CARDS, help='card file (default: card_options_v7b.json)')
    ap.add_argument('--picks', help='other rows, e.g. "Stock Exchange=J, Refinery=G" (default: the Kept rows)')
    ap.add_argument('--tune', metavar='DIR', help='apply a balance tune\'s current cost/★ centers and 4-player seat '
                    'money (DIR\\tune.json, e.g. results\\v7tune_4p)')
    ap.add_argument('--adjust', help='card_adjust text, e.g. "Kiln=cost+1 pts-1, Mill=pts+2" (on top of --tune)')
    ap.add_argument('--template', default=TEMPLATE, help='layout template save (default: tts_v7/layout_v7.json)')
    ap.add_argument('--adopt', nargs='?', const='', metavar='SAVE',
                    help='take this save (default: the module\'s save in the Saves folder) as the layout template')
    a = ap.parse_args(argv)
    saves = a.saves or default_saves()
    path = os.path.join(saves, SAVE_NAME + '.json')
    adjust, seat4 = {}, None
    if a.tune:
        adjust, seat4 = tune_result(a.tune)
        print(f'Tune {a.tune}: {len(adjust)} cards off their printed cost/★' +
              (f', 4-player seat money +{"/+".join(map(str, seat4))}' if seat4 else ''))
    adjust = merge_adjust(adjust, parse_adjust(a.adjust))
    groups = final_rows(a.cards, {**V7_PICKS, **parse_picks(a.picks)}, adjust)
    if a.adopt is not None:
        src = a.adopt or path
        print(f'Adopting {src}')
        adopt(src, groups)
        return src
    img_dir = a.images or os.path.join(saves, SAVE_NAME + ' images')
    os.makedirs(saves, exist_ok=True)
    counts = {k: (sum(n for _, n in v) if k in ('spaces',) else len(v)) for k, v in groups.items()}
    counts['events'] = EVENT_DECK
    print('Cards: ' + ', '.join(f'{k} {v}' for k, v in counts.items()))
    print(f'Drawing images into {img_dir} ...')
    files = render(groups, img_dir)
    sigs, manifest = signatures(groups), load_manifest()
    local = []

    def U(name):
        e = manifest.get(name)
        if e and (e['sig'] == sigs[name] or e.get('pinned')):     # pinned: an image Josh made himself
            return e['url']
        local.append(name)
        return file_url(files[name])

    objs, cfg = build_objects(groups, files, U)
    tpl = load_json(a.template) if a.template and os.path.exists(a.template) else {'ObjectStates': []}
    if not tpl['ObjectStates']:
        print('No layout template: pieces are left in rough spots.')
    objs = apply_template(objs, cfg, tpl)
    consts = lua_constants(objs, cfg, tpl)
    if seat4:
        consts['SEAT_MONEY_4'] = seat4
    save = save_json(objs, consts, tpl, seat4)
    if os.path.exists(path):
        bdir = os.path.join(img_dir, 'backups')
        os.makedirs(bdir, exist_ok=True)
        shutil.copyfile(path, os.path.join(bdir, time.strftime('%Y-%m-%d %H%M%S') + '.json'))
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(save, f, ensure_ascii=False, indent=1)
    thumb = im.Image.open(files['board']).convert('RGB').resize((512, 295))     # Josh's board, v7 text
    thumb.save(os.path.join(saves, SAVE_NAME + '.png'))
    print(f'Wrote {path}')
    local = sorted(set(local))
    if local:
        print(f'On this PC only (not on the Steam cloud yet): {", ".join(local)}')
        print('  To play with others: load it, Modding > Cloud Manager > Upload all loaded files, save, '
              'then run adopt_tts_v7.bat.')
    else:
        print('All images are on the Steam cloud.')
    print('In Tabletop Simulator: Create > Singleplayer (or Multiplayer) > Games > Save & Load > "Venture Capital v7".')
    return path


if __name__ == '__main__':
    main()
