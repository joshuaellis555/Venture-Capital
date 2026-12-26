"""Update the cards in the v7 Tabletop Simulator save, and nothing else (Dec 20: v7 final).

    python -m auction_engine.tts_v7.update [--save SAVE] [--cards FILE] [--out SAVE] [--images DIR]
                                           [--picks "Card=X,..."] [--tune RUN_DIR] [--adjust "Card=cost+1 pts-1,..."]

The v7 counterpart of the v6 module's update (auction_engine/tts/update.py, which stays as it was). Reads the save
(by default "Venture Capital v7.json" in the TTS Saves folder) and the v7 card set as build_tts_v7.bat would draw it
(card_options_v7b.json's Kept rows = v7 final; --picks, --tune and --adjust as in the build). Every card whose name
and text already match is left exactly as it is, with its cloud image. The board, mats, tokens, sizes, positions,
snap points and scripts aren't touched. Only cards whose text changed (or that are new) are redrawn, onto one small
image per deck:

  <images>/tier1_patch_MMDD_HHMM.png      ...one per deck that changed
  the save                                those cards point at the placeholder  update_link_tier1_patch_MMDD_HHMM

To finish: upload each image in TTS (Modding > Cloud Manager), copy its link, and in the save replace the
placeholder with that link (Notepad++ Ctrl+H; a double click selects the whole placeholder). Until then TTS can't
load those cards' faces. The old save is kept in <Saves>/Venture Capital v7 backups/.

With --tune, a tune's 4-player seat money also goes into the setup script and the rules note (a small edit).
When any public space changes, every space card is redrawn, so their faces stay alike.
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
from ..tts.update import _guids, _keys_in_use, plan

DECKS = {'Tier I deck': 'tier1', 'Tier II deck': 'tier2', 'Tier III deck': 'tier3', 'Starting cards': 'starting',
         'Event deck': 'events'}


def wanted(groups: dict) -> dict:
    """{deck name: [(card name, text, draw)]} in the order the cards should be, from the card file."""
    biz = lambda r: (r[2], build.describe(r), lambda r=r: im.business_face(r))
    out = {f'tier{t}': [biz(r) for r in groups[f'tier{t}']] for t in (1, 2, 3)}
    out['starting'] = [(r[2], build.describe(r), lambda r=r: im.starting_face(r)) for r in groups['starting']]
    out['events'] = [(n, build._txt(e), lambda n=n, e=e: im.event_face(n, e))
                     for n, e in build.event_cards(groups['events'])]
    out['spaces'] = [(r[2], build.describe(r), lambda r=r: im.space_face(r)) for r, n in groups['spaces'] for _ in range(n)]
    return out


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
        sheet.save(os.path.join(img_dir, fname + '.png'))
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
        if change:                                   # redraw every space so their faces stay alike
            change = list(change) + [(c, want['spaces'].index(next(w for w in want['spaces']
                                                                    if w[0] == c.get('Nickname'))))
                                     for c in keep]
        patch('spaces', [(c, want['spaces'][i]) for c, i in change], spaces[0])
    return report


SEAT_HOOK = 'if SEAT_MONEY_4 then SEAT_EXTRA[4] = {money = SEAT_MONEY_4} end     -- only in a build from a balance tune (--tune)\n'
NOTE_4P = re.compile(r'   With 4 players \(balance tune\), the seats start with [^\n]*\n')
NOTE_2P = '   7 bid tokens (setup removes one) and the second seat starts with $7.\n'


def patch_seat_money(save: dict, seat4: list | None) -> list:
    """A tune's 4-player seat money in the setup script and the rules note (None: back to $6 each). Returns what
    changed."""
    done = []
    lua = save.get('LuaScript', '')
    new = re.sub(r'(?m)^SEAT_MONEY_4 = [^\n]*\n', '', lua)
    if seat4:
        if SEAT_HOOK not in new:
            m = re.search(r'local SEAT_EXTRA = \{.*?\n\}\n', new, flags=re.S)
            if not m:
                raise ValueError('the setup script has no SEAT_EXTRA table: rebuild with build_tts_v7.bat instead')
            new = new[:m.end()] + SEAT_HOOK + new[m.end():]
        at = new.find('local SEATS = ')                 # the build's constants sit just above this line
        at = at if at >= 0 else 0
        new = new[:at] + 'SEAT_MONEY_4 = ' + build.lua_value(seat4) + '\n' + new[at:]
    if new != lua:
        save['LuaScript'] = new
        done.append('setup script')
    note = save.get('Note', '')
    nn = NOTE_4P.sub('', note)
    if seat4 and NOTE_2P in nn:
        nn = nn.replace(NOTE_2P, NOTE_2P + '   With 4 players (balance tune), the seats start with ' +
                        ' / '.join(f'${build.START_MONEY + m}' for m in seat4) + '.\n', 1)
    for was in ('Venture Capital v7 (prototype module, Dec 19)',
                'Venture Capital v7 (prototype module; v7 final cards, Dec 20)'):
        nn = nn.replace(was, build.RULES.split('\n', 1)[0], 1)
    recall = build.RULES[build.RULES.index('6. When you Recall'):]
    if '6. When you Recall' not in nn:              # Dec 26: the rule for space Recalls
        nn = nn.rstrip('\n') + '\n' + recall
    if nn != note:
        save['Note'] = nn
        done.append('rules note')
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--save', help='the save to update (default: the module\'s save in the TTS Saves folder)')
    ap.add_argument('--cards', default=build.DEFAULT_CARDS, help='card file (default: card_options_v7b.json)')
    ap.add_argument('--out', help='where to write the updated save (default: over --save, keeping a backup)')
    ap.add_argument('--images', help='folder for the new card images (default: "<Saves>/Venture Capital v7 updates")')
    ap.add_argument('--picks', help='other rows, e.g. "Stock Exchange=J, Refinery=G" (default: the Kept rows)')
    ap.add_argument('--tune', metavar='DIR', help='a balance tune\'s current cost/★ centers and 4-player seat money')
    ap.add_argument('--adjust', help='card_adjust text, e.g. "Kiln=cost+1 pts-1, Mill=pts+2" (on top of --tune)')
    a = ap.parse_args(argv)
    path = a.save or os.path.join(build.default_saves(), build.SAVE_NAME + '.json')
    if not os.path.exists(path):
        sys.exit(f'No save at {path}. Pass --save "C:\\path\\to\\save.json", or build one with build_tts_v7.bat.')
    adjust, seat4 = {}, None
    if a.tune:
        adjust, seat4 = build.tune_result(a.tune)
        print(f'Tune {a.tune}: {len(adjust)} cards off their printed cost/★' +
              (f', 4-player seat money +{"/+".join(map(str, seat4))}' if seat4 else ''))
    adjust = build.merge_adjust(adjust, build.parse_adjust(a.adjust))
    groups = build.final_rows(a.cards, {**build.V7_PICKS, **build.parse_picks(a.picks)}, adjust)
    save = build.load_json(path)
    folder = os.path.dirname(os.path.abspath(path))
    img_dir = a.images or os.path.join(folder, build.SAVE_NAME + ' updates')
    stamp = time.strftime('%m%d_%H%M')
    report = update(save, groups, img_dir, stamp)
    setup = patch_seat_money(save, seat4)
    out = a.out or path
    if os.path.exists(out):
        bdir = os.path.join(folder, build.SAVE_NAME + ' backups')
        os.makedirs(bdir, exist_ok=True)
        shutil.copyfile(out, os.path.join(bdir, time.strftime('%Y-%m-%d %H%M%S') + '.json'))
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(save, f, ensure_ascii=False, indent=1)
    print(f'Wrote {out}' + (f' (also updated: {", ".join(setup)})' if setup else ''))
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
