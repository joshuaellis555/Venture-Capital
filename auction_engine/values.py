"""Effect-based card values (v6 step 3): what one use of a card is worth, worked out from what the card does,
so a card the bot has never seen (any sheet tuning) gets a sensible value. Replaces the hand table
cards.SURPLUS (values by card name) and the hand event values when the search bot runs with flag 'h'.

Prices are in ★ at the margin, and every number here is a parameter the v6 runs can tune:

    PRICE        what a unit of each resource is worth (Red, Green, White, money, track, ★)
    BUDGET       how much a card can be fed in one use (★ of inputs); a conversion runs about
                 BUDGET / (cost of one run) times, never more than its cap
    KEYWORD      the flow-changing abilities (return a token, reveal, consult, move, the free bid, ...)
    PASSIVE      Static abilities, per round of ownership expressed as uses
    COUNT        the expected count behind "per X" abilities

A conversion only counts the surplus it creates (a player converts when it pays). Conversions into ★ (the
Galleries) are left out: the estimate's engine route (flag 'r') values them in detail, so counting them here
too would count them twice.
"""
from __future__ import annotations

# Prices follow the game's exchange rates: Red costs $2 (Smallholding), Green $2-3 (Smelter, sales at $3),
# White about $10 (Assayer's Yard, Smelting Trust) and sells for $16 or ★7-9 at a Gallery.
PRICE = {'R': 0.4, 'G': 0.6, 'W': 2.5, '$': 0.2, 'up': 0.25, 'pts': 1.0}   # $: buying and selling goods
                                                                             # both roughly break even
BUDGET = 2.0          # ★ of inputs fed per use (v5.4 runs: Gristmill 3.2 runs, Kiln 1.3, Curio Shop 4.7)
SCALE = 1.0           # set by calibrate(): the default cards average the same as the old hand table
KEYWORD = {'return_tok': 0.4, 'scout': 0.2, 'consult': 0.8, 'move': 0.8, 'free_bid': 0.4,
           'keep_track': 0.1,       # per track space kept
           'sell_all': 0.3, 'pts_all': 0.3, 'franchise_any': 0.5, 'court_buy': 0.5,
           'launch': 0.3, 'place_act': 1.2}
PASSIVE = {'win_ties': 0.5, 'blind2': 0.0, 'refill2': 0.4, 'refill2_claim': 0.6, 'claim_refill': 0.25, 'pts_bonus': 0.8,
           'pts_bonus_turn': 0.6, 'pts_after_red': 1.2, 'pts_after2_red': 0.9,
           'pts_after2': 0.6, 'fran_up': 0.5,      # fran_up:N scales with N
           'keep_track': 0.15,                     # Static keep_track:N, per track space kept (Recall: 0.1)
           'track_stop': 0.05}                     # Static track_stop:N (Dec 27), per space of the stop's height
COUNT = {'own_type_other': 1.0, 'own_type': 1.5, 'own_cards': 5.0, 'money_div': 2.0, 'own_fran_type': 2.0}


def price(d: dict) -> float:
    return sum(PRICE.get(k, 0.0) * v for k, v in d.items())


def _conversions(effs, count):
    """[(surplus per run, cost per run, cap)] for the conversions in a list of effects."""
    out = []
    for e in effs:
        if e[0] == 'conv':
            inp, got, cap = e[1], e[2], e[3]
        elif e[0] == 'conv_per':
            n = count(e[3], e[4])
            inp, got, cap = e[1], {k: v * n for k, v in e[2].items()}, e[5]
        else:
            continue
        if got.get('pts'):
            continue                       # points conversions: the estimate's engine route values them
        cost = price(inp)
        out.append((price(got) - cost, cost, cap))
    return out


def ability_value(effs, count=None) -> float:
    """★ one use of an Action or Recall ability creates."""
    count = count or (lambda counter, arg: COUNT.get(counter, 1.0))
    v = 0.0
    for e in effs:
        k = e[0]
        if k == 'gain':
            v += price(e[1])
        elif k == 'gain_per':
            n = count(e[3], e[4])
            if e[5]:
                n = min(n, e[5])
            v += PRICE.get(e[1], 0.0) * e[2] * n
        elif k == 'keep_track':
            v += KEYWORD['keep_track'] * e[1]
        elif k == 'fee':                   # Dec 28: a space's entry fee
            v -= price(e[1])
        elif k == 'sell_all':
            v += KEYWORD['sell_all']
        elif k == 'choose':                # Messenger C: the best of the pieces
            v += max(ability_value(sub, count) for sub in e[1])
        elif k == 'conv_ret':              # Middleman C: n returns for the price, if worth doing
            v += max(0.0, KEYWORD['return_tok'] * e[2] - price(e[1]))
        elif k in KEYWORD:
            v += KEYWORD[k]
    # conversions share the feed: the best surplus per ★ of input first, each up to its cap
    budget = BUDGET
    for surplus, cost, cap in sorted(_conversions(effs, count), key=lambda c: -(c[0] / c[1] if c[1] else 0)):
        if surplus <= 0 or budget <= 0:
            continue
        runs = budget / cost if cost > 0 else 1.0
        if cap:
            runs = min(runs, cap)
        v += surplus * runs
        budget -= runs * cost
    return v


def passive_value(passive) -> float:
    v = 0.0
    for x in passive:
        name, _, n = x.partition(':')
        v += PASSIVE.get(name, 0.0) * (int(n) if n else 1)
    return v


_CACHE = {}


_PER = ('gain_per', 'conv_per')


def card_value(d, count=None) -> float:
    """★ per use of an owned card: its Action and Recall abilities plus its Static ones. `count(counter, arg)`
    gives the player's real counts for "per X" abilities (default: typical counts). Cached when no count is
    involved."""
    if count is not None and any(e[0] in _PER for e in d.action + d.recall):
        return SCALE * (ability_value(d.action, count) + ability_value(d.recall, count) + passive_value(d.passive))
    hit = _CACHE.get(id(d))
    if hit is None or hit[0] is not d:
        v = SCALE * (ability_value(d.action) + ability_value(d.recall) + passive_value(d.passive))
        hit = _CACHE[id(d)] = (d, v)
    return hit[1]


def calibrate(cards, target_mean: float = 1.5) -> float:
    """Set SCALE so these cards average target_mean (the old hand table's mean over the v5 cards), so the
    estimate's weights, tuned on that scale, still fit. Returns the scale."""
    global SCALE
    SCALE = 1.0
    _CACHE.clear()
    raw = [card_value(d) for d in cards]
    SCALE = target_mean / (sum(raw) / len(raw))
    _CACHE.clear()
    return SCALE


def event_value(effect) -> float:
    """An unflipped event, in Red-equivalents (the unit of the estimate's goods budget)."""
    re = lambda dd: price(dd) / PRICE['R']
    if effect[0] == 'gain_all':
        return re(effect[1])
    if effect[0] == 'may':
        return max(0.0, re(effect[2]) - re(effect[1]))
    return 0.0


# ---------------------------------------------------------------- what the bots use

SCALE = 1.947         # calibrate() over the v5 final cards: they average 1.5, the hand table's mean
_DEFAULTS = None


def _defaults() -> dict:
    """Tuning A of every concept in the Card Options sheet, by name."""
    global _DEFAULTS
    if _DEFAULTS is None:
        from .cardtext import parse_all
        _DEFAULTS = {c: d for (c, t), d in parse_all().items() if t == 'A' and not isinstance(d, tuple)}
    return _DEFAULTS


_HELD = {}


def held_value(d, count=None) -> float:
    """★ per use of an owned card, as the bots value it. Anchored on the hand table (cards.SURPLUS, tuned over
    the v5 runs): a card keeps its hand value, and a sheet tuning adds the computed difference from its
    tuning A, so every tuning moves the value the right way. A concept with no hand value gets its computed
    value. On the default cards this is exactly the hand table. (The v6 regression can replace the anchors.)"""
    if count is not None and d.source == 'sheet' and any(e[0] in _PER for e in d.action + d.recall):
        from .cards import SURPLUS                 # "per X" with this player's real counts (not cached)
        base = SURPLUS.get(d.name)
        default = _defaults().get(d.name)
        if base is None or default is None:
            return card_value(d, count)
        delta = card_value(d, count) - card_value(default, count)
        return base if abs(delta) < 1e-9 else max(0.0, base + delta)
    hit = _HELD.get(id(d))
    if hit is None or hit[0] is not d:
        from .cards import SURPLUS
        base = SURPLUS.get(d.name)
        if base is None:
            v = card_value(d)
        elif d.source != 'sheet':
            v = base                               # built-in cards: the hand table, as in every run before v6
        else:
            default = _defaults().get(d.name)
            delta = 0.0 if default is None else card_value(d) - card_value(default)
            v = base if abs(delta) < 1e-9 else max(0.0, base + delta)   # a use is never worth less than skipping it
        hit = _HELD[id(d)] = (d, v)
    return hit[1]


def event_value_re(effect) -> float:
    """An unflipped event in Red-equivalents: the v5 events keep their hand values, others are computed."""
    from .mcts import _EVENT_BY_EFFECT
    v = _EVENT_BY_EFFECT.get(repr(effect))
    return v if v is not None else event_value(effect)
