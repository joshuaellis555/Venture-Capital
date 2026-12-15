"""Card data for the from-scratch card set (Cards_from_scratch.xlsx).

Resource keys used everywhere in the engine:
    '$'   money          'R' / 'G' / 'W'   Red / Green / White goods
    'up'  bid track      'pts'             points (★) gained during play

Effect vocabulary (tuples, resolved top to bottom, each one skippable):
    ('gain', {res: n})                      gain resources (auto-applied; never worth skipping)
    ('conv', {in}, {out}, limit)            conversion; limit None = repeatable (→), 1 = (1x)
    ('red',  {lose}, {gain})                reduction: lose UP TO the amounts, gain regardless
    ('gain_per', res, n, counter, arg, cap) gain n per counted thing (see engine._count)
    ('scout',)                              reveal the top card of a deck into the market
    ('move',)                               move one of your market tokens to another market card, take its action
    ('return_tok',)                         return one of your tokens from any card to your supply
    ('consult',)                            take the Action of an owned card that already has your token
    ('keep_track', n)                       (Recall only) keep up to n track instead of dropping to 0
End-of-game effects:
    ('end_per', res, per, pts)              pts for every `per` of res you hold
    ('end_types', pts)                      pts per distinct type among your franchised cards
    ('end_largest', pts)                    pts per card in your largest franchised type (v5.1)
Other effects (v5.1):
    ('franchise_any', {tier: $})            franchise any number of extra cards, paying their costs plus $ by tier
Passives (strings): 'win_ties', 'blind2' (blind draws, and v5.1 refills: draw 2, keep 1),
    'pts_bonus' (Showroom), 'fran_up' (Head Office)
"""
from __future__ import annotations
from dataclasses import dataclass, field


def res(**kw) -> dict:
    """res(m=2, R=1, up=1, pts=3) -> {'$': 2, 'R': 1, 'up': 1, 'pts': 3}"""
    return {('$' if k == 'm' else k): v for k, v in kw.items()}


def gain(**kw):
    return ('gain', res(**kw))


def conv(inp: dict, out: dict, limit: int | None = None):
    return ('conv', inp, out, limit)


def red(lose: dict, get: dict):
    return ('red', lose, get)


@dataclass(frozen=True)
class CardDef:
    name: str
    tier: int
    type: str
    cost: int
    points: int
    fr: dict                       # franchise cost in goods, e.g. {'R': 1, 'G': 1}
    action: tuple = ()
    recall: tuple = ()
    passive: frozenset = field(default_factory=frozenset)
    end: tuple = ()
    copies: int = 1                # tier 0 copies at 4 players
    source: str = 'builtin'        # 'sheet' for cards read from the Card Options sheet (v6)

    @property
    def franchisable(self) -> bool:
        """Business cards (tiers 1-3) and drafted starting cards (tier -2)."""
        return self.tier > 0 or self.tier == -2


C = CardDef
P = frozenset

CARD_DEFS: tuple[CardDef, ...] = (
    # ---- Tier 0: untyped, not franchisable -------------------------------------------
    C("Broker's Desk", 0, '—', 3, 0, {}, (conv(res(m=2), res(up=1)),), copies=2),
    C('Back Room Deal', 0, '—', 4, 0, {}, (conv(res(m=3), res(up=2), 1),), copies=2),
    C('Smallholding', 0, '—', 3, 0, {}, (gain(R=1),)),
    C('Grain Cart', 0, '—', 3, 0, {}, (conv(res(R=2), res(G=1)),)),
    # ---- Farm: makes Red --------------------------------------------------------------
    C('Orchard', 1, 'Farm', 2, 1, res(R=2), (gain(R=2),)),
    C('Truck Garden', 1, 'Farm', 2, 1, res(R=2), (gain(R=1, m=1),)),
    C('Grange', 1, 'Farm', 3, 2, res(R=1, G=1), (gain(R=1),), (gain(R=1),)),
    C('Estate Farm', 2, 'Farm', 6, 3, res(G=3), (gain(R=3, m=1),)),
    C('Farm Co-op', 2, 'Farm', 5, 3, res(R=2, G=2),
      (gain(R=2), ('gain_per', 'R', 1, 'own_type_other', 'Farm', None))),
    C('Agri Combine', 3, 'Farm', 9, 5, res(R=4, W=1), (gain(R=3),), end=(('end_per', 'R', 2, 1),)),
    # ---- Mill: Red -> Green -------------------------------------------------------------
    C('Gristmill', 1, 'Mill', 3, 1, res(R=2), (conv(res(R=1), res(G=1)),)),
    C('Cannery', 1, 'Mill', 3, 1, res(R=2), (gain(G=1),)),
    C('Bakery', 1, 'Mill', 3, 2, res(R=1, G=1), (gain(m=1), conv(res(R=2), res(R=1, G=1)))),
    C('Textile Mill', 2, 'Mill', 6, 3, res(R=2, G=2), (conv(res(R=1, m=1), res(G=2)),)),
    C('Brewery', 2, 'Mill', 7, 3, res(R=2, G=2), (gain(G=2),), (conv(res(R=1), res(G=1)),)),
    C('Mill Trust', 3, 'Mill', 9, 5, res(R=2, G=1, W=1), (conv(res(R=2), res(G=3)),)),
    # ---- Refinery: -> White, eats money ------------------------------------------------
    C('Assay Office', 1, 'Refinery', 2, 1, res(R=1, G=1), (conv(res(G=2, m=6), res(W=1)),)),
    C('Smelter', 1, 'Refinery', 3, 2, res(R=1, G=1), (gain(up=1), conv(res(m=2), res(G=1)))),
    C('Kiln', 1, 'Refinery', 4, 2, res(R=1, G=1), (), (conv(res(G=2, m=6), res(W=1)),)),
    C('Refinery', 2, 'Refinery', 7, 3, res(R=2, G=2), (conv(res(G=2, m=4), res(W=1)),)),
    C('Glassworks', 2, 'Refinery', 6, 3, res(G=3), (red(res(m=8), res(W=1)),)),
    C('Smelting Trust', 3, 'Refinery', 10, 5, res(G=2, W=1), (conv(res(G=2, m=2), res(W=1)),)),
    # ---- Bank: money and interest ------------------------------------------------------
    C('Savings & Loan', 1, 'Bank', 2, 1, res(R=2), (gain(m=2),)),
    C('Teller Window', 1, 'Bank', 3, 1, res(R=1, G=1), (gain(m=1, up=1),)),
    C('Interest Office', 1, 'Bank', 3, 2, res(R=1, G=1), (),
      (('gain_per', '$', 1, 'money_div', 5, 4),)),
    C('Trust Company', 2, 'Bank', 6, 3, res(R=2, G=2), (gain(m=2), conv(res(m=3), res(up=2)))),
    C('Investment House', 2, 'Bank', 6, 3, res(G=3), (),
      (('gain_per', '$', 1, 'own_cards', None, None),)),
    C('Central Bank', 3, 'Bank', 9, 5, res(G=2, W=1), (gain(m=4),), end=(('end_per', '$', 4, 1),)),
    # ---- Brokerage: track and auction tricks -------------------------------------------
    C('Runner', 1, 'Brokerage', 2, 1, res(R=2), (gain(up=1, R=1),)),
    C('Ticker Office', 1, 'Brokerage', 3, 1, res(G=1), (), (gain(up=2),)),
    C('Messenger', 1, 'Brokerage', 3, 2, res(R=1, G=1), (red(res(m=2), res(up=2)),)),
    C('Floor Exchange', 2, 'Brokerage', 7, 3, res(R=2, G=2), (gain(up=2),), passive=P({'win_ties'})),
    C('Clearing House', 2, 'Brokerage', 6, 3, res(G=3), (('move',),)),
    C('Stock Exchange', 3, 'Brokerage', 10, 6, res(R=2, G=2, W=1),
      (conv(res(m=2), res(up=2)),), (('keep_track', 3),)),
    # ---- Shop: sells goods for money ---------------------------------------------------
    C('General Store', 1, 'Shop', 2, 1, res(R=2), (conv(res(R=1), res(m=2)),)),
    C('Pawnbroker', 1, 'Shop', 4, 2, res(R=1, G=1), (conv(res(G=1), res(m=3)),)),
    C('Market Stall', 1, 'Shop', 3, 1, res(R=1, G=1), (),
      (conv(res(R=1), res(m=2)), conv(res(G=1), res(m=3)))),
    C('Department Store', 2, 'Shop', 6, 3, res(R=2, G=2),
      (conv(res(G=1), res(m=3)), conv(res(W=1), res(m=16)))),
    C('Catalog House', 2, 'Shop', 5, 3, res(R=1, G=3), (gain(m=3),),
      (('gain_per', '$', 1, 'own_type', 'Shop', None),)),
    C('Trading Company', 3, 'Shop', 8, 6, res(R=2, G=2, W=1), (conv(res(R=1, G=1), res(m=6)),)),
    # ---- Gallery: scores goods at Recall -----------------------------------------------
    C('Sketch Studio', 1, 'Gallery', 3, 1, res(G=1), (), (conv(res(R=2), res(pts=2)),)),
    C('Curio Shop', 1, 'Gallery', 3, 1, res(R=2), (), (conv(res(G=2), res(pts=3)),)),
    C('Exhibit Hall', 1, 'Gallery', 3, 2, res(R=1, G=1), (gain(R=1),),
      (conv(res(R=1, G=1), res(pts=2)),)),
    C('Gallery', 2, 'Gallery', 6, 3, res(G=3), (), (conv(res(W=1), res(pts=8)),)),
    C('Salon', 2, 'Gallery', 7, 4, res(G=4), (),
      (conv(res(G=2), res(pts=3)), conv(res(W=1), res(pts=7)))),
    C('Museum', 3, 'Gallery', 10, 5, res(G=2, W=1), (),
      (conv(res(W=1), res(pts=9)), conv(res(G=2), res(pts=3)))),
    # ---- Agency: market, draws, flexibility --------------------------------------------
    C('Scout', 1, 'Agency', 2, 1, res(R=2), (gain(m=1), ('scout',))),
    C('Fixer', 1, 'Agency', 2, 1, res(R=1, G=1), (conv(res(G=1), res(R=3)),)),
    C('Middleman', 1, 'Agency', 3, 2, res(R=1, G=1), (('return_tok',), gain(m=1))),
    C('Talent Agency', 2, 'Agency', 5, 3, res(R=2, G=2), passive=P({'blind2'})),
    C('Consultancy', 2, 'Agency', 7, 3, res(R=1, G=3), (('consult',),)),
    C('Holding Company', 3, 'Agency', 9, 5, res(R=1, G=1, W=1), (gain(m=2),),
      end=(('end_types', 2),)),
)

# Extra-goods card mixes (config.goods_mix): an extra +1 good appended to a card's Action.
# 'r8g6' = +1 Red on one tier 1 card per type, +1 Green on one tier 2 card in six types.
GOODS_MIXES = {
    'none': {},
    'r8g6': {
        'Orchard': {'R': 1}, 'Gristmill': {'R': 1}, 'Assay Office': {'R': 1}, 'Savings & Loan': {'R': 1},
        'Runner': {'R': 1}, 'General Store': {'R': 1}, 'Sketch Studio': {'R': 1}, 'Scout': {'R': 1},
        'Estate Farm': {'G': 1}, 'Textile Mill': {'G': 1}, 'Refinery': {'G': 1}, 'Trust Company': {'G': 1},
        'Gallery': {'G': 1}, 'Talent Agency': {'G': 1},
    },
}

# Starting buildings (config.starting_buildings): every player begins owning one of each.
# Tier -1 = untyped, never in the market or decks, not franchisable.
STARTING_BUILDINGS = (
    CardDef('Counting House', -1, '—', 0, 0, {}, (gain(m=2),)),
    CardDef('Garden Plot', -1, '—', 0, 0, {}, (gain(R=1),)),
)

# Drafted starting cards (config.starter_draft). Tier -2 = owned from setup, never in the market.
# Typed ones count toward their type's set when franchised; untyped ones score their points flat.
# First draft from the design discussion (Nov 7, 2026); numbers are placeholders.
STARTER_CARDS = (
    CardDef('Homestead', -2, 'Farm', 0, 1, res(R=1, G=1), (gain(R=1),), (gain(R=1),)),
    CardDef('Hand Mill', -2, 'Mill', 0, 1, res(R=1, G=1), (conv(res(R=1), res(G=1)),), (gain(R=1),)),
    CardDef('Crucible', -2, 'Refinery', 0, 1, res(R=1, G=1), (conv(res(m=2), res(G=1)),),
            (conv(res(G=3, m=2), res(W=1)),)),
    CardDef('Strongbox', -2, 'Bank', 0, 1, res(R=1, G=1), (gain(m=2),),
            (('gain_per', '$', 1, 'money_div', 4, 3),)),
    CardDef('Ticker Stand', -2, 'Brokerage', 0, 1, res(R=1, G=1), (gain(up=1),), (gain(up=2),)),
    CardDef('Corner Shop', -2, 'Shop', 0, 1, res(R=1, G=1), (conv(res(R=1), res(m=2)),), (gain(m=1, R=1),)),
    CardDef('Studio', -2, 'Gallery', 0, 1, res(R=1, G=1), (gain(m=1),), (conv(res(R=2), res(pts=2)),)),
    CardDef('Errand Office', -2, 'Agency', 0, 1, res(R=1, G=1), (('return_tok',), gain(m=1)), (('scout',),)),
    CardDef('Charter', -2, '—', 0, 5, res(R=1, G=1), (gain(m=1, up=1),), (gain(R=1),)),
    CardDef('Guild Hall', -2, '—', 0, 0, res(R=1, G=1), (gain(R=1),), (gain(m=2),), end=(('end_types', 1, 5),)),
)

# v5.1: two new untyped starting cards (12 in all), added when config.starter_set = 'v51'.
STARTER_CARDS_V51 = STARTER_CARDS + (
    CardDef('Showroom', -2, '—', 0, 0, res(R=1, G=1), (gain(G=1),), (gain(R=1),), passive=frozenset({'pts_bonus'})),
    CardDef('Head Office', -2, '—', 0, 0, res(R=1, G=1), passive=frozenset({'fran_up'}), end=(('end_largest', 1),)),
)

# v5.1 card updates (config.card_updates): Studio and Sketch Studio capped at 2 conversions,
# Corner Shop buffed. Keys are card names; values replace the listed fields.
CARD_UPDATES_V51 = {
    'Studio': {'recall': (conv(res(R=2), res(pts=2), 2),)},
    'Sketch Studio': {'recall': (conv(res(R=2), res(pts=2), 2),)},
    'Corner Shop': {'action': (conv(res(R=1), res(m=3)),), 'recall': (gain(m=2, R=1),)},
}

# v5.1 franchise space (config.franchise_space): a public space; franchise any number of extra cards
# for their normal goods cost plus money by tier.
FRANCHISE_SPACE = CardDef('Chamber of Commerce', 0, '—', 0, 0, {}, (('franchise_any', {1: 2, 2: 4, 3: 6}),))

# Public space set 'v54' (config.public_spaces): Grain Cart takes $2 and 1 Red instead of 2 Red, and a new
# space sells goods for money ('Wholesaler' is a placeholder name). ('sell_all', rates): choose one good
# and sell all of it at that rate.
SPACES_V54_CHANGES = {
    'Grain Cart': {'action': (conv(res(m=2, R=1), res(G=1)),)},
}
# v5.4 test (Nov 14): a public space that converts money and goods into points, each chosen kind as many
# times as possible ("(all)"). Rates are the cost of *1. Name is a placeholder.
POINTS_SPACE_RATES = {'base': {'$': 10, 'R': 6, 'G': 3, 'W': 1},
                      'generous': {'$': 8, 'R': 5, 'G': 2, 'W': 1}}


def points_space(rates: str) -> 'CardDef':
    return CardDef('Civic Fund', 0, '—', 0, 0, {}, (('pts_all', POINTS_SPACE_RATES[rates]),))


# v5.4 test (Nov 14): the event deck. One card per round, flipped by the start player before the first
# turn; the game ends when it runs out. Most cards are blank.
EVENTS = {
    'red': ('Harvest', ('gain_all', {'R': 1}), 'Each player gets 1 Red.'),
    'green': ('Good season', ('gain_all', {'G': 1}), 'Each player gets 1 Green.'),
    'money': ('Dividend', ('gain_all', {'$': 3}), 'Each player gains $3.'),
    'buy_red': ('Surplus sale', ('may', {'$': 2}, {'R': 1}), 'Each player may pay $2 for 1 Red.'),
    'buy_green': ('Processing deal', ('may', {'R': 1, '$': 1}, {'G': 1}), 'Each player may pay 1 Red $1 for 1 Green.'),
    'track': ('Market dip', ('track_down', 2), 'Each player moves down 2 on the bid track.'),
    'white': ('Windfall', ('gain_all', {'W': 1}), 'Each player gets 1 White.'),
    'blank': ('Quiet round', ('blank',), 'This meeting could have been an email.'),
}
EVENT_DECKS = {'x2': {'red': 2, 'green': 2, 'money': 2, 'buy_red': 2, 'buy_green': 2, 'track': 2},
               'x2w': {'red': 2, 'green': 2, 'money': 2, 'buy_red': 2, 'buy_green': 2, 'track': 2, 'white': 1}}

WHOLESALER = CardDef('Wholesaler', 0, '—', 0, 0, {}, (('sell_all', {'R': 1, 'G': 2, 'W': 10}),))

# Downward-conversion caps (config.down_caps), design rule decided Nov 14, 2026: tiers run
# money -> Red -> Green -> White -> points, and any conversion that goes down a tier is capped, so no loop
# of repeatable conversions can grow without limit. Keys: card name -> {highest-tier input good: limit}.
# The Wholesaler's sale gets a maximum count instead ('sell_all', rates, max).
DOWN_CAPS = {
    'v54d': {
        'Fixer': {'G': 1},
        'Corner Shop': {'R': 4}, 'General Store': {'R': 4}, 'Pawnbroker': {'G': 4},
        'Market Stall': {'R': 4, 'G': 4}, 'Department Store': {'G': 4, 'W': 1},
        'Trading Company': {'G': 3},
    },
}
WHOLESALER_MAX = {'v54d': 6}
GOOD_TIER = {'$': 0, 'up': 0, 'R': 1, 'G': 2, 'W': 3, 'pts': 4}


def top_input(inp: dict) -> str:
    """The highest-tier good a conversion takes (money and track are tier 0)."""
    return max(inp, key=lambda k: GOOD_TIER[k])


def apply_down_caps(d: 'CardDef', caps: dict) -> 'CardDef':
    """Set the per-use limit on a card's conversions from the cap table (card name -> {input good: n})."""
    if d.name not in caps:
        return d
    c = caps[d.name]
    fix = lambda effs: tuple(('conv', e[1], e[2], c[top_input(e[1])]) if e[0] == 'conv' and top_input(e[1]) in c
                             else e for e in effs)
    return CardDef(**{**d.__dict__, 'action': fix(d.action), 'recall': fix(d.recall)})

# Public White space (config.white_space): a tier 0 action space that makes White at a premium.
WHITE_SPACE = CardDef("Assayer's Yard", 0, '—', 0, 0, {}, (conv(res(m=8, G=1), res(W=1)),))

# v5 card cleanups (config.card_cleanup): reductions replaced by real costs.
CLEANUP_ACTIONS = {
    'Messenger': (conv(res(m=2), res(up=2), 1),),
    'Glassworks': (conv(res(m=7), res(W=1), 1),),
}
ASSAY_CHEAP = (conv(res(G=1, m=7), res(W=1)),)

# Hand-estimated surplus (★) one use of a card's Action/Recall creates; the MCTS position
# estimate credits held cards with remaining uses × this. From Cards_from_scratch.xlsx column O.
SURPLUS = {
    "Broker's Desk": -0.25, 'Back Room Deal': 0, 'Smallholding': 0.5, 'Grain Cart': 0.25, 'Orchard': 1,
    'Truck Garden': 1, 'Grange': 1, 'Estate Farm': 2, 'Farm Co-op': 1.75, 'Agri Combine': 3, 'Gristmill': 1,
    'Cannery': 1, 'Bakery': 1, 'Textile Mill': 2, 'Brewery': 2.5, 'Mill Trust': 4, 'Assay Office': 1,
    'Smelter': 0.75, 'Kiln': 1, 'Refinery': 2.5, 'Glassworks': 2, 'Smelting Trust': 4.5, 'Savings & Loan': 1,
    'Teller Window': 1.25, 'Interest Office': 1, 'Trust Company': 1.5, 'Investment House': 2,
    'Central Bank': 3, 'Runner': 1.25, 'Ticker Office': 1.5, 'Messenger': 0.5, 'Floor Exchange': 2,
    'Clearing House': 1.5, 'Stock Exchange': 3, 'General Store': 1, 'Pawnbroker': 1, 'Market Stall': 1,
    'Department Store': 2, 'Catalog House': 2, 'Trading Company': 3, 'Sketch Studio': 1, 'Curio Shop': 1,
    'Exhibit Hall': 1, 'Gallery': 2, 'Salon': 2, 'Museum': 4, 'Scout': 1, 'Fixer': 1, 'Middleman': 1,
    'Talent Agency': 1.5, 'Consultancy': 2, 'Holding Company': 4,
    'Counting House': 1, 'Garden Plot': 0.5,
    'Homestead': 1, 'Hand Mill': 1, 'Crucible': 1.5, 'Strongbox': 1, 'Ticker Stand': 1.25,
    'Corner Shop': 1, 'Studio': 1.5, 'Errand Office': 1, 'Charter': 1, 'Guild Hall': 1,
    'Showroom': 1.5, 'Head Office': 1.2, "Assayer's Yard": 0.5, 'Chamber of Commerce': 0, 'Wholesaler': 0.25,
}

# A/B variant for the tier 0 one-shot boost (config.back_room_variant = 'reduce')
BACK_ROOM_REDUCE = (red(res(m=3), res(up=2)),)

# Effects that start a nested action; a nested action may not use them again.
META_EFFECTS = frozenset({'move', 'consult'})
