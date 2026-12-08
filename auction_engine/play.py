"""Play or watch one game in the terminal.

    python -m auction_engine.play --seed 7 --agents human,mcts:1000:2:own,mcts:1000:2:own,mcts:1000:2:own
    python -m auction_engine.play --seed 7 --set tokens_per_player=8 --agents human,greedy,greedy,greedy
    python -m auction_engine.play --seed 7 --log          # watch bots, print every decision

Rules default to the v6 final preset (change with --preset); --set overrides single settings.
Put 'human' in more than one seat for a hot-seat game.

Every game with a human seat is saved to played_games/ as it is played: a .txt transcript of the
screen (including your answers) and, at the end, a .json with the seed, settings, scores and the
full decision log.
"""
from __future__ import annotations
import argparse
import builtins
import json
import os
import sys
import time

from .config import GameConfig, PRESETS
from .runner import play_game


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--players', type=int, default=4)
    ap.add_argument('--agents', default='random')
    ap.add_argument('--preset', default='v6', choices=sorted(PRESETS))
    ap.add_argument('--set', action='append', default=[], metavar='KEY=VALUE')
    ap.add_argument('--log', action='store_true', help='print the decision log')
    ap.add_argument('--forced', action='store_true', help='include forced (single-option) steps in the log')
    args = ap.parse_args(argv)

    cfg = GameConfig.from_strings(args.set, **{**PRESETS[args.preset], 'num_players': args.players})
    agents = args.agents.split(',')
    agents = agents * cfg.num_players if len(agents) == 1 else agents
    agents = agents[:cfg.num_players]          # e.g. --players 2 with the batch file's 4-seat list: the first 2 seats
    base = None
    if 'human' in agents:
        os.makedirs('played_games', exist_ok=True)
        base = os.path.join('played_games', time.strftime('%Y-%m-%d_%H%M%S') + f'_seed{args.seed}')
        _start_transcript(base + '.txt')
        print(f'Saving this game to {base}.txt')
    r = play_game(args.seed, cfg, agents, record=True)
    if args.log:
        for p, text, forced in r['log']:
            if args.forced or not forced:
                print(f'P{p}: {text}' + ('  (forced)' if forced else ''))
    print(f"\nEnded after round {r['rounds']} ({r['end_reason']}).")
    for p, sc in enumerate(r['scores']):
        print(f"P{p}: {sc['total']:>3}  (franchise {sc['franchise']}, recall ★ {sc['recall_pts']}, "
              f"end {sc['end']}, money {sc['money']}; franchised {sc['n_franchised']}, "
              f"largest set {sc['largest_set']})")
    print('Winner(s):', ', '.join(f'P{w}' for w in r['winners']))
    if base:
        with open(base + '.json', 'w') as fh:
            json.dump({'seed': args.seed, 'preset': args.preset, 'agents': agents, 'config': cfg.__dict__,
                       'scores': r['scores'], 'winners': r['winners'], 'rounds': r['rounds'],
                       'log': [[p, text, forced] for p, text, forced in r['log']]}, fh, indent=1)
        print(f'Game saved: {base}.txt and {base}.json')


class _Tee:
    """Copies everything printed to the screen into the transcript file as well."""
    def __init__(self, stream, fh):
        self.stream, self.fh = stream, fh

    def write(self, text):
        self.stream.write(text)
        self.fh.write(text)
        self.fh.flush()
        return len(text)

    def flush(self):
        self.stream.flush()
        self.fh.flush()


def _start_transcript(path):
    fh = open(path, 'w', encoding='utf-8')
    sys.stdout = _Tee(sys.stdout, fh)
    real_input = builtins.input

    def logged_input(prompt=''):
        answer = real_input(prompt)
        fh.write(answer + '\n')                 # the prompt went through the tee; add what was typed
        fh.flush()
        return answer
    builtins.input = logged_input


if __name__ == '__main__':
    main()
