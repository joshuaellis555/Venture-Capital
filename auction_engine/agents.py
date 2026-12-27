"""Players. Every agent has the same interface, so humans, scripted bots,
MCTS and RL policies plug in the same way:

    agent.act(state, legal_actions) -> one of legal_actions

Agents must not read state.decks order (that is hidden information).
"""
from __future__ import annotations
import random

from .engine import _fran_ok, describe, price, tokens_out


class RandomAgent:
    name = 'random'

    def __init__(self, seed: int = 0):
        self.rng = random.Random(seed)

    def act(self, state, options):
        return self.rng.choice(options)


class RandomKindAgent(RandomAgent):
    """Uniform over action *kinds* first (place / blind / buy / recall / ...), then within the kind.
    Plain uniform play almost never Recalls, because Recall is one option among ~15."""
    name = 'random_kind'

    def act(self, state, options):
        kinds = sorted({a[0] for a in options})
        k = self.rng.choice(kinds)
        return self.rng.choice([a for a in options if a[0] == k])


REF_MULT = 1.5   # the v5 franchise multiplier: the bots' hand-tuned constants assume printed ★ scored at x1.5


def bot_points(s, d) -> float:
    """A card's ★ on the scale the bots' hand-tuned constants assume (v5: printed ★, scored x1.5). Under v6
    the sheet prints the scored value and the multiplier is 1.0, so the same card gets the same number and the
    bots play the same. Untyped cards score flat either way. (Replaced by the effect-based heuristic.)"""
    if d.type == '—' or d.tier == -1:
        return d.points
    return d.points * s.cfg.franchise_points_mult / REF_MULT


def _types_of(s, p, tableau: bool) -> dict:
    """{type: [(Block slot, ★)]} of p's franchised cards (and, with tableau, the typed cards p holds), in order."""
    from . import blocks
    pl = s.players[p]
    by_type = {}
    for u in (list(pl.franchised) + list(pl.tableau)) if tableau else pl.franchised:
        d = s.cards[u]
        if d.franchisable and d.type != '—':
            by_type.setdefault(d.type, []).append((blocks.slot(d), d.points))
    return by_type


def block_gain(s, by_type: dict, d) -> float:
    """What card d adds to a franchise score under v7 Blocks (the change in the best arrangement's total), on the
    bot_points scale. Untyped cards and v6 sets (no franchise_blocks) use bot_points."""
    from . import blocks
    if not s.cfg.franchise_blocks or d.type == '—' or d.tier == -1:
        return bot_points(s, d)
    before = blocks.total(by_type, s.cfg)
    after = dict(by_type)
    after[d.type] = list(by_type.get(d.type, ())) + [(blocks.slot(d), d.points)]
    return (blocks.total(after, s.cfg) - before) * s.cfg.franchise_points_mult / REF_MULT


def _starter_value(s, d) -> float:
    from .values import held_value
    return held_value(d) + bot_points(s, d)


def _pts_card(d) -> bool:
    """Does this card's Recall turn goods into points?"""
    return any(e[0] == 'conv' and e[2].get('pts', 0) > 0 for e in d.recall)


def _ready_points(s, p) -> int:
    """Points a Recall right now would make from the cards carrying p's token, with the goods in hand."""
    pl = s.players[p]
    cards = [u for u in pl.tableau if s.tokens[u][p] > 0]
    if s.cfg.recall_market:
        cards += [u for u in s.market if s.tokens[u][p] > 0]
    g = {'R': pl.R, 'G': pl.G, 'W': pl.W}
    pts = 0
    for u in cards:
        for e in s.cards[u].recall:
            if e[0] != 'conv' or not e[2].get('pts', 0) or not set(e[1]) <= {'R', 'G', 'W'}:
                continue
            n = min(g[k] // v for k, v in e[1].items())
            if e[3]:
                n = min(n, e[3])
            for k, v in e[1].items():
                g[k] -= n * v
            pts += n * e[2]['pts']
    return pts


def _space_value(s, p, d) -> int:
    """Points p would get now from a points-space card d (0 for any other card)."""
    e = next((e for e in d.action if e[0] == 'pts_all'), None)
    if not e:
        return 0
    pl = s.players[p]
    from .cardtext import pts_gains
    g = pts_gains(e)
    return sum(pl.get(r) // rate * g[r] for r, rate in e[1].items())


class GreedyAgent(RandomAgent):
    """A crude scripted bot, used to measure pacing (not strength):
    franchise whenever possible (highest points first); buy whenever winning a typed card
    (best points-for-price first); Recall when low on tokens or when a franchise is affordable
    and franchising needs a Recall; otherwise place (80% on a market card, else blind draw).
    Converts toward Green/White/points as much as possible and never buys track; sells goods at the
    Wholesaler only in the last 2 rounds. Uses the points space (config.points_space) in the last 2
    rounds when it would give ★2 or more, converting everything; accepts every event offer.

    engine=True (v5.4, the rollout policy of MCTS flag 'r'): also plays Recall-conversion engines:
    uses an owned card whose Recall makes points first, bids with the Broker's Desk on a market card
    whose Recall makes points (when market cards fire), and Recalls as soon as the cards with its
    token can turn the goods in hand into ENGINE_READY or more points.

    blocks=True (Dec 20, the rollout policy of MCTS flag 'k'): plays toward v7 franchise Blocks. A card is worth
    what it adds to the best Block arrangement of the cards p holds and has franchised (block_gain; Admins wild),
    not its printed ★: buys and franchises go by that. Placing: with chance EPS_PLACE a random market card (as
    before), otherwise the card with the most (its held value + its Block gain, x WIN_SHARE if a rival's track is
    higher than p's on that card). Buys and franchises take a random option with chance EPS_PICK."""
    name = 'greedy'
    ENGINE_READY = 3
    EPS_PLACE = 0.25
    EPS_PICK = 0.1
    WIN_SHARE = 0.25

    def __init__(self, seed: int = 0, engine: bool = False, blocks: bool = False):
        super().__init__(seed)
        self.engine = engine
        self.blocks = blocks

    def act(self, state, options):
        s, rng = state, self.rng
        p = s.actor
        pl = s.players[p]
        f = s.stack[-1]
        kinds = {a[0] for a in options}
        if self.engine and 'recall' in kinds and _ready_points(s, p) >= self.ENGINE_READY:
            return ('recall',)
        if self.engine and 'own' in kinds:
            eng = [a for a in options if a[0] == 'own' and _pts_card(s.cards[a[1]])]
            if eng:
                return eng[0]
        if self.engine and 'fbid' in kinds and pl.supply > 1 and s.cfg.recall_market:
            eng = [a for a in options if a[0] == 'fbid' and _pts_card(s.cards[a[1]])]
            if eng:
                return eng[0]
        if 'evyes' in kinds:                           # event offers are priced at or below the market rate
            return ('evyes',)
        if 'ptsall' in kinds:                          # points space: cash everything in, but only near the end
            if s.round >= s.cfg.max_rounds - 1:
                return max((a for a in options if a[0] == 'ptsall'), key=lambda a: len(a[1]))
            return ('skip',)
        if 'fran' in kinds:
            fr = [a for a in options if a[0] == 'fran']
            if self.blocks:
                if rng.random() < self.EPS_PICK:
                    return rng.choice(fr)
                bt = _types_of(s, p, False)
                return max(fr, key=lambda a: block_gain(s, bt, s.cards[a[1]]))
            return max(fr, key=lambda a: bot_points(s, s.cards[a[1]]))
        if 'recall' in kinds and f['k'] != 'main':     # the free Recall (recall_free), offered outside main
            if pl.supply <= 1 and tokens_out(s, p) >= 4:
                return ('recall',)
            options = [a for a in options if a[0] != 'recall']
            kinds = {a[0] for a in options}
        if 'fbid' in kinds:                            # Broker's Desk upgrade: bid on the best card if tokens allow
            if pl.supply > 2:
                return max((a for a in options if a[0] == 'fbid'), key=lambda a: bot_points(s, s.cards[a[1]]))
            return ('skip',)
        if 'xfran' in kinds:
            best = max((a for a in options if a[0] == 'xfran'), key=lambda a: bot_points(s, s.cards[a[1]]))
            return best if s.round >= s.cfg.max_rounds - 2 else ('skip',)
        if 'claim' in kinds:
            return next(a for a in options if a[0] == 'claim') if pl.supply > 1 else ('noclaim',)
        if 'sdrop' in kinds:
            return min(options, key=lambda a: _starter_value(s, s.cards[a[1]]))
        if 'keep_pair' in kinds:
            held = sum(_starter_value(s, s.cards[u]) for u in s.held_pairs.get(p, []))
            best = max((a for a in options if a[0] == 'swap'),
                       key=lambda a: sum(_starter_value(s, s.cards[u]) for u in s.starter_pairs[a[1]]), default=None)
            if best and sum(_starter_value(s, s.cards[u]) for u in s.starter_pairs[best[1]]) > held:
                return best
            return ('keep_pair',)
        if 'pick' in kinds:
            return max(options, key=lambda a: bot_points(s, s.cards[a[1]]))
        if 'buy' in kinds:
            buys = [a for a in options if a[0] == 'buy' and s.cards[a[1]].tier > 0]
            if buys and self.blocks:
                if rng.random() < self.EPS_PICK:
                    return rng.choice(buys)
                bt = _types_of(s, p, True)
                return max(buys, key=lambda a: block_gain(s, bt, s.cards[a[1]]) * 2.33 - 0.5 * price(s, p, a[1]))
            if buys:
                return max(buys, key=lambda a: bot_points(s, s.cards[a[1]]) * 2.33 - 0.5 * price(s, p, a[1]))
            if f['k'] == 'more_buy':
                return ('done',)
        if f['k'] == 'main':
            if s.round >= s.cfg.max_rounds - 1:        # points space in the last two rounds, if worth ★2+
                sp = next((a for a in options if a[0] == 'place' and _space_value(s, p, s.cards[a[1]]) >= 2), None)
                if sp:
                    return sp
            places = [a for a in options if a[0] == 'place' and s.cards[a[1]].tier > 0]
            blinds = [a for a in options if a[0] == 'blind']
            fran_needs_recall = s.cfg.franchise_mode == 'recall' and any(
                _fran_ok(s, p, u) for u in pl.tableau)
            if 'recall' in kinds and (pl.supply <= 2 or (fran_needs_recall and tokens_out(s, p) >= 4)
                                      or not (places or blinds)):
                return ('recall',)
            if places and self.blocks:
                if rng.random() < self.EPS_PLACE:
                    return rng.choice(places)
                from .values import held_value
                bt = _types_of(s, p, True)

                def want(a):
                    u = a[1]
                    d = s.cards[u]
                    behind = any(q != p and c and s.players[q].track > pl.track for q, c in enumerate(s.tokens[u]))
                    return held_value(d) + block_gain(s, bt, d) * (self.WIN_SHARE if behind else 1.0)
                return max(places, key=want)
            if places and (rng.random() < 0.8 or not blinds):
                return rng.choice(places)
            if blinds:
                return rng.choice(blinds)
            return next((a for a in options if a[0] in ('buy', 'pass', 'recall')), rng.choice(options))
        if 'own' in kinds:
            return next(a for a in options if a[0] == 'own')
        if 'n' in kinds:
            e = f['eff'][f['i']]
            useful = e[0] != 'conv_ret' and any(k in e[2] for k in ('G', 'W', 'pts'))
            return max(options, key=lambda a: a[1]) if useful else ('n', 0)
        if 'take' in kinds:
            return ('take',)
        if 'hdrop' in kinds:                    # over the hold limit: discard Red first, White last
            return next(a for r in ('R', 'G', 'W') for a in options if a == ('hdrop', r))
        if 'sell' in kinds:                     # sells only in the last 2 rounds, the good it holds most of
            if s.round >= s.cfg.max_rounds - 1:
                return max((a for a in options if a[0] == 'sell'), key=lambda a: pl.get(a[1]))
            return ('skip',)
        if 'pay_tok' in kinds:
            u = next(a for a in options if a[0] == 'pay_tok')[1]
            winning = u in s.market and s.cards[u].tier > 0 and all(
                s.players[q].track <= pl.track for q, c in enumerate(s.tokens[u]) if c and q != p)
            keep = ('keep_tok', u)
            return keep if winning and keep in options else ('pay_tok', u)
        if 'track' in kinds or 'keep' in kinds:
            return max(options, key=lambda a: a[1])
        if 'rtake' in kinds:                    # Dec 27 recall_pick: take every token back
            return next(a for a in options if a[0] == 'rtake')
        return rng.choice(options)


class HumanAgent:
    """Text-interface player: shows what happened since your last decision, the board, and your options."""
    name = 'human'

    def __init__(self, seed: int = 0):
        self.seen = 0

    def act(self, state, options):
        from .textview import render, card_text
        from .engine import describe
        new = state.log[self.seen:]
        if new:
            print('\n--- since your last decision ---')
            for p, a, forced in new:
                if forced:
                    if p == state.actor and a[0] == 'recall':     # don't let a forced Recall pass silently
                        print(f'  P{p}: Recall (forced: no tokens left in your supply and no card you can buy)')
                    continue
                if p != state.actor and a[0] in ('discard', 'sdrop'):
                    print(f'  P{p}: sets aside a card face down')          # hidden choices stay hidden
                else:
                    print(f'  P{p}: {describe(state, a)}')
        print()
        print(render(state, state.actor))
        if state.stack[-1].get('k') in ('spick', 'sswap') and any(state.starter_pairs):
            print('Starting pairs:' if state.stack[-1]['k'] == 'spick' else 'Pairs in the middle:')
            for i, pr in enumerate(state.starter_pairs):
                if pr:
                    for u in pr:
                        d = state.cards[u]
                        print(f'  pair {i}: {d.name} [{d.type}, *{d.points}] {card_text(d)}')
        f = state.stack[-1]
        if f.get('k') == 'sswap':
            print('Your pair:')
            for u in state.held_pairs.get(state.actor, []):
                print(f'  {state.cards[u].name}: {card_text(state.cards[u])}')
        if f.get('k') == 'discard':
            print('Seeding: the cards you keep go into the market with your token on them'
                  + (', +1 track each,' if state.cfg.seed_track else ',') + ' and their Actions fire now.')
        if f.get('k') in ('discard', 'bpick', 'skeep'):
            print('Your cards:')
            for u in f.get('hand') or f.get('cards') or []:
                d = state.cards[u]
                head = 'starting card' if d.tier < 0 else f'T{d.tier}, cost ${d.cost}'
                print(f'  {d.name} [{head}, {d.type}, *{d.points}]: {card_text(d)}')
        print(f'P{state.actor}, choose:')
        for i, a in enumerate(options):
            print(f'  [{i}] {describe(state, a)}')
        while True:
            raw = input('> ').strip()
            if raw.isdigit() and int(raw) < len(options):
                self.seen = len(state.log) + 1
                return options[int(raw)]
            print('enter a number from the list')


AGENTS = {'random': RandomAgent, 'random_kind': RandomKindAgent, 'greedy': GreedyAgent,
          'human': HumanAgent}


def make_agent(name: str, seed: int, shared=None):
    """'greedy', 'random', ... or 'mcts:ITERS:HORIZON:REUSE[:FLAGS[:WEIGHTS]]' (e.g. 'mcts:3000:2:own:fe').
    WEIGHTS (flag g only) sets the climb reward's weights as WIN/RIVALS/OWN[/SCALE], e.g. 0.5/0.35/0.15
    (default mcts.CLIMB, 0.5/0.4/0.1/100); '/' keeps the spec usable inside a comma-separated --agents list.
    REUSE is none (default), own, or shared; `shared` is the per-game TreeHolder for 'shared'.
    FLAGS (v5.2) is any of f (feasibility estimate), e (endgame playouts), o (3x opening steps),
    l (4-round opening lookahead), b (opening book); see mcts.py."""
    if name.startswith('lock-'):                  # lockout test bot (Dec 1): an MCTS bot held to mcts.lock_filter
        ag = make_agent(name[5:], seed, shared)
        if not hasattr(ag, 'iterations'):
            raise ValueError(f'lock- needs an MCTS agent: {name}')
        ag.lock = True
        return ag
    if name.startswith('mcts'):
        from .mcts import MCTSAgent
        parts = name.split(':')
        iters = int(parts[1]) if len(parts) > 1 else 200
        horizon = int(parts[2]) if len(parts) > 2 else 1
        reuse = parts[3] if len(parts) > 3 else 'none'
        flags = parts[4] if len(parts) > 4 else ''
        weights = parts[5] if len(parts) > 5 else None
        return MCTSAgent(seed, iters=iters, horizon=horizon, reuse=reuse,
                         holder=shared if reuse == 'shared' else None, flags=flags, climb_weights=weights)
    return AGENTS[name](seed)


def make_agents(names: list[str], seed: int) -> list:
    """One agent per seat; every 'shared' MCTS agent in the game gets the same tree."""
    from .mcts import TreeHolder
    shared = TreeHolder()
    return [make_agent(name, seed * 1009 + i, shared) for i, name in enumerate(names)]


def notify(agents: list, step: int, action) -> None:
    """Tell every agent that keeps state (tree reuse) which action was just played."""
    for ag in agents:
        obs = getattr(ag, 'observe', None)
        if obs is not None:
            obs(step, action)
