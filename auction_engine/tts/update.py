"""Update the cards in Josh's Tabletop Simulator save, and nothing else.

    python -m auction_engine.tts.update [--save SAVE] [--cards FILE] [--out SAVE] [--images DIR]

Reads the save (by default "Venture Capital v6.json" in the TTS Saves folder) and the card file (by default the
final set, card_options_v6c14.json). Every card whose name and text already match is left exactly as it is,
with its cloud image. The board, mats, tokens, sizes, positions and scripts aren't touched. Only cards whose text
changed (or that are new) are redrawn, onto one small image per deck:

  <images>/tier1_patch_MMDD_HHMM.png      ...one per deck that changed
  the save                                those cards point at the placeholder  update_link_tier1_patch_MMDD_HHMM

To finish: upload each image in TTS (Modding > Cloud Manager), copy its link, and in the save replace the
placeholder with that link (Notepad++ Ctrl+H; a double click selects the whole placeholder). Until then TTS
can't load those cards' faces. The old save is kept in <Saves>/Venture Capital v6 backups/.

It also takes the "Re-tidy the table" button out of the setup panel, and (v12) makes the setup buttons put the
track markers on 2 instead of 0, and (Dec 16) on 5: a small edit to the setup script and the rules note, nothing
else. When any public space changes, every space card is redrawn, so their faces stay alike.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import shutil
import sys
import time

from . import build, images as im

DEFAULT_CARDS = os.path.join(os.path.dirname(build.HERE), 'data', 'card_options_v6c14.json')   # v6 final (Dec 16)
DECKS = {'Tier I deck': 'tier1', 'Tier II deck': 'tier2', 'Tier III deck': 'tier3', 'Starting cards': 'starting',
         'Event deck': 'events'}


def wanted(groups: dict) -> dict:
    """{deck name: [(card name, text, draw)]} in the order the cards should be, from the card file."""
    biz = lambda r: (r[2], build.describe(r), lambda r=r: im.business_face(r))
    out = {f'tier{t}': [biz(r) for r in groups[f'tier{t}']] for t in (1, 2, 3)}
    out['starting'] = [(r[2], build.describe(r), lambda r=r: im.starting_face(r)) for r in groups['starting']]
    out['events'] = [(n, build._txt(e), lambda n=n, e=e: im.event_face(n, e)) for n, e in build.event_cards(groups['events'])]
    out['spaces'] = [(r[2], build.describe(r), lambda r=r: im.space_face(r)) for r, n in groups['spaces'] for _ in range(n)]
    return out


def _keys_in_use(save: dict) -> set:
    keys = set()
    for o in save['ObjectStates']:
        for x in build._walk(o):
            keys |= {int(k) for k in x.get('CustomDeck', {})}
    return keys


def _guids(save: dict) -> set:
    return {x['GUID'] for o in save['ObjectStates'] for x in build._walk(o)}


def plan(cards: list, want: list) -> tuple:
    """Match a deck's cards (save objects) to the wanted (name, text) list.
    Returns (keep, change, add, remove): change = [(card object, wanted index)], add = [wanted index],
    remove = [card object]. An exact name-and-text match is kept; a card with a wanted name but new text is
    changed; a card no longer wanted is removed; a wanted card with nothing left to change is added."""
    left = list(range(len(want)))
    keep, rest = [], []
    for c in cards:
        i = next((i for i in left if want[i][0] == c.get('Nickname') and want[i][1] == c.get('Description')), None)
        if i is None:
            rest.append(c)
        else:
            left.remove(i)
            keep.append(c)
    change, remove = [], []
    for c in rest:
        i = next((i for i in left if want[i][0] == c.get('Nickname')), None)
        if i is None:
            remove.append(c)
        else:
            left.remove(i)
            change.append((c, i))
    for c in list(remove):                          # a renamed card takes the place of one that went away
        if left:
            change.append((c, left.pop(0)))
            remove.remove(c)
    return keep, change, left, remove


def update(save: dict, groups: dict, img_dir: str, stamp: str) -> list:
    """Patch the save in place. Returns [(deck, image file, placeholder, [card names])] for what changed."""
    want = wanted(groups)
    used_keys, used_guids = _keys_in_use(save), _guids(save)
    build._used.update(used_guids)
    report = []

    def patch(deck: str, targets: list, template: dict):
        """targets: [(card object, (name, text, draw))]. Draws them onto one image and points them at it."""
        if not targets:
            return
        faces, index = [], {}
        for _, (name, text, draw) in targets:
            if (name, text) not in index:
                index[(name, text)] = len(faces)
                faces.append(draw())
        sheet, cols, rows = im.sheet(faces)
        fname = f'{deck}_patch_{stamp}'
        os.makedirs(img_dir, exist_ok=True)
        sheet.save(os.path.join(img_dir, fname + '.png'), optimize=True)
        key = max(used_keys | {6}) + 1
        used_keys.add(key)
        back = next(iter(template['CustomDeck'].values()))['BackURL']
        spec = {str(key): {'FaceURL': 'update_link_' + fname, 'BackURL': back, 'NumWidth': cols, 'NumHeight': rows,
                           'BackIsHidden': True, 'UniqueBack': False, 'Type': 0}}
        for c, (name, text, _) in targets:
            c['Nickname'], c['Description'] = name, text
            c['CardID'] = key * 100 + index[(name, text)]
            c['CustomDeck'] = copy.deepcopy(spec)
        report.append((deck, fname + '.png', 'update_link_' + fname, sorted({n for _, (n, _, _) in targets})))

    for o in save['ObjectStates']:
        deck = DECKS.get(o.get('Nickname')) if o.get('Name') == 'Deck' else None
        if not deck:
            continue
        cards = o['ContainedObjects']
        keep, change, add, remove = plan(cards, want[deck])
        targets = [(c, want[deck][i]) for c, i in change]
        for i in add:                                # a new card: a copy of one of the deck's cards
            c = copy.deepcopy(cards[0])
            c['GUID'] = build.guid()
            cards.append(c)
            targets.append((c, want[deck][i]))
        for c in remove:
            cards.remove(c)
        patch(deck, targets, cards[0])
        if remove:
            report.append((deck, None, None, ['removed: ' + c.get('Nickname', '?') for c in remove]))
        o['CustomDeck'] = {k: v for c in cards for k, v in c['CustomDeck'].items()}
        o['DeckIDs'] = [c['CardID'] for c in cards]

    space_names = {n for n, _, _ in want['spaces']}
    spaces = [o for o in save['ObjectStates'] if o.get('Name') == 'Card' and
              (o.get('Nickname') in space_names or build._is_space(o))]
    if spaces:
        keep, change, add, remove = plan(spaces, want['spaces'])
        if add or remove:
            print('Public spaces added or removed: place them by hand (' +
                  ', '.join([want['spaces'][i][0] for i in add] + [c['Nickname'] for c in remove]) + ').')
        if change:                                   # Dec 16: redraw every space so their faces stay alike (footer)
            change = [(c, i) for c, i in change] + [(c, want['spaces'].index(next(w for w in want['spaces']
                                                                                if w[0] == c.get('Nickname'))))
                                                    for c in keep]
        patch('spaces', [(c, want['spaces'][i]) for c, i in change], spaces[0])
    return report


def drop_retidy(save: dict) -> bool:
    """Takes the "Re-tidy the table" button out of the setup panel."""
    xml = save.get('XmlUI', '')
    new = re.sub(r'\s*<Button onClick="relayout"[^>]*>.*?</Button>', '', xml, flags=re.S)
    save['XmlUI'] = new
    return new != xml


SEAT_DEF = '-- Extra starting resources by player count and seat (Dec 5, v6 final): with 2 players the second seat starts with\n-- $2 more, 2 stars and one step higher on the track; 3 players start with $6 / $7 / $8 in seat order.\nlocal SEAT_EXTRA = {\n    [2] = {money = {0, 2}, stars = {0, 2}, track = {0, 1}},\n    [3] = {money = {0, 1, 2}},\n}\n\nlocal function extra(n, kind, i)\n    local e = SEAT_EXTRA[n]\n    return (e and e[kind] and e[kind][i]) or 0\nend\n\n'
OLD_M, NEW_M = 'local m = obj(p.money); if m then m.Counter.setValue(START_MONEY) end', 'local m = obj(p.money); if m then m.Counter.setValue(START_MONEY + extra(n, "money", i)) end'
OLD_S, NEW_S = 'local s = obj(p.stars); if s then s.Counter.setValue(0) end', 'local s = obj(p.stars); if s then s.Counter.setValue(extra(n, "stars", i)) end'
OLD_C, V13_C, FINAL_C = '-- starting resources: $6, 2 Red, 2 Green in the first warehouse cells; track markers on 2', '-- starting resources: $6 (3 players: $6/$7/$8 by seat), 2 Red, 2 Green in the first warehouse cells; markers on 2', '-- starting resources: $6, 2 Red, 2 Green in the first warehouse cells, track markers on 2, plus SEAT_EXTRA'
OLD_B, V13_BL, FINAL_BL = 'broadcastToAll("Venture Capital set up for " .. n .. " players. Seat order: " .. order .. ".", {1, 1, 1})', 'if SEAT_EXTRA[n] then broadcastToAll("Later seats start with more money (see the money counters).", {0.9, 0.9, 0.8}) end', 'if SEAT_EXTRA[n] then broadcastToAll("Later seats start ahead to make up for moving later: see their money and star counters and track markers.", {0.9, 0.9, 0.8}) end'
V13_HEAD, FINAL_HEAD = '-- Extra starting resources by player count and seat (Dec 5): 3 players start with $6 / $7 / $8 in seat order.\nlocal SEAT_EXTRA = {\n    [3] = {money = {0, 1, 2}},\n}', '-- Extra starting resources by player count and seat (Dec 5, v6 final): with 2 players the second seat starts with\n-- $2 more, 2 stars and one step higher on the track; 3 players start with $6 / $7 / $8 in seat order.\nlocal SEAT_EXTRA = {\n    [2] = {money = {0, 2}, stars = {0, 2}, track = {0, 1}},\n    [3] = {money = {0, 1, 2}},\n}'
OLD_P, NEW_P = 'if pawn then pawn.setPosition(onBoard(TRACK_START_LOCAL[i], 0.6)) end', 'if pawn then\n                local t, k = TRACK_START_LOCAL[i], extra(n, "track", i)\n                pawn.setPosition(onBoard({t[1] + k * TRACK_STEP_LOCAL[1], t[2] + k * TRACK_STEP_LOCAL[2],\n                                         t[3] + k * TRACK_STEP_LOCAL[3]}, 0.6))\n            end'

LUA_EDITS = [   # (old, new, skip if this is already in the script), applied in order
    # v12 (Dec 4): track markers start on 2
    ('track markers to 0', 'track markers on 2', None),
    ('pawn.setPosition(onBoard(TRACK0_LOCAL[i], 0.6))', 'pawn.setPosition(onBoard(TRACK_START_LOCAL[i], 0.6))', None),
    ('with a token on each; move up 1 on the track for each.', 'with a token on each. Your track marker stays on 2.', None),
    # v13 and v6 final (Dec 5): extra starting money, stars and track by seat (SEAT_EXTRA)
    ('local function seatsFor(n)', SEAT_DEF + 'local function seatsFor(n)', 'local SEAT_EXTRA'),
    (V13_HEAD, FINAL_HEAD, None),
    (OLD_M, NEW_M, None), (OLD_S, NEW_S, None),
    (OLD_C, FINAL_C, None), (V13_C, FINAL_C, None),
    (OLD_B, OLD_B + '\n        ' + FINAL_BL, 'if SEAT_EXTRA[n] then broadcastToAll'),
    (V13_BL, FINAL_BL, None),
    (OLD_P, NEW_P, None),
    # v6 final (Dec 16): track markers start on 5
    ('track markers on 2, plus SEAT_EXTRA', 'track markers on 5, plus SEAT_EXTRA', None),
    ('Your track marker stays on 2.', 'Your track marker stays on 5.', None),
]
NOTE_EDITS = [
    ('and sets $6, 2 Red, 2 Green and the track marker\n   at 0 for each player.',
     'and sets $6, 2 Red, 2 Green and the track marker\n   on 2 for each player. Seeding your two cards gives their '
     'Actions only; it doesn\'t move your marker.'),
    ("Actions only; it doesn't move your marker.",
     "Actions only; it doesn't move your marker. With 3 players, the second and third seats start with $7 and $8."),
    ("the second and third seats start with $7 and $8.",
     "the second and third seats start with $7 and $8. With 2 players, the second seat starts\n   with $8, ★2 and on "
     "track space 3."),
    # v6 final (Dec 16): track markers start on 5
    ('the track marker\n   on 2 for each player.', 'the track marker\n   on 5 for each player.'),
    ('★2 and on track space 3.', '★2 and on track space 6.'),
]


def _track_start(lua: str) -> str | None:
    """The TRACK_START_LOCAL line: the space-0 marker spots (TRACK0_LOCAL in the script) moved START_TRACK cells
    along the track. The board's pixel-to-table scale comes from the two side-by-side spots, 70 pixels apart."""
    m = re.search(r'^TRACK0_LOCAL = (\{.*\})$', lua, flags=re.M)
    if not m:
        return None
    pts = [[float(x) for x in g.split(',')] for g in re.findall(r'\{([^{}]+)\}', m.group(1))]
    if len(pts) != 4:
        return None
    per_px = (pts[1][0] - pts[0][0]) / 70
    dx = build.START_TRACK * im.CELL * per_px
    moved = [[x + dx, y, z] for x, y, z in pts]
    return 'TRACK_START_LOCAL = ' + build.lua_value([[round(v, 4) for v in p] for p in moved])


def _track_step(lua: str) -> str | None:
    """The TRACK_STEP_LOCAL line: one track space along the first row, in the board's frame, from the two side-by-side
    space-0 spots (70 pixels apart) in the script's TRACK0_LOCAL."""
    m = re.search(r'^TRACK0_LOCAL = (\{.*\})$', lua, flags=re.M)
    if not m:
        return None
    pts = [[float(x) for x in g.split(',')] for g in re.findall(r'\{([^{}]+)\}', m.group(1))]
    if len(pts) != 4:
        return None
    step = [round((b - a) * im.CELL / 70, 4) for a, b in zip(pts[0], pts[1])]
    return 'TRACK_STEP_LOCAL = ' + build.lua_value(step)


def patch_setup(save: dict) -> list:
    """Track markers start on 2 (v12) and later seats start ahead (v6 final): edits the setup script and the rules
    note in place, nothing else.
    Returns what changed (empty if the save already has it)."""
    lua, done = save.get('LuaScript', ''), []
    if lua and 'TRACK_START_LOCAL =' not in lua:
        line = _track_start(lua)
        if line is None:
            print(f'Setup script: TRACK0_LOCAL not found; track markers still go to 0 '
                  f'(move them to {build.START_TRACK} by hand).')
        else:
            lua = re.sub(r'^(TRACK0_LOCAL = .*)$', lambda m: m.group(1) + '\n' + line, lua, count=1, flags=re.M)
            done.append(f'track marker spots for space {build.START_TRACK}')
    elif lua:                                        # Dec 16: the start space moved (2 -> 5)
        line = _track_start(lua)
        old = re.search(r'^TRACK_START_LOCAL = .*$', lua, flags=re.M)
        if line and old and old.group(0) != line:
            lua = lua[:old.start()] + line + lua[old.end():]
            done.append(f'track marker spots moved to space {build.START_TRACK}')
    if lua and 'TRACK_STEP_LOCAL =' not in lua:
        line = _track_step(lua)
        if line:
            lua = re.sub(r'^(TRACK0_LOCAL = .*)$', lambda m: m.group(1) + '\n' + line, lua, count=1, flags=re.M)
            done.append('track step')
    for old, new, skip in LUA_EDITS:
        if old in lua and new not in lua and not (skip and skip in lua):
            lua = lua.replace(old, new)
            done.append('setup: ' + new.strip().splitlines()[0][:70])
    save['LuaScript'] = lua
    note = save.get('Note', '')
    for old, new in NOTE_EDITS:
        if old in note and new not in note:
            save['Note'] = note = note.replace(old, new)
            done.append('rules note')
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--save', help='the save to update (default: the module\'s save in the TTS Saves folder)')
    ap.add_argument('--cards', default=DEFAULT_CARDS, help='card file (default: card_options_v6c14.json)')
    ap.add_argument('--out', help='where to write the updated save (default: over --save, keeping a backup)')
    ap.add_argument('--images', help='folder for the new card images (default: "<Saves>/Venture Capital v6 updates")')
    a = ap.parse_args(argv)
    path = a.save or os.path.join(build.default_saves(), build.SAVE_NAME + '.json')
    if not os.path.exists(path):
        sys.exit(f'No save at {path}. Pass --save "C:\\path\\to\\save.json".')
    save = build.load_json(path)
    folder = os.path.dirname(os.path.abspath(path))
    img_dir = a.images or os.path.join(folder, build.SAVE_NAME + ' updates')
    stamp = time.strftime('%m%d_%H%M')
    report = update(save, build.final_rows(a.cards), img_dir, stamp)
    retidy = drop_retidy(save)
    setup = patch_setup(save)
    out = a.out or path
    if os.path.exists(out):
        bdir = os.path.join(folder, build.SAVE_NAME + ' backups')
        os.makedirs(bdir, exist_ok=True)
        shutil.copyfile(out, os.path.join(bdir, time.strftime('%Y-%m-%d %H%M%S') + '.json'))
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(save, f, ensure_ascii=False, indent=1)
    print(f'Wrote {out}' + (' (removed the Re-tidy button)' if retidy else ''))
    if setup:
        print(f'Setup: track markers now start on {build.START_TRACK} (' + '; '.join(setup) + ').')
    if not any(r[1] for r in report):
        print('No card changed: nothing to upload.')
    for deck, fname, holder, names in report:
        if fname:
            print(f'\n{deck}: {len(names)} card(s) changed: {", ".join(names)}')
            print(f'  upload   {os.path.join(img_dir, fname)}')
            print(f'  replace  {holder}')
        else:
            print(f'\n{deck}: ' + ', '.join(names))
    if any(r[1] for r in report):
        lines = [f'{holder}  ->  upload {fname}' for _, fname, holder, _ in report if fname]
        with open(os.path.join(img_dir, f'placeholders_{stamp}.txt'), 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines) + '\n')
        print('\nUpload each image (Modding > Cloud Manager), then replace its placeholder in the save with the link.')
    return out


if __name__ == '__main__':
    main()
