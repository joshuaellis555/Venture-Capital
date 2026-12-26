"""Print sheets for every v7 card (Dec 26): the three business decks, the starting cards, the public spaces (each
copy the game uses) and the 22-card event deck, nine cards to a page at true size (2.5 x 3.5 in, poker size).

The faces are the Tabletop Simulator module's (auction_engine/tts_v7/images.py), drawn from the same card set:
card_options_v7b.json's Kept rows, with the sheet's names (Pit Brokers, Curator, Recruiter). So the printed cards
and the TTS cards always match.

Writes two PDFs to the output folder (default: print_v7 next to this repository's batch files):
  Venture Capital v7 cards.pdf            faces only, for sleeving or for cards with no printed back
  Venture Capital v7 cards (duplex).pdf   each page of faces followed by its backs, laid out for double-sided
                                          printing that flips on the long edge
card list.txt, the cards in each deck with their page numbers, and a cards folder with one PNG of each
unique card (500 x 700 pixels, square corners) in a subfolder per deck, plus each deck's back.

Each deck starts on a new page, so one sheet holds one deck's backs. The cards on a page touch, with cut marks
in the margins on every card edge: cut along the marks. Print at 100% (actual size), not "fit to page".

  python -m auction_engine.tts_v7.printsheets [--paper letter|a4] [--out DIR] [--picks "Museum=M"] [--adjust ...]
"""
from __future__ import annotations

import argparse
import os

from PIL import Image, ImageDraw

from . import build
from . import images as im

DPI = 200                         # the faces are drawn 500 x 700 pixels: 2.5 x 3.5 inches at 200 dpi
PAPER = {'letter': (8.5, 11.0), 'a4': (8.27, 11.69)}
COLS, ROWS = 3, 3
MARK = (110, 110, 110)            # cut marks
DECK_TITLES = {'tier1': 'Tier I business cards', 'tier2': 'Tier II business cards',
               'tier3': 'Tier III business cards', 'starting': 'Starting cards', 'spaces': 'Public spaces',
               'events': 'Event deck'}
BACKS = {'tier1': ('Tier Ⅰ', (93, 64, 55)), 'tier2': ('Tier Ⅱ', (55, 71, 79)), 'tier3': ('Tier Ⅲ', (26, 35, 126)),
         'starting': ('Starting', (69, 90, 100)), 'spaces': ('Public space', im.SPACE), 'events': ('Event', im.EVENT)}
BACK_SUBS = {'starting': 'deal 3, keep 2', 'spaces': 'place, never buy', 'events': 'one per round'}


def square_corners(face: Image.Image) -> Image.Image:
    """The TTS faces have rounded corners on a dark background; on paper the card is cut square, so the four
    corners take the card's border colour instead of the dark."""
    face = face.copy()
    border = face.getpixel((im.CARD_W // 2, 4))
    dark = face.getpixel((0, 0))
    for x, y in ((0, 0), (im.CARD_W - 1, 0), (0, im.CARD_H - 1), (im.CARD_W - 1, im.CARD_H - 1)):
        if face.getpixel((x, y)) == dark:
            ImageDraw.floodfill(face, (x, y), border, thresh=40)
    return face


def decks(groups: dict) -> list:
    """[(deck key, [(card name, face image)], back image)] in print order."""
    out = []
    for t in (1, 2, 3):
        rows = groups[f'tier{t}']
        out.append((f'tier{t}', [(r[2], im.business_face(r)) for r in rows], len(rows)))
    out.append(('starting', [(r[2], im.starting_face(r)) for r in groups['starting']], None))
    out.append(('spaces', [(r[2], im.space_face(r)) for r, n in groups['spaces'] for _ in range(n)], None))
    out.append(('events', [(n, im.event_face(n, e)) for n, e in build.event_cards(groups['events'])], None))
    done = []
    for key, faces, n in out:
        label, color = BACKS[key]
        sub = f'{n} business cards' if n else BACK_SUBS[key]
        done.append((key, [(name, square_corners(f)) for name, f in faces], im.card_back(label, sub, color)))
    return done


def page_size(paper: str) -> tuple:
    w, h = PAPER[paper]
    return round(w * DPI), round(h * DPI)


def grid_origin(paper: str) -> tuple:
    pw, ph = page_size(paper)
    return (pw - COLS * im.CARD_W) // 2, (ph - ROWS * im.CARD_H) // 2


def cut_marks(d: ImageDraw.ImageDraw, paper: str) -> None:
    """Short lines in the margins at every card edge (never over a card)."""
    pw, ph = page_size(paper)
    x0, y0 = grid_origin(paper)
    x1, y1 = x0 + COLS * im.CARD_W, y0 + ROWS * im.CARD_H
    gap = 6
    for i in range(COLS + 1):
        x = x0 + i * im.CARD_W
        d.line([x, max(0, y0 - 40), x, y0 - gap], fill=MARK, width=2)
        d.line([x, y1 + gap, x, min(ph, y1 + 40)], fill=MARK, width=2)
    for j in range(ROWS + 1):
        y = y0 + j * im.CARD_H
        d.line([max(0, x0 - 40), y, x0 - gap, y], fill=MARK, width=2)
        d.line([x1 + gap, y, min(pw, x1 + 40), y], fill=MARK, width=2)


def page(paper: str, cards: list, label: str, mirror: bool = False) -> Image.Image:
    """One page: up to 9 card images in a 3 x 3 grid. mirror: each row right to left (the backs of a page that
    is printed double-sided and flipped on the long edge)."""
    pw, ph = page_size(paper)
    pg = Image.new('RGB', (pw, ph), 'white')
    x0, y0 = grid_origin(paper)
    for i, card in enumerate(cards):
        c, r = i % COLS, i // COLS
        if mirror:
            c = COLS - 1 - c
        pg.paste(card, (x0 + c * im.CARD_W, y0 + r * im.CARD_H))
    d = ImageDraw.Draw(pg)
    cut_marks(d, paper)
    f = im.font(16)
    d.text((pw // 2, ph - max(8, y0 // 2)), label, font=f, fill=(120, 120, 120), anchor='mm')
    return pg


def pages(groups: dict, paper: str) -> tuple:
    """(face pages, duplex pages, card list lines)."""
    faces_out, duplex, lines = [], [], []
    per = COLS * ROWS
    for key, faces, back in decks(groups):
        n_pages = -(-len(faces) // per)
        lines.append(f'{DECK_TITLES[key]}: {len(faces)} cards')
        for k in range(n_pages):
            chunk = faces[k * per:(k + 1) * per]
            label = f'Venture Capital v7 · {DECK_TITLES[key]} · page {k + 1} of {n_pages}'
            front = page(paper, [f for _, f in chunk], label)
            faces_out.append(front)
            duplex.append(front)
            duplex.append(page(paper, [back] * len(chunk), label + ' · backs', mirror=True))
            names = ', '.join(n for n, _ in chunk)
            lines.append(f'  page {len(faces_out)} (duplex pages {len(duplex) - 1}-{len(duplex)}): {names}')
        lines.append('')
    return faces_out, duplex, lines


DECK_FOLDERS = {'tier1': '1 Tier I', 'tier2': '2 Tier II', 'tier3': '3 Tier III', 'starting': '4 Starting',
                'spaces': '5 Public spaces', 'events': '6 Events'}


def safe_name(n: str) -> str:
    return ''.join('_' if ch in '<>:"/\\|?*' else ch for ch in n).strip().rstrip('.') or 'card'


def save_pngs(groups: dict, folder: str) -> int:
    """One PNG per unique card (a card that comes twice, like Back Room Deal or Good Harvest, once), in a
    subfolder per deck, and each deck's back in backs/. Returns the number of card images."""
    n = 0
    os.makedirs(os.path.join(folder, 'backs'), exist_ok=True)
    for key, faces, back in decks(groups):
        sub = os.path.join(folder, DECK_FOLDERS[key])
        os.makedirs(sub, exist_ok=True)
        seen = set()
        for name, f in faces:
            if name in seen:
                continue
            seen.add(name)
            f.save(os.path.join(sub, safe_name(name) + '.png'))
            n += 1
        back.save(os.path.join(folder, 'backs', DECK_FOLDERS[key] + '.png'))
    return n


def save_pdf(path: str, pgs: list) -> None:
    pgs[0].save(path, 'PDF', resolution=DPI, save_all=True, append_images=pgs[1:], quality=95, subsampling=0)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--paper', choices=sorted(PAPER), default='letter', help='paper size (default letter)')
    ap.add_argument('--out', default='print_v7', help='output folder (default: print_v7)')
    ap.add_argument('--cards', default=build.DEFAULT_CARDS, help='card file (default: card_options_v7b.json)')
    ap.add_argument('--picks', help='other rows, e.g. "Museum=M" (default: the Kept rows)')
    ap.add_argument('--adjust', help='card_adjust text, e.g. "Kiln=cost+1 pts-1" (hand changes to cost and ★)')
    a = ap.parse_args(argv)
    groups = build.final_rows(a.cards, {**build.V7_PICKS, **build.parse_picks(a.picks)},
                              build.parse_adjust(a.adjust))
    faces, duplex, lines = pages(groups, a.paper)
    os.makedirs(a.out, exist_ok=True)
    p1 = os.path.join(a.out, 'Venture Capital v7 cards.pdf')
    p2 = os.path.join(a.out, 'Venture Capital v7 cards (duplex).pdf')
    save_pdf(p1, faces)
    save_pdf(p2, duplex)
    total = sum(int(l.split(': ')[1].split()[0]) for l in lines if l and not l.startswith(' '))
    head = [f'Venture Capital v7 print sheets ({a.paper}, {len(faces)} pages, {total} cards). Print at 100% '
            '(actual size). Cut along the marks.', '']
    with open(os.path.join(a.out, 'card list.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(head + lines))
    n_png = save_pngs(groups, os.path.join(a.out, 'cards'))
    print(f'{total} cards on {len(faces)} pages ({a.paper}).')
    print(f'  {os.path.abspath(p1)}')
    print(f'  {os.path.abspath(p2)}   (double-sided, flip on the long edge)')
    print(f'  {os.path.abspath(os.path.join(a.out, "card list.txt"))}')
    print(f'  {os.path.abspath(os.path.join(a.out, "cards"))}   ({n_png} unique cards as PNGs, and the backs)')
    return p1, p2


if __name__ == '__main__':
    main()
