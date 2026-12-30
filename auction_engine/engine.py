"""Headless rules engine.

The whole game is a stack of small decisions. `legal_actions(state)` lists the
options for the decision on top of the stack, and `apply_action(state, a)` resolves
it and advances until the next real decision. Decisions with exactly one option
are applied automatically, so every decision an agent sees has at least two options.

Actions are plain tuples (hashable, cheap to compare), e.g.
    ('place', uid)  ('blind', tier)  ('buy', uid)  ('recall',)
    ('own', uid)  ('skip',)  ('end',)  ('n', k)  ('take',)
    ('pay_tok', uid)  ('keep_tok', uid)  ('track', t)  ('keep', k)
    ('resolve', uid)  ('fran', uid)  ('done',)  ('discard', uid)  ('pick', uid)
    ('deck', tier)  ('move', src, dst)  ('return', uid)  ('consult', uid)

All randomness happens in new_game (deck shuffles). After setup the game is
deterministic, so a State can be cloned and replayed freely (MCTS-friendly).
Deck order is the only hidden information besides the setup hands.
"""
from __future__ import annotations
import copy
import math
import random
from dataclasses import dataclass, field

from .cards import (CARD_DEFS, BACK_ROOM_REDUCE, GOODS_MIXES, META_EFFECTS, STARTING_BUILDINGS, CardDef,
                    STARTER_CARDS, WHITE_SPACE, SPACES_V54_CHANGES, WHOLESALER, CLEANUP_ACTIONS, ASSAY_CHEAP,
                    STARTER_CARDS_V51, CARD_UPDATES_V51, FRANCHISE_SPACE, points_space, EVENTS, EVENT_DECKS,
                    DOWN_CAPS, WHOLESALER_MAX, apply_down_caps)
from .config import GameConfig
from . import blocks
from .cardtext import pts_gains

ATTR = {'$': 'money', 'R': 'R', 'G': 'G', 'W': 'W', 'up': 'track', 'pts': 'pts'}


@dataclass
class Player:
    money: int = 0
    R: int = 0
    G: int = 0
    W: int = 0
    track: int = 0
    supply: int = 0
    pts: int = 0                       # ★ earned during play (Recall abilities)
    max_track: int = 0                 # highest track reached (statistics)
    max_goods: int = 0                 # most goods held at once (statistics)
    max_R: int = 0
    max_G: int = 0
    max_W: int = 0
    made_W: int = 0                    # White made and spent over the game (statistics)
    spent_W: int = 0
    space_pts: int = 0                 # ★ from the points space (config.points_space), scored apart
    max_money: int = 0                 # most money held at the end of any turn (statistics)
    max_end_goods: int = 0             # most goods held at the end of any of your turns (statistics)
    dropped: int = 0                   # goods discarded to the hold limit (config.hold_limit)
    tableau: list = field(default_factory=list)
    franchised: list = field(default_factory=list)

    def get(self, k: str) -> int:
        return getattr(self, ATTR[k])

    def add(self, k: str, v: int) -> None:
        setattr(self, ATTR[k], getattr(self, ATTR[k]) + v)


@dataclass
class State:
    cfg: GameConfig
    cards: tuple                       # uid -> CardDef (shared, never mutated)
    players: list
    market: list
    tokens: dict                       # uid -> [count per player]
    decks: dict                        # tier -> list, top of deck = end of list
    current: int = 0
    round: int = 1
    turns: int = 0
    started: bool = False
    ending: bool = False
    end_reason: str = ''
    done: bool = False
    own_used: bool = False
    bought_now: tuple = ()                       # cards bought this turn (config.no_use_bought)
    recalled: bool = False                       # config.recall_free: the free Recall was used this turn
    fran_done: bool = False                      # config.free_franchise: this turn's franchise is taken
    fran_noted: bool = False                     # config.free_franchise: this turn's franchise options were logged
    stack: list = field(default_factory=list)
    options: list = field(default_factory=list)
    actor: int = 0
    seeded: dict = field(default_factory=dict)
    extra_seed: dict = field(default_factory=dict)   # tier 2 cards seeded at setup, by player
    starter_pairs: list = field(default_factory=list)  # draft offers; None once taken
    pending_tier2: int = 0                            # tier 2 cards to reveal at the end of round 1
    pairs_offered: tuple = ()                         # the starting pairs as dealt (for logs; never changes)
    held_pairs: dict = field(default_factory=dict)    # starter_mode='swap': each player's dealt pair until they decide
    removed: list = field(default_factory=list)       # [owner, uid, tier] of cards out of the game face down
                                                      # (setup discards, removed for player count); owner -1 = nobody
    unused_starters: list = field(default_factory=list)  # starting cards not dealt this game (unknown to everyone)
    bonus: set = field(default_factory=set)           # (turn, uid) pairs that already got Showroom's +1
    event_deck: list = field(default_factory=list)   # config.event_deck: event keys, top = end of list (hidden order)
    event_now: str = ''                               # the event flipped this round
    event_defs: dict = field(default_factory=dict)    # event key -> (title, effect, text); shared, never mutated
    table_peak: tuple = (0, 0, 0, 0)                  # most Red, Green, White, money on the table at a turn's end
    court: int = -1                                   # Antitrust Court's uid (-1: not in the game)
    court_recall: bool = False                        # Antitrust Court C: the token comes back at its owner's Recall
    rng_seed: int = 0                                 # for the shuffles setup decisions need (deterministic)
    pending_refills: int = 0                          # refills owed by the current Buy action (made after all its purchases)
    record: bool = False
    log: list = field(default_factory=list)      # (player, action, forced) when record=True
    events: list = field(default_factory=list)   # buys, franchises, recalls for statistics
    result: dict | None = None

    def clone(self, light: bool = False) -> 'State':
        """Copy for search. light=True drops the log and event history (rollouts don't need them)."""
        s = copy.copy(self)
        s.players = [copy.copy(p) for p in self.players]
        for p, q in zip(s.players, self.players):
            p.tableau, p.franchised = list(q.tableau), list(q.franchised)
        s.market = list(self.market)
        s.tokens = {k: list(v) for k, v in self.tokens.items()}
        s.decks = {k: list(v) for k, v in self.decks.items()}
        s.stack = [{k: (list(v) if isinstance(v, list) else v) for k, v in f.items()} for f in self.stack]
        s.options = list(self.options)
        s.seeded = {k: list(v) for k, v in self.seeded.items()}
        s.extra_seed = {k: list(v) for k, v in self.extra_seed.items()}
        s.starter_pairs = [list(x) if x is not None else None for x in self.starter_pairs]
        s.held_pairs = {k: list(v) for k, v in self.held_pairs.items()}
        s.removed = [list(x) for x in self.removed]
        s.unused_starters = list(self.unused_starters)
        s.event_deck = list(self.event_deck)
        s.bonus = set(self.bonus)
        if light:
            s.log, s.events, s.record = [], [], False
        else:
            s.log, s.events = list(self.log), list(self.events)
        return s


# ======================================================================================
# Public API
# ======================================================================================

SHEET_ORDER: list | None = None   # tests only: put sheet cards in this name order (to match a built-in deal)


def _sheet_cards(cfg: GameConfig):
    """config.card_set='sheet': (defs, starter pool, event defs, event counts) from the Card Options sheet."""
    from .cardtext import card_set, parse_tunings, parse_adjust
    business, starting, spaces, events = card_set(parse_tunings(cfg.card_tunings),
                                                  adjust=parse_adjust(getattr(cfg, 'type_adjust', ''),
                                                                      getattr(cfg, 'card_adjust', '')),
                                                  drop_weights=getattr(cfg, 'drop_weights', ''))
    if SHEET_ORDER is not None:
        rank = {nm: i for i, nm in enumerate(SHEET_ORDER)}
        key = lambda d: rank.get(d.name, len(rank))
        business, starting, spaces = sorted(business, key=key), sorted(starting, key=key), sorted(spaces, key=key)
    defs = []
    for d in (spaces + business if SHEET_ORDER is None else sorted(spaces + business, key=key)):
        defs.extend([d] * (d.copies if d.tier == 0 else 1))
    edefs = {nm: (nm, eff, '') for nm, eff, _ in events}
    for nm, eff, _ in events:                      # the blank event pads the deck to the game's length
        if eff == ('blank',):
            edefs['blank'] = (nm, eff, '')
    edefs.setdefault('blank', ('Quiet round', ('blank',), ''))
    counts = {nm: c for nm, eff, c in events if eff != ('blank',)}
    return defs, tuple(starting), edefs, counts


def new_game(cfg: GameConfig, seed: int, record: bool = False) -> State:
    rng = random.Random(seed)
    n = cfg.num_players
    if cfg.card_set == 'sheet':
        return _new_game_from(cfg, seed, record, rng, *_sheet_cards(cfg))
    if cfg.card_set != 'builtin':
        raise ValueError(f'unknown card_set: {cfg.card_set}')
    defs = []
    mix = GOODS_MIXES[cfg.goods_mix]
    for d in CARD_DEFS:
        if d.name == 'Back Room Deal' and cfg.back_room_variant == 'reduce':
            d = CardDef(**{**d.__dict__, 'action': BACK_ROOM_REDUCE})
        if cfg.card_cleanup and d.name in CLEANUP_ACTIONS:
            d = CardDef(**{**d.__dict__, 'action': CLEANUP_ACTIONS[d.name]})
        if d.name == 'Assay Office' and cfg.assay_variant == 'cheap':
            d = CardDef(**{**d.__dict__, 'action': ASSAY_CHEAP})
        if d.tier == 3 and cfg.tier3_points_bonus:
            d = CardDef(**{**d.__dict__, 'points': d.points + cfg.tier3_points_bonus})
        if d.name == 'Smallholding' and cfg.smallholding == 'buy':
            d = CardDef(**{**d.__dict__, 'action': (('conv', {'$': 2}, {'R': 1}, None),)})
        if cfg.card_updates and d.name in CARD_UPDATES_V51:
            d = CardDef(**{**d.__dict__, **CARD_UPDATES_V51[d.name]})
        if d.name in mix:
            d = CardDef(**{**d.__dict__, 'action': d.action + (('gain', mix[d.name]),)})
        if cfg.broker_bid and d.name == "Broker's Desk":
            d = CardDef(**{**d.__dict__, 'action': d.action + (('free_bid',),)})
        if cfg.public_spaces == 'v54' and d.name in SPACES_V54_CHANGES:
            d = CardDef(**{**d.__dict__, **SPACES_V54_CHANGES[d.name]})
        if d.tier != 0:
            copies = 1
        elif cfg.space_copies_scale:
            copies = max(1, math.ceil(d.copies * n / 4))
        else:
            copies = d.copies
        defs.extend([d] * copies)
    if cfg.public_spaces == 'v54':
        if cfg.down_caps != 'none':
            defs.append(CardDef(**{**WHOLESALER.__dict__, 'action': tuple(
                (e[0], e[1], WHOLESALER_MAX[cfg.down_caps]) if e[0] == 'sell_all' else e for e in WHOLESALER.action)}))
        else:
            defs.append(WHOLESALER)
    elif cfg.public_spaces != 'v5':
        raise ValueError(f'unknown public_spaces: {cfg.public_spaces}')
    if cfg.points_space != 'none':
        defs.append(points_space(cfg.points_space))
    if cfg.white_space:
        defs.extend([WHITE_SPACE] * (max(1, math.ceil(n / 4)) if cfg.space_copies_scale else 1))
    if cfg.franchise_space:
        defs.append(FRANCHISE_SPACE)
    pool = ()
    if cfg.starter_draft:
        pool = STARTER_CARDS_V51 if cfg.starter_set == 'v51' else STARTER_CARDS
        if cfg.card_updates:
            pool = tuple(CardDef(**{**d.__dict__, **CARD_UPDATES_V51[d.name]}) if d.name in CARD_UPDATES_V51 else d
                         for d in pool)
    if cfg.down_caps != 'none':
        defs = [apply_down_caps(d, DOWN_CAPS[cfg.down_caps]) for d in defs]
        pool = tuple(apply_down_caps(d, DOWN_CAPS[cfg.down_caps]) for d in pool)
    counts = EVENT_DECKS[cfg.event_deck] if cfg.event_deck != 'none' else None
    return _new_game_from(cfg, seed, record, rng, defs, pool, EVENTS, counts)


def _new_game_from(cfg, seed, record, rng, defs, pool, event_defs, event_counts) -> State:
    n = cfg.num_players
    defs = list(defs)
    starter_uids = []
    if cfg.starter_draft:
        starter_uids = list(range(len(defs), len(defs) + len(pool)))
        defs.extend(pool)
    start_uids = {}
    if cfg.starting_buildings:
        for p in range(n):
            start_uids[p] = list(range(len(defs), len(defs) + len(STARTING_BUILDINGS)))
            defs.extend(STARTING_BUILDINGS)
    cards = tuple(defs)

    players = [Player(cfg.start_money + cfg.seat_extra('seat_money', p), cfg.start_red + cfg.seat_extra('seat_red', p),
                      cfg.start_green + cfg.seat_extra('seat_green', p), cfg.start_white,
                      cfg.start_track + cfg.seat_extra('seat_track', p), cfg.tokens_per_player,
                      cfg.seat_extra('seat_points', p)) for p in range(n)]
    for pl in players:
        _note_goods(pl)
    s = State(cfg, cards, players, market=[], tokens={}, decks={1: [], 2: [], 3: []}, record=record)
    s.court = next((u for u, d in enumerate(cards) if {'court', 'court_recall'} & d.passive), -1)
    s.court_recall = s.court >= 0 and 'court_recall' in cards[s.court].passive
    s.rng_seed = rng.randrange(1 << 30)
    for uid, d in enumerate(cards):
        if d.tier == 0:
            _to_market(s, uid)
        elif d.tier > 0:
            s.decks[d.tier].append(uid)
    for p, uids in start_uids.items():
        for u in uids:
            s.tokens[u] = [0] * n
            s.players[p].tableau.append(u)
    for t in (1, 2, 3):
        rng.shuffle(s.decks[t])
    s.event_defs = event_defs
    if event_counts is not None:                 # own RNG, so the rest of the deal matches runs without it
        counts = event_counts
        deck = [k for k, c in counts.items() for _ in range(c)]
        if len(deck) > cfg.max_rounds:
            raise ValueError('event deck has more events than rounds')
        deck += ['blank'] * (cfg.max_rounds - len(deck))
        random.Random(seed * 104729 + 17).shuffle(deck)
        s.event_deck = deck
    for t, per in ((1, cfg.tier1_removed_per_missing_player), (2, cfg.tier2_removed_per_missing_player)):
        for _ in range(per * max(0, 4 - n)):
            if s.decks[t]:
                s.removed.append([-1, s.decks[t].pop(), t])

    mode = cfg.tier2_setup
    if mode == 'face_up':
        for _ in range(cfg.start_tier2):
            if s.decks[2]:
                _to_market(s, s.decks[2].pop())
    elif mode == 'after_round1':
        s.pending_tier2 = cfg.start_tier2
    elif mode == 'last_seats':
        for i in range(cfg.start_tier2):
            if s.decks[2]:
                s.extra_seed.setdefault((n - 1 - i) % n, []).append(s.decks[2].pop())
    elif mode == 'each_player':
        for p in range(n):
            if s.decks[2]:
                s.extra_seed.setdefault(p, []).append(s.decks[2].pop())
    elif mode == 'each_choose':
        pass                                  # dealt below, after the tier 1 hands
    else:
        raise ValueError(f'unknown tier2_setup {mode}')

    starter_frames = []
    if starter_uids:
        rng.shuffle(starter_uids)
        smode = cfg.starter_mode
        if smode == 'pairs':
            k = min(cfg.starter_pairs, len(starter_uids) // 2)
            s.starter_pairs = [starter_uids[2 * i:2 * i + 2] for i in range(k)]
            s.pairs_offered = tuple(tuple(pr) for pr in s.starter_pairs)
            s.unused_starters = starter_uids[2 * k:]
            starter_frames = [{'k': 'spick', 'p': p} for p in range(n)]          # reverse seat order (top = last)
        elif smode == 'deal3':
            h = cfg.starter_hand
            hands = [starter_uids[h * p:h * p + h] for p in range(n)]
            s.unused_starters = starter_uids[h * n:]
            if len(starter_uids) < h * n:            # starting cards left out (Dec 17): random seats get one fewer
                seats = list(range(n))
                random.Random(seed * 7919 + 5).shuffle(seats)
                if h * n - len(starter_uids) > n:
                    raise ValueError('more starting cards left out than players')
                short = set(seats[:h * n - len(starter_uids)])
                hands, i = [], 0
                for p in range(n):
                    k = h - (p in short)
                    hands.append(starter_uids[i:i + k])
                    i += k
                s.unused_starters = []
            for p in range(n):
                s.events.append(('sdeal', p, tuple(hands[p])))
            # random keeps (Dec 19): with chance cfg.random_starters a player gives up random cards instead of
            # choosing; 'rand' holds the index of the card given up at each drop (the frame offers only that one)
            rand = {}
            if cfg.random_starters > 0:
                rr = random.Random(seed * 7927 + 13)
                for p in range(n):
                    x = rr.random()
                    if x < cfg.random_starters and len(hands[p]) > 2:
                        rand[p] = [rr.randrange(len(hands[p]) - i) for i in range(len(hands[p]) - 2)]
                        s.events.append(('srandom', p))
            starter_frames = [{'k': 'skeep', 'p': p, 'hand': hands[p], **({'rand': rand[p]} if p in rand else {})}
                              for p in reversed(range(n))]
        elif smode == 'swap':
            for p in range(n):
                s.held_pairs[p] = starter_uids[2 * p:2 * p + 2]
            s.starter_pairs = [starter_uids[2 * n:2 * n + 2], starter_uids[2 * n + 2:2 * n + 4]]
            s.starter_pairs = [x for x in s.starter_pairs if len(x) == 2]
            s.pairs_offered = tuple(tuple(pr) for pr in s.starter_pairs)
            s.unused_starters = starter_uids[2 * n + 4:]
            starter_frames = [{'k': 'sswap', 'p': p} for p in range(n)]          # reverse seat order (top = last)
        else:
            raise ValueError(f'unknown starter_mode {smode}')

    # Setup: draw, then each player discards down to setup_seed; with tier2_setup='each_choose'
    # each player also draws tier2_draw tier 2 cards and seeds one of them.
    s.stack.append({'k': 'setup_seed'})
    if mode == 'each_choose':
        h2 = {p: [s.decks[2].pop() for _ in range(min(cfg.tier2_draw, len(s.decks[2])))] for p in range(n)}
        for p in reversed(range(n)):
            s.stack.append({'k': 'discard', 'p': p, 'hand': h2[p], 'tier': 2, 'keep': 1})
    hands = {p: [s.decks[1].pop() for _ in range(min(cfg.setup_draw, len(s.decks[1])))]
             for p in range(n)}
    for p in reversed(range(n)):
        s.stack.append({'k': 'discard', 'p': p, 'hand': hands[p], 'tier': 1, 'keep': cfg.setup_seed})
    s.stack.extend(starter_frames)           # starting cards are decided first
    _advance(s)
    return s


def legal_actions(s: State) -> list:
    return s.options


def current_player(s: State) -> int:
    return s.actor


def apply_action(s: State, a: tuple) -> None:
    if a not in s.options:
        raise ValueError(f'illegal action {a!r}; legal: {s.options}')
    _apply(s, a, forced=False)
    _advance(s)


# ======================================================================================
# Helpers
# ======================================================================================

def _to_market(s: State, uid: int) -> None:
    s.market.append(uid)
    s.tokens.setdefault(uid, [0] * s.cfg.num_players)


def market_cap(s: State) -> int:
    """Refill the market while it has fewer typed cards than this (market_min; -1 = players + 2 slots)."""
    m = s.cfg.market_min
    return s.cfg.num_players + 2 if m < 0 else m


def _own_card(s: State, p: int, uid: int) -> None:
    s.tokens[uid] = [0] * s.cfg.num_players
    s.players[p].tableau.append(uid)


def _made_pts(s: State, p: int, f: dict, n: int) -> None:
    """The ability in frame f just gave ★n: logged for its card ('pts' event), then Showroom A's bonus now and
    Showroom F's once the ability has resolved."""
    s.events.append(('pts', p, f['uid'], n))
    f['made'] = f.get('made', 0) + n
    _pts_bonus(s, p, f['uid'])


def _passive_card(s: State, p: int, names: tuple) -> int:
    """The first card player p owns with one of these Static abilities (the card a bonus is credited to)."""
    return next(u for u in s.players[p].tableau if s.cards[u].passive & set(names))


AFTER = (('pts_after_red', 1, True), ('pts_after2_red', 2, True), ('pts_after2', 2, False))


def _after_ability(s: State, p: int, f: dict) -> None:
    """Showroom F: after resolving an Action or Recall ability that produced any ★, gain ★1 and 1 Red.
    Showroom G (Dec 3): only if it produced ★2 or more. Showroom H: the same, ★1 without the Red."""
    made = f.get('made', 0)
    if not made:
        return
    ps = passives(s, p)
    for name, need, red in AFTER:
        if name in ps:
            if made >= need:
                pl = s.players[p]
                pl.pts += 1
                if red:
                    _gain(s, p, {'R': 1})
                s.events.append(('pts', p, _passive_card(s, p, (name,)), 1))
                s.events.append(('bonus', p, f['uid'], s.round))
            return


def _pts_bonus(s: State, p: int, uid: int) -> None:
    """Showroom: an Action or Recall ability that gave ★ gives ★1 more (max once per card per turn)."""
    ps = passives(s, p)
    key = (s.turns, uid) if 'pts_bonus' in ps else (s.turns, None) if 'pts_bonus_turn' in ps else None
    if key is not None and key not in s.bonus:
        s.bonus.add(key)
        s.players[p].pts += 1
        s.events.append(('pts', p, _passive_card(s, p, ('pts_bonus', 'pts_bonus_turn')), 1))
        s.events.append(('bonus', p, uid, s.round))


def _after_fran(s: State, p: int) -> None:
    """Head Office: whenever you franchise another card, ↑1."""
    up = max((1 if x == 'fran_up' else int(x.split(':')[1]) for x in passives(s, p) if x.startswith('fran_up')),
             default=0)
    if up:
        pl = s.players[p]
        pl.track = min(pl.track + up, s.cfg.track_max)
        pl.max_track = max(pl.max_track, pl.track)


def _space_fee(s: State, uid: int, fee: dict) -> int:
    t = s.cards[uid].tier
    return fee.get(t if t > 0 else 1, 0)


def _max_affordable(s: State, p: int) -> int:
    """How many franchises the player could pay for at once (cheapest first; statistics only)."""
    pl = s.players[p]
    goods = {'R': pl.R, 'G': pl.G, 'W': pl.W}
    costs = sorted((fran_cost(s, u) for u in pl.tableau if _fran_ok(s, p, u)), key=lambda c: sum(c.values()))
    n = 0
    for c in costs:
        if all(goods.get(k, 0) >= v for k, v in c.items()):
            for k, v in c.items():
                goods[k] -= v
            n += 1
    return n


def _return_to_deck(s: State, tier: int, uid: int) -> None:
    """Shuffle a card back into its deck (deterministic, so replays stay identical)."""
    deck = s.decks[tier]
    deck.append(uid)
    random.Random(s.rng_seed * 7919 + uid * 31 + len(deck)).shuffle(deck)


def determinize(s: State, me: int, rng: random.Random) -> None:
    """Resample everything player `me` cannot see (for search): the order of every deck, other players'
    setup hands, the identity of cards others discarded face down, and other players' starting-card hands."""
    def resample(slots):
        vals = [c[i] for c, i in slots]
        rng.shuffle(vals)
        for (c, i), v in zip(slots, vals):
            c[i] = v
    for t in (1, 2, 3):
        slots = [(s.decks[t], i) for i in range(len(s.decks[t]))]
        for f in s.stack:
            if f['k'] == 'discard' and f['p'] != me and f.get('tier', 1) == t:
                slots += [(f['hand'], i) for i in range(len(f['hand']))]
        slots += [(x, 1) for x in s.removed if x[0] != me and x[2] == t]
        resample(slots)
    slots = [(s.unused_starters, i) for i in range(len(s.unused_starters))]
    for f in s.stack:
        if f['k'] == 'skeep' and f['p'] != me:
            slots += [(f['hand'], i) for i in range(len(f['hand']))]
    slots += [(x, 1) for x in s.removed if x[0] != me and x[2] == -2]
    resample(slots)
    rng.shuffle(s.event_deck)                     # the order of the unflipped events is hidden


def passives(s: State, p: int) -> set:
    out = set()
    for uid in s.players[p].tableau:
        out |= s.cards[uid].passive
    return out


def tokens_out(s: State, p: int) -> int:
    """Tokens player p has on cards. Tokens are conserved (supply + on cards = tokens_per_player)."""
    out = s.cfg.tokens_per_player - s.players[p].supply
    if s.court >= 0 and not s.court_recall:   # a token parked on Antitrust Court B doesn't come back at Recall
        out -= s.tokens[s.court][p]
    return out


def _pay_tokens(s: State, p: int) -> int:
    """Tokens player p can spend on a purchase: every token out except one on Antitrust Court."""
    out = s.cfg.tokens_per_player - s.players[p].supply
    return out - s.tokens[s.court][p] if s.court >= 0 else out


def _bidders(s: State, uid: int, exclude: int) -> list:
    return [q for q, c in enumerate(s.tokens[uid]) if c > 0 and q != exclude]


def price(s: State, p: int, uid: int) -> int:
    others = [s.players[q].track for q in _bidders(s, uid, p)]
    return s.cards[uid].cost + (max(others) if others else 0)


def can_buy(s: State, p: int, uid: int) -> bool:
    if s.tokens[uid][p] == 0 or s.round < s.cfg.buy_from_round:
        return False
    if s.cards[uid].tier == 0 and not s.cfg.tier0_buyable:
        return False
    rivals = _bidders(s, uid, p)
    mine = s.players[p].track
    if rivals:
        top = max(s.players[q].track for q in rivals)
        if mine < top:
            return False
        if mine == top:
            tied = [q for q in rivals if s.players[q].track == mine]
            mine_wins = 'win_ties' in passives(s, p)
            if any('win_ties' in passives(s, q) for q in tied) and not mine_wins:
                return False
            if not (mine_wins or s.cfg.tie_can_buy):
                return False
    pl = s.players[p]
    return price(s, p, uid) <= _pay_tokens(s, p) * s.cfg.token_value + pl.track + _funds(s, pl)


def _funds(s: State, pl: Player) -> int:
    """Money available for a purchase (plus goods at $1 each when goods_as_money='purchase')."""
    return pl.money + ((pl.R + pl.G + pl.W) if s.cfg.goods_as_money == 'purchase' else 0)


def _gain(s: State, p: int, d: dict, sign: int = 1) -> None:
    pl = s.players[p]
    for k, v in d.items():
        pl.add(k, sign * v)
        if k == 'W' and v:
            if sign * v > 0:
                pl.made_W += v
            else:
                pl.spent_W += v
    pl.track = min(pl.track, s.cfg.track_max)
    if pl.track > pl.max_track:
        pl.max_track = pl.track
    _note_goods(pl)


def _note_goods(pl: Player) -> None:
    total = pl.R + pl.G + pl.W
    if total > pl.max_goods:
        pl.max_goods = total
    if pl.R > pl.max_R:
        pl.max_R = pl.R
    if pl.G > pl.max_G:
        pl.max_G = pl.G
    if pl.W > pl.max_W:
        pl.max_W = pl.W


def max_runs(s: State, p: int, inp: dict, out: dict, limit) -> int:
    pl = s.players[p]
    vals = {k: pl.get(k) for k in set(inp) | set(out)}
    cap = limit if limit else 99
    n = 0
    while n < cap and all(vals[k] >= v for k, v in inp.items()):
        if out.get('up', 0) and vals['up'] - inp.get('up', 0) + out['up'] > s.cfg.track_max:
            break
        for k, v in inp.items():
            vals[k] -= v
        for k, v in out.items():
            vals[k] += v
        n += 1
    return n


def _count(s: State, p: int, uid: int, counter: str, arg) -> int:
    pl = s.players[p]
    if counter == 'own_type_other':
        return sum(1 for u in pl.tableau if u != uid and s.cards[u].type == arg)
    if counter == 'own_type':
        return sum(1 for u in pl.tableau if s.cards[u].type == arg)
    if counter == 'own_cards':
        return len(pl.tableau)
    if counter == 'own_fran_type':                   # Farm Co-op E/F: owned plus franchised cards of the type
        return (sum(1 for u in pl.tableau if s.cards[u].type == arg)
                + sum(1 for u in pl.franchised if s.cards[u].type == arg))
    if counter == 'money_div':
        return pl.money // arg
    raise ValueError(counter)


def _conv_io(s: State, p: int, uid: int, e: tuple):
    """(inputs, outputs, limit) of a conversion; 'conv_per' scales its outputs by a count (v6)."""
    if e[0] == 'conv':
        return e[1], e[2], e[3]
    _, inp, out, counter, arg, limit = e
    n = _count(s, p, uid, counter, arg)
    return inp, {k: v * n for k, v in out.items()}, limit


def _choice_ok(s: State, p: int, uid: int, effs) -> bool:
    """A 'choose one' piece is offered if it can do something: a conversion needs at least one run."""
    for e in effs:
        if e[0] in ('conv', 'conv_per'):
            inp, out, limit = _conv_io(s, p, uid, e)
            if not any(out.values()) or not max_runs(s, p, inp, out, limit):
                return False
    return True


def _court_can_buy(s: State, p: int, uid: int, pre: dict | None = None) -> bool:
    """Antitrust Court: can_buy without the winning-bid check (a token on the card, its usual price). `pre`
    (court D): what the space costs first, paid from your goods and money before the purchase."""
    if s.tokens[uid][p] == 0 or s.round < s.cfg.buy_from_round or s.cards[uid].tier <= 0:
        return False
    pl = s.players[p]
    pre = pre or {}
    if any(pl.get(k) < v for k, v in pre.items()):
        return False
    return (price(s, p, uid) + s.cfg.court_fee
            <= _pay_tokens(s, p) * s.cfg.token_value + pl.track + _funds(s, pl) - pre.get('$', 0))


def _ret_cands(s: State, p: int, uid: int) -> list:
    """Cards other than uid that hold p's tokens (Middleman C), in token order."""
    return [u for u, t in s.tokens.items() if t[p] > 0 and u != uid and u != s.court]


def _own_eligible(s: State, p: int) -> list:
    if s.players[p].supply == 0:
        return []
    return [u for u in s.players[p].tableau
            if s.tokens[u][p] == 0 and (s.cards[u].action or s.cards[u].recall)
            and not (s.cfg.no_use_bought and u in s.bought_now)]


def _push_action(s: State, p: int, uid: int, meta: bool = True) -> None:
    eff = s.cards[uid].action
    if eff:
        s.stack.append({'k': 'ab', 'p': p, 'uid': uid, 'eff': eff, 'i': 0, 'meta': meta})


def _place(s: State, p: int, uid: int) -> None:
    pl = s.players[p]
    had = s.tokens[uid][p]
    pl.supply -= 1
    s.tokens[uid][p] += 1
    pl.track = min(pl.track + s.cfg.place_track, s.cfg.track_max)
    pl.max_track = max(pl.max_track, pl.track)
    if uid == s.court and not s.court_recall:   # Antitrust Court B: placing here frees the other tokens
        for q in range(s.cfg.num_players):
            if q != p and s.tokens[uid][q]:
                s.players[q].supply += s.tokens[uid][q]
                if s.cfg.return_pay:
                    s.players[q].money += s.tokens[uid][q] * s.cfg.token_value
                s.tokens[uid][q] = 0
    if had == 0:
        _push_action(s, p, uid)


def _end_per(pl, e) -> int:
    v = pl.get(e[1]) // e[2] * e[3]
    return min(v, e[4]) if len(e) > 4 else v    # Dec 28: optional cap in ★


def _fee_ok(s: State, p: int, uid: int) -> bool:
    """Dec 28: a space whose Action starts with an entry fee ("Pay $3, ...") takes a token only from a player who
    can pay it."""
    act = s.cards[uid].action
    if not act or act[0][0] != 'fee':
        return True
    pl = s.players[p]
    return all(pl.get(k) >= v for k, v in act[0][1].items())


def _free_recall_open(s: State) -> bool:
    return s.cfg.recall_free and not s.recalled


def _free_fran(s: State, p: int) -> list:
    """config.free_franchise: this turn's franchise, while not yet taken, offered at every free-action step."""
    if not s.cfg.free_franchise or s.fran_done:
        return []
    opts = [('fran', u) for u in s.players[p].tableau if _fran_ok(s, p, u)]
    if opts and not s.fran_noted:
        s.fran_noted = True
        s.events.append(('tfran_opts', p, s.round, _max_affordable(s, p)))
    return opts


FREE_FRAN_AT = {'pre': 'pre', 'main': 'mid', 'post': 'post'}


def _start_turn(s: State) -> None:
    s.own_used = False
    s.bought_now = ()
    s.recalled = False
    s.fran_done = s.fran_noted = False
    p = s.current
    if s.cfg.turn_start_track:                        # Dec 15 test: ↑ at the start of every turn
        pl = s.players[p]
        pl.track = min(pl.track + s.cfg.turn_start_track, s.cfg.track_max)
        pl.max_track = max(pl.max_track, pl.track)
    if s.cfg.hold_limit:                              # discard down to the limit at the very end of the turn
        s.stack.append({'k': 'hold', 'p': p})
    if s.cfg.franchise_mode in ('turn_plus_recall', 'turn_only') and not s.cfg.free_franchise:
        s.stack.append({'k': 'tfran', 'p': p})
    s.stack += [{'k': 'post', 'p': p}, {'k': 'main', 'p': p}, {'k': 'pre', 'p': p}]


def _end_turn(s: State) -> None:
    if not s.started:
        s.started = True
        _start_turn(s)
        _flip_event(s)
        return
    s.turns += 1
    _note_turn_end(s, s.current)
    if s.cfg.end_on_tier3_empty and not s.decks[3] and not s.end_reason:
        s.end_reason = 'tier3_empty'
    s.current = (s.current + 1) % s.cfg.num_players
    if s.current == 0:
        if s.pending_tier2 and s.round == 1:          # tier2_setup = 'after_round1'
            for _ in range(s.pending_tier2):
                if s.decks[2]:
                    _to_market(s, s.decks[2].pop())
            s.pending_tier2 = 0
        if not s.end_reason and s.round >= s.cfg.max_rounds:
            s.end_reason = 'max_rounds'
        if s.end_reason:
            s.ending = True
            s.stack.append({'k': 'score'})
            if s.cfg.final_recall:
                for p in reversed(range(s.cfg.num_players)):
                    s.stack.append({'k': 'final_recall', 'p': p})
            return
        s.round += 1
        _start_turn(s)
        _flip_event(s)
        return
    _start_turn(s)


def _note_turn_end(s: State, p: int) -> None:
    """Statistics at the end of a turn: holdings of the player whose turn ended, money of everyone,
    and the table's totals (the components the physical game needs at once)."""
    pl = s.players[p]
    held = pl.R + pl.G + pl.W
    if held > pl.max_end_goods:
        pl.max_end_goods = held
    for q in s.players:
        if q.money > q.max_money:
            q.max_money = q.money
    tot = (sum(q.R for q in s.players), sum(q.G for q in s.players), sum(q.W for q in s.players),
           sum(q.money for q in s.players))
    if any(t > m for t, m in zip(tot, s.table_peak)):
        s.table_peak = tuple(max(t, m) for t, m in zip(tot, s.table_peak))
    s.events.append(('held', p, pl.R, pl.G, pl.W, pl.money, s.round, pl.track))   # Dec 28: + track (engine 28)


def _flip_event(s: State) -> None:
    """config.event_deck: the start player flips the round's event before the first turn."""
    if not s.event_deck:
        return
    key = s.event_deck.pop()
    s.event_now = key
    s.events.append(('event', key, s.round))
    e = s.event_defs[key][1]
    n = s.cfg.num_players
    if s.cfg.event_track:                          # Dec 15 test: ↑ on every event card, before its own effect
        for p in range(n):
            _gain(s, p, {'up': s.cfg.event_track})
    if e[0] == 'gain_all':
        for p in range(n):
            _gain(s, p, e[1])
    elif e[0] == 'track_down':
        for pl in s.players:
            pl.track = max(0, pl.track - e[1])
    elif e[0] == 'may':                            # decided in turn order (top of the stack = player 0)
        for p in reversed(range(n)):
            s.stack.append({'k': 'evmay', 'p': p, 'key': key})


def _recall(s: State, p: int, pick: bool = True) -> None:
    marked = [u for u, t in s.tokens.items() if t[p] > 0 and (u != s.court or s.court_recall)]
    if pick and s.cfg.recall_pick and len(marked) > 1:  # Dec 27: choose the cards to take your tokens from
        s.stack.append({'k': 'rpick', 'p': p, 'cands': marked, 'i': 0, 'take': []})
        return
    _recall_go(s, p, marked)


def _recall_go(s: State, p: int, marked: list) -> None:
    pl = s.players[p]
    n_out = sum(s.tokens[u][p] for u in marked)
    taken = set(marked)
    fired = [u for u in pl.tableau if u in taken and s.cards[u].recall]
    if s.cfg.recall_market:                              # v5.4: market cards you bid on fire too
        fired += [u for u in s.market if u in taken and s.cards[u].recall]
    # Dec 21 (engine 25): a public space's Recall that is a plain gain (no choice, no cost) fires on its own,
    # before you order the rest. (Spaces sit in s.market, so with recall_market each copy you hold fires.)
    auto = [u for u in fired if s.cards[u].tier == 0 and all(e[0] == 'gain' for e in s.cards[u].recall)]
    fired = [u for u in fired if u not in auto]
    for u in marked:
        s.tokens[u][p] = 0
    pl.supply += n_out
    pl.money += n_out * s.cfg.token_value
    s.events.append(('recall', p, s.round, n_out + pl.track))

    if s.cfg.franchise_mode != 'turn_only':
        s.stack.append({'k': 'fran', 'p': p})
    pending = [u for u in fired if any(e[0] != 'keep_track' for e in s.cards[u].recall)]
    if pending:
        s.stack.append({'k': 'rorder', 'p': p, 'pending': pending})
    for u in reversed(auto):                             # after any keep, before the ordered Recalls
        s.stack.append({'k': 'ab', 'p': p, 'uid': u, 'eff': s.cards[u].recall, 'i': 0, 'meta': True})
    keep = max((e[1] for u in fired for e in s.cards[u].recall if e[0] == 'keep_track'), default=0)
    own = passives(s, p)
    keep = max([keep] + [int(x.split(':')[1]) for x in own if x.startswith('keep_track:')])
    opts = recall_options(s.cfg, keep, [int(x.split(':')[1]) for x in own if x.startswith('track_stop:')], pl.track)
    if len(opts) > 1:
        s.stack.append({'k': 'keep', 'p': p, 'opts': opts})
    else:
        pl.money += pl.track
        pl.track = 0


def recall_options(cfg, keep: int, card_stops, track: int) -> list:
    """The track values a Recall may leave you on: 0 to `keep` (keep_track), and the stops at or below your track
    (config.recall_stops, Dec 27, plus your cards' "Recall stop at N")."""
    stops = {int(x) for x in str(cfg.recall_stops or '').replace(' ', '').split(',') if x} | set(card_stops)
    if 0 < track < getattr(cfg, 'recall_stay_below', 0):     # Dec 28: or stay where you are, below N
        stops.add(track)
    return sorted(set(range(min(keep, track) + 1)) | {x for x in stops if 0 < x <= track})


def _buy(s: State, p: int, uid: int, extra: int = 0) -> None:
    pl = s.players[p]
    cost = price(s, p, uid) + extra                  # extra: config.court_fee on an Antitrust Court purchase
    second = cost - s.cards[uid].cost
    remaining = cost - s.tokens[uid][p] * s.cfg.token_value
    for q in range(s.cfg.num_players):
        c = s.tokens[uid][q]
        s.players[q].supply += c
        if q != p and s.cfg.loser_payout:
            s.players[q].money += c
        elif q != p and s.cfg.return_pay:            # Dec 28: losers' tokens come home with $1 each
            s.players[q].money += c * s.cfg.token_value
        s.tokens[uid][q] = 0
    s.market.remove(uid)
    pl.tableau.append(uid)
    if s.cfg.no_use_bought:
        s.bought_now = s.bought_now + (uid,)
    s.events.append(('buy', p, uid, cost, second, s.round, s.turns, pl.track))
    tier = s.cards[uid].tier
    typed = sum(1 for u in s.market if s.cards[u].tier > 0)
    cap = market_cap(s)
    if s.cfg.refill_choice:
        if tier > 0:                      # refilled once the whole Buy action is over (see 'more_buy')
            s.pending_refills += 1
    elif tier > 0 and s.decks[tier]:
        if s.cfg.refill_on_buy or typed < cap:
            _to_market(s, s.decks[tier].pop())
    if remaining > 0:
        cands = sorted(u for u, t in s.tokens.items() if t[p] > 0 and u != s.court)
        s.stack.append({'k': 'pay', 'p': p, 'rem': remaining, 'cands': cands, 'i': 0, 'stage': 'tok'})


def fran_cost(s: State, uid: int) -> dict:
    d = s.cards[uid]
    return {'G': s.cfg.starter_franchise_green} if d.tier == -1 else d.fr


def _fran_ok(s: State, p: int, uid: int) -> bool:
    d = s.cards[uid]
    pl = s.players[p]
    ok = d.franchisable or (d.tier == -1 and s.cfg.starter_franchise_points > 0)
    return ok and all(pl.get(k) >= v for k, v in fran_cost(s, uid).items())


# ======================================================================================
# The decision stack
# ======================================================================================

def _advance(s: State) -> None:
    while not s.done:
        if not s.stack:
            _end_turn(s)
            continue
        opts = _options(s, s.stack[-1])
        if opts is None:
            continue
        if len(opts) == 1:
            _apply(s, opts[0], forced=True)
            continue
        s.options = opts
        s.actor = s.stack[-1]['p']
        return
    s.options = []


def _options(s: State, f: dict):
    """Return the options for frame f, or None after resolving an automatic step."""
    k = f['k']
    p = f.get('p', 0)
    pl = s.players[p] if 'p' in f else None

    if k == 'discard':
        if len(f['hand']) <= f.get('keep', s.cfg.setup_seed):
            s.stack.pop()
            s.seeded[p] = s.seeded.get(p, []) + f['hand']
            return None
        return [('discard', u) for u in f['hand']]

    if k == 'hold':                                   # config.hold_limit: discard one good at a time
        if pl.R + pl.G + pl.W <= s.cfg.hold_limit:
            s.stack.pop()
            return None
        return [('hdrop', r) for r in ('R', 'G', 'W') if pl.get(r) > 0]

    if k == 'spick':
        return [('pair', i) for i, pr in enumerate(s.starter_pairs) if pr is not None]

    if k == 'skeep':
        if len(f['hand']) <= 2:
            s.stack.pop()
            for u in f['hand']:
                _own_card(s, p, u)
            s.events.append(('spick', p, tuple(f['hand']), 0))
            return None
        if f.get('rand'):                             # a random keep: only the card drawn at setup can go
            done = len(f['rand']) + 2 - len(f['hand'])
            return [('sdrop', f['hand'][f['rand'][done]])]
        return [('sdrop', u) for u in f['hand']]

    if k == 'sswap':
        return [('keep_pair',)] + [('swap', i) for i in range(len(s.starter_pairs))]

    if k == 'rclaim':
        if pl.supply == 0 or f['uid'] not in s.market:
            s.stack.pop()
            return None
        if s.cfg.claim_forced:                       # no choice: the token goes on the new card
            s.stack.pop()
            if f.get('act'):
                _place(s, p, f['uid'])
                s.events.append(('place', p, f['uid'], s.round))
                return None
            pl.supply -= 1
            s.tokens[f['uid']][p] += 1
            s.events.append(('claim', p, f['uid'], s.round, s.turns))
            return None
        return [('claim', f['uid']), ('noclaim',)]

    if k == 'refill':
        opts = [('refill', t) for t in (1, 2, 3) if s.decks[t]]
        if not opts:
            s.stack.pop()
            return None
        return opts

    if k == 'setup_seed':
        s.stack.pop()
        for q in range(s.cfg.num_players):
            s.seeded[q] = s.seeded.get(q, []) + s.extra_seed.get(q, [])
            for u in s.seeded.get(q, []):
                _to_market(s, u)
                s.tokens[u][q] += 1
                s.players[q].supply -= 1
                if s.cfg.seed_track:
                    s.players[q].track += 1
        for q in reversed(range(s.cfg.num_players)):
            for u in reversed(s.seeded.get(q, [])):
                _push_action(s, q, u)
        return None

    if k == 'pre':
        own = _own_eligible(s, p)
        free = _free_recall_open(s)
        fr = _free_fran(s, p)
        if not own and not free and not fr:
            s.stack.pop()
            return None
        return [('own', u) for u in own] + [('skip',)] + ([('recall',)] if free else []) + fr

    if k == 'post':
        own = [] if s.own_used or s.cfg.own_before_only else _own_eligible(s, p)
        free = _free_recall_open(s)
        fr = _free_fran(s, p)
        if not own and not free and not fr:
            s.stack.pop()
            return None
        return [('own', u) for u in own] + [('end',)] + ([('recall',)] if free else []) + fr

    if k == 'main':
        opts = []
        if pl.supply > 0:
            opts += [('place', u) for u in s.market
                     if (s.tokens[u][p] == 0 or s.cfg.allow_stacking) and _fee_ok(s, p, u)]
            if s.cfg.blind_max == 0 or (s.cfg.blind_max > 0 and
                                        sum(1 for u in s.market if s.cards[u].tier > 0) < s.cfg.blind_max):
                opts += [('blind', t) for t in (1, 2, 3) if s.decks[t]]
        opts += [('buy', u) for u in s.market if can_buy(s, p, u)]
        if not s.cfg.recall_free:
            opts.append(('recall',))
        elif not s.recalled:
            opts.append(('recall',))        # the free Recall: does not use up the main action
        elif not opts:
            opts.append(('pass',))          # nothing left to do (rare)
        return opts + _free_fran(s, p)      # config.free_franchise: doesn't use up the main action

    if k == 'ab':
        if f['i'] >= len(f['eff']):
            s.stack.pop()
            _after_ability(s, p, f)
            return None
        e = f['eff'][f['i']]
        kind = e[0]
        if kind == 'gain':
            _gain(s, p, e[1])
            if e[1].get('pts', 0) > 0:
                _made_pts(s, p, f, e[1]['pts'])
        elif kind == 'gain_per':
            _, r, amt, counter, arg, cap = e
            n = _count(s, p, f['uid'], counter, arg)
            got = amt * (min(n, cap) if cap else n)
            _gain(s, p, {r: got})
            if r == 'pts' and got > 0:
                _made_pts(s, p, f, got)
        elif kind == 'franchise_any':
            opts = [('xfran', u) for u in pl.tableau
                    if _fran_ok(s, p, u) and pl.money >= _space_fee(s, u, e[1])]
            if opts:
                return opts + [('skip',)]
        elif kind in ('conv', 'conv_per'):
            inp, out, limit = _conv_io(s, p, f['uid'], e)
            m = max_runs(s, p, inp, out, limit) if any(out.values()) else 0
            if m:
                return [('n', i) for i in range(m + 1)]
        elif kind == 'red':
            return [('take',), ('skip',)]
        elif kind == 'choose':                    # Messenger C: one of the pieces (those that can do something)
            opts = [('choose', j) for j, sub in enumerate(e[1]) if _choice_ok(s, p, f['uid'], sub)]
            if opts:
                return opts
        elif kind == 'court_buy':                 # Antitrust Court: any card you bid on that you can pay for
            pre = e[1] if len(e) > 1 and 'free_court' not in passives(s, p) else None   # Shadow Broker: $0
            opts = [('cbuy', u) for u in s.market if _court_can_buy(s, p, u, pre)]
            if opts:
                return opts + [('skip',)]
        elif kind == 'conv_ret':                  # Middleman C: pay, then return up to n tokens from other cards
            if all(pl.get(r) >= v for r, v in e[1].items()) and _ret_cands(s, p, f['uid']):
                return [('n', 0), ('n', 1)]
        elif kind == 'fee':                       # Dec 28: paid on placing (placing needs it)
            if all(pl.get(r) >= v for r, v in e[1].items()):
                _gain(s, p, e[1], -1)
            else:                                 # reached another way (a move) without the fee: nothing happens
                f['i'] = len(f['eff'])
                return None
        elif kind == 'place_act':                 # Dec 28 Business Meeting: a second token, with the card's Action
            if pl.supply > 0:
                opts = [('pact', u) for u in s.market if s.cards[u].tier > 0 and s.tokens[u][p] == 0]
                if opts:
                    return opts + [('skip',)]
        elif kind == 'free_bid':
            if pl.supply > 0:
                opts = [('fbid', u) for u in s.market if s.cards[u].tier > 0 and s.tokens[u][p] == 0]
                if opts:
                    return opts + [('skip',)]
        elif kind == 'sell_all':
            opts = [('sell', r) for r in e[1] if pl.get(r) > 0]
            if opts:
                return opts + [('skip',)]
        elif kind == 'pts_all':                   # points space: any non-empty set of the kinds you can pay
            kinds = [r for r, rate in e[1].items() if pl.get(r) >= rate]
            if kinds:
                subs = [tuple(k for i, k in enumerate(kinds) if m >> i & 1) for m in range(1, 1 << len(kinds))]
                return [('ptsall', sub) for sub in subs] + [('skip',)]
        elif kind == 'launch':                    # Business Registry (Dec 15): pay by tier for a new market card
            opts = [('launch', t) for t in (1, 2, 3) if s.decks[t] and pl.money >= e[1][t - 1]]
            if opts:
                return opts + [('skip',)]
        elif kind == 'scout':
            decks = [('deck', t) for t in (1, 2, 3) if s.decks[t]]
            if decks:
                return decks + [('skip',)]
        elif kind == 'move' and f['meta']:
            src = [u for u in s.market if s.tokens[u][p] > 0 and u != s.court]
            dst = [u for u in s.market if s.tokens[u][p] == 0 and u != s.court]
            opts = [('move', a, b) for a in src for b in dst]
            if opts:
                return opts + [('skip',)]
        elif kind == 'return_tok':
            opts = [('return', u) for u, t in s.tokens.items() if t[p] > 0 and u != s.court]
            if opts:
                return opts + [('skip',)]
        elif kind == 'consult' and f['meta']:
            opts = [('consult', u) for u in pl.tableau
                    if s.tokens[u][p] > 0 and s.cards[u].action
                    and not any(x[0] in META_EFFECTS for x in s.cards[u].action)]
            if opts:
                return opts + [('skip',)]
        f['i'] += 1                     # automatic or nothing to do
        return None

    if k == 'rtn':                                # tokens still to return (Middleman C)
        cands = _ret_cands(s, p, f['uid']) if f['left'] > 0 else []
        if not cands:
            s.stack.pop()
            return None
        return [('return', u) for u in cands] + [('skip',)]

    if k == 'bpick':
        return [('pick', u) for u in f['cards']]

    if k == 'evmay':
        cost = s.event_defs[f['key']][1][1]
        if all(pl.get(r) >= v for r, v in cost.items()):
            return [('evyes',), ('evno',)]
        s.stack.pop()
        return None

    if k == 'pay':
        if f['rem'] <= 0:
            s.stack.pop()
            return None
        if f['stage'] == 'tok':
            while f['i'] < len(f['cands']) and s.tokens[f['cands'][f['i']]][p] == 0:
                f['i'] += 1
            if f['i'] >= len(f['cands']):
                f['stage'] = 'track'
                return None
            u = f['cands'][f['i']]
            later = sum(s.tokens[c][p] for c in f['cands'][f['i'] + 1:]) * s.cfg.token_value
            opts = [('pay_tok', u)]
            if f['rem'] <= later + pl.track + _funds(s, pl):
                opts.append(('keep_tok', u))
            return opts
        lo = max(0, f['rem'] - _funds(s, pl))
        hi = min(pl.track, f['rem'])
        return [('track', t) for t in range(lo, hi + 1)]

    if k == 'more_buy':
        opts = [('buy', u) for u in s.market if can_buy(s, p, u)] if f['left'] != 0 else []
        if not opts:
            s.stack.pop()
            # Refill after all the purchases of this Buy action, so a refilled (and claimed) card
            # cannot be bought in the same action. Refill only while the market is below its slots.
            owed, s.pending_refills = s.pending_refills, 0
            typed = sum(1 for u in s.market if s.cards[u].tier > 0)
            n = owed if s.cfg.refill_on_buy else min(owed, max(0, market_cap(s) - typed))
            for _ in range(n):
                s.stack.append({'k': 'refill', 'p': p})
            return None
        return opts + [('done',)]

    if k == 'tfran':
        opts = [('fran', u) for u in pl.tableau if _fran_ok(s, p, u)]
        if not opts:
            s.stack.pop()
            return None
        if not f.get('noted'):
            f['noted'] = True
            s.events.append(('tfran_opts', p, s.round, _max_affordable(s, p)))
        return opts + [('done',)]

    if k == 'keep':
        return [('keep', i) for i in f['opts']]

    if k == 'rorder':
        return [('resolve', u) for u in f['pending']]

    if k == 'rpick':                                     # Dec 27 (recall_pick): one card at a time, in token order
        u = f['cands'][f['i']]
        if f['i'] == len(f['cands']) - 1 and not f['take']:
            return [('rtake', u)]                        # at least one token comes back
        return [('rtake', u), ('rleave', u)]

    if k == 'fran':
        return [('fran', u) for u in pl.tableau if _fran_ok(s, p, u)] + [('done',)]

    if k == 'final_recall':
        s.stack.pop()
        _recall(s, p, pick=False)
        return None

    if k == 'score':
        s.stack.pop()
        s.result = final_scores(s)
        s.done = True
        return None

    raise RuntimeError(f'unknown frame {k}')


def _apply(s: State, a: tuple, forced: bool) -> None:
    f = s.stack[-1]
    p = f['p']
    pl = s.players[p]
    if s.record:
        s.log.append((p, a, forced))
    op = a[0]

    if op == 'discard':
        f['hand'].remove(a[1])
        if f.get('tier', 1) == 2:
            _return_to_deck(s, 2, a[1])
        else:
            s.removed.append([p, a[1], 1])
    elif op == 'sdrop':
        f['hand'].remove(a[1])
        s.removed.append([p, a[1], -2])
    elif op in ('keep_pair', 'swap'):
        s.stack.pop()
        pair = s.held_pairs.pop(p)
        if op == 'swap':
            pair, s.starter_pairs[a[1]] = s.starter_pairs[a[1]], pair
        for u in pair:
            _own_card(s, p, u)
        order = sum(1 for e in s.events if e[0] == 'spick') + 1
        s.events.append(('spick', p, tuple(pair), order))
        s.events.append(('sswap', p, op == 'swap'))
    elif op == 'claim' and f.get('act'):           # Dec 28 Referral B: a placement, with the card's Action
        s.stack.pop()
        _place(s, p, a[1])
        s.events.append(('place', p, a[1], s.round))
    elif op == 'claim':
        s.stack.pop()
        pl.supply -= 1
        s.tokens[a[1]][p] += 1
        s.events.append(('claim', p, a[1], s.round, s.turns))
    elif op == 'noclaim':
        s.stack.pop()
    elif op == 'pair':
        s.stack.pop()
        pair = s.starter_pairs[a[1]]
        s.starter_pairs[a[1]] = None
        for u in pair:
            s.tokens[u] = [0] * s.cfg.num_players
            pl.tableau.append(u)
        s.events.append(('spick', p, tuple(pair), sum(1 for x in s.starter_pairs if x is None)))
    elif op == 'refill':
        s.stack.pop()
        deck = s.decks[a[1]]
        ps = passives(s, p)
        if s.cfg.refill_claim and 'blind2' in ps and len(deck) >= 2:
            s.stack.append({'k': 'bpick', 'p': p, 'cards': [deck.pop(), deck.pop()], 'tier': a[1], 'refill': True})
        elif ({'refill2', 'refill2_claim'} & ps) and len(deck) >= 2:      # v6 Talent Agency B / C
            s.stack.append({'k': 'bpick', 'p': p, 'cards': [deck.pop(), deck.pop()], 'tier': a[1], 'refill': True,
                            'claim': 'refill2_claim' in ps})
        else:
            u = deck.pop()
            _to_market(s, u)
            s.events.append(('refill', p, a[1], s.round, s.turns))
            if s.cfg.refill_claim or 'claim_refill' in ps:     # v6 Talent Agency E / F: claim the new card
                s.stack.append({'k': 'rclaim', 'p': p, 'uid': u})
    elif op in ('own',):
        if f['k'] in ('pre', 'post'):
            s.stack.pop()
        s.own_used = True
        pl.supply -= 1
        s.tokens[a[1]][p] += 1
        s.events.append(('own', p, a[1], s.round))
        _push_action(s, p, a[1])
    elif op in ('skip', 'end') and f['k'] in ('pre', 'post'):
        s.stack.pop()
    elif op == 'hdrop':
        pl.add(a[1], -1)
        pl.dropped += 1
        s.events.append(('hdrop', p, a[1], s.round))
    elif op == 'place':
        s.stack.pop()
        s.events.append(('main', p, s.turns, s.round, 'place'))
        _place(s, p, a[1])
        s.events.append(('place', p, a[1], s.round))
    elif op == 'blind':
        s.stack.pop()
        s.events.append(('main', p, s.turns, s.round, 'blind'))
        deck = s.decks[a[1]]
        s.events.append(('blind', p, a[1], s.round))
        if 'blind2' in passives(s, p) and len(deck) >= 2:
            s.stack.append({'k': 'bpick', 'p': p, 'cards': [deck.pop(), deck.pop()], 'tier': a[1]})
        else:
            u = deck.pop()
            _to_market(s, u)
            _place(s, p, u)
    elif op == 'pick':
        s.stack.pop()
        other = [u for u in f['cards'] if u != a[1]][0]
        s.decks[f['tier']].insert(0, other)
        _to_market(s, a[1])
        if f.get('refill'):                      # Talent Agency on a refill: then the optional claim
            s.events.append(('refill', p, f['tier'], s.round, s.turns))
            if s.cfg.refill_claim or f.get('claim'):
                s.stack.append({'k': 'rclaim', 'p': p, 'uid': a[1]})
        else:
            _place(s, p, a[1])
    elif op == 'buy':
        if f['k'] == 'main':
            s.stack.pop()
            s.events.append(('main', p, s.turns, s.round, 'buy'))
            limit = s.cfg.max_buys_per_action    # 0 = unlimited, shown as -1 remaining
            s.stack.append({'k': 'more_buy', 'p': p, 'left': limit - 1 if limit else -1})
        else:                                    # an extra purchase in the same Buy action
            f['left'] -= 1
        _buy(s, p, a[1])
    elif op == 'recall' and s.cfg.recall_free:
        s.recalled = True                       # the frame stays: Recall doesn't use up this step
        s.events.append(('frecall', p, s.round, f['k'] if f['k'] != 'main' else 'mid'))
        _recall(s, p)
    elif op == 'recall':
        s.stack.pop()
        s.events.append(('main', p, s.turns, s.round, 'recall'))
        _recall(s, p)
    elif op == 'pass':
        s.stack.pop()
        s.events.append(('main', p, s.turns, s.round, 'pass'))
    elif op == 'return' and f['k'] == 'rtn':
        s.events.append(('eff', p, f['uid'], op, 1))
        s.tokens[a[1]][p] -= 1
        pl.supply += 1
        if s.cfg.return_pay:
            pl.money += s.cfg.token_value
        f['left'] -= 1
    elif op == 'skip' and f['k'] == 'rtn':
        s.stack.pop()
    elif op == 'cbuy':                           # Antitrust Court: a purchase inside the space's action
        e = f['eff'][f['i']]
        s.events.append(('eff', p, f['uid'], 'court_buy', 1))
        f['i'] += 1
        if len(e) > 1 and 'free_court' not in passives(s, p):   # court D: its cost first (the $10), then the
            _gain(s, p, e[1], -1)                                # usual purchase; v7 Shadow Broker waives it
        s.stack.append({'k': 'more_buy', 'p': p, 'left': 0})   # no more purchases; refills when it closes
        _buy(s, p, a[1], s.cfg.court_fee)
    elif op == 'choose':
        e = f['eff'][f['i']]
        s.events.append(('eff', p, f['uid'], op, a[1]))
        f['eff'] = f['eff'][:f['i']] + e[1][a[1]] + f['eff'][f['i'] + 1:]
    # ---- inside an ability ----
    elif op == 'n' and f['eff'][f['i']][0] == 'conv_ret':
        e = f['eff'][f['i']]
        s.events.append(('eff', p, f['uid'], 'conv_ret', a[1]))
        f['i'] += 1
        if a[1]:
            _gain(s, p, e[1], -1)
            s.stack.append({'k': 'rtn', 'p': p, 'uid': f['uid'], 'left': e[2]})
    elif op == 'n':
        e = f['eff'][f['i']]
        inp, out, _ = _conv_io(s, p, f['uid'], e)
        for _ in range(a[1]):
            _gain(s, p, inp, -1)
            _gain(s, p, out)
        if a[1] and out.get('pts', 0) > 0:
            _made_pts(s, p, f, a[1] * out['pts'])
        s.events.append(('eff', p, f['uid'], 'conv', a[1]))
        f['i'] += 1
    elif op == 'pact':
        f['i'] += 1
        _place(s, p, a[1])                       # pushes the card's Action on top of this ability
        s.events.append(('place', p, a[1], s.round))
    elif op == 'fbid':
        pl.supply -= 1
        s.tokens[a[1]][p] += 1
        s.events.append(('fbid', p, a[1], s.round))
        f['i'] += 1
    elif op == 'ptsall':
        e = f['eff'][f['i']]
        rates, gains = e[1], pts_gains(e)
        caps = e[3] if len(e) > 3 and e[3] else {}   # Dec 30: at most N conversions of a kind per visit
        for r in a[1]:
            n = pl.get(r) // rates[r]
            if caps.get(r):
                n = min(n, caps[r])
            if n:
                _gain(s, p, {r: n * rates[r]}, -1)
                pl.space_pts += n * gains[r]
                s.events.append(('space', p, r, n * gains[r], s.round))
        f['i'] += 1
    elif op in ('evyes', 'evno'):
        if op == 'evyes':
            _, cost, gain = s.event_defs[f['key']][1]
            _gain(s, p, cost, -1)
            _gain(s, p, gain)
            s.events.append(('evmay', p, f['key'], s.round))
        s.stack.pop()
    elif op == 'sell':
        e = f['eff'][f['i']]
        cap = e[2] if len(e) > 2 else None
        if isinstance(cap, dict):                 # Dec 30: a cap per kind
            cap = cap.get(a[1])
        n = pl.get(a[1]) if not cap else min(pl.get(a[1]), cap)
        pl.add(a[1], -n)
        pl.money += n * e[1][a[1]]
        s.events.append(('eff', p, f['uid'], 'sell', n))
        s.events.append(('sold', p, a[1], n, s.round))
        f['i'] += 1
    elif op == 'take':
        e = f['eff'][f['i']]
        for r, v in e[1].items():
            pl.add(r, -min(v, pl.get(r)))
        _gain(s, p, e[2])
        s.events.append(('eff', p, f['uid'], 'red', 1))
        f['i'] += 1
    elif op == 'skip':
        s.events.append(('eff', p, f['uid'], f['eff'][f['i']][0], 0))
        f['i'] += 1
    elif op == 'deck':
        s.events.append(('eff', p, f['uid'], op, 1))
        _to_market(s, s.decks[a[1]].pop())
        f['i'] += 1
    elif op == 'launch':
        e = f['eff'][f['i']]
        s.events.append(('eff', p, f['uid'], op, a[1]))     # the count field holds the tier
        _gain(s, p, {'$': e[1][a[1] - 1]}, -1)
        u = s.decks[a[1]].pop()
        _to_market(s, u)
        f['i'] += 1
        if e[2]:                                        # the claim version: a token on it, no Action, no track
            s.stack.append({'k': 'rclaim', 'p': p, 'uid': u, 'act': e[2] == 'act'})
    elif op == 'move':
        s.events.append(('eff', p, f['uid'], op, 1))
        s.tokens[a[1]][p] -= 1
        s.tokens[a[2]][p] += 1
        f['i'] += 1
        _push_action(s, p, a[2], meta=False)
    elif op == 'return':
        s.events.append(('eff', p, f['uid'], op, 1))
        s.tokens[a[1]][p] -= 1
        pl.supply += 1
        if s.cfg.return_pay:
            pl.money += s.cfg.token_value
        f['i'] += 1
    elif op == 'consult':
        s.events.append(('eff', p, f['uid'], op, 1))
        f['i'] += 1
        _push_action(s, p, a[1], meta=False)
    # ---- paying for a purchase ----
    elif op == 'pay_tok':
        s.tokens[a[1]][p] -= 1
        pl.supply += 1
        f['rem'] = max(0, f['rem'] - s.cfg.token_value)
        f['i'] += 1
    elif op == 'keep_tok':
        f['i'] += 1
    elif op == 'track':
        pl.track -= a[1]
        cash = f['rem'] - a[1]
        from_money = min(cash, pl.money)
        pl.money -= from_money
        cash -= from_money
        for g in ('R', 'G', 'W'):                  # only when goods_as_money allows it
            use = min(cash, pl.get(g))
            pl.add(g, -use)
            cash -= use
        assert cash == 0
        f['rem'] = 0
        s.stack.pop()
    # ---- recall ----
    elif op in ('rtake', 'rleave'):
        if op == 'rtake':
            f['take'].append(a[1])
        f['i'] += 1
        if f['i'] == len(f['cands']):
            s.stack.pop()
            left = [u for u in f['cands'] if u not in f['take']]
            s.events.append(('rpick', p, s.round, len(f['take']), len(left), sum(s.tokens[u][p] for u in left)))
            _recall_go(s, p, f['take'])
    elif op == 'keep':
        s.events.append(('rkeep', p, s.round, a[1], pl.track))
        pl.money += pl.track - a[1]
        pl.track = a[1]
        s.stack.pop()
    elif op == 'resolve':
        f['pending'].remove(a[1])
        if not f['pending']:
            s.stack.pop()
        eff = tuple(e for e in s.cards[a[1]].recall if e[0] != 'keep_track')
        s.stack.append({'k': 'ab', 'p': p, 'uid': a[1], 'eff': eff, 'i': 0, 'meta': True})
    elif op in ('fran', 'xfran'):
        for r, v in fran_cost(s, a[1]).items():
            pl.add(r, -v)
            if r == 'W':
                pl.spent_W += v
        if op == 'xfran':
            pl.money -= _space_fee(s, a[1], f['eff'][f['i']][1])
        pl.tableau.remove(a[1])
        pl.franchised.append(a[1])
        if s.cfg.fran_returns_tokens and s.tokens[a[1]][p]:   # the card leaves play: its tokens come home
            pl.supply += s.tokens[a[1]][p]
            if s.cfg.return_pay:
                pl.money += s.tokens[a[1]][p] * s.cfg.token_value
            s.tokens[a[1]][p] = 0
        if op == 'xfran':
            how = 'space'
        elif f['k'] in FREE_FRAN_AT:             # config.free_franchise: the frame stays, like the free Recall
            how = FREE_FRAN_AT[f['k']]
            s.fran_done = True
        else:
            how = 'turn' if f['k'] == 'tfran' else 'recall'
        s.events.append(('fran', p, a[1], s.round, how, s.turns))
        _after_fran(s, p)
        if f['k'] == 'tfran':
            s.stack.pop()
    elif op == 'done':
        if f['k'] == 'more_buy':
            f['left'] = 0                        # the frame closes itself and makes the owed refills
        else:
            s.stack.pop()
    else:
        raise RuntimeError(f'unhandled action {a}')


# ======================================================================================
# Scoring
# ======================================================================================

def score_player(s: State, p: int) -> dict:
    pl = s.players[p]
    by_type: dict[str, list] = {}                    # type -> [(Block slot, ★)] (blocks.py)
    starters = 0
    flat = 0
    for u in pl.franchised:
        d = s.cards[u]
        if d.tier == -1:
            starters += 1
        elif d.type == '—':                 # untyped drafted starting card: flat points, no set
            starters += 1
            flat += d.points
        else:
            by_type.setdefault(d.type, []).append((blocks.slot(d), d.points))
            if ('double_set',) in d.end:             # Farm Co-op F: counts as two for its set's size
                by_type[d.type].append((0, 0))
    franchise = blocks.total(by_type, s.cfg) * s.cfg.franchise_points_mult
    if s.cfg.franchise_rounding == 'half_even':      # v5 and earlier: the total rounded once (Python's round)
        franchise = int(round(franchise))
    elif franchise == int(franchise):                # 'none' (v6 testing): fractional points allowed
        franchise = int(franchise)
    starter_pts = sum(1 for u in pl.franchised if s.cards[u].tier == -1) * s.cfg.starter_franchise_points + flat
    end = 0
    end_cards = pl.franchised if s.cfg.end_abilities == 'franchised' else pl.tableau
    for u in end_cards:
        for e in s.cards[u].end:
            if e[0] == 'end_per':
                end += _end_per(pl, e)
            elif e[0] == 'end_types':
                n_types = len(by_type)
                end += e[1] * (min(n_types, e[2]) if len(e) > 2 else n_types)
            elif e[0] == 'end_largest':
                end += e[1] * max((len(v) for v in by_type.values()), default=0)
    money_total = pl.money + (pl.R + pl.G + pl.W) * s.cfg.goods_to_money
    money = money_total // s.cfg.money_per_point
    total = pl.pts + franchise + end + money + starter_pts + pl.space_pts
    return {'total': total, 'franchise': franchise, 'recall_pts': pl.pts, 'end': end, 'space_pts': pl.space_pts,
            'money': money, 'starter': starter_pts, 'max_track': pl.max_track,
            'max_goods': pl.max_goods, 'max_end_goods': pl.max_end_goods, 'max_money': pl.max_money,
            'dropped': pl.dropped, 'max_R': pl.max_R, 'max_G': pl.max_G, 'max_W': pl.max_W,
            'end_R': pl.R, 'end_G': pl.G, 'end_W': pl.W, 'made_W': pl.made_W, 'spent_W': pl.spent_W,
            'n_franchised': sum(1 for u in pl.franchised if s.cards[u].tier > 0),
            'starters_franchised': sum(1 for u in pl.franchised if s.cards[u].tier < 0),
            'n_owned': len(pl.tableau),
            'largest_set': max((len(v) for v in by_type.values()), default=0)}


def card_shares(s: State, p: int) -> list:
    """[[uid, franchise points, End points]] for each card that scores at the end for player p: a typed card's
    share of its set's franchise points is its ★ x the set's size (x franchise_points_mult), an untyped starting
    card scores its ★ flat; End points are the card's own End abilities. The shares add up to score_player's
    franchise + starter and end."""
    pl = s.players[p]
    size: dict[str, int] = {}
    for u in pl.franchised:
        d = s.cards[u]
        if d.tier != -1 and d.type != '—':
            size[d.type] = size.get(d.type, 0) + (2 if ('double_set',) in d.end else 1)
    end_cards = pl.franchised if s.cfg.end_abilities == 'franchised' else pl.tableau
    in_block = {}                                    # v7 Blocks: each card's share is ★ x its Block's count
    caps = blocks.caps_of(s.cfg)
    if caps is not None:
        by_type, uids = {}, {}
        for u in pl.franchised:
            d = s.cards[u]
            if d.tier != -1 and d.type != '—':
                by_type.setdefault(d.type, []).append((blocks.slot(d), d.points))
                uids.setdefault(d.type, []).append(u)
        arrange = blocks.best_commit if s.cfg.franchise_commit else blocks.best
        for blk in arrange(by_type, s.cfg.wild_type, caps, arrange=True)[1]:
            for t, k in blk:
                in_block[uids[t][k]] = len(blk)
    out = {}
    for u in pl.franchised:
        d = s.cards[u]
        if d.tier == -1:
            share = s.cfg.starter_franchise_points
        elif d.type == '—':
            share = d.points
        elif caps is not None:
            share = d.points * in_block[u] * s.cfg.franchise_points_mult
        else:
            share = d.points * size[d.type] * s.cfg.franchise_points_mult
        out[u] = [u, share, 0]
    for u in end_cards:
        v = 0
        for e in s.cards[u].end:
            if e[0] == 'end_per':
                v += _end_per(s.players[p], e)
            elif e[0] == 'end_types':
                v += e[1] * (min(len(size), e[2]) if len(e) > 2 else len(size))
            elif e[0] == 'end_largest':
                v += e[1] * max(size.values(), default=0)
        if v:
            out.setdefault(u, [u, 0, 0])[2] = v
    return list(out.values())


def final_scores(s: State) -> dict:
    per = [score_player(s, p) for p in range(s.cfg.num_players)]
    best = max(x['total'] for x in per)
    return {'scores': per, 'winners': [p for p, x in enumerate(per) if x['total'] == best],
            'rounds': s.round, 'turns': s.turns, 'end_reason': s.end_reason,
            'table_peak': dict(zip(('R', 'G', 'W', '$'), s.table_peak)),
            'card_shares': [[p] + x for p in range(s.cfg.num_players) for x in card_shares(s, p)]}


def _pair_uids(s: State, i: int) -> tuple:
    """Cards of starting pair i, also after it has been taken (for logs)."""
    return s.pairs_offered[i] if i < len(s.pairs_offered) else ()


_GOOD_NAMES = {'R': 'Red', 'G': 'Green', 'W': 'White', '$': 'money'}


def describe(s: State, a: tuple) -> str:
    """Human-readable action, for logs and the text interface."""
    name = lambda u: s.cards[u].name
    op = a[0]
    table = {
        'place': lambda: f'place a bid token on {name(a[1])}',
        'blind': lambda: f'blind draw from tier {a[1]}',
        'buy': lambda: f'buy {name(a[1])}',
        'recall': lambda: 'Recall',
        'own': lambda: f'use your {name(a[1])}',
        'n': lambda: f'convert {a[1]} time(s)',
        'sell': lambda: f'sell your {_GOOD_NAMES.get(a[1], a[1])}',
        'ptsall': lambda: 'turn into points: ' + ', '.join(_GOOD_NAMES.get(r, r) for r in a[1]),
        'evyes': lambda: 'yes, take the event offer',
        'evno': lambda: 'no, pass on the event offer',
        'hdrop': lambda: f'discard 1 {_GOOD_NAMES.get(a[1], a[1])} (over the hold limit)',
        'fbid': lambda: f'place a token on {name(a[1])} (no action, no track)',
        'pact': lambda: f'place a token on {name(a[1])} and take its action',
        'pay_tok': lambda: f'pay with your token on {name(a[1])}',
        'keep_tok': lambda: f'keep your token on {name(a[1])}',
        'track': lambda: f'pay {a[1]} with track, the rest with money',
        'keep': lambda: f'keep {a[1]} track',
        'rtake': lambda: f'take back your token(s) on {name(a[1])}',
        'rleave': lambda: f'leave your token(s) on {name(a[1])}',
        'resolve': lambda: f'resolve {name(a[1])} Recall ability',
        'fran': lambda: f'franchise {name(a[1])}',
        'discard': lambda: f'discard {name(a[1])}',
        'pick': lambda: f'keep {name(a[1])}',
        'deck': lambda: f'reveal from tier {a[1]}',
        'launch': lambda: f'put the top tier {a[1]} card into the market',
        'move': lambda: f'move token {name(a[1])} -> {name(a[2])}',
        'return': lambda: f'return token from {name(a[1])}',
        'consult': lambda: f'take the action of {name(a[1])}',
        'pair': lambda: 'take starting pair: ' + ' + '.join(name(u) for u in _pair_uids(s, a[1])),
        'refill': lambda: f'refill the market from tier {a[1]}',
        'sdrop': lambda: f'give up {name(a[1])}',
        'keep_pair': lambda: 'keep your starting pair',
        'swap': lambda: 'swap your pair for ' + ' + '.join(name(u) for u in s.starter_pairs[a[1]]),
        'claim': lambda: f'put a bid token on {name(a[1])}',
        'xfran': lambda: f'franchise {name(a[1])} (extra, paying the fee)',
    }
    return table[op]() if op in table else {'skip': 'skip', 'end': 'end turn', 'take': 'take it',
                                            'done': 'done', 'noclaim': 'no token',
                                            'pass': 'pass (nothing else to do)'}.get(op, str(a))
