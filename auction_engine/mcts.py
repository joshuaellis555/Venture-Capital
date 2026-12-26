"""Information-set MCTS agent (single-observer ISMCTS with determinization).

Hidden information is the order of the three decks, plus (at setup) other players' hands, the
identity of cards others discarded face down, and other players' starting-card hands. Each iteration:
  1. determinize: copy the real state and resample everything the acting player cannot see
     (engine.determinize);
  2. select down the shared tree with UCB, counting a child as "available" only when its
     action is legal in this determinization (the ISMCTS availability fix);
  3. expand one untried action;
  4. roll out with the greedy bot for `horizon` rounds, then score the position with
     `estimate()` (or the true final scores if the game ended);
  5. back up a reward for every player; each node stores the reward of the player who chose it.

Opponents inside the tree are modelled as players maximising their own reward (max^n style).
(v5.1) The earlier leak, seeing other players' setup hands and discards, is closed.

Tree reuse (`reuse`): 'none' builds a fresh tree for every decision; 'own' keeps this agent's
tree and follows it along the moves actually played (including other seats' moves);
'shared' does the same with one tree shared by every agent in the game that asks for it.
The runner must call agent.observe(step, action) after every applied action.

Budget: `iters` iterations for the big decisions (main action, owned-card use, extra buys,
franchising) and `iters * sub_frac` for small ones (conversion counts, payment, Recall order).

v5.2 upgrades, each its own switch (agent spec 'mcts:ITERS:HORIZON:REUSE:FLAGS', FLAGS any of 'feolbrg'):
  f  feasibility estimate: estimate() stops crediting held franchises the player cannot pay for
     before the end (goods on hand plus a projection of goods still to come, given to held cards
     in order of value) or has no franchise opportunity left for (one per turn under turn_only).
  e  endgame: from the last ENDGAME_ROUNDS rounds on, rollouts play to the real end of the game.
  o  opening steps: setup decisions and the first OPENING_ROUNDS rounds get OPENING_MULT x iterations.
  l  opening lookahead: the same decisions use an OPENING_HORIZON-round lookahead.
  b  opening book: a progressive bias toward starting cards that did well in the v5.1 runs
     (book.STARTER_EDGE), fading as the choice gets real visits.
Dec 20 (v7):
  k  Block-aware playouts: the greedy rollout bot buys, franchises and places toward v7 franchise Blocks, with a
     little randomness (GreedyAgent blocks=True).
v5.4 (Nov 12):
  r  Recall engines (needs f): estimate() also values Recall conversions that turn goods into
     points, on owned cards and, under recall_market, on market cards you have a token on; the
     greedy rollout bot uses engine cards and Recalls to cash them in (GreedyAgent engine=True).
"""
from __future__ import annotations
import math
import random
import time

from . import blocks
from .agents import GreedyAgent, bot_points
from .values import held_value
from .engine import apply_action, determinize, passives, score_player, tokens_out, _count

MAJOR = frozenset({'main', 'pre', 'post', 'more_buy', 'tfran', 'fran', 'discard', 'spick', 'skeep', 'sswap'})
STARTER_FRAMES = frozenset({'spick', 'skeep', 'sswap'})

SPACE_ROUNDS = 3        # the search uses the points space (config.points_space) only in the last 3 rounds; the
                        # estimate undervalues early goods, so it cashed starting Green in for ★1 (v54_space,
                        # Nov 14: early users finished 8.3 below the table). A rule of thumb until v6's estimate.
ENDGAME_ROUNDS = 4      # 'e': rollouts play to the end from round max_rounds - 3 on
OPENING_ROUNDS = 2      # 'o' and 'l': setup plus rounds 1-2 count as the opening...
OPENING_MULT = 3        #      ...'o': 3x the iterations
OPENING_HORIZON = 4     #      ...'l': a 4-round lookahead
BOOK_VISITS = 300       # 'b': the book bias is halved once a choice has this many real visits


class TreeHolder:
    """Holds the current root of a reusable tree and follows it along the moves actually played."""
    __slots__ = ('node', 'last_step')

    def __init__(self):
        self.node = None
        self.last_step = -1

    def observe(self, step: int, action) -> None:
        if step == self.last_step:          # several agents may share this holder
            return
        self.last_step = step
        self.node = self.node.children.get(action) if self.node is not None else None


class Node:
    __slots__ = ('action', 'player', 'children', 'visits', 'avail', 'total', 'bias')

    def __init__(self, action, player, bias: float = 0.0):
        self.action = action
        self.player = player
        self.children = {}
        self.visits = 0
        self.avail = 1
        self.total = 0.0
        self.bias = bias


ESTIMATE = {
    'space_weight': 0.8,      # points space (config.points_space): weight on converting leftovers at its rates
    'held_affordable': 0.9,   # weight on a held card's set value when its franchise is affordable now
    'held_unaffordable': 0.5, # ...and when it is not
    'use_weight': 0.5,        # weight on the credit for a held card's remaining uses
    'rounds_per_use': 3.0,    # an owned card gets used about once per this many rounds
    # feasibility estimate (flag 'f'), goods counted in Red-equivalents:
    'base_goods_per_turn': 1.0,   # what placements and the public spaces can add per turn, beyond owned cards
    'value_R': 1.0, 'value_G': 1.5, 'value_W': 4.0,
    # Recall-conversion engines (flag 'r', v5.4):
    'rounds_per_recall': 5.0,       # rounds between a player's Recalls when Recall is a main action
    'rounds_per_recall_free': 3.0,  # ...and when it is free (config.recall_free)
    'armed_weight': 0.9,            # a card with your token fires at the next Recall
    'future_weight': 0.6,           # each later Recall (the card must be used again first)
    'prod_weight': 0.6,             # share of future production that can feed conversions
    'engine_weight': 0.9,           # overall weight on the engine's points
}

_YIELD = {}


def _goods_yield(d) -> float:
    """Red-equivalents a card's Action and Recall gains produce per use (conversions not counted)."""
    hit = _YIELD.get(id(d))                    # keyed by the card itself: tunings share names
    if hit is None or hit[0] is not d:
        y = sum(e[1].get(k, 0) * ESTIMATE['value_' + k]
                for e in d.action + d.recall if e[0] == 'gain' for k in ('R', 'G', 'W'))
        hit = _YIELD[id(d)] = (d, y)
    return hit[1]


def estimate(s, p: int, feasible: bool = False, engine: bool = False) -> float:
    """Rough expected final score for player p from a mid-game position (v5 version).

    current score
    + cash still on the board (tokens, track) at the money-scoring rate (0 under no-money rules)
    + held franchisable cards: their marginal set value, weighted by whether the goods to
      franchise them are in hand (the v4 version counted every held card at half value, which
      pushed the agent to franchise immediately)
    + held cards' remaining ability uses × their estimated surplus per use

    feasible=True (v5.2, flag 'f'): a held card keeps its value only if it can still be paid for
    before the end. Goods on hand go to held cards in order of value (affordable: full weight);
    a card that is short draws on the goods the player can still make in the turns left
    (base_goods_per_turn plus their owned cards' gains; reduced weight); a card the projection
    can't cover gets nothing. Under one franchise per turn, at most (rounds left) cards count.

    engine=True (v5.4, flag 'r', needs feasible): also values Recall conversions that turn goods
    into points (Salon, Studio, Curio Shop, ...), fed by the goods left after franchising; the
    player takes the better of franchising those cards or keeping them as an engine. See
    _engine_value.
    """
    from .engine import fran_cost
    sc = score_player(s, p)
    pl = s.players[p]
    cfg = s.cfg
    pending = (tokens_out(s, p) * cfg.token_value + pl.track) / cfg.money_per_point

    by_type = {}
    for u in pl.franchised:
        d = s.cards[u]
        if d.franchisable and d.type != '—':
            by_type.setdefault(d.type, []).append((blocks.slot(d), d.points))   # (Block slot, ★)
            if ('double_set',) in d.end:             # Farm Co-op F: counts twice for its set's size
                by_type[d.type].append((0, 0))

    goods = {'R': pl.R, 'G': pl.G, 'W': pl.W}
    if cfg.hold_limit:                               # config.hold_limit: goods over the limit will be discarded at
        over = sum(goods.values()) - cfg.hold_limit  # the end of the turn, so they're worth nothing (Red goes first)
        for k in ('R', 'G', 'W'):
            if over <= 0:
                break
            cut = min(goods[k], over)
            goods[k] -= cut
            over -= cut
    held = 0.0
    rounds_left = max(0, cfg.max_rounds - s.round + 1)
    uses_left = rounds_left / ESTIMATE['rounds_per_use']
    cands = []
    for u in pl.tableau:
        d = s.cards[u]
        held += ESTIMATE['use_weight'] * held_value(d, lambda c, a, u=u: _count(s, p, u, c, a)) * uses_left
        if d.franchisable or (d.tier == -1 and cfg.starter_franchise_points):
            cands.append(u)
    if feasible:
        cands.sort(key=lambda u: -bot_points(s, s.cards[u]))

    def marginal(d) -> float:
        if d.tier == -1:
            return cfg.starter_franchise_points
        if d.type == '—':
            return d.points + _end_value(d, by_type)
        if cfg.franchise_blocks:                     # v7 Blocks: the change in the best arrangement's total
            before = blocks.total(by_type, cfg)
            by_type.setdefault(d.type, []).append((blocks.slot(d), d.points))
            return (blocks.total(by_type, cfg) - before) * cfg.franchise_points_mult
        v = by_type.setdefault(d.type, [])
        before = len(v) * sum(x[1] for x in v)
        v.append((blocks.slot(d), d.points))
        if ('double_set',) in d.end:
            v.append((0, 0))
        return (len(v) * sum(x[1] for x in v) - before) * cfg.franchise_points_mult

    if not feasible:
        for u in cands:
            d = s.cards[u]
            cost = fran_cost(s, u)
            ok = all(goods.get(k, 0) >= v for k, v in cost.items())
            if ok:                                   # earmark these goods for this card
                for k, v in cost.items():
                    goods[k] -= v
            w = ESTIMATE['held_affordable'] if ok else ESTIMATE['held_unaffordable']
            held += w * marginal(d)
        return sc['total'] + pending + held

    rate = ESTIMATE['base_goods_per_turn'] + sum(
        _goods_yield(s.cards[u]) for u in pl.tableau) / ESTIMATE['rounds_per_use']
    budget0 = rate * rounds_left
    if s.event_deck:                                 # config.event_deck: expected goods from events still to come
        budget0 += sum(event_value(s.event_defs[k][1]) for k in s.event_deck)
    goods0 = dict(goods)
    space = _space_rates(s)

    def floor(g) -> float:
        """Points the points space would give for the money and goods left over."""
        if not space:
            return 0.0
        rates, gains = space
        v = pl.money / rates['$'] * gains['$'] + sum(g.get(k, 0) / rates[k] * gains[k] for k in ('R', 'G', 'W'))
        return ESTIMATE['space_weight'] * v

    def franchise_route(cands_used):
        """Held franchise value, plus the goods and production left over."""
        g, budget, val = dict(goods0), budget0, 0.0
        types_saved = {k: list(v) for k, v in by_type.items()}
        slots = rounds_left if cfg.franchise_mode == 'turn_only' else len(cands_used)
        for u in cands_used:
            if slots <= 0:
                break
            d = s.cards[u]
            cost = fran_cost(s, u)
            if all(g.get(k, 0) >= v for k, v in cost.items()):
                for k, v in cost.items():
                    g[k] -= v
                w = ESTIMATE['held_affordable']
            else:
                short = sum(max(0, v - g.get(k, 0)) * ESTIMATE['value_' + k] for k, v in cost.items())
                if short > budget:
                    continue                             # can't be paid for before the end
                budget -= short
                for k, v in cost.items():
                    g[k] = max(0, g.get(k, 0) - v)
                w = ESTIMATE['held_unaffordable']
            val += w * marginal(d)
            slots -= 1
        by_type.clear()
        by_type.update(types_saved)                  # marginal() appends; restore for the next route
        return val, g, budget

    if not engine:
        val, g, _ = franchise_route(cands)
        return sc['total'] + pending + held + val + floor(g)

    # flag 'r': Recall-conversion engines. Route A franchises every card as before; route B keeps
    # the cards whose Recall turns goods into points and feeds them instead. Market cards you have
    # a token on count in both routes when their Recall abilities fire (config.recall_market).
    eng = [u for u in pl.tableau if _pts_convs(s.cards[u])]
    market = [u for u in s.market if cfg.recall_market and s.tokens[u][p] > 0 and _pts_convs(s.cards[u])]
    n_rc = rounds_left / ESTIMATE['rounds_per_recall_free' if cfg.recall_free else 'rounds_per_recall']
    ps = passives(s, p)
    bonus, bmin = _showroom_bonus(ps)
    val_a, g_a, b_a = franchise_route(cands)
    val_a += max(_engine_value(s, p, [], market, g_a, b_a, n_rc, bonus, bmin), floor(g_a))
    if not eng:
        return sc['total'] + pending + held + val_a
    eng_set = set(eng)
    val_b, g_b, b_b = franchise_route([u for u in cands if u not in eng_set])
    val_b -= sum(ESTIMATE['use_weight'] * held_value(s.cards[u], lambda c, a, u=u: _count(s, p, u, c, a)) * uses_left
                 for u in eng)
    val_b += max(_engine_value(s, p, eng, market, g_b, b_b, n_rc, bonus, bmin), floor(g_b))
    return sc['total'] + pending + held + max(val_a, val_b)


# config.event_deck: rough value of an unflipped event in Red-equivalents (goods the player gains)
EVENT_VALUE = {'red': 1.0, 'green': 1.5, 'money': 0.75, 'buy_red': 0.1, 'buy_green': 0.3, 'white': 4.0}


def event_value(effect) -> float:
    """Rough value of an unflipped event, in Red-equivalents. The v5 events keep their hand values; other
    events (v6 sheet tunings) get a generic one until the effect-based heuristic."""
    from .values import event_value_re
    return event_value_re(effect)


def _event_by_effect():
    from .cards import EVENTS
    return {repr(e[1]): EVENT_VALUE[k] for k, e in EVENTS.items() if k in EVENT_VALUE}


_EVENT_BY_EFFECT = _event_by_effect()


def _space_rates(s):
    """The points space's rates if it is in this game, else None (cached per card tuple)."""
    hit = _SPACE_CACHE.get(id(s.cards))
    if hit is None or hit[0] is not s.cards:
        e = next((e for d in s.cards if d.tier == 0 for e in d.action if e[0] == 'pts_all'), None)
        from .cardtext import pts_gains
        hit = _SPACE_CACHE[id(s.cards)] = (s.cards, (dict(e[1]), pts_gains(e)) if e else None)
    return hit[1]


_SPACE_CACHE = {}


_PTS_CONVS = {}


def _pts_convs(d) -> tuple:
    """A card's Recall conversions that make points: ((inputs, pts, limit), ...)."""
    hit = _PTS_CONVS.get(id(d))                # keyed by the card itself: tunings share names
    if hit is None or hit[0] is not d:
        c = tuple((e[1], e[2]['pts'], e[3]) for e in d.recall
                  if e[0] == 'conv' and e[2].get('pts', 0) > 0 and set(e[1]) <= {'R', 'G', 'W'})
        hit = _PTS_CONVS[id(d)] = (d, c)
    return hit[1]


BONUS_PTS = 1.0          # Showroom A: ★1 per card that made points, per Recall
BONUS_RED_PTS = 1.5      # Showroom F: ★1 and 1 Red (a Red is worth about half a ★ through the Gallery conversions)


def _showroom_bonus(ps) -> tuple:
    """(bonus per card that made points per Recall, the ★ a card must make per Recall to earn it).
    Showroom G and H (Dec 3) pay only after an ability that made ★2 or more."""
    if 'pts_bonus' in ps:
        return BONUS_PTS, 0
    if 'pts_after_red' in ps:
        return BONUS_RED_PTS, 0
    if 'pts_after2_red' in ps:
        return BONUS_RED_PTS, 2
    if 'pts_after2' in ps:
        return BONUS_PTS, 2
    return 0.0, 0


def _engine_value(s, p, owned, market, goods, budget, n_rc, bonus, bmin=0) -> float:
    """Points the Recall conversions on these cards can still make (flag 'r').

    Each card fires at a Recall only if your token is on it. A card that already has your token
    ("armed") fires at the next Recall (weight armed_weight); an owned card also fires at the later
    Recalls (n_rc in all, weight future_weight each). Market cards fire once, only if armed.
    Goods come from what's on hand after franchising (goods), then from the production left
    (budget, Red-equivalents, weight prod_weight). Best points per Red-equivalent goes first.
    """
    E = ESTIMATE
    if n_rc <= 0 and not any(s.tokens[u][p] for u in owned + market):
        return 0.0
    convs = []                                 # (pts per Red-equivalent, inputs, pts, slots, card)
    for u in owned + market:
        armed = s.tokens[u][p] > 0
        fires = (E['armed_weight'] if armed else 0.0)
        if u in owned:
            fires += E['future_weight'] * max(0.0, n_rc - (1 if armed else 0))
        if fires <= 0:
            continue
        for inp, pts, limit in _pts_convs(s.cards[u]):
            cost = sum(v * E['value_' + k] for k, v in inp.items())
            convs.append((pts / cost, inp, pts, fires * (limit if limit else 99), u, fires))
    convs.sort(key=lambda c: -c[0])
    g = dict(goods)
    b = budget * E['prod_weight']
    val = 0.0
    used = {}
    made = {}                                  # ★ per card over all its fires (for bmin)
    for _, inp, pts, slots, u, fires in convs:
        n = 0.0
        while n < slots - 1e-9:
            step = min(1.0, slots - n)
            short = sum(max(0.0, v - g.get(k, 0)) * E['value_' + k] for k, v in inp.items())
            if short > b + 1e-9:
                break
            b -= short * step
            for k, v in inp.items():
                g[k] = max(0.0, g.get(k, 0) - v * step)
            n += step
        if n > 0:
            val += n * pts
            used[u] = max(used.get(u, 0.0), fires)
            made[u] = made.get(u, 0.0) + n * pts
    if bonus:                                  # Showroom: ★1 more for each card that made points, per Recall
        if bmin:                               # G, H: only cards making ★bmin or more per fire
            used = {u: f for u, f in used.items() if made[u] >= bmin * f - 1e-9}
        val += bonus * sum(used.values())       # (F: ★1 and 1 Red, the Red counted as BONUS_RED_PTS - 1)
    return E['engine_weight'] * val


def _end_value(d, by_type) -> float:
    """Value of a held card's End abilities if it were franchised with the current sets."""
    v = 0
    for e in d.end:
        if e[0] == 'end_types':
            v += e[1] * (min(len(by_type), e[2]) if len(e) > 2 else len(by_type))
        elif e[0] == 'end_largest':
            v += e[1] * max((len(x) for x in by_type.values()), default=0)
    return v


CLIMB = (0.5, 0.4, 0.1, 100.0)   # flag 'g': weights of winning, beating each rival, own score; score for the top of the scale


def parse_climb(text) -> tuple:
    """'0.5/0.35/0.15[/100]' -> (0.5, 0.35, 0.15, 100.0); None -> CLIMB."""
    if not text:
        return CLIMB
    w = [float(x) for x in text.split('/')]
    if len(w) not in (3, 4):
        raise ValueError(f'climb weights are WIN/RIVALS/OWN[/SCALE]: {text}')
    return tuple(w) if len(w) == 4 else (w[0], w[1], w[2], CLIMB[3])


def rewards(s, scale: float = 8.0, feasible: bool = False, engine: bool = False, climb=None) -> list:
    """Reward in [0, 1] per player: 0.5 + 0.5*tanh(lead over the best rival / scale).
    Mixes winning with margin, which is less noisy than win/loss in a 4-player game.

    climb=(win, rivals, own, scale) weights (flag 'g', Nov 16; None = off): a player far behind the leader got the
    same near-zero reward for every move and stopped trying (players at 20 or below fell behind early, then scored 0.5 a round and sat on money). Here the
    reward also counts beating each rival (the same curve per rival, averaged) and the player's own score, so
    climbing from 4th to 3rd, or simply scoring more, still matters when winning is out of reach."""
    n = s.cfg.num_players
    vals = ([x['total'] for x in s.result['scores']] if s.done
            else [estimate(s, p, feasible, engine) for p in range(n)])
    out = []
    for p in range(n):
        best_other = max(vals[q] for q in range(n) if q != p)
        w = 0.5 + 0.5 * math.tanh((vals[p] - best_other) / scale)
        if climb:
            pair = 0.0
            for q in range(n):
                if q != p:
                    pair += 0.5 + 0.5 * math.tanh((vals[p] - vals[q]) / scale)
            pair = pair / (n - 1)
            own = min(1.0, max(0.0, vals[p] / climb[3]))
            w = climb[0] * w + climb[1] * pair + climb[2] * own
        out.append(w)
    return out


def _book_bias(s, a) -> float:
    """Opening-book prior for a starting-card decision, on the reward scale (about ±0.1)."""
    from .book import STARTER_EDGE
    edge = lambda u: STARTER_EDGE.get(s.cards[u].name, 0.0)
    k = a[0]
    if k == 'sdrop':                       # deal 3 keep 2: giving up a strong card is bad
        x = -edge(a[1])
    elif k == 'pair':
        x = sum(edge(u) for u in s.starter_pairs[a[1]])
    elif k == 'swap':
        x = sum(edge(u) for u in s.starter_pairs[a[1]]) - sum(edge(u) for u in s.held_pairs.get(s.actor, []))
    else:
        x = 0.0
    return 0.5 * math.tanh(x / 8.0)


def lock_filter(s, options: list) -> list:
    """The lockout test bot (Dec 1, 'lock-mcts:...'): it never Recalls while anything else is legal. On its main
    action it bids on every typed market card it hasn't bid on yet first, then places on public spaces (each
    placement raises its track, so the price of every card it holds), and buys only when it can't place; the
    search picks within that step. Free franchises stay open. A test of whether one player can hold the market."""
    opts = [a for a in options if a[0] != 'recall'] or list(options)
    if s.stack[-1]['k'] != 'main':
        return opts
    fran = [a for a in opts if a[0] == 'fran']
    for keep in (lambda a: a[0] == 'place' and s.cards[a[1]].tier > 0,
                 lambda a: a[0] == 'place',
                 lambda a: a[0] == 'buy'):
        pick = [a for a in opts if keep(a)]
        if pick:
            return pick + fran
    return opts


def _prune(s, legal: list) -> list:
    """Search-side filter (not a rule): no points-space conversions before the last SPACE_ROUNDS rounds."""
    if s.round > s.cfg.max_rounds - SPACE_ROUNDS or not any(a[0] == 'ptsall' for a in legal):
        return legal
    return [a for a in legal if a[0] != 'ptsall']


class MCTSAgent:
    name = 'mcts'
    lock = False                # lockout test bot (agents.make_agent 'lock-mcts:...'): see lock_filter

    def __init__(self, seed: int = 0, iters: int = 200, horizon: int = 1, c: float = 0.7,
                 sub_frac: float = 0.25, reuse: str = 'none', holder: TreeHolder | None = None,
                 flags: str = '', climb_weights: str | None = None):
        bad = set(flags) - set('feolbrgk')
        if bad:
            raise ValueError(f'unknown MCTS flags: {"".join(sorted(bad))} (use any of f, e, o, l, b, r, g, k)')
        self.feasible, self.endgame, self.opening, self.lookahead, self.book = (x in flags for x in 'feolb')
        self.engine = 'r' in flags
        self.climb = parse_climb(climb_weights) if 'g' in flags else None
        if climb_weights and 'g' not in flags:
            raise ValueError('climb weights need flag g')
        if self.engine and not self.feasible:
            raise ValueError("MCTS flag r (Recall engines) needs flag f")
        self.rng = random.Random(seed)
        self.reuse = reuse
        self.holder = holder if holder is not None else (TreeHolder() if reuse != 'none' else None)
        self.policy = GreedyAgent(seed + 7919, engine=self.engine, blocks='k' in flags)
        self.iters, self.horizon, self.c, self.sub_frac = iters, horizon, c, sub_frac
        self.decisions = 0          # instrumentation for calibration
        self.iterations = 0
        self.seconds = 0.0

    def act(self, state, options):
        if self.lock:
            options = lock_filter(state, options)
        options = _prune(state, options)
        if len(options) == 1:
            return options[0]
        t0 = time.perf_counter()
        big = state.stack[-1]['k'] in MAJOR
        n = self.iters if big else max(8, int(self.iters * self.sub_frac))
        root = self.holder.node if self.holder is not None and self.holder.node is not None else Node(None, None)
        horizon = self.horizon
        if not state.started or state.round <= OPENING_ROUNDS:
            if self.opening and big:
                n *= OPENING_MULT
            if self.lookahead:
                horizon = max(horizon, OPENING_HORIZON)
        stop_round = state.round + horizon
        if self.endgame and state.round > state.cfg.max_rounds - ENDGAME_ROUNDS:
            stop_round = math.inf
        feasible, book = self.feasible, self.book
        rng = self.rng
        me = state.actor
        for _ in range(n):
            s = state.clone(light=True)
            determinize(s, me, rng)
            node, path = root, []
            # selection / expansion
            while not s.done:
                legal = options if self.lock and not path else _prune(s, s.options)
                untried = [a for a in legal if a not in node.children]
                for a in legal:
                    ch = node.children.get(a)
                    if ch is not None:
                        ch.avail += 1
                if untried:
                    a = rng.choice(untried)
                    child = Node(a, s.actor, _book_bias(s, a)
                                 if book and s.stack[-1].get('k') in STARTER_FRAMES else 0.0)
                    node.children[a] = child
                    apply_action(s, a)
                    path.append(child)
                    break
                logs = self.c
                best, best_v = None, -1.0
                for a in legal:
                    ch = node.children[a]
                    v = ch.total / ch.visits + logs * math.sqrt(math.log(ch.avail) / ch.visits)
                    if ch.bias:
                        v += ch.bias * BOOK_VISITS / (BOOK_VISITS + ch.visits)
                    if v > best_v:
                        best, best_v = ch, v
                apply_action(s, best.action)
                path.append(best)
                node = best
            # rollout
            pol = self.policy
            while not s.done and s.round < stop_round:
                apply_action(s, pol.act(s, s.options))
            r = rewards(s, feasible=feasible, engine=self.engine, climb=self.climb)
            for nd in path:
                nd.visits += 1
                nd.total += r[nd.player]
        if self.holder is not None:
            self.holder.node = root
        self.decisions += 1
        self.iterations += n
        self.seconds += time.perf_counter() - t0
        choices = [root.children[a] for a in options if a in root.children]
        return max(choices, key=lambda ch: ch.visits).action

    def observe(self, step: int, action) -> None:
        if self.holder is not None:
            self.holder.observe(step, action)
