"""Long balance-and-closeness tune (Dec 20, Josh): every card's cost and ★ nudged at random in every game, with each
card's center moved toward balance (and closer finishes) as the evidence comes in.

    overnight --preset v7 ... --tune "batch=500,half=5000,close=0.5" --games 100000 --out results\\v7tune

How a game is set up. Every tune card (by default every tier 1-3 business card and every starting card of the
config's card set) has a center: an offset from its printed cost and ★, (0, 0) at the start. Each game draws, for
every card, a cost nudge and a ★ nudge of -1, 0 or +1 (starting cards: ★ only) and plays the card at its center plus
the nudge (cost never below 0, ★ never below 0). Seats 2-4 get a starting-money nudge the same way around their own
center (seat 1 stays at the config's). The draws come from the game's seed and the centers, so both engines play the
same games and a stopped run resumes the same.

What is measured. A card's buyer win rate (starting cards: its owners' win rate; a tie shares the win) and its par
(the average over every business card bought, or every starting card kept), as in the annealing sweeps. Because the
nudges are random, the change in win rate per ★ and per $1 can be read straight off them: one slope each, pooled over
the cards of a tier (T1, T2, T3, starting cards), which is far steadier than one per card. A card's win rate at its
current center is its whole history moved to the center along those slopes. Closeness is the game's last / winner
score: each card's effect on it per ★ (and per $1) is the slope of last / winner on that card's nudge in the games
where someone bought it, shrunk toward 0 by its noise (x (1 - 1/t^2), floored at 0), times how often it is bought.

How a center moves. Before each batch of games, from every earlier game, each old game weighing 0.5 ^ (games played
after it / half): for each card with min_n or more (effective) buys or keeps, the candidates are staying, ★ +1 or -1,
and cost +1 or -1 (business cards), within limits of the printed card (lim_pts, lim_cost; cost at least 1 for a
business card). Each candidate scores

    J = |predicted win rate - par| / spread  -  close x (closeness gain) / closeness spread

where spread is the typical distance from par over all cards and closeness spread the typical closeness effect of a
step (so the two terms are in the same units and close = 0.5 counts closeness half as much as balance).

Strategy balance (Dec 21, Josh): players who score style_cut (40%) or more of their points outside franchising
(Recall points + End points) should win as often as the others. The gap G = win rate of those players - win rate
of the rest is measured over all games (decayed), and each card's effect on G per ★ (and per $1) the same way as
closeness: the slope, on the card's nudge in the games where it was bought, of each game's contribution to G
(linearized), shrunk by its noise, times how often the card is bought. A step's style gain is how much it brings
|G| down (|G| - |G + effect|, so overshooting past 0 earns less), and J subtracts style x style gain / style spread
(style = 0.5: like closeness, half the weight of balance).

Effect levers (Dec 21, Josh; levers=1): a card whose conversions make ★ also gets a third nudge, on the ★ each
conversion makes (cardtext lever 'rpts', never below ★1); its win-rate slope is one pooled over all such cards, and
it moves like ★ (balance first, then closeness and strategy balance). The public spaces that make the baseline
economy (Smallholding, Grain Cart, Assayer's Yard: their $ price; the Wholesaler: $ per White, $2 a step; Civic
Fund: ★ per White) get one lever each, nudged in every game and measured over all games; with no buyers they have no
balance term, so a space's lever moves only for closeness and strategy balance. Levers stay within lim_lever steps. A candidate
may not take the win rate outside the band (band points from par) unless it is already outside and the move brings it
closer. Noise gate (Dec 21, after the first night's run moved 60 of 68 cards on 1000 games): the balance term counts
a card's distance from par less noise x its SE (never below 0), so a card within noise SEs of par counts as on par and
moves only for closeness or strategy balance; and a closeness or strategy effect counts only past gain_t SEs
(x (1 - (gain_t / t)^2), floored at 0). noise = 0 with gain_t = 1 is the first night's rule. The best candidate is taken only if it beats staying by margin, and a card that moved sits out the next
`cooldown` batches. A seat whose predicted win rate is more than seat_band points from 25% moves its money center
one $ toward it (within lim_seat), if that gets closer by more than a quarter of its SE.

tune.json in the run folder lists each batch's centers and moves and the numbers behind the latest choice;
tunereport.py prints them, with closeness and balance by phase and the card list the centers make.
"""
from __future__ import annotations

import json
import math
import os
import random
from collections import defaultdict

DEFAULTS = {'batch': 500, 'half': 5000.0, 'close': 0.5, 'band': 1.5, 'margin': 0.25, 'min_n': 100.0,
            'lim_pts': 2, 'lim_cost': 2, 'lim_seat': 3, 'seat_band': 0.75, 'cooldown': 2, 'seats': 1,
            'style': 0.5, 'style_cut': 0.4, 'levers': 1, 'lim_lever': 2, 'noise': 1.0, 'gain_t': 2.0}
STEPS = (-1, 0, 1)
ZERO = (0, 0, 0, 0, 0, 0)          # a card's (cost offset, ★ offset, cost nudge, ★ nudge, lever offset, lever nudge)
UNIT = {'rpts': 1, 'in$': 1, 'ptsW': 1, 'sellW': 2}    # one lever step, in the card's own amounts


def settings(text_or_dict) -> dict:
    """--tune "batch=500,half=5000,close=0.5" (or meta's dict) -> every setting, defaults filled in."""
    out = dict(DEFAULTS)
    if isinstance(text_or_dict, dict):
        src = text_or_dict
    else:
        src = {}
        for part in (text_or_dict or '').split(','):
            if part.strip():
                k, _, v = part.partition('=')
                if k.strip() not in DEFAULTS or not v.strip():
                    raise ValueError(f'--tune: unknown setting {part.strip()!r} (have {", ".join(DEFAULTS)})')
                src[k.strip()] = float(v)
    for k, v in src.items():
        if k not in DEFAULTS:
            raise ValueError(f'--tune: unknown setting {k!r}')
        out[k] = type(DEFAULTS[k])(v)
    return out


def _lever(d):
    """A card's effect lever (Dec 21) and the lowest offset in steps it allows: 'rpts' on cards whose conversions make
    ★ (never below ★1), and on public spaces 'ptsW' (the points space's ★ per White), 'sellW' (the Wholesaler's $ per
    White) or 'in$' (the $ price of a space that makes goods). (None, 0) for the rest."""
    pts = [e[2]['pts'] for e in d.action + d.recall if e[0] in ('conv', 'conv_per') and e[2].get('pts')]
    if d.tier != 0:
        return ('rpts', 1 - min(pts)) if pts else (None, 0)
    for e in d.action:
        if e[0] == 'pts_all' and 'W' in e[2]:
            return 'ptsW', 1 - e[2]['W']
        if e[0] == 'sell_all' and 'W' in e[1]:
            return 'sellW', -((e[1]['W'] - 1) // UNIT['sellW'])
        if e[0] == 'conv' and '$' in e[1] and any(x in e[2] for x in ('R', 'G', 'W')):
            return 'in$', -e[1]['$']
    return None, 0


def card_info(cfg, names=None, levers=True) -> dict:
    """{name: (kind, tier label, printed cost, printed ★, lever, lowest lever step)} for the tune cards: kind
    'business', 'starting' or 'space' (public spaces with a lever, when levers is on)."""
    from .cardtext import card_set, parse_tunings
    business, starting, spaces, _ = card_set(parse_tunings(cfg.card_tunings))
    out = {}
    for d in business:
        if d.tier in (1, 2, 3):
            lv, lo = _lever(d) if levers else (None, 0)
            out[d.name] = ('business', f'T{d.tier}', int(d.cost), float(d.points), lv, lo)
    for d in starting:
        lv, lo = _lever(d) if levers else (None, 0)
        out[d.name] = ('starting', 'Start', 0, float(d.points), lv, lo)
    if levers:
        for d in spaces:
            lv, lo = _lever(d)
            if lv and d.name not in out:
                out[d.name] = ('space', 'Space', 0, 0.0, lv, lo)
    if names:
        missing = [c for c in names if c not in out]
        if missing:
            raise ValueError(f'--tune-cards: not in this card set: {", ".join(missing)}')
        out = {c: out[c] for c in names}
    return dict(sorted(out.items()))


def draw(seed: int, info: dict, centers: dict, seat_centers: list, base_seat: list, seats: bool):
    """This game's offsets {name: [cost +, ★ +]} (center plus nudge, floored so cost and ★ stay >= 0), the nudges as
    played {name: [cost, ★]} (offset - center, after the floor), and the seat money [s1..s4] with its nudges."""
    rng = random.Random(f'v7 tune {seed}')
    off, jit = {}, {}
    for c, (kind, _, cost, pts, lv, lo) in info.items():
        cc, cp, cl = centers[c]
        dc = rng.choice(STEPS) if kind == 'business' else 0
        dp = rng.choice(STEPS) if kind != 'space' else 0
        dl = rng.choice(STEPS) if lv else 0
        oc = max(cc + dc, -cost) if kind == 'business' else 0
        op = max(cp + dp, -int(pts)) if kind != 'space' else 0
        ol = max(cl + dl, lo) if lv else 0
        if oc or op or ol:
            off[c] = [oc, op, ol]
        if oc - cc or op - cp or ol - cl:
            jit[c] = [oc - cc, op - cp, ol - cl]
    money, mj = list(base_seat), [0] * len(base_seat)
    for s in range(1, len(base_seat)):
        j = rng.choice(STEPS) if seats else 0
        money[s] = base_seat[s] + seat_centers[s] + j
        mj[s] = j
    return off, jit, money, mj


def engine_adjust(off: dict, info: dict) -> dict:
    """A game's offsets in steps {name: [cost, ★, lever]} -> the engines' adjust {name: [cost +, ★ +, rpts, in$,
    ptsW, sellW]} (lever steps times UNIT, in cardtext.LEVERS order)."""
    from .cardtext import LEVERS
    out = {}
    for c, v in off.items():
        ops = [0] * len(LEVERS)
        lv = info[c][4]
        if lv and len(v) > 2 and v[2]:
            ops[LEVERS.index(lv)] = v[2] * UNIT[lv]
        out[c] = [v[0], v[1]] + (ops if any(ops) else [])
    return out


def compact(g: dict) -> tuple:
    """What the tune needs of a games.jsonl record: (seed, winners, buys [(player, card)], kept starters
    [(player, [cards])], last / winner, {card: (cost offset, ★ offset, cost nudge, ★ nudge)}, seat money, seat nudges,
    players, each player's share of points from outside franchising). One dict of small tuples per game keeps a
    week's run small in memory."""
    tot = [x['total'] for x in g['scores']]
    shares = tuple(round((x.get('recall_pts', 0) + x.get('end', 0)) / max(1, x['total']), 4) for x in g['scores'])
    t = g.get('tune') or {}
    off, jit = t.get('off', {}), t.get('jit', {})
    cards = {}
    for c in set(off) | set(jit):
        o, j = list(off.get(c, ())) + [0, 0, 0], list(jit.get(c, ())) + [0, 0, 0]
        cards[c] = (o[0], o[1], j[0], j[1], o[2], j[2])
    return (g['seed'], tuple(g['winners']), tuple((b[0], b[1]) for b in g.get('buys', [])),
            tuple((p, tuple(k)) for p, k, *_ in g.get('starter_picks', [])),
            min(tot) / max(tot) if max(tot) > 0 else 0.0, cards, tuple(t.get('seat', ())),
            tuple(t.get('seat_jit', ())), len(tot), shares)


def load_compact(jsonl: str) -> dict:
    """{seed: compact record}, streaming the file (a week's run is too big to hold as full records)."""
    out = {}
    if not os.path.exists(jsonl):
        return out
    with open(jsonl, encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    g = json.loads(line)
                except json.JSONDecodeError:            # a line cut off when the run was stopped
                    continue
                out[g['seed']] = compact(g)
    return out


class Stats:
    """Decayed sums over the games so far (each sum is over games, weight 0.5 ^ (games after it / half))."""

    def __init__(self, info, n_seats, cut=0.4):
        self.cut = cut
        self.c = {c: defaultdict(float) for c in info}
        self.spaces = [c for c, v in info.items() if v[0] == 'space']
        self.lever = {c for c, v in info.items() if v[4]}
        self.g = defaultdict(float)
        self.s = [defaultdict(float) for _ in range(n_seats)]

    def decay(self, f):
        for d in list(self.c.values()) + [self.g] + self.s:
            for k in d:
                d[k] *= f * f if k.endswith('2w') else f

    def add(self, rec, w, info):
        seed, winners, buys, picks, ratio, cards, seat, sjit, n = rec[:9]
        shares = rec[9] if len(rec) > 9 else ()
        win = {p: 1 / len(winners) for p in winners}
        g = self.g
        v = None
        if shares:                                      # strategy balance: (wins of heavy, heavy, wins of rest, rest)
            hv = [1.0 if x >= self.cut else 0.0 for x in shares]
            v = (sum(win.get(q, 0.0) * hv[q] for q in range(len(hv))), sum(hv),
                 sum(win.get(q, 0.0) * (1 - hv[q]) for q in range(len(hv))), len(hv) - sum(hv))
            g['VW'] += w
            for i in range(4):
                g[f'V{i}'] += w * v[i]
                for j in range(i, 4):
                    g[f'V{i}{j}'] += w * v[i] * v[j]
        g['W'] += w
        g['W2w'] += w * w
        g['Y'] += w * ratio
        g['YY'] += w * ratio * ratio
        bought = set()
        for p, c in buys:
            sh = win.get(p, 0.0)
            g['PB_W'] += w
            g['PB_S'] += w * sh
            if c in self.c:
                self._own(c, sh, w, cards)
                bought.add(c)
        for p, kept in picks:
            sh = win.get(p, 0.0)
            for c in kept:
                g['PS_W'] += w
                g['PS_S'] += w * sh
                if c in self.c:
                    self._own(c, sh, w, cards)
                    bought.add(c)
        for c in list(bought) + self.spaces:            # closeness: slope of last/winner on the card's nudges
            d = self.c[c]                               # (public spaces: in every game)
            jc, jp = cards.get(c, ZERO)[2:4]
            if c in self.lever:
                jl = (tuple(cards.get(c, ZERO)) + (0, 0))[5]
                d['Xl'] += w * jl
                d['Xl2'] += w * jl * jl
                d['XlY'] += w * jl * ratio
                if v is not None:
                    for i in range(4):
                        d[f'XlV{i}'] += w * jl * v[i]
            d['B'] += w
            d['Xp'] += w * jp
            d['Xp2'] += w * jp * jp
            d['XpY'] += w * jp * ratio
            d['Xc'] += w * jc
            d['Xc2'] += w * jc * jc
            d['XcY'] += w * jc * ratio
            if v is not None:
                for i in range(4):
                    d[f'XpV{i}'] += w * jp * v[i]
                    d[f'XcV{i}'] += w * jc * v[i]
        for s in range(min(len(seat), len(self.s))):
            d = self.s[s]
            sh = win.get(s, 0.0)
            d['W'] += w
            d['S'] += w * sh
            d['SS'] += w * sh * sh
            d['M'] += w * seat[s]
            d['J'] += w * sjit[s]
            d['J2'] += w * sjit[s] * sjit[s]
            d['JS'] += w * sjit[s] * sh
            d['W2w'] += w * w

    def _own(self, c, sh, w, cards):
        d = self.c[c]
        oc, op, jc, jp, ol, jl = (tuple(cards.get(c, ZERO)) + (0, 0))[:6]   # 4-tuples: no lever
        d['L'] += w * ol
        d['Jl'] += w * jl
        d['Jl2'] += w * jl * jl
        d['JlS'] += w * jl * sh
        d['W'] += w
        d['W2w'] += w * w
        d['S'] += w * sh
        d['SS'] += w * sh * sh
        d['P'] += w * op
        d['C'] += w * oc
        d['Jp'] += w * jp
        d['Jp2'] += w * jp * jp
        d['JpS'] += w * jp * sh
        d['Jc'] += w * jc
        d['Jc2'] += w * jc * jc
        d['JcS'] += w * jc * sh


def _slope(num, den):
    return num / den if den > 1e-9 else 0.0


def numbers(st: Stats, info: dict, centers: dict, seat_centers: list, base_seat: list) -> dict:
    """Everything a choice needs, from the decayed sums: pars, tier slopes, each card's win rate at its center, its
    closeness effects, and the seats'."""
    g = st.g
    par = {'business': g['PB_S'] / g['PB_W'] if g['PB_W'] else 0.25,
           'starting': g['PS_S'] / g['PS_W'] if g['PS_W'] else 0.25}
    slopes = {}
    for tier in sorted({v[1] for v in info.values()}):
        np_ = dp_ = nc_ = dc_ = 0.0
        for c, v in info.items():
            d = st.c[c]
            if v[1] != tier or d['W'] <= 0:
                continue
            m = d['S'] / d['W']
            np_ += d['JpS'] - m * d['Jp']
            dp_ += d['Jp2'] - d['Jp'] ** 2 / d['W']
            nc_ += d['JcS'] - m * d['Jc']
            dc_ += d['Jc2'] - d['Jc'] ** 2 / d['W']
        slopes[tier] = {'pts': _slope(np_, dp_), 'cost': _slope(nc_, dc_)}
    nl_ = dl_ = 0.0                                     # Recall ★ (rpts): one slope over every card that has it
    for c, v in info.items():
        d = st.c[c]
        if v[4] != 'rpts' or d['W'] <= 0:
            continue
        m = d['S'] / d['W']
        nl_ += d['JlS'] - m * d['Jl']
        dl_ += d['Jl2'] - d['Jl'] ** 2 / d['W']
    slopes['rpts'] = {'pts': _slope(nl_, dl_), 'cost': 0.0}
    W, Y = g['W'], g['Y']
    ybar = Y / W if W else 0.0
    var_y = max(g['YY'] / W - ybar ** 2, 1e-9) if W else 0.0
    n_eff_g = W * W / g['W2w'] if g['W2w'] else 0.0
    style = _style(g)
    cards = {}
    for c, (kind, tier, cost, pts, lv, lo) in info.items():
        d = st.c[c]
        cc, cp, cl = centers[c]
        if kind == 'space':                             # no buyers: closeness and strategy effects only
            row = {'n': n_eff_g, 'rate': 1.0, 'space': True}
            levers = (('lever', 'Xl', 'Xl2', 'XlY'),)
        elif d['W'] <= 0:
            cards[c] = {'n': 0.0}
            continue
        else:
            b, k = slopes[tier]['pts'], slopes[tier]['cost']
            kr = slopes['rpts']['pts'] if lv == 'rpts' else 0.0
            a = (d['S'] - b * (d['P'] - cp * d['W']) - k * (d['C'] - cc * d['W']) - kr * (d['L'] - cl * d['W'])) / d['W']
            n_eff = d['W'] ** 2 / d['W2w'] if d['W2w'] else 0.0
            var = max(d['SS'] / d['W'] - (d['S'] / d['W']) ** 2, 1e-6)
            row = {'wr': a, 'se': math.sqrt(var / max(n_eff, 1.0)), 'n': n_eff, 'rate': d['B'] / W if W else 0.0}
            levers = (('pts', 'Xp', 'Xp2', 'XpY'), ('cost', 'Xc', 'Xc2', 'XcY'))
            if lv:
                levers += (('lever', 'Xl', 'Xl2', 'XlY'),)
        for lever, X, X2, XY in levers:
            den = d[X2] - d[X] ** 2 / W if W else 0.0
            e = _slope(d[XY] - ybar * d[X], den)
            se = math.sqrt(var_y / den) * math.sqrt(W / n_eff_g) if den > 1e-9 and n_eff_g else float('inf')
            t = e / se if se and se != float('inf') else 0.0
            shrunk = e * max(0.0, 1 - 1 / (t * t)) if t else 0.0
            row[f'close_{lever}'] = e
            row[f'close_{lever}_se'] = se
            row[f'gain_{lever}'] = shrunk * row['rate']        # last/winner per step, over all games
            if style and den > 1e-9:                           # strategy balance: the same slope on G's influence
                co = style['coef']
                xz = sum(co[i] * d[f'{X}V{i}'] for i in range(4))
                e2 = (xz - style['zbar'] * d[X]) / den
                se2 = math.sqrt(style['var_z'] / den) * math.sqrt(W / n_eff_g) if n_eff_g else float('inf')
                t2 = e2 / se2 if se2 and se2 != float('inf') else 0.0
                row[f'style_{lever}'] = e2
                row[f'style_{lever}_se'] = se2
                row[f'sgain_{lever}'] = (e2 * max(0.0, 1 - 1 / (t2 * t2)) if t2 else 0.0) * row['rate']
            else:
                row[f'style_{lever}'] = row[f'sgain_{lever}'] = 0.0
                row[f'style_{lever}_se'] = float('inf')
        cards[c] = row
    seats = []
    num = den = 0.0
    for s, d in enumerate(st.s):
        if d['W'] > 0:
            m = d['S'] / d['W']
            num += d['JS'] - m * d['J']
            den += d['J2'] - d['J'] ** 2 / d['W']
    sl = _slope(num, den)
    for s, d in enumerate(st.s):
        if d['W'] <= 0:
            seats.append({'wr': None})
            continue
        mc = base_seat[s] + seat_centers[s]
        wr = (d['S'] - sl * (d['M'] - mc * d['W'])) / d['W']
        n_eff = d['W'] ** 2 / d['W2w'] if d['W2w'] else 1.0
        var = max(d['SS'] / d['W'] - (d['S'] / d['W']) ** 2, 1e-6)
        seats.append({'wr': wr, 'se': math.sqrt(var / max(n_eff, 1.0))})
    return {'par': par, 'slopes': slopes, 'cards': cards, 'seat_slope': sl, 'seats': seats,
            'closeness': ybar, 'games_eff': n_eff_g,
            'style': None if not style else {k: style[k] for k in ('gap', 'gap_se', 'wr_heavy', 'wr_rest', 'heavy')}}


def _style(g) -> dict | None:
    """Strategy balance from the decayed sums: G = win rate of heavy (non-franchise share >= cut) players - the
    rest's, its SE, and the linearization z = coef . (a, h, b, l) of a game's contribution to G (delta method)."""
    W = g['VW']
    if W <= 0 or g['V1'] <= 0 or g['V3'] <= 0:
        return None
    m = [g[f'V{i}'] / W for i in range(4)]
    wh, wl = g['V0'] / g['V1'], g['V2'] / g['V3']
    co = (1 / m[1], -wh / m[1], -1 / m[3], wl / m[3])
    cov = [[g[f'V{min(i, j)}{max(i, j)}'] / W - m[i] * m[j] for j in range(4)] for i in range(4)]
    var_z = max(sum(co[i] * co[j] * cov[i][j] for i in range(4) for j in range(4)), 1e-9)
    n_eff = W * W / g['W2w'] if g['W2w'] else W
    return {'gap': wh - wl, 'gap_se': math.sqrt(var_z / max(n_eff, 1.0)), 'wr_heavy': wh, 'wr_rest': wl,
            'heavy': m[1] / (m[1] + m[3]), 'coef': co, 'zbar': sum(co[i] * m[i] for i in range(4)), 'var_z': var_z}


def _rms(xs):
    xs = [x for x in xs if x is not None]
    return math.sqrt(sum(x * x for x in xs) / len(xs)) if xs else 0.0


def choose(nums: dict, info: dict, centers: dict, seat_centers: list, cool: dict, cfg: dict):
    """New centers, seat centers and the moves made: {card: [cost step, ★ step, lever step, J stay, J new]}. A public
    space has no balance term: its lever moves only for closeness and strategy balance."""
    LV = ('pts', 'cost', 'lever')
    judged = [c for c in info if nums['cards'][c].get('n', 0) >= cfg['min_n']]
    gt = cfg['gain_t']

    def eff(row, what, lv):
        """A closeness ('close') or strategy ('style') effect per step over all games, kept only past gain_t SEs:
        x (1 - (gain_t / t)^2), floored at 0 (gain_t = 1 is the numbers' own gain_/sgain_)."""
        e, se = row.get(f'{what}_{lv}', 0.0), row.get(f'{what}_{lv}_se', float('inf'))
        t = e / se if se and se != float('inf') else 0.0
        return e * max(0.0, 1 - (gt / t) ** 2) * row.get('rate', 0.0) if t else 0.0
    ge = {c: {lv: eff(nums['cards'][c], 'close', lv) for lv in LV} for c in judged}
    se_ = {c: {lv: eff(nums['cards'][c], 'style', lv) for lv in LV} for c in judged}
    devs = [100 * (nums['cards'][c]['wr'] - nums['par'][info[c][0]]) for c in judged if info[c][0] != 'space']
    spread = max(_rms(devs), 1.0)
    gains = [100 * ge[c][lv] for c in judged for lv in LV if ge[c][lv]]
    gspread = _rms(gains)
    sty = nums.get('style')
    sgains = [100 * se_[c][lv] for c in judged for lv in LV if se_[c][lv]]
    sspread = _rms(sgains) if sty and cfg['style'] else 0.0
    new, moves = dict(centers), {}
    for c in judged:
        if cool.get(c, 0) > 0:
            continue
        kind, tier, cost, pts, lv, lo = info[c]
        row = nums['cards'][c]
        space = kind == 'space'
        sl = {'pts': 0.0, 'cost': 0.0} if space else nums['slopes'][tier]
        kr = nums['slopes']['rpts']['pts'] if lv == 'rpts' else 0.0
        par = 0.0 if space else nums['par'][kind]
        cc, cp, cl = centers[c]
        cands = [(0, 0, 0)]
        if not space and sl['pts'] > 0:
            cands += [(0, s, 0) for s in (-1, 1) if abs(cp + s) <= cfg['lim_pts'] and pts + cp + s >= 0]
        if kind == 'business' and sl['cost'] < 0:
            cands += [(s, 0, 0) for s in (-1, 1) if abs(cc + s) <= cfg['lim_cost'] and cost + cc + s >= 1]
        if lv and cfg['levers'] and (space or kr > 0):
            cands += [(0, 0, s) for s in (-1, 1) if abs(cl + s) <= cfg['lim_lever'] and cl + s >= lo]

        def dev(m):
            if space:
                return 0.0
            return abs(100 * (row['wr'] + sl['pts'] * m[1] + sl['cost'] * m[0] + kr * m[2] - par))

        se = 0.0 if space else 100 * cfg['noise'] * row.get('se', 0.0)

        def score(m):
            gain = 100 * sum(ge[c][x] * k for x, k in zip(('cost', 'pts', 'lever'), m))
            j = max(dev(m) - se, 0.0) / spread - (cfg['close'] * gain / gspread if gspread else 0.0)
            if sspread:                                  # strategy balance: how far this step brings |G| down
                G = 100 * sty['gap']
                ef = 100 * sum(se_[c][x] * k for x, k in zip(('cost', 'pts', 'lever'), m))
                j -= cfg['style'] * (abs(G) - abs(G + ef)) / sspread
            return j
        stay = score((0, 0, 0))
        limit = max(cfg['band'], dev((0, 0, 0)))
        ok = [m for m in cands[1:] if space or (dev(m) <= limit and (dev(m) < dev((0, 0, 0)) or dev(m) <= cfg['band']))]
        if not ok:
            continue
        best = min(ok, key=lambda m: (score(m), m))
        if score(best) < stay - cfg['margin']:
            new[c] = (cc + best[0], cp + best[1], cl + best[2])
            moves[c] = [best[0], best[1], best[2], round(stay, 3), round(score(best), 3)]
    seats_new, seat_moves = list(seat_centers), {}
    sl = nums['seat_slope']
    if cfg['seats'] and sl > 0:
        for s in range(1, len(seat_centers)):
            x = nums['seats'][s]
            if x.get('wr') is None:
                continue
            d0 = abs(100 * (x['wr'] - 0.25))
            if d0 <= cfg['seat_band']:
                continue
            step = -1 if x['wr'] > 0.25 else 1
            if abs(seat_centers[s] + step) > cfg['lim_seat']:
                continue
            d1 = abs(100 * (x['wr'] + sl * step - 0.25))
            if d1 < d0 - 25 * x['se']:
                seats_new[s] = seat_centers[s] + step
                seat_moves[s + 1] = step
    return new, seats_new, moves, seat_moves


def schedule(games: dict, info: dict, first_seed: int, total: int, cfg: dict, base_seat: list):
    """[(start, end, centers, seat centers, moves, seat moves, numbers or None)] per batch, replayed from the games
    played so far (one pass, in seed order, so a resumed run makes the same choices). Stops at the first batch whose
    earlier games aren't all done."""
    centers = {c: (0, 0, 0) for c in info}
    seat_c = [0] * len(base_seat)
    st = Stats(info, len(base_seat), cfg.get('style_cut', 0.4))
    cool = {}
    out = []
    B, half = int(cfg['batch']), cfg['half']
    start = first_seed
    end_all = first_seed + total
    nums = None
    while start < end_all:
        end = min(start + B, end_all)
        moves, smoves = {}, {}
        if start > first_seed:
            prev_a, prev_b = out[-1][0], out[-1][1]
            if any(s not in games for s in range(prev_a, prev_b)):
                break
            st.decay(0.5 ** ((prev_b - prev_a) / half))
            for s in range(prev_a, prev_b):
                st.add(games[s], 0.5 ** ((prev_b - 1 - s) / half), info)
            nums = numbers(st, info, centers, seat_c, base_seat)
            cool = {c: k - 1 for c, k in cool.items() if k > 1}
            centers, seat_c, moves, smoves = choose(nums, info, centers, seat_c, cool, cfg)
            for c in moves:
                cool[c] = int(cfg['cooldown']) + 1
        out.append((start, end, dict(centers), list(seat_c), moves, smoves, nums))
        start = end
    return out


def write_log(out_dir: str, sched, info: dict, cfg: dict):
    rows = [{'from_seed': a, 'to_seed': b - 1, 'moves': mv, 'seat_moves': sm,
             'centers': {c: list(v) for c, v in cen.items() if tuple(v) != (0, 0, 0)}, 'seat_centers': sc}
            for a, b, cen, sc, mv, sm, _ in sched]
    latest = next((x for x in reversed(sched) if x[6]), None)
    with open(os.path.join(out_dir, 'tune.json'), 'w') as fh:
        json.dump({'settings': cfg, 'cards': {c: list(v) for c, v in info.items()}, 'batches': rows,
                   'latest': None if latest is None else {'from_seed': latest[0], 'numbers': latest[6],
                                                          'centers': {c: list(v) for c, v in latest[2].items()},
                                                          'seat_centers': latest[3]}}, fh, indent=1)


def adjust_of(centers: dict, info: dict | None = None) -> dict:
    """{name: [cost +, ★ +, lever steps]} for the cards off their printed version; with info, in the engines' adjust
    form (engine_adjust: [cost +, ★ +, rpts, in$, ptsW, sellW])."""
    off = {c: list(v) + [0] * (3 - len(v)) for c, v in centers.items() if tuple(v) not in ((0, 0), (0, 0, 0))}
    return engine_adjust(off, info) if info else off
