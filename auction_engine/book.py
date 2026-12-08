"""Opening book for the MCTS 'b' flag (v5.2).

STARTER_EDGE: how many points above the table average a player who kept each starting card
finished with, in the v51_deal3 run (200 games; every starting card is dealt once per game, and
kept 67-197 times), shrunk toward 0 by n / (n + 100).

These come from self-play between the v5.1 bots, so they describe what worked for those bots,
not true card strength, and they are noisy: pooled over four v5.1 runs the order is quite
different (Homestead +1.4, Head Office +0.2). Both cards of a kept pair share the credit.
Regenerate after the card pass or a rules change.
"""

STARTER_EDGE = {
    'Charter': 1.47,
    'Ticker Stand': 0.93,
    'Strongbox': 0.89,
    'Crucible': 0.85,
    'Hand Mill': 0.33,
    'Homestead': 0.15,
    'Errand Office': -0.26,
    'Corner Shop': -0.41,
    'Showroom': -0.91,
    'Head Office': -0.92,
    'Guild Hall': -1.24,
    'Studio': -1.56,
}
