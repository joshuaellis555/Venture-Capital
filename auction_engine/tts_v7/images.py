"""v7 card, board and token images for the Tabletop Simulator module (prototype look, drawn with Pillow).

A copy of the v6 module's images.py (auction_engine/tts) with the v7 changes (Dec 19): Admin cards take Agency's
colour (Agency became Admin), the board is Josh's own with its text brought up to v7, the mats show 8 tokens (7
with 2 players) with a place for each, and the incorporated-cards tile shows the Corporation shape and how
Corporations score.

Every card face is drawn from the card file's sheet text, so the module can be rebuilt whenever the sheet
changes. Fonts are bundled (DejaVu, free license) so the ★, ↑ and → signs render on any machine.
"""
from __future__ import annotations

import math
import os
import re

from PIL import Image, ImageDraw, ImageFont

FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts')
CARD_W, CARD_H = 500, 700

TYPE_COLORS = {                                   # Josh's palette, Nov 20
    'Agency': (247, 205, 218),      # light pink
    'Admin': (247, 205, 218),       # v7: Agency became Admin
    'Administration': (247, 205, 218),   # Dec 26 printed type names (names.py)
    'Bank': (176, 176, 176),        # medium-light gray
    'Brokerage': (24, 42, 94),      # navy
    'Farm': (183, 33, 33),          # red
    'Gallery': (250, 250, 250),     # white
    'Mill': (196, 160, 112),        # light brown
    'Factory': (196, 160, 112),
    'Refinery': (72, 72, 72),       # dark gray
    'Atelier': (72, 72, 72),
    'Shop': (36, 122, 58),          # green
    'Outlet': (36, 122, 58),
}
UNTYPED = (184, 164, 222)           # lavender
ABILITY_COLORS = {'Action': (198, 40, 40), 'Recall': (46, 125, 50), 'Static': (232, 184, 0),
                  'End': (123, 63, 158), 'Inc.': (123, 63, 158)}
SPACE = (109, 93, 75)
EVENT = (38, 50, 56)
PAPER = (247, 243, 234)
INK = (33, 33, 33)
GOOD_COLORS = {'Red': (198, 40, 40), 'Green': (46, 125, 50), 'White': (240, 240, 240)}
WORD_COLORS = {'Red': (198, 40, 40), 'Green': (46, 125, 50), 'White': (96, 125, 139)}
STAR = (196, 144, 0)
TRACK = (21, 101, 192)
PLAYER_COLORS = {'Orange': (244, 100, 29), 'Teal': (33, 177, 155), 'Purple': (160, 32, 240),
                 'Blue': (30, 135, 255)}
ROMAN = {1: 'Ⅰ', 2: 'Ⅱ', 3: 'Ⅲ'}            # the roman numeral signs: they keep their serifs, so Ⅰ isn't a bar


def font(size: int, bold: bool = False, condensed: bool = False, italic: bool = False):
    name = 'DejaVuSans'
    if condensed:
        name += 'Condensed'
    if bold:
        name += '-Bold'
    elif italic and not condensed:
        name += '-Oblique'
    return ImageFont.truetype(os.path.join(FONT_DIR, name + '.ttf'), size)


def clean(text) -> str:
    """Sheet text to card text: '*3' -> '★3', a leading apostrophe (the sheet's text marker) dropped."""
    if text is None:
        return ''
    t = str(text).strip()
    if t.startswith("'"):
        t = t[1:]
    t = re.sub(r'\*(\d)', r'★\1', t)
    t = t.replace(' *', ' ★')
    t = re.sub(r'\b(\d+) \$', r'$\1', t)          # 'per 4 $ you hold' reads as 'per $4 you hold'
    return t


# ---------------------------------------------------------------- rich text

_TOKEN = re.compile(r'(\s+|\d+\s+(?:Red|Green|White)\b|Red\b|Green\b|White\b|★\d+|↑\d+|\$\d+|'
                    r'[^\s]+?(?=Red|Green|White|★|↑|\$|\s|$)|[^\s])')
CUBES_INLINE = 6                       # up to this many goods are drawn as that many cubes; more as "n×" one cube


def _runs(text: str):
    """Split text into runs: ('t', text, color, bold) for words (★ gold, ↑ blue) and ('c', good, n) for goods,
    which are drawn as cubes: '2 Red' is two red cubes, a bare 'Red' one."""
    out = []
    for tok in _TOKEN.findall(text):
        m = re.fullmatch(r'(?:(\d+)\s+)?(Red|Green|White)', tok)
        if m:
            out.append(('c', m.group(2), int(m.group(1) or 1)))
        elif tok.startswith('★'):
            out.append(('t', tok, STAR, True))
        elif tok.startswith('↑'):
            out.append(('t', tok, TRACK, True))
        else:
            out.append(('t', tok, INK, False))
    return out


def _cube(d, x, y, s, good):
    d.rounded_rectangle([x, y, x + s, y + s], radius=max(3, s // 6), fill=GOOD_COLORS[good],
                        outline=(60, 60, 60), width=2)


class _Rich:
    """Measures and draws runs at one size."""

    def __init__(self, d, size):
        self.d, self.size = d, size
        self.regular, self.bold = font(size, condensed=True), font(size, bold=True, condensed=True)
        self.cs, self.gap = int(size * 0.74), max(3, int(size * 0.16))
        self.space = d.textlength(' ', font=self.regular)
        top, bottom = self.regular.getbbox('Hg')[1], self.regular.getbbox('Hg')[3]
        self.mid = (top + bottom) / 2

    def width(self, r):
        if r[0] == 't':
            return self.d.textlength(r[1], font=self.bold if r[3] else self.regular)
        n = r[2]
        if n > CUBES_INLINE:
            return self.d.textlength(f'{n}×', font=self.bold) + self.gap + self.cs
        return n * self.cs + (n - 1) * self.gap

    def draw(self, x, y, r):
        if r[0] == 't':
            f = self.bold if r[3] else self.regular
            self.d.text((x, y), r[1], font=f, fill=r[2])
            return
        good, n = r[1], r[2]
        cy = int(y + self.mid - self.cs / 2)
        if n > CUBES_INLINE:
            lab = f'{n}×'
            self.d.text((x, y), lab, font=self.bold, fill=INK)
            x += self.d.textlength(lab, font=self.bold) + self.gap
            n = 1
        for _ in range(n):
            _cube(self.d, int(x), cy, self.cs, good)
            x += self.cs + self.gap

    def wrap(self, text, width, hang=False):
        """Lines as (words, width, x offset). hang (Dec 29, Josh): a line that wraps after a leading bullet or an
        early '→' continues under the text that follows it (a hanging indent), as long as that keeps half the width."""
        words, cur = [], []                         # runs grouped into words (no break inside a word)
        for r in _runs(text):
            if r[0] == 't' and r[1].isspace():
                if cur:
                    words.append(cur)
                    cur = []
            else:
                cur.append(r)
        if cur:
            words.append(cur)
        off = 0
        if hang:
            pre = 0
            for i, word in enumerate(words):
                pre += sum(self.width(r) for r in word) + self.space
                if len(word) == 1 and word[0][0] == 't' and word[0][1] in ('→', '•'):
                    if i + 1 < len(words) and pre <= width / 2:
                        off = pre
                    break
        lines, line, w, x0 = [], [], 0, 0
        for word in words:
            ww = sum(self.width(r) for r in word)
            if line and w + self.space + ww > width - x0:
                lines.append((line, w, x0))
                line, w, x0 = [], 0, off
            if line:
                w += self.space
            line.append(word)
            w += ww
        if line:
            lines.append((line, w, x0))
        return lines

    def draw_lines(self, x, y, width, lines, align='left'):
        lh = int(self.size * 1.25)
        for line, lw, x0 in lines:
            cx = x + (width - lw) / 2 if align == 'center' else x + x0
            for i, word in enumerate(line):
                if i:
                    cx += self.space
                for r in word:
                    self.draw(cx, y, r)
                    cx += self.width(r)
            y += lh
        return y


def draw_rich(d: ImageDraw.ImageDraw, x: int, y: int, width: int, text: str, size: int,
              align: str = 'left', max_lines: int | None = None) -> int:
    """Draw wrapped rich text; returns the y below the last line. Shrinks the size until it fits max_lines."""
    while True:
        rt = _Rich(d, size)
        lines = rt.wrap(text, width)
        if max_lines is None or len(lines) <= max_lines or size <= 16:
            break
        size -= 2
    return rt.draw_lines(x, y, width, lines, align)


def _split_top(text: str, sep: str) -> list:
    """Split at `sep` outside parentheses and quotes."""
    out, depth, quote, cur = [], 0, False, ''
    for ch in text:
        if ch == '"':
            quote = not quote
        elif ch == '(' and not quote:
            depth += 1
        elif ch == ')' and not quote:
            depth = max(0, depth - 1)
        if ch == sep and depth == 0 and not quote:
            out.append(cur)
            cur = ''
        else:
            cur += ch
    out.append(cur)
    return [p.strip() for p in out if p.strip()]


def _cap(t: str) -> str:
    return t[:1].upper() + t[1:] if t[:1].isalpha() else t


CLAUSE = re.compile(r'(even|using)\b')        # ", even if ...", ", using ...": the same sentence, not a new item


def ability_lines(text: str, prose: bool = False) -> list:
    """An ability as (indent, line) pairs: each comma-separated item on its own line, and whatever follows a colon
    on new indented lines. 'whenever X, Y' reads as 'Whenever X:' then Y indented. prose (Static abilities, Dec 3):
    one sentence, not split at its commas."""
    text = clean(text)
    head, items = None, None
    parts = _split_top(text, ':')
    if len(parts) == 2 and not prose:
        head, items = parts[0], _split_top(parts[1], ',')
    else:
        items = _split_top(text, ',')
        m = re.match(r'(whenever|when|if)\b', items[0], re.I)
        if m and len(items) > 1 and not (prose and ':' in items[0]):
            head, items = items[0], items[1:]
        if prose:
            items = [', '.join(items)]
    merged = []
    for t in items:
        if merged and CLAUSE.match(t):
            merged[-1] += ', ' + t
        else:
            merged.append(t)
    items = merged
    out = [(0, _cap(head) + ':')] if head else []
    # Dec 29 (Josh): the options after a colon ("sell all your goods of one kind: Red $2 each, ...") get bullets;
    # 'whenever X, Y' steps don't
    bullet = '• ' if head and len(parts) == 2 and not prose and len(items) > 1 else ''
    return out + [(1 if head else 0, bullet + _cap(t)) for t in items]


INDENT = 30


def ability_blocks(d, text: str, width: int, size: int, label: str = '') -> tuple:
    """(renderer, [(indent level, wrapped lines)]) for one ability at one size."""
    rt = _Rich(d, size)
    return rt, [(lvl, rt.wrap(t, width - lvl * INDENT, hang=True))
                for lvl, t in ability_lines(text, label == 'Static')]


def draw_blocks(rt, blocks, x: int, y: int, width: int) -> int:
    for lvl, ls in blocks:
        y = rt.draw_lines(x + lvl * INDENT, y, width - lvl * INDENT, ls)
    return y


def fit_text(d, text, max_w, size, bold=True, condensed=False):
    while size > 14:
        f = font(size, bold=bold, condensed=condensed)
        if d.textlength(text, font=f) <= max_w:
            return f
        size -= 2
    return font(size, bold=bold, condensed=condensed)


def goods_icons(d: ImageDraw.ImageDraw, x: int, y: int, cost_text: str, size: int = 34) -> int:
    """'2 Red 1 Green' as colored cubes; returns the x after the last cube."""
    for n, good in re.findall(r'(\d+)\s+(Red|Green|White)', cost_text or ''):
        for _ in range(int(n)):
            _cube(d, x, y, size, good)
            x += size + 8
    return x


# ---------------------------------------------------------------- card faces

LABELS = (('Action', 'A'), ('Recall', 'R'), ('Static', 'S'), ('End', 'E'))


def _ink_on(color):
    """Dark text on a light colour, white on a dark one."""
    lum = 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]
    return (INK, (70, 70, 70)) if lum > 150 else ((255, 255, 255), (232, 232, 232))


def _frame(color):
    im = Image.new('RGB', (CARD_W, CARD_H), (30, 30, 30))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, CARD_W - 1, CARD_H - 1], radius=30, fill=color, outline=(80, 80, 80), width=3)
    d.rounded_rectangle([14, 14, CARD_W - 15, CARD_H - 15], radius=22, fill=PAPER, outline=(120, 120, 120),
                        width=2)
    return im, d


def tier_shape(d: ImageDraw.ImageDraw, label: str, cx: float, cy: float, r: float, fill, outline, width: int):
    """The badge behind a tier sign (Josh, Dec 26): a circle for S and Ⅰ, a square for Ⅱ, a hexagon for Ⅲ, so a
    Corporation's slots (Ⅰ/S, Ⅰ/S, Ⅱ, Ⅲ) can be shown by shape alone."""
    if 'Ⅲ' in label or label == 'III':
        pts = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in range(0, 360, 60)]
        d.polygon(pts, fill=fill, outline=outline, width=width)
    elif 'Ⅱ' in label or label == 'II':
        h = r * 0.86
        d.rounded_rectangle([cx - h, cy - h, cx + h, cy + h], radius=max(2, r * 0.08), fill=fill, outline=outline,
                            width=width)
    else:
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill, outline=outline, width=width)


def card_face(name: str, color, subtitle: str, cost=None, points=None, fr: str = '',
              abilities=(), corner: str = '', footer_note: str = '') -> Image.Image:
    im, d = _frame(color)
    ink, sub_ink = _ink_on(color)
    d.rounded_rectangle([14, 14, CARD_W - 15, 150], radius=22, fill=color)
    d.rectangle([14, 110, CARD_W - 15, 150], fill=color)
    d.line([14, 150, CARD_W - 15, 150], fill=(120, 120, 120), width=2)
    if corner:                                   # tier (or S): large, top left, so it shows in a fanned hand
        tier_shape(d, corner, 62, 70, 46, PAPER, (80, 80, 80), 3)
        cf = fit_text(d, corner, 58 if 'Ⅲ' in corner else 62, 54)
        d.text((62, 72), corner, font=cf, fill=INK, anchor='mm')
        x0, w = 118, CARD_W - 118 - 30
        f = fit_text(d, name, w, 40)
        d.text((x0, 62), name, font=f, fill=ink, anchor='lm')
        d.text((x0, 118), subtitle, font=fit_text(d, subtitle, w, 22, bold=False, condensed=True), fill=sub_ink,
               anchor='lm')
    else:
        f = fit_text(d, name, CARD_W - 60, 40)
        d.text((CARD_W / 2, 62), name, font=f, fill=ink, anchor='mm')
        d.text((CARD_W / 2, 118), subtitle, font=font(22, condensed=True), fill=sub_ink, anchor='mm')
    y = 168
    if cost is not None or points is not None:
        if cost is not None:
            d.ellipse([30, y, 130, y + 70], fill=(255, 236, 179), outline=(160, 120, 20), width=3)
            d.text((80, y + 35), f'${cost}', font=font(34, bold=True), fill=INK, anchor='mm')
            d.text((80, y + 86), 'cost', font=font(16), fill=(110, 110, 110), anchor='mm')
        if points is not None:
            d.rounded_rectangle([CARD_W - 140, y, CARD_W - 30, y + 70], radius=14, fill=(255, 248, 225),
                                outline=STAR, width=3)
            d.text((CARD_W - 85, y + 35), f'★{points}', font=font(34, bold=True), fill=STAR, anchor='mm')
            d.text((CARD_W - 85, y + 86), 'incorporate', font=font(16), fill=(110, 110, 110), anchor='mm')
        y += 110
    body = [(lab, t) for lab, t in abilities if clean(t)]
    bottom = 575 if fr else (585 if footer_note else 665)
    badge, gap, width = 36, 12, CARD_W - 68
    for size in range(42, 17, -2):                # one text size for the whole card: the largest that fits
        laid = [(lab, *ability_blocks(d, t, width, size, lab)) for lab, t in body]
        lh = int(size * 1.25)
        need = sum(badge + gap + lh * sum(len(ls) for _, ls in blocks) for _, _, blocks in laid)
        if y + need <= bottom:
            break
    lf = font(18, bold=True)
    for lab, rt, blocks in laid:
        col = ABILITY_COLORS.get(lab, (66, 66, 66))
        d.rounded_rectangle([30, y, 30 + 30 + d.textlength(lab.upper(), font=lf), y + 28], radius=8, fill=col)
        d.text((45, y + 14), lab.upper(), font=lf, fill=_ink_on(col)[0], anchor='lm')
        y = draw_blocks(rt, blocks, 34, y + badge, width) + gap
    if footer_note:
        d.text((CARD_W / 2, 610), footer_note, font=font(20, italic=True), fill=(90, 90, 90), anchor='mm')
    if fr:
        d.rectangle([14, 590, CARD_W - 15, 592], fill=(200, 195, 185))
        lf = font(22, bold=True)
        d.text((32, 640), 'Incorporate', font=lf, fill=(90, 90, 90), anchor='lm')
        goods_icons(d, max(160, round(32 + d.textlength('Incorporate', font=lf) + 16)), 623, fr)
    return im


def business_face(row) -> Image.Image:
    _, _, name, _, _, typ, tier, cost, pts, fr, a, r, s, e = row[:14]
    t = int(str(tier)[-1])
    return card_face(name, TYPE_COLORS.get(typ, UNTYPED), f'{typ} · Tier {t}', cost, pts, fr,
                     zip(('Action', 'Recall', 'Static', 'Inc.'), (a, r, s, e)), corner=ROMAN[t])


def starting_face(row) -> Image.Image:
    _, _, name, _, _, typ, _, _, pts, fr, a, r, s, e = row[:14]
    typed = typ not in (None, '(none)', '—')
    sub = f'Starting card · {typ}' if typed else 'Starting card · untyped'
    return card_face(name, TYPE_COLORS.get(typ, UNTYPED), sub, None, pts, fr,
                     zip(('Action', 'Recall', 'Static', 'Inc.'), (a, r, s, e)), corner='S')


def space_face(row) -> Image.Image:
    """A public space: its Action (taken when you place there), and its Recall (Dec 26: v7's spaces have Recalls,
    which pay at your Recall while your token is on the space) and Static if it has them."""
    name, action, recall, static = row[2], row[10], row[11], row[12]
    return card_face(name, SPACE, 'Public space', None, None, '',
                     [('Action', action), ('Recall', recall or ''), ('Static', static or '')],
                     footer_note='Place: take the Action')


def event_face(name: str, effect: str) -> Image.Image:
    im, d = _frame(EVENT)
    d.rounded_rectangle([14, 14, CARD_W - 15, 150], radius=22, fill=EVENT)
    d.rectangle([14, 110, CARD_W - 15, 150], fill=EVENT)
    d.text((CARD_W / 2, 62), name, font=fit_text(d, name, CARD_W - 60, 42), fill='white', anchor='mm')
    d.text((CARD_W / 2, 118), 'Event · flip at the start of the round', font=font(22, condensed=True),
           fill=(220, 220, 220), anchor='mm')
    text = clean(effect)
    if text.startswith('each player'):
        text = 'Each player' + text[len('each player'):]
    if name == 'Quiet round':
        draw_rich(d, 40, 300, CARD_W - 80, 'Nothing happens.', 36, align='center')
        d.multiline_text((CARD_W / 2, 470), '"This meeting could have\nbeen an email."', font=font(24, italic=True),
                         fill=(90, 90, 90), anchor='mm', align='center')
    else:
        draw_rich(d, 40, 280, CARD_W - 80, text, 38, align='center')  # goods show as cubes
        if 'may' in text:
            d.multiline_text((CARD_W / 2, 560), 'Decided in seat order,\nonce per player.', font=font(22, italic=True),
                             fill=(90, 90, 90), anchor='mm', align='center')
    return im


def card_back(label: str, sub: str, color) -> Image.Image:
    im = Image.new('RGB', (CARD_W, CARD_H), color)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([18, 18, CARD_W - 19, CARD_H - 19], radius=24, outline=(255, 255, 255), width=4)
    d.rounded_rectangle([34, 34, CARD_W - 35, CARD_H - 35], radius=18, outline=(255, 255, 255, 120), width=2)
    d.text((CARD_W / 2, 220), 'VENTURE', font=font(54, bold=True), fill='white', anchor='mm')
    d.text((CARD_W / 2, 285), 'CAPITAL', font=font(54, bold=True), fill='white', anchor='mm')
    d.text((CARD_W / 2, 430), label, font=fit_text(d, label, CARD_W - 80, 64), fill='white', anchor='mm')
    d.text((CARD_W / 2, 500), sub, font=font(24), fill=(230, 230, 230), anchor='mm')
    return im


def sheet(faces: list) -> tuple[Image.Image, int, int]:
    """Faces into one TTS deck image: up to 10 across, rows as needed (at most 69 cards)."""
    assert 0 < len(faces) <= 69, len(faces)
    cols = min(10, len(faces)) if len(faces) > 1 else 2       # TTS needs at least a 2-wide grid
    rows = max(2, math.ceil(len(faces) / cols))
    im = Image.new('RGB', (cols * CARD_W, rows * CARD_H), (30, 30, 30))
    for i, f in enumerate(faces):
        im.paste(f, ((i % cols) * CARD_W, (i // cols) * CARD_H))
    return im, cols, rows


# ---------------------------------------------------------------- board, mats, tokens

BOARD_W, BOARD_H = 4000, 2300
SLOT_W, SLOT_H = 300, 420
# Board regions in image pixels (x, y of the top-left corner). The Lua layout reads these as fractions.
TRACK_X, TRACK_Y, CELL = 70, 120, 178
SPACES_Y, MARKET_Y = 640, 1150
ROW_X, ROW_STEP = 70, 330
RIGHT_X = 3580
DECK_SLOTS = {'tier1': (RIGHT_X, 640), 'tier2': (RIGHT_X, 1150), 'tier3': (RIGHT_X, 1660),
              'starting': (70, 1700), 'events': (400, 1700), 'event_discard': (730, 1700),
              'out': (1060, 1700)}


def track_cell(v: int) -> tuple[int, int]:
    """Top-left of the track cell for value v (0-20 on the first row, 21-40 on the second)."""
    if v <= 20:
        return TRACK_X + v * CELL, TRACK_Y
    return TRACK_X + (v - 21) * CELL + CELL // 2, TRACK_Y + CELL + 24



MAT_W, MAT_H = 1800, 800
WAREHOUSE = (60, 230, 120, 16)            # x, y, cell size, gap: 5 x 3 cells
MAT_REGIONS = {'tokens': (980, 230, 760, 170), 'money': (980, 430, 360, 190), 'stars': (1380, 430, 360, 190)}
ZONE_W, ZONE_H = 1400, 800                # the franchised-cards area beside each mat (about 4 card columns)


def warehouse_cell(i: int) -> tuple[int, int]:
    """Centre of warehouse cell i (0-14), in mat pixels."""
    x0, y0, s, g = WAREHOUSE
    return x0 + (i % 5) * (s + g) + s // 2, y0 + (i // 5) * (s + g) + s // 2


def token_image(color_name: str) -> Image.Image:
    c = PLAYER_COLORS[color_name]
    im = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([8, 8, 248, 248], fill=c + (255,), outline=(40, 40, 40, 255), width=8)
    d.ellipse([60, 60, 196, 196], outline=(255, 255, 255, 200), width=10)
    return im


# ---------------------------------------------------------------- v7: board, mats, franchise tile

HERE = os.path.dirname(os.path.abspath(__file__))
JOSH_BOARD = os.path.join(HERE, 'board_josh.png')
BOARD_BG = (226, 219, 200)
BOARD_INK = (80, 70, 55)

# Token rows under the cards (board pixels): 4 tokens per card, centred under it.
SPACE_TOKEN_Y = 1081
MARKET_TOKEN_Y = 1592
TOKEN_DX = (-105, -35, 35, 105)

V7_PLACE = ('Place on a Market Card: place a Stake Token from your supply on a Market Card without your token and '
            'take its action.')
V7_SCORE = ('Incorporation Score: incorporated cards form Corporations of one type, each up to 2 Tier I (or S), 1 Tier II '
            'and 1 Tier III cards.',
            'Each Corporation scores [number of cards in it] * [their total ★]. Administration cards are wild and can '
            'be placed in Corporations at the end of the game.')
V7_TRACK = 'Investments Track: the value of your investments in companies which you have a stake.'
MARKET_HEAD = ('Market: purchasable buisnesses, requires your stake token, you pay its cost plus the track of the '
               'highest staked opponent.')
REFILL = 'Refill the market after purchase'
V7_INCORPORATE = ('Incorporate a Card: pay the incorporation cost of one card you own, and move the card to your '
                  'Incorporated Cards (face up).')      # Dec 26: Franchise became Incorporate


def _bold(size):
    return ImageFont.truetype(os.path.join(FONT_DIR, 'DejaVuSans-Bold.ttf'), size)


def _text(dst: Image.Image, text: str, x: int, baseline: int, cap: float, width_size: float, color=BOARD_INK):
    """Bold text in the board's own lettering: DejaVu Sans Bold drawn to the board's cap height, then narrowed to
    its letter widths (the board's text is a little taller than DejaVu at the same width)."""
    hs = cap / 0.729
    f = _bold(hs)
    l, t, r, b = f.getbbox(text, anchor='ls')
    m = Image.new('L', (r - l + 4, b - t + 4), 0)
    ImageDraw.Draw(m).text((2 - l, 2 - t), text, font=f, fill=255, anchor='ls')
    m = m.resize((max(1, round(m.width * width_size / hs)), m.height), Image.LANCZOS)
    dst.paste(Image.new('RGB', m.size, color), (x - 2, baseline - (2 - t)), m)
    return x - 2 + m.width


def _clear(d: ImageDraw.ImageDraw, box):
    d.rectangle(box, fill=BOARD_BG)


def board_image() -> Image.Image:
    """Josh's board (Dec 26 version: ten space slots, the v7 Market header, Refill line and quick reference
    already laid out), with the Dec 26 words drawn over his: Investments Track, Incorporate."""
    im = Image.open(JOSH_BOARD).convert('RGB')
    if im.size != (BOARD_W, BOARD_H):
        im = im.resize((BOARD_W, BOARD_H), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    _clear(d, (698, 45, 2600, 92))              # the track's name, top left beside the title
    _text(im, V7_TRACK, 702, 77, 25, 34.6)
    _clear(d, (1466, 1941, 3565, 1976))         # quick reference: the Franchise line
    _text(im, V7_INCORPORATE, 1469, 1967, 21, 26.5)
    _clear(d, (1405, 2140, 3565, 2215))         # and the incorporation score (Corporations)
    _text(im, V7_SCORE[0], 1414, 2167, 21, 26.5)
    _text(im, V7_SCORE[1], 1414, 2204, 21, 26.5)
    return im


def mat_image(color_name: str) -> Image.Image:
    c = PLAYER_COLORS[color_name]
    im = Image.new('RGB', (MAT_W, MAT_H), (240, 236, 226))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, MAT_W - 1, 130], fill=c)
    d.rectangle([0, 0, MAT_W - 1, MAT_H - 1], outline=c, width=14)
    d.text((50, 66), f'{color_name} player', font=font(56, bold=True), fill='white', anchor='lm')
    d.text((MAT_W - 50, 66), 'Owned cards go above this mat', font=font(32), fill='white', anchor='rm')
    x0, y0, s, g = WAREHOUSE
    d.text((x0, y0 - 50), 'Warehouse: 15 goods at most at the end of your turn', font=font(30, bold=True),
           fill=(80, 70, 55), anchor='lm')
    for i in range(15):
        cx, cy = warehouse_cell(i)
        d.rounded_rectangle([cx - s // 2, cy - s // 2, cx + s // 2, cy + s // 2], radius=14, fill=(226, 219, 200),
                            outline=(160, 145, 115), width=3)
    for key, title in (('tokens', 'Stake tokens: 8 (7 with 2 players)'), ('money', 'Money'),
                       ('stars', '★ during play')):
        x, y, w, h = MAT_REGIONS[key]
        d.rounded_rectangle([x, y, x + w, y + h], radius=18, outline=(160, 145, 115), width=4)
        d.text((x + 20, y + 28), title, font=font(28, bold=True), fill=(110, 95, 70), anchor='lm')
    for cx, cy in token_cells():
        d.ellipse([cx - 34, cy - 34, cx + 34, cy + 34], outline=(200, 190, 165), width=3)
    notes = ['Start: $6, 2 Red, 2 Green, 8 stake tokens (7 with 2 players), investments track 5.',
             'Use an owned card: put a token on it (none of yours there yet) and take its Action. No track.',
             'Incorporate (free, once a turn): pay its goods; it joins a Corporation on your tile.']
    for i, n in enumerate(notes):
        d.text((60, 676 + i * 42), n, font=font(26), fill=(80, 70, 55), anchor='lm')
    return im


def token_cells() -> list:
    """Centres of the 8 token places in the mat's token box (mat pixels)."""
    x, y, w, h = MAT_REGIONS['tokens']
    return [(x + w * (i + 0.5) / 8, y + 105) for i in range(8)]


def zone_image(color_name: str) -> Image.Image:
    c = PLAYER_COLORS[color_name]
    W, H = ZONE_W, ZONE_H
    im = Image.new('RGB', (W, H), (232, 228, 216))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W - 1, 130], fill=c)
    d.rectangle([0, 0, W - 1, H - 1], outline=c, width=14)
    d.text((40, 66), 'Incorporated cards: Corporations', font=font(52, bold=True), fill='white', anchor='lm')
    # one Corporation: | Ⅰ/S | Ⅰ/S | Ⅱ | Ⅲ |, each slot's tier sign on the card faces' badge shape
    cw, ch, gap = 120, 168, 18
    x0 = (W - (4 * cw + 3 * gap)) / 2
    y0 = 165
    ink = (120, 105, 80)
    for i, lab in enumerate(('Ⅰ/S', 'Ⅰ/S', 'Ⅱ', 'Ⅲ')):
        x = x0 + i * (cw + gap)
        d.rounded_rectangle([x, y0, x + cw, y0 + ch], radius=14, fill=(244, 240, 230), outline=(150, 140, 115),
                            width=4)
        tier_shape(d, lab, x + cw / 2, y0 + ch / 2, 48, (250, 247, 240), ink, 4)
        d.text((x + cw / 2, y0 + ch / 2), lab, font=font(34 if '/' in lab else (44 if 'Ⅲ' in lab else 48),
                                                          bold=True), fill=ink, anchor='mm')
    d.text((W / 2, y0 + ch + 34), 'One Corporation: up to 2 Tier I (or S), 1 Tier II, 1 Tier III, all one type',
           font=font(28, bold=True), fill=(110, 95, 70), anchor='mm')
    lines = ['A typed starting card (S) fills a Tier I slot.',
             'When you incorporate a card, it joins a Corporation of its type with a',
             'free slot (where it scores most) or starts a new one, and stays.',
             'Administration cards are wild: at game end, put each in any free slot',
             'of its tier, or in Corporations of their own. Untyped starters score their own ★.',
             'Score each Corporation: cards in it × the sum of their ★.']
    for i, n in enumerate(lines):
        d.text((W / 2, 440 + i * 52), n, font=font(31, bold=(i == len(lines) - 1)), fill=(95, 85, 65),
               anchor='mm')
    return im
