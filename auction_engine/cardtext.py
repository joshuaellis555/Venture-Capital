"""Cards as data (v6): read the Card Options sheet and turn the card notation into engine effects.

The sheet is the card source. Each row is one tuning of one concept in one pool. Ability text follows the
notation standard (goods first, then money, track and points):

    gain          1 Red $1 ↑1                     ('gain', {...})
    conversion    1 Red $1 → 2 Green (2x)          ('conv', inputs, outputs, limit)   limit None = repeatable
    per-count     1 Red per other Farm you own     ('gain_per', res, n, counter, arg, cap)
                  $2 → 1 Red per Farm you own (1x) ('conv_per', inputs, outputs, counter, arg, limit)
    keywords      return one of your tokens ...    ('return_tok',), ('scout',), ('consult',), ('move',),
                                                   ('free_bid',), ('keep_track', n), ('sell_all', ...),
                                                   ('pts_all', costs, ★ per conversion)

Several effects in one cell are separated by ", " and resolve left to right. Static and End text map to the
engine's passives and end effects. Anything that matches no pattern raises CardTextError naming the row, so
nothing is guessed. Adding an ability: a new pattern here plus, if it changes the game's flow, a small
function in the engine.

    python -m auction_engine.cardtext          parse every row and run the checker on the default set
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import replace

from .cards import CardDef, GOOD_TIER

DATA = os.path.join(os.path.dirname(__file__), 'data', 'card_options_v6c14.json')   # v6 final (Dec 16, leap_s5b)
if os.environ.get('VC_CARD_DATA'):
    # Another card file for a run (set VC_CARD_DATA=card_options_v6k.json in a batch): a bare name is looked for in
    # auction_engine/data. Lets a new card version sit beside the current one without disturbing running batches.
    _f = os.environ['VC_CARD_DATA']
    DATA = _f if os.path.dirname(_f) else os.path.join(os.path.dirname(__file__), 'data', _f)


def data_source() -> dict:
    """Which card file this process reads, for a run's meta.json."""
    try:
        with open(DATA, encoding='utf-8') as f:
            src = json.load(f).get('source', '')
    except OSError:
        src = ''
    return {'file': os.path.basename(DATA), 'source': src}

GOOD = {'Red': 'R', 'Green': 'G', 'White': 'W'}
TIER = {'T1': 1, 'T2': 2, 'T3': 3, 'Start': -2, 'Space': 0, 'Event': None}
ARROW = r'\s*(?:→|->)\s*'
_AMOUNT = re.compile(r'(\d+)\s+(Red|Green|White)\b|\$(\d+)|↑(\d+)|[★*](\d+)')
_CAP = re.compile(r'\s*\((\d+)x\)$')


class CardTextError(ValueError):
    pass


# ---------------------------------------------------------------- amounts

def amounts(text: str) -> dict:
    """'1 Red 2 Green $3 ↑1 ★2' -> {'R': 1, 'G': 2, '$': 3, 'up': 1, 'pts': 2}. The whole text must be amounts."""
    text = text.strip()
    out, pos = {}, 0
    for m in _AMOUNT.finditer(text):
        if text[pos:m.start()].strip():
            raise CardTextError(f'not an amount: {text!r}')
        pos = m.end()
        if m.group(1):
            k, v = GOOD[m.group(2)], int(m.group(1))
        elif m.group(3):
            k, v = '$', int(m.group(3))
        elif m.group(4):
            k, v = 'up', int(m.group(4))
        else:
            k, v = 'pts', int(m.group(5))
        out[k] = out.get(k, 0) + v
    if text[pos:].strip() or not out:
        raise CardTextError(f'not an amount: {text!r}')
    return out


# ---------------------------------------------------------------- abilities

_WHOLE = [   # whole-cell patterns (they contain commas)
    (re.compile(r'choose one: sell up to (\d+) of your Red at \$(\d+) each, Green at \$(\d+) each, '
                r'or White at \$(\d+) each'),
     lambda m: (('sell_all', {'R': int(m[2]), 'G': int(m[3]), 'W': int(m[4])}, int(m[1])),)),
    (re.compile(r'sell all your goods of one kind \((\d+) at most\): Red \$(\d+) each, Green \$(\d+) each, '
                r'White \$(\d+) each'),             # Wholesaler wording from Nov 19 (same rule as 'sell up to 6')
     lambda m: (('sell_all', {'R': int(m[2]), 'G': int(m[3]), 'W': int(m[4])}, int(m[1])),)),
    (re.compile(r'[Ss]ell (\d+) goods of one kind \((?:sell )?all of them if you have fewer\): Red \$(\d+) each, '
                r'Green \$(\d+) each, White \$(\d+) each'),   # Dec 29 (Josh): Wholesaler wording, same rule
     lambda m: (('sell_all', {'R': int(m[2]), 'G': int(m[3]), 'W': int(m[4])}, int(m[1])),)),
    (re.compile(r'[Ss]ell any number of goods of one kind: Red \$(\d+) each, Green \$(\d+) each, '
                r'White \$(\d+) each'),          # Dec 29 (Josh): Wholesaler I, pick a kind and how many, no cap
     lambda m: (('choose', tuple(((('conv', {k: 1}, {'$': int(v)}, None)),) for k, v in zip('RGW', m.groups()))),)),
    (re.compile(r'sell all your goods of one kind: Red \$(\d+) each, Green \$(\d+) each, White \$(\d+) each'),
     lambda m: (('sell_all', {'R': int(m[1]), 'G': int(m[2]), 'W': int(m[3])}),)),
    (re.compile(r'choose one: sell all your Red at \$(\d+) each, Green at \$(\d+) each, or White at \$(\d+) each'),
     lambda m: (('sell_all', {'R': int(m[1]), 'G': int(m[2]), 'W': int(m[3])}),)),
    (re.compile(r'choose one or more: \$(\d+), (\d+) Red, (\d+) Green, (\d+) White' + ARROW +
                r'[★*](\d+), each chosen kind as many times as you can pay'),
     lambda m: (('pts_all', {'$': int(m[1]), 'R': int(m[2]), 'G': int(m[3]), 'W': int(m[4])},
                 dict.fromkeys('$RGW', int(m[5]))),)),
    # Dec 30 solo caps (Josh): Wholesaler with a cap per kind ("at most 6 Red, 4 Green or 2 White")
    (re.compile(r'[Ss]ell goods of one kind, at most (\d+) Red, (\d+) Green or (\d+) White \((?:sell )?all of them if '
                r'you have fewer\): Red \$(\d+) each, Green \$(\d+) each, White \$(\d+) each'),
     lambda m: (('sell_all', {'R': int(m[4]), 'G': int(m[5]), 'W': int(m[6])},
                 {'R': int(m[1]), 'G': int(m[2]), 'W': int(m[3])}),)),
    # Dec 30 (Josh): the same with no limit on Red ("any number of Red")
    (re.compile(r'[Ss]ell goods of one kind, any number of Red, at most (\d+) Green or (\d+) White \((?:sell )?all of '
                r'them if you have fewer\): Red \$(\d+) each, Green \$(\d+) each, White \$(\d+) each'),
     lambda m: (('sell_all', {'R': int(m[3]), 'G': int(m[4]), 'W': int(m[5])},
                 {'R': 0, 'G': int(m[1]), 'W': int(m[2])}),)),
    # Dec 30 solo caps: Civic Fund with "(Nx)" after any kind = at most N conversions of that kind per visit
    (re.compile(r'\$(\d+)' + ARROW + r'[★*](\d+)(?: \((\d+)x\))?, +(\d+) Red' + ARROW + r'[★*](\d+)(?: \((\d+)x\))?, +'
                r'(\d+) Green' + ARROW + r'[★*](\d+)(?: \((\d+)x\))?, +(\d+) White' + ARROW + r'[★*](\d+)'
                r'(?: \((\d+)x\))?'),
     lambda m: (('pts_all', {'$': int(m[1]), 'R': int(m[4]), 'G': int(m[7]), 'W': int(m[10])},
                 {'$': int(m[2]), 'R': int(m[5]), 'G': int(m[8]), 'W': int(m[11])})
                + ((({k: int(v) for k, v in zip('$RGW', (m[3], m[6], m[9], m[12])) if v}),)
                   if any((m[3], m[6], m[9], m[12])) else ()),)),
    # Civic Fund B/C: a ★ amount per kind; works like the line above (any of the kinds, each as often as you pay)
    (re.compile(r'\$(\d+)' + ARROW + r'[★*](\d+), +(\d+) Red' + ARROW + r'[★*](\d+), +(\d+) Green' + ARROW +
                r'[★*](\d+), +(\d+) White' + ARROW + r'[★*](\d+)'),
     lambda m: (('pts_all', {'$': int(m[1]), 'R': int(m[3]), 'G': int(m[5]), 'W': int(m[7])},
                 {'$': int(m[2]), 'R': int(m[4]), 'G': int(m[6]), 'W': int(m[8])}),)),
    # Middleman C (Dec 1): pay, then return up to N of your tokens from cards other than this one
    (re.compile(r'(.+?)' + ARROW + r'return up to (one|two|three|\d+) of your tokens from any other cards \(1x\)'),
     lambda m: (('conv_ret', amounts(m[1].replace(',', ' ')), _NUM.get(m[2]) or int(m[2])),)),
]

_NUM = {'one': 1, 'two': 2, 'three': 3}
_WHOLE.append(   # Antitrust Court (Dec 1): buy without the winning bid, at the usual price and payment
    (re.compile(r"[Bb]uy a market card that has your token, even if you (?:are not|aren't) the winning bid"
                r" \(usual price and payment(?: rules)?\)"), lambda m: (('court_buy',),)))
_WHOLE.append(   # Antitrust Court D (Dec 2): pay the inputs first, then buy at the usual price and payment
    (re.compile(r"(.+?)" + ARROW + r"[Bb]uy a market card that has your token, even if you (?:are not|aren't) the "
                r"winning bid, using the usual payment rules\.? \(1x\)"),
     lambda m: (('court_buy', amounts(m[1])),)))

_WHOLE.append(   # Dec 15 test (Business Registry): pay by tier to put a new card into the market, maybe claim it
    (re.compile(r"[Rr]eveal the top card of a deck of your choice into the market: tier 1 \$(\d+), tier 2 \$(\d+), "
                r"tier 3 \$(\d+)(; you may place a token on it (?:\(no Action(?:, no ↑)?\)|and take its [Aa]ction))?\.?"),
     # claim: False, True (a token, no Action) or 'act' (Dec 28 Referral B: a placement, with the card's Action)
     lambda m: (('launch', (int(m[1]), int(m[2]), int(m[3])),
                 ('act' if m[4] and 'take its' in m[4] else bool(m[4]))),)))

_WHOLE.append(   # Dec 29 (Josh): one price for every tier reads "$5 → Reveal the top card ... (1x)"; same effect
    (re.compile(r"\$(\d+) → [Rr]eveal the top card of a deck of your choice into the market \(1x\)\.?"),
     lambda m: (('launch', (int(m[1]),) * 3, False),)))

_KEYWORD = [  # one comma-separated piece
    (re.compile(r'return one of your tokens from any card'), lambda m: ('return_tok',)),
    (re.compile(r'reveal the top card of any deck into the market'), lambda m: ('scout',)),
    (re.compile(r'take the Action of an owned card that has your token'), lambda m: ('consult',)),
    (re.compile(r'move one of your market tokens to another market card and take its action'), lambda m: ('move',)),
    (re.compile(r'then you may place a token on a market card \(no action(?:, no ↑)?\)'), lambda m: ('free_bid',)),  # Dec 28: "no ↑" dropped (placing gives no track in v7)
    # Dec 28 (Josh): Business Meeting's second placement, with the card's Action
    (re.compile(r'then you may place a token on a market card and take its [Aa]ction'), lambda m: ('place_act',)),
    (re.compile(r'keep up to (\d+) track at Recall'), lambda m: ('keep_track', int(m[1]))),
]

_COUNTER = [  # "... per X" -> (counter, arg)
    (re.compile(r'(\w+) you own and have franchised'), lambda m: ('own_fran_type', m[1])),   # Farm Co-op E/F
    (re.compile(r'other (\w+) you own'), lambda m: ('own_type_other', m[1])),
    (re.compile(r'card you own'), lambda m: ('own_cards', None)),
    (re.compile(r'(\w+) you own'), lambda m: ('own_type', m[1])),
    (re.compile(r'\$(\d+) you have'), lambda m: ('money_div', int(m[1]))),
]


def _counter(text: str):
    for rx, f in _COUNTER:
        m = rx.fullmatch(text)
        if m:
            return f(m)
    raise CardTextError(f'unknown count: {text!r}')


def _piece(text: str):
    text = text.strip()
    for rx, f in _KEYWORD:
        m = rx.fullmatch(text)
        if m:
            return f(m)
    m = re.fullmatch(r'[Pp]ay (.+)', text)        # Dec 28: a space's entry fee (only placed on if you can pay it)
    if m:
        return ('fee', amounts(m[1]))
    limit = None
    m = _CAP.search(text)
    if m:
        limit = int(m[1])
        text = text[:m.start()]
    if re.search(ARROW, text):
        left, right = re.split(ARROW, text, maxsplit=1)
        if ' per ' in right:
            out, what = right.split(' per ', 1)
            counter, arg = _counter(what)
            return ('conv_per', amounts(left), amounts(out), counter, arg, limit)
        return ('conv', amounts(left), amounts(right), limit)
    if limit is not None:
        raise CardTextError(f'a cap needs a conversion: {text!r}')
    m = re.fullmatch(r'(.+?) per (.+?)(?: \(max (.+)\))?', text)
    if m:
        unit = amounts(m[1])
        if len(unit) != 1:
            raise CardTextError(f'a per-count gives one kind: {text!r}')
        (k, n), = unit.items()
        counter, arg = _counter(m[2])
        cap = None
        if m[3]:
            mx = amounts(m[3])
            if set(mx) != {k} or mx[k] % n:
                raise CardTextError(f'bad max: {text!r}')
            cap = mx[k] // n
        return ('gain_per', k, n, counter, arg, cap)
    return ('gain', amounts(text))


def abilities(text) -> tuple:
    """One Action or Recall cell -> tuple of effects."""
    if text is None or not str(text).strip():
        return ()
    text = str(text).strip().lstrip("'")
    for rx, f in _WHOLE:
        m = rx.fullmatch(text)
        if m:
            return f(m)
    m = re.fullmatch(r'[Cc]hoose one: (.+)', text)     # Messenger C (Dec 1): one of the listed pieces
    if m:
        return (('choose', tuple((_piece(p),) for p in _split(m[1]))),)
    return tuple(_piece(p) for p in _split(text))


def _split(text: str) -> list[str]:
    """Split on ', ' outside parentheses."""
    parts, depth, cur = [], 0, ''
    for i, ch in enumerate(text):
        depth += (ch == '(') - (ch == ')')
        if ch == ',' and depth == 0:
            parts.append(cur)
            cur = ''
            continue
        cur += ch
    return [p.strip() for p in parts + [cur]]


_STATIC = [
    (re.compile(r'you win track ties'), lambda m: ('win_ties',)),
    # Stock Exchange (Dec 20, Josh): the Recall ability as a Static, so it works whether or not you placed there
    (re.compile(r'keep up to (\d+) track at Recall'), lambda m: (f'keep_track:{m[1]}',)),
    (re.compile(r'Recall stop at (\d+)'), lambda m: (f'track_stop:{m[1]}',)),   # Dec 27: with config.recall_stops
    (re.compile(r'when you blind draw or refill: draw 2, keep 1'), lambda m: ('blind2',)),
    (re.compile(r'when you refill the market: draw 2, keep 1 \(the other goes to the bottom of its deck\)'),
     lambda m: ('refill2',)),
    (re.compile(r'when you refill the market: draw 2, keep 1 \(the other goes to the bottom of its deck\); '
                r'you may place a token on the card you keep \(no Action, no track\)'), lambda m: ('refill2_claim',)),
    (re.compile(r'when you refill the market: you may place a token on the new card \(no Action, no track\)'),
     lambda m: ('claim_refill',)),                 # v6 Talent Agency E / F
    (re.compile(r'whenever you franchise another card, ↑(\d+)'),
     lambda m: ('fran_up',) if m[1] == '1' else (f'fran_up:{m[1]}',)),
    (re.compile(r'your Action and Recall abilities that give any [★*] give [★*]1 more '
                r'\(max [★*]1 per card per turn\)'), lambda m: ('pts_bonus',)),
    (re.compile(r'your Action and Recall abilities that give any [★*] give [★*]1 more \(max [★*]1 per turn\)'),
     lambda m: ('pts_bonus_turn',)),
    (re.compile(r"[Pp]lacing here returns every other player's token on this space to their supply\. Your token "
                r"here can't be,? Recalled,? (?:returned,? or moved|returned) until another player uses this space\.?"),
     lambda m: ('court',)),                       # Antitrust Court B (Dec 1): freed when another player places
    (re.compile(r"[Yy]our token here can't be returned,? (?:moved,? )?or used to pay; it (?:comes back|returns "
                r"only) when you Recall\.?"),
     lambda m: ('court_recall',)),                # Antitrust Court C (Dec 1): back only at your Recall
    (re.compile(r"[Ww]hen you take the Antitrust Court,\s+you may pay \$0 instead of its action's cost\.?"),
     lambda m: ('free_court',)),                  # v7 Shadow Broker (Dec 18): the Court's $10 is waived
    (re.compile(r'[Aa]fter resolving an Action or Recall ability that produced any [★*], gain [★*]1 and 1 Red'),
     lambda m: ('pts_after_red',)),               # v6 Showroom F (Nov 30): once per ability, after it resolves
    (re.compile(r'[Aa]fter resolving an Action or Recall ability that produced [★*]2 or more, gain [★*]1 and 1 Red'),
     lambda m: ('pts_after2_red',)),              # Showroom G (Dec 3): F, only after an ability that made ★2+
    (re.compile(r'[Aa]fter resolving an Action or Recall ability that produced [★*]2 or more, gain [★*]1'),
     lambda m: ('pts_after2',)),                  # Showroom H (Dec 3): G without the Red
]

_END = [
    # Dec 28 Central Bank K: a capped hold count
    (re.compile(r'[★*](\d+) per \$(\d+) you hold \(max [★*](\d+)\)'),
     lambda m: ('end_per', '$', int(m[2]), int(m[1]), int(m[3]))),
    (re.compile(r'[★*](\d+) per franchised type \(max [★*](\d+)\)'), lambda m: ('end_types', int(m[1]), int(m[2]))),
    (re.compile(r'[★*](\d+) per franchised type'), lambda m: ('end_types', int(m[1]))),
    (re.compile(r'[★*](\d+) per (\d+) \$ you hold'), lambda m: ('end_per', '$', int(m[2]), int(m[1]))),
    (re.compile(r'[★*](\d+) per \$(\d+) you hold'), lambda m: ('end_per', '$', int(m[2]), int(m[1]))),   # Central Bank D (Dec 3)
    (re.compile(r'[★*](\d+) per (\d+) (Red|Green|White) you hold'),
     lambda m: ('end_per', GOOD[m[3]], int(m[2]), int(m[1]))),
    (re.compile(r'[★*](\d+) per card in your largest franchised type'), lambda m: ('end_largest', int(m[1]))),
    # Farm Co-op F (Dec 1): adds one to its set's size when franchised (its ★ counts once)
    (re.compile(r'[Cc]ounts as two \w+ during scoring if franchised\.?'), lambda m: ('double_set',)),
]

_EVENT = [
    (re.compile(r'each player (?:gets|gains) (.+)'), lambda m: ('gain_all', amounts(m[1]))),
    (re.compile(r'each player may pay (.+) for (.+)'), lambda m: ('may', amounts(m[1]), amounts(m[2]))),
    (re.compile(r'each player moves down (\d+) on the track \(not below 0\)'), lambda m: ('track_down', int(m[1]))),
    (re.compile(r'nothing(?: \(.*\))?'), lambda m: ('blank',)),
]


def _match(table, text, what):
    text = str(text).strip()
    for rx, f in table:
        m = rx.fullmatch(text)
        if m:
            return f(m)
    raise CardTextError(f'unknown {what}: {text!r}')


def statics(text) -> frozenset:
    if text is None or not str(text).strip():
        return frozenset()
    return frozenset(_match(_STATIC, text, 'Static ability'))


def ends(text) -> tuple:
    if text is None or not str(text).strip():
        return ()
    return (_match(_END, text, 'End ability'),)


def event(text) -> tuple:
    return _match(_EVENT, text, 'event')


# ---------------------------------------------------------------- rows

SKIPPED = []           # (row, concept, tuning, reason): Idea/Dropped rows the engine can't parse, left out by load()


def load(path: str | None = None) -> list[dict]:
    """The sheet's rows. A row marked Idea or Dropped whose text the engine can't parse (a new kind of ability)
    is left out and listed in SKIPPED, so it never stops a run; any other row that fails stops it."""
    with open(path or DATA, encoding='utf-8') as f:
        d = json.load(f)
    keys = ['pool', 'slots', 'concept', 'tuning', 'status', 'type', 'tier', 'cost', 'points', 'fr',
            'action', 'recall', 'static', 'end', 'copies']
    out = []
    SKIPPED.clear()
    for i, r in enumerate(d['rows']):
        r = dict(zip(keys, r), row=i + 2)
        if (r['status'] or '').strip() in ('Idea', 'Dropped'):
            try:
                event(r['action']) if r['pool'] == 'Events' else card(r)
            except CardTextError as e:
                SKIPPED.append((r['row'], r['concept'], r['tuning'], str(e)))
                continue
        out.append(r)
    return out


def parse_type_adjust(text: str) -> dict:
    """config.type_adjust, e.g. 'Agency pts+1, Gallery cost+1 pts-1, Farm pts*0.9' ->
    {'Agency': (0, 1.0, 1.0), 'Gallery': (1, -1.0, 1.0), 'Farm': (0, 0.0, 0.9)}: (cost change, ★ change,
    ★ multiplier) for every tier 1-3 business card of that type (a test of type-wide balance). The multiplier
    applies first, so 'pts*1.2 pts-1' is ★ x 1.2 - 1; a multiplied ★ may be fractional (testing only)."""
    out = {}
    for part in (text or '').split(','):
        words = part.split()
        if not words:
            continue
        dc, dp, mul = 0, 0.0, 1.0
        ops = [0] * len(LEVERS)
        for w in words[1:]:
            m = re.fullmatch(r'(cost|pts)([+-]\d+(?:\.\d+)?)', w)
            k = re.fullmatch(r'pts\*(\d+(?:\.\d+)?)', w)
            o = re.fullmatch(r'(rpts|in\$|ptsW|sellW)([+-]\d+)', w)
            if o:
                ops[LEVERS.index(o.group(1))] += int(o.group(2))
            elif m:
                v = float(m.group(2))
                if m.group(1) == 'cost':
                    dc += int(v)
                else:
                    dp += v
            elif k:
                mul *= float(k.group(1))
            else:
                raise CardTextError(f'type_adjust: cannot read {w!r} (use cost+1, pts-1, pts*1.2, rpts+1, in$+1, '
                                    f'ptsW+1, sellW+2)')
        out[words[0]] = (dc, dp, mul) + ((tuple(ops),) if any(ops) else ())
    return out


# Effect levers (Dec 21, the balance tune): amounts added to a card's abilities, applied before anything else.
#   rpts   every conversion's ★ output (Recall or Action; never below 1)
#   in$    the $ input of every conversion that makes goods (a public space's price; never below 0)
#   ptsW   the points space's ★ per White (never below 1)
#   sellW  the Wholesaler's $ per White (never below 1)
LEVERS = ('rpts', 'in$', 'ptsW', 'sellW')


def apply_levers(d, ops):
    """d with the effect levers ops (amounts in LEVERS order) applied to its Action and Recall."""
    import dataclasses
    r, i, w, sw = ops

    def eff(e):
        k = e[0]
        if k in ('conv', 'conv_per'):
            inp, out = e[1], e[2]
            if r and out.get('pts'):
                out = {x: (max(1, v + r) if x == 'pts' else v) for x, v in out.items()}
            if i and '$' in inp and any(x in out for x in ('R', 'G', 'W')):
                inp = {x: (max(0, v + i) if x == '$' else v) for x, v in inp.items()}
            return (k, inp, out) + tuple(e[3:])
        if k == 'pts_all' and w and 'W' in e[2]:
            return (k, e[1], {x: (max(1, v + w) if x == 'W' else v) for x, v in e[2].items()}) + tuple(e[3:])
        if k == 'sell_all' and sw and 'W' in e[1]:
            return (k, {x: (max(1, v + sw) if x == 'W' else v) for x, v in e[1].items()}) + tuple(e[2:])
        return e
    return dataclasses.replace(d, action=tuple(eff(e) for e in d.action), recall=tuple(eff(e) for e in d.recall))


def parse_card_adjust(text: str) -> dict:
    """config.card_adjust, e.g. 'General Store=pts+1, Exhibit Hall=pts+1 cost-1' -> {('card', 'General Store'):
    (0, 1.0, 1.0), ...}: the same changes as type_adjust, for single tier 1-3 business cards by name (a test knob:
    the cards that work get their own rows in the sheet)."""
    out = {}
    for part in (text or '').split(','):
        if not part.strip():
            continue
        if '=' not in part:
            raise CardTextError(f'card_adjust: {part.strip()!r} needs Name=pts+1')
        name, ops = part.split('=', 1)
        out[('card', name.strip())] = parse_type_adjust('x ' + ops)['x']
    return out


def parse_adjust(type_adjust: str = '', card_adjust: str = '') -> dict:
    """type_adjust and card_adjust together, as adjust_card takes them."""
    return {**parse_type_adjust(type_adjust), **parse_card_adjust(card_adjust)}


def adjust_card(d, adjust: dict):
    """A tier 1-3 business card with config.type_adjust, then config.card_adjust, applied (cost never below 0,
    ★ never below 0). Starting cards take only a card_adjust entry by name, and only its ★ (Dec 20, overnight
    --tune); type_adjust leaves them alone, even typed ones."""
    import dataclasses
    a = adjust.get(('card', d.name)) if adjust else None
    if a and len(a) > 3:                             # effect levers (any card, public spaces too)
        d = apply_levers(d, a[3])
    if adjust and d.tier == -2 and adjust.get(('card', d.name)):
        a = adjust[('card', d.name)]
        return dataclasses.replace(d, points=_num(max(0, d.points * a[2] + a[1])))
    if not adjust or d.tier not in (1, 2, 3):
        return d
    for a in (adjust.get(d.type), adjust.get(('card', d.name))):
        if a:
            d = dataclasses.replace(d, cost=max(0, d.cost + a[0]), points=_num(max(0, d.points * a[2] + a[1])))
    return d


def card(r: dict) -> CardDef:
    """A sheet row -> CardDef. Raises CardTextError naming the row and the cell that failed."""
    try:
        tier = TIER[r['tier']]
        typ = '—' if r['type'] in (None, '(none)') else r['type']
        fr = amounts(r['fr']) if r['fr'] and r['fr'] != '(none)' else {}
        return CardDef(r['concept'], tier, typ, int(r['cost'] or 0), _num(r['points'] or 0), fr,
                       abilities(r['action']), abilities(r['recall']), statics(r['static']), ends(r['end']),
                       copies=1 if r['copies'] is None else int(r['copies']), source='sheet')   # 0: not in the game
    except (CardTextError, KeyError) as e:
        raise CardTextError(f"row {r['row']} ({r['concept']} {r['tuning']}): {e}") from None


def _num(x):
    return int(x) if float(x) == int(x) else float(x)


def parse_all(rows=None) -> dict:
    """Parse every row (all tunings). Returns {(concept, tuning): CardDef or event effect}."""
    rows = rows if rows is not None else load()
    out = {}
    for r in rows:
        if r['pool'] == 'Events':
            try:
                out[(r['concept'], r['tuning'])] = event(r['action'])
            except CardTextError as e:
                raise CardTextError(f"row {r['row']} ({r['concept']} {r['tuning']}): {e}") from None
        else:
            out[(r['concept'], r['tuning'])] = card(r)
    return out


# ---------------------------------------------------------------- choosing a card set

DEFAULT_STATUSES = ('Kept', 'Default (v5 final)')     # a concept's default: its Kept row, else its v5 default


def defaults(rows=None) -> dict:
    """{concept: its default tuning}: the row marked Kept if there is one, else the row marked Default (v5 final),
    else A. Lets the sheet change a card's default (Trading Company B, Nov 16) without touching any config."""
    rows = rows if rows is not None else load()
    out, kept = {}, {}
    for r in rows:
        c, status = r['concept'], (r['status'] or '').strip()
        if status == 'Kept':
            if c in kept:
                raise CardTextError(f'{c}: two tunings are marked Kept ({kept[c]} and {r["tuning"]})')
            kept[c] = r['tuning']
        elif status.startswith('Default') and c not in out:
            out[c] = r['tuning']
        out.setdefault(c, 'A')
    out.update(kept)
    return out


def with_defaults(tunings: dict | None, rows=None) -> dict:
    """Every concept's tuning for a game: the sheet's defaults, overridden by `tunings`."""
    out = defaults(rows)
    out.update(tunings or {})
    return out


OUT = 'OUT'   # the tuning that leaves a business or starting card out of the game (Dec 17 leave-out test)


def parse_drop_weights(text: str) -> dict:
    """config.drop_weights, 'Kiln=Refinery:1.2345, Studio=Gallery:3.1, ...' -> {concept: (type, weight)}: each
    card's ★ x franchise rate in a baseline run (dropweights.py writes it). Only cards with a type are listed."""
    out = {}
    for part in filter(None, (p.strip() for p in (text or '').split(','))):
        c, _, rest = part.partition('=')
        t, _, w = rest.rpartition(':')
        if not t or not w:
            raise CardTextError(f'drop_weights needs Concept=Type:weight: {part!r}')
        out[c.strip()] = (t.strip(), float(w))
    return out


def drop_scales(dropped, weights: dict) -> dict:
    """{type: ★ multiplier} for the cards of a type that stay in when `dropped` concepts are left out: the type's
    total ★ x franchise rate over what is left of it, so the type keeps its franchise value (Dec 17). Sums go in
    concept-name order (the Rust engine adds them in the same order, so both get the same multipliers)."""
    total, gone = {}, {}
    for c in sorted(weights):
        t, w = weights[c]
        total[t] = total.get(t, 0.0) + w
        if c in dropped:
            gone[t] = gone.get(t, 0.0) + w
    return {t: total[t] / (total[t] - g) for t, g in gone.items() if g > 0 and total[t] - g > 0}


def card_set(tunings: dict | None = None, rows=None, adjust: dict | None = None, drop_weights: str = ''):
    """The cards and events for one game: every concept at its default tuning (see defaults), with
    `tunings` = {concept: tuning} overriding. Returns (business, starting, spaces, events), where events is
    [(name, effect, copies)]. A business or starting card whose tuning is OUT is left out of the game; with
    drop_weights, the cards of its type that stay get their ★ scaled up (drop_scales)."""
    rows = rows if rows is not None else load()
    by = {(r['concept'], r['tuning']): r for r in rows}
    pool_of = {r['concept']: r['pool'] for r in rows}
    for c, t in (tunings or {}).items():
        if t == OUT and pool_of.get(c) not in (None, 'Events', 'Public spaces'):
            continue
        if (c, t) not in by:
            raise CardTextError(f'no tuning {t} of {c} in the sheet')
    chosen = with_defaults(tunings, rows)
    dropped = {c for c, t in chosen.items() if t == OUT}
    scale = drop_scales(dropped, parse_drop_weights(drop_weights)) if dropped and drop_weights else {}
    concepts = []
    for r in rows:
        if r['concept'] not in concepts:
            concepts.append(r['concept'])
    business, starting, spaces, events = [], [], [], []
    for c in concepts:
        if c in dropped:
            continue
        r = by[(c, chosen[c])]
        if r['pool'] == 'Events':
            events.append((c, event(r['action']), int(r['copies'] or 0)))
            continue
        d = adjust_card(card(r), adjust)
        if d.tier != 0 and d.type in scale:
            import dataclasses
            d = dataclasses.replace(d, points=_num(d.points * scale[d.type]))
        (starting if d.tier == -2 else spaces if d.tier == 0 else business).append(d)
    return business, starting, spaces, events


def parse_tunings(text: str) -> dict:
    """'Fixer=B, Homestead=C' -> {'Fixer': 'B', 'Homestead': 'C'} (the config's card_tunings setting)."""
    out = {}
    for part in filter(None, (p.strip() for p in (text or '').split(','))):
        c, _, t = part.partition('=')
        if not t:
            raise CardTextError(f'card_tunings needs Concept=Tuning: {part!r}')
        out[c.strip()] = t.strip()
    return out


# ---------------------------------------------------------------- checker

def _convs(d: CardDef):
    for slot, effs in (('A', d.action), ('R', d.recall)):
        for e in effs:
            yield slot, e


def check(cards, final: bool = False) -> list[str]:
    """Design-rule problems in a card set (an empty list = fine).

    - every conversion that goes down a tier (money -> Red -> Green -> White -> points) has a cap
    - money -> track costs at least $1 per step
    - a sale of goods for money has a maximum
    - final=True: every ★ is a whole number (players never apply a multiplier)
    """
    problems = []
    for d in cards:
        for slot, e in _convs(d):
            if e[0] in ('conv', 'conv_per'):
                inp, out = e[1], e[2]
                limit = e[3] if e[0] == 'conv' else e[5]
                top_in = max(GOOD_TIER[k] for k in inp)
                top_out = max(GOOD_TIER[k] for k in out)
                if top_out < top_in and not limit:
                    problems.append(f'{d.name}: {slot} {_show(e)} goes down a tier with no cap')
                if set(inp) == {'$'} and set(out) == {'up'} and inp['$'] < out['up']:
                    problems.append(f'{d.name}: {slot} {_show(e)} makes track for less than $1 a step')
            if e[0] == 'sell_all' and (len(e) < 3 or not e[2]):
                problems.append(f'{d.name}: {slot} sells all with no maximum')
        if final and d.points != int(d.points):
            problems.append(f'{d.name}: ★{d.points} is not a whole number')
    return problems


def _show(e) -> str:
    from .textview import effect_text
    return effect_text(e)


def pool_counts(rows=None, tunings=None) -> list[str]:
    """Pools whose default concepts don't fill their slot count."""
    rows = rows if rows is not None else load()
    slots, seen = {}, {}
    for r in rows:
        slots[r['pool']] = int(r['slots'])
        if r['tuning'] == 'A':
            seen.setdefault(r['pool'], set()).add(r['concept'])
    return [f"{p}: {len(seen.get(p, ()))} default concepts for {n} slots"
            for p, n in slots.items() if len(seen.get(p, ())) != n]


def main():
    rows = load()
    every = parse_all(rows)
    print(f'{len(rows)} rows parsed, {len(every)} tunings, no unreadable text')
    b, st, sp, ev = card_set(rows=rows)
    print(f'default set: {len(b)} business cards, {len(st)} starting cards, {len(sp)} public spaces '
          f'({sum(d.copies for d in sp)} cards), {len(ev)} events ({sum(c for _, _, c in ev)} cards)')
    for p in pool_counts(rows):
        print('  pool:', p)
    allcards = [x for x in every.values() if isinstance(x, CardDef)]
    probs = check(allcards)
    print('design rules on every tuning:', 'fine' if not probs else '')
    for p in probs:
        print('  ', p)
    halves = sorted({f'{d.name} ★{d.points}' for d in allcards if d.points != int(d.points)})
    print(f'not yet whole-number ★ (must be settled before a version is final): {len(halves)} tunings')


if __name__ == '__main__':
    main()


def pts_gains(e) -> dict:
    """★ per conversion of a points-space effect ('pts_all', costs[, gains]); ★1 each when not given."""
    return e[2] if len(e) > 2 and e[2] else dict.fromkeys(e[1], 1)
