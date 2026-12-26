"""Make the v7 layout template (layout_v7.json) from Josh's v6 table (auction_engine/tts/layout_v6.json), Dec 19.

    python -m auction_engine.tts_v7.layout

Everything stays where Josh put it, except:
  - the board's snap points are re-placed at the exact centres of the board's slots (the 10 market slots, the 3 tier
    decks and the 4 slots of the bottom row); Josh's hand-placed ones were up to about 0.1 off;
  - the board gets 4 token snap points under each of the 10 public spaces and each of the 10 market slots
    (images.SPACE_TOKEN_Y, MARKET_TOKEN_Y, TOKEN_DX), so a token dropped under a card lands in a neat row;
  - the public spaces and the decks sit exactly on their slots;
  - each mat gets 8 token snap points (images.token_cells) next to its 15 warehouse ones, and the 8 tokens start on
    them.
Run once; the build then reads layout_v7.json like v6 reads layout_v6.json (and adopt replaces it with a saved game).
"""
from __future__ import annotations

import json
import os

from . import images as im
from .build import HERE, fit_board, board_local, _is_space

V6_LAYOUT = os.path.join(os.path.dirname(HERE), 'tts', 'layout_v6.json')
OUT = os.path.join(HERE, 'layout_v7.json')

DECK_NICKS = {'Tier I deck': 'tier1', 'Tier II deck': 'tier2', 'Tier III deck': 'tier3',
              'Starting cards': 'starting', 'Event deck': 'events'}


def slot_centre(x, y):
    return x + im.SLOT_W / 2, y + im.SLOT_H / 2


def snap(p):
    return {'Position': {'x': p[0], 'y': p[1], 'z': p[2]}, 'Rotation': {'x': 0.0, 'y': 0.0, 'z': 0.0}}


def board_snaps(m) -> list:
    pts = [slot_centre(im.ROW_X + i * im.ROW_STEP, im.MARKET_Y) for i in range(10)]
    pts += [slot_centre(*im.DECK_SLOTS[k]) for k in ('tier1', 'tier2', 'tier3', 'starting', 'events',
                                                     'event_discard', 'out')]
    for y in (im.SPACE_TOKEN_Y, im.MARKET_TOKEN_Y):
        for i in range(10):
            cx = slot_centre(im.ROW_X + i * im.ROW_STEP, 0)[0]
            pts += [(cx + dx, y) for dx in im.TOKEN_DX]
    return [snap(board_local(m, x, y)) for x, y in pts]


def mat_local(px, py):
    """A mat image pixel in the mat's own frame (a Custom_Tile spans x ±(W/H), z ±1; the image is turned 180°)."""
    half = im.MAT_W / im.MAT_H
    return [round((0.5 - px / im.MAT_W) * 2 * half, 4), 0.05, round((py / im.MAT_H - 0.5) * 2, 4)]


def mat_snaps() -> list:
    return [snap(mat_local(*im.warehouse_cell(i))) for i in range(15)] + [snap(mat_local(*c)) for c in im.token_cells()]


def to_world(o, p):
    """A point in a flat object's own frame to the table (turned only about y, by 0 or 180)."""
    t = o['Transform']
    turned = abs(((t['rotY'] + 90) % 360) - 270) < 1        # rotY ≈ 180
    sx, sz = t['scaleX'], t['scaleZ']
    k = -1 if turned else 1
    return t['posX'] + k * p[0] * sx, t['posZ'] + k * p[2] * sz


def board_world(objs, board, m):
    """board local -> table, fitted from the decks that sit on the board's slots (TTS stretches a board's frame to
    its image, so x and z scale differently)."""
    pairs = []
    for o in objs:
        k = DECK_NICKS.get(o.get('Nickname'))
        if o['Name'] == 'Deck' and k:
            loc = board_local(m, *slot_centre(*im.DECK_SLOTS[k]))
            pairs.append((loc[0], loc[2], o['Transform']['posX'], o['Transform']['posZ']))

    def fit(ls, ws):
        n = len(ls)
        ml, mw = sum(ls) / n, sum(ws) / n
        k = sum((a - ml) * (b - mw) for a, b in zip(ls, ws)) / sum((a - ml) ** 2 for a in ls)
        return k, mw - k * ml
    kx, bx = fit([p[0] for p in pairs], [p[2] for p in pairs])
    kz, bz = fit([p[1] for p in pairs], [p[3] for p in pairs])
    return lambda loc: (round(kx * loc[0] + bx, 4), round(kz * loc[2] + bz, 4))


def make(src=V6_LAYOUT, out=OUT):
    tpl = json.load(open(src, encoding='utf-8'))
    objs = tpl['ObjectStates']
    board = next(o for o in objs if o['Name'] == 'Custom_Board')
    m = fit_board(board)
    w = board_world(objs, board, m)
    board['AttachedSnapPoints'] = board_snaps(m)
    for o in objs:                                        # decks onto their slots
        k = DECK_NICKS.get(o.get('Nickname'))
        if o['Name'] == 'Deck' and k:
            o['Transform']['posX'], o['Transform']['posZ'] = w(board_local(m, *slot_centre(*im.DECK_SLOTS[k])))
    spaces = sorted((o for o in objs if _is_space(o)), key=lambda o: o['Transform']['posX'])
    for i, o in enumerate(spaces):                        # slot 0 is the board's left as Orange sees it (-x)
        o['Transform']['posX'], o['Transform']['posZ'] = w(board_local(
            m, *slot_centre(im.ROW_X + i * im.ROW_STEP, im.SPACES_Y)))
    for o in objs:
        nick = o.get('Nickname', '')
        if o['Name'] == 'Custom_Tile' and nick.endswith(' mat'):
            o['AttachedSnapPoints'] = mat_snaps()
            color = nick.split()[0]
            toks = [t for t in objs if t['Name'] == 'Custom_Token' and t.get('Nickname') == f'{color} token']
            toks.sort(key=lambda t: t['Transform']['posX'] * (1 if 90 < o['Transform']['rotY'] < 270 else -1))
            for t, c in zip(toks, im.token_cells()):
                t['Transform']['posX'], t['Transform']['posZ'] = to_world(o, mat_local(*c))
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(tpl, f, ensure_ascii=False, indent=1)
    return out


if __name__ == '__main__':
    print(make())
