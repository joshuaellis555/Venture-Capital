"""Export everything the Rust engine needs as plain data, so both engines play the identical cards with the
identical numbers:

    cards      every row of the Card Options sheet, parsed (all tunings, sheet order)
    surplus    the hand table the bots anchor on (cards.SURPLUS)
    values     the effect-based value model's constants (values.py)
    estimate   the search bot's estimate weights (mcts.ESTIMATE) and its other constants
    events     the hand values of the v5 events (by effect)

    python -m auction_engine.export [out.json]      (default: rust_engine/data/compiled.json)
"""
from __future__ import annotations

import json
import os
import sys

from . import cardtext, values
from .cards import CardDef, SURPLUS, EVENTS


def _card(d: CardDef) -> dict:
    return {'name': d.name, 'tier': d.tier, 'type': d.type, 'cost': d.cost, 'points': d.points, 'fr': d.fr,
            'action': [list(e) for e in d.action], 'recall': [list(e) for e in d.recall],
            'passive': sorted(d.passive), 'end': [list(e) for e in d.end], 'copies': d.copies,
            'source': d.source}


def compiled(type_adjust: str = '', card_adjust: str = '') -> dict:
    """type_adjust / card_adjust: the config's, baked into the cards' cost and ★ (Rust reads them from here)."""
    from . import mcts, agents
    rows = cardtext.load()
    adjust = cardtext.parse_adjust(type_adjust, card_adjust)
    out = []
    for r in rows:
        item = {'pool': r['pool'], 'concept': r['concept'], 'tuning': r['tuning'], 'row': r['row']}
        if r['pool'] == 'Events':
            item['event'] = list(cardtext.event(r['action']))
            item['copies'] = int(r['copies'] or 0)
        else:
            item['card'] = _card(cardtext.adjust_card(cardtext.card(r), adjust))
        out.append(item)
    return {
        'source': 'auction_engine.export: Card Options sheet copy data/' + os.path.basename(cardtext.DATA),
        'rows': out,
        'surplus': SURPLUS,
        'values': {'price': values.PRICE, 'budget': values.BUDGET, 'keyword': values.KEYWORD,
                   'passive': values.PASSIVE, 'count': values.COUNT, 'scale': values.SCALE},
        'estimate': mcts.ESTIMATE,
        'mcts': {'space_rounds': mcts.SPACE_ROUNDS, 'endgame_rounds': mcts.ENDGAME_ROUNDS,
                 'opening_rounds': mcts.OPENING_ROUNDS, 'opening_mult': mcts.OPENING_MULT,
                 'opening_horizon': mcts.OPENING_HORIZON, 'mid_round': 12,
                 'ref_mult': agents.REF_MULT, 'engine_ready': agents.GreedyAgent.ENGINE_READY},
        'event_values': [[list(EVENTS[k][1]), v] for k, v in mcts.EVENT_VALUE.items() if k in EVENTS],
    }


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'rust_engine', 'data', 'compiled.json')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(compiled(), f, ensure_ascii=False, indent=1)
    print('wrote', path)


if __name__ == '__main__':
    main()
