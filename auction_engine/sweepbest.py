"""Print the card_tunings a sweep ended on: the run's base card_tunings (meta.json) with each swept card set to the
version its last batch used (anneal.json), then any overrides given after the folder.

    python -m auction_engine.sweepbest results\\v7sweep5_4p ["Errand Office=D, Middleman=G"]

Bats read the line into a variable and pass it as --set "card_tunings=...". (Dec 28, for the rules battery after
sweep 5.)"""
import json
import os
import sys

from .cardtext import parse_tunings


def final_tunings(run_dir: str, extra: str = '') -> dict:
    meta = json.load(open(os.path.join(run_dir, 'meta.json'), encoding='utf-8'))
    log = json.load(open(os.path.join(run_dir, 'anneal.json'), encoding='utf-8'))
    tun = dict(parse_tunings(meta['config'].get('card_tunings') or ''))
    tun.update(log['batches'][-1]['best'])
    tun.update(parse_tunings(extra or ''))
    return tun


def text(tun: dict) -> str:
    return ', '.join(f'{c}={t}' for c, t in sorted(tun.items()))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    print(text(final_tunings(argv[0], ' '.join(argv[1:]))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
