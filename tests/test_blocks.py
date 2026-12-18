"""Franchise Blocks (v7, Dec 18): the search finds the best arrangement (checked against brute force)."""
import random

from auction_engine import blocks


def _brute(by_type, wild, caps):
    cards = [(t, x) for t, v in by_type.items() for x in v]
    best = 0

    def rec(i, bl):
        nonlocal best
        if i == len(cards):
            best = max(best, sum(len(b) * sum(c[1][1] for c in b) for b in bl))
            return
        t, c = cards[i]
        for b in bl:
            types = {u for u, _ in b if u != wild}
            if t != wild and types and t not in types:
                continue
            if sum(1 for _, cc in b if cc[0] == c[0]) < caps[c[0] - 1] and len(b) < caps[3]:
                b.append((t, c))
                rec(i + 1, bl)
                b.pop()
        bl.append([(t, c)])
        rec(i + 1, bl)
        bl.pop()
    rec(0, [])
    return best


def test_examples():
    assert blocks.best_group([(1, 1), (1, 1), (2, 1), (3, 1)], (2, 1, 1, 4))[0] == 16
    assert blocks.best_group([(1, 1), (1, 1), (2, 1), (3, 1)], (1, 1, 1, 3))[0] == 10
    assert blocks.best_group([(1, 1)] * 4, (4, 4, 4, 4))[0] == 16        # size only: four T1s in one Block
    assert blocks.best_group([(1, 1)] * 4, (3, 3, 3, 3))[0] == 10
    by = {'Farm': [(1, 2), (3, 5)], 'Admin': [(2, 3)]}
    assert blocks.best(by, 'Admin', (1, 1, 1, 3))[0] == 30      # the Admin T2 joins the Farms
    assert blocks.best(by, '', (1, 1, 1, 3))[0] == 17


def test_caps_text():
    from types import SimpleNamespace as N
    assert blocks.caps_of(N(franchise_blocks='2,1,1')) == (2, 1, 1, 4)
    assert blocks.caps_of(N(franchise_blocks='3')) == (3, 3, 3, 3)
    assert blocks.caps_of(N(franchise_blocks='')) is None


def test_random_against_brute_force():
    rng = random.Random(3)
    for caps in ((1, 1, 1, 3), (2, 1, 1, 4), (3, 3, 3, 3), (4, 4, 4, 4)):
        for _ in range(120):
            by = {}
            for t in ('Bank', 'Farm', 'Shop', 'Admin'):
                k = rng.randint(0, 3)
                if k:
                    by[t] = [(rng.choice([1, 1, 2, 3]), rng.randint(1, 9)) for _ in range(k)]
            v, arr = blocks.best(by, 'Admin', caps, arrange=True)
            assert v == _brute(by, 'Admin', caps)
            assert v == sum(len(b) * sum(by[t][k][1] for t, k in b) for b in arr)
