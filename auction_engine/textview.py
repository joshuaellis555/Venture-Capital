"""Plain-text rendering of a game state (for human play and readable logs)."""
from __future__ import annotations

_RES = {'$': '$', 'R': 'Red', 'G': 'Green', 'W': 'White', 'up': '↑', 'pts': '*'}
_COUNT = {'own_type_other': 'other {arg} you own', 'own_type': '{arg} you own',
          'own_cards': 'card you own', 'money_div': '${arg} you have',
          'own_fran_type': '{arg} you own and have franchised'}


def _amt(d: dict) -> str:
    parts = []
    for k, v in d.items():
        if k in ('$',):
            parts.append(f'${v}')
        elif k in ('up', 'pts'):
            parts.append(f'{_RES[k]}{v}')
        else:
            parts.append(f'{v} {_RES.get(k, k)}')
    return ' '.join(parts)


def effect_text(e) -> str:
    k = e[0]
    if k == 'gain':
        return _amt(e[1])
    if k == 'free_bid':
        return 'then you may place a token on a market card (no action)'
    if k == 'place_act':
        return 'then you may place a token on a market card and take its action'
    if k == 'fee':
        return 'Pay ' + _amt(e[1])
    if k == 'pts_all':
        from .cardtext import pts_gains
        g = pts_gains(e)
        return ('choose one or more: ' + ', '.join(f'{_amt({r: v})} → *{g[r]} (all)' for r, v in e[1].items()))
    if k == 'sell_all':
        if len(e) > 2 and e[2]:
            return (f'Sell {e[2]} goods of one kind (sell all of them if you have fewer): ' +
                    ', '.join(f'{_RES[r]} ${v} each' for r, v in e[1].items()))
        return 'sell all your goods of one kind: ' + ', '.join(f'{_RES[r]} ${v} each' for r, v in e[1].items())
    if k == 'conv':
        return f'{_amt(e[1])} → {_amt(e[2])}' + (' (1x)' if e[3] == 1 else '' if e[3] is None else f' ({e[3]}x)')
    if k == 'conv_per':
        what = _COUNT.get(e[3], e[3]).format(arg=e[4])
        cap = '' if e[5] is None else f' ({e[5]}x)'
        return f'{_amt(e[1])} → {_amt(e[2])} per {what}{cap}'
    if k == 'red':
        return f'lose up to {_amt(e[1])}, gain {_amt(e[2])}'
    if k == 'gain_per':
        cap = f' (max {_amt({e[1]: e[5]})})' if e[5] else ''
        what = _COUNT.get(e[3], e[3]).format(arg=e[4])
        unit = _amt({e[1]: e[2]})
        return f'{unit} per {what}{cap}'
    if k == 'court_buy' and len(e) > 1:
        return f"{_amt(e[1])} → Buy a market card that has your token, even if you aren't the winning bid, using the usual payment rules. (1x)"
    if k == 'court_buy':
        return "Buy a market card that has your token, even if you aren't the winning bid (usual price and payment)"
    if k == 'choose':
        return 'Choose one: ' + ', '.join(', '.join(effect_text(x) for x in sub) for sub in e[1])
    if k == 'conv_ret':
        return f'{_amt(e[1])} → return up to {e[2]} of your tokens from any other cards (1x)'
    if k == 'double_set':
        return 'Counts as two of its type during scoring if franchised'
    if k == 'launch':
        if not e[2] and e[1][0] == e[1][1] == e[1][2]:
            return f'${e[1][0]} → Reveal the top card of a deck of your choice into the market (1x)'
        claim = ('; you may place a token on it and take its action' if e[2] == 'act'
                 else '; you may place a token on it (no Action)' if e[2] else '')
        return ('Reveal the top card of a deck of your choice into the market: '
                f'tier 1 ${e[1][0]}, tier 2 ${e[1][1]}, tier 3 ${e[1][2]}{claim}')
    if k == 'scout':
        return 'reveal the top card of any deck into the market'
    if k == 'move':
        return 'move one of your market tokens to another market card and take its action'
    if k == 'return_tok':
        return 'return one of your tokens from any card'
    if k == 'consult':
        return 'take the Action of an owned card that has your token'
    if k == 'keep_track':
        return f'keep up to {e[1]} track at Recall'
    if k == 'end_per':
        cap = f' (max *{e[4]})' if len(e) > 4 else ''
        return f'*{e[3]} per {e[2]} {_RES.get(e[1], e[1])} you hold{cap}'
    if k == 'end_largest':
        return f'*{e[1]} per card in your largest franchised type'
    if k == 'franchise_any':
        fees = ' / '.join(f'${v}' for _, v in sorted(e[1].items()))
        return f'franchise any number of extra cards: their cost + {fees} for tier 1 / 2 / 3'
    if k == 'end_types':
        cap = f' (max *{e[2]})' if len(e) > 2 else ''
        return f'*{e[1]} per franchised type{cap}'
    return str(e)


_PASSIVE = {'win_ties': 'you win track ties', 'blind2': 'when you blind draw or refill: draw 2, keep 1',
            'pts_bonus': 'your Action and Recall abilities that give any * give *1 more (max *1 per card per turn)',
            'fran_up': 'whenever you franchise another card, ↑1',
            'pts_bonus_turn': 'your Action and Recall abilities that give any * give *1 more (max *1 per turn)',
            'pts_after_red': 'after resolving an Action or Recall ability that produced any *, gain *1 and 1 Red',
            'pts_after2_red': 'after resolving an Action or Recall ability that produced *2 or more, gain *1 and 1 Red',
            'pts_after2': 'after resolving an Action or Recall ability that produced *2 or more, gain *1',
            'refill2': 'when you refill the market: draw 2, keep 1 (the other goes to the bottom of its deck)',
            'refill2_claim': 'when you refill the market: draw 2, keep 1 (the other goes to the bottom of its deck);'
                             ' you may place a token on the card you keep (no Action, no track)',
            'claim_refill': 'when you refill the market: you may place a token on the new card (no Action, no track)',
            'court': "placing here returns every other player's token on this space to their supply; your token here "
                     "can't be Recalled, returned or moved until another player uses this space",
            'court_recall': "your token here can't be returned, moved or used to pay; it returns only when you Recall"}


def _passive_text(x: str) -> str:
    if x in _PASSIVE:
        return _PASSIVE[x]
    if x.startswith('fran_up:'):
        return f'whenever you franchise another card, ↑{x.split(":", 1)[1]}'
    if x.startswith('keep_track:'):
        return f'keep up to {x.split(":", 1)[1]} track at Recall'
    if x.startswith('track_stop:'):
        return f'Recall stop at {x.split(":", 1)[1]}'
    return x


def card_text(d) -> str:
    bits = []
    if d.action:
        bits.append('A[' + ', '.join(effect_text(e) for e in d.action) + ']')
    if d.recall:
        bits.append('R[' + ', '.join(effect_text(e) for e in d.recall) + ']')
    if d.passive:
        bits.append('S[' + ', '.join(_passive_text(x) for x in sorted(d.passive)) + ']')
    if d.end:
        bits.append('E[' + ', '.join(effect_text(e) for e in d.end) + ']')
    if d.fr:
        bits.append('franchise: ' + _amt(d.fr))
    return '  '.join(bits)


def _tok(s, uid) -> str:
    marks = [f'P{q}' for q, c in enumerate(s.tokens[uid]) for _ in range(c)]
    return ' '.join(marks) or '-'


def render(s, viewer: int | None = None) -> str:
    from .engine import price
    lines = [f'=== Round {s.round}, P{s.current} to act '
             f'(decks: T1 {len(s.decks[1])}, T2 {len(s.decks[2])}, T3 {len(s.decks[3])}) ===']
    if s.event_now:
        title, _, text = s.event_defs[s.event_now]
        lines.append(f'Event this round: {title}. {text}  ({len(s.event_deck)} event cards left)')
    lines.append('Market:')
    for u in s.market:
        d = s.cards[u]
        head = f'  {d.name:<18} T{d.tier} {d.type:<10}'
        if d.tier > 0:
            you = ''
            if viewer is not None:
                you = f'  your price ${price(s, viewer, u)}'
                rivals = [q for q, c in enumerate(s.tokens[u]) if c and q != viewer]
                top = max((s.players[q].track for q in rivals), default=-1)
                if s.tokens[u][viewer] and s.players[viewer].track < top:
                    you += f' (you need track {top}, you have {s.players[viewer].track})'
                elif not s.tokens[u][viewer]:
                    you += ' (needs your token first)'
            head += f' cost ${d.cost:<3} *{d.points}  bids: {_tok(s, u)}{you}'
        else:
            head += f' public space  tokens: {_tok(s, u)}'
        lines.append(head)
        lines.append(f'      {card_text(d)}')
    for q, pl in enumerate(s.players):
        me = ' <- you' if q == viewer else ''
        lines.append(f'P{q}: ${pl.money} R{pl.R} G{pl.G} W{pl.W} track {pl.track} '
                     f'tokens {pl.supply} *{pl.pts}{me}')
        for u in pl.tableau:
            d = s.cards[u]
            used = ' (token on it)' if s.tokens[u][q] else ''
            lines.append(f'    owns {d.name} [{d.type}, *{d.points}]{used}: {card_text(d)}')
        if pl.franchised:
            lines.append('    franchised: ' + ', '.join(
                f'{s.cards[u].name} [{s.cards[u].type}]' for u in pl.franchised))
    return '\n'.join(lines)
