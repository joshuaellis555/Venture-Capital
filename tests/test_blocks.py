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


def _brute_commit(by_type, wild, caps):
    """Committed Blocks by hand, then every placement of the Admins (Blocks' free slots or their own Blocks)."""
    flat = caps[0] == caps[1] == caps[2] == caps[3]
    bl = []
    for t, v in by_type.items():
        if t == wild:
            continue
        mine = []
        for sl, p in v:
            k = 0 if flat else sl - 1
            room = [b for b in mine if sum(1 for c in b if (0 if flat else c[0] - 1) == k) < caps[k] and len(b) < caps[3]]
            if room:
                max(room, key=lambda b: (sum(c[1] for c in b) + (len(b) + 1) * p, -mine.index(b))).append((sl, p))
            else:
                mine.append([(sl, p)])
        bl += mine
    admins = list(by_type.get(wild, ()))
    best = 0

    def rec(i, pool):
        nonlocal best
        if i == len(admins):
            v = sum(len(b) * sum(c[1] for c in b) for b in bl)
            v += _brute({wild: pool}, wild, caps) if pool else 0
            best = max(best, v)
            return
        sl, p = admins[i]
        k = 0 if flat else sl - 1
        for b in bl:
            if sum(1 for c in b if (0 if flat else c[0] - 1) == k) < caps[k] and len(b) < caps[3]:
                b.append((sl, p))
                rec(i + 1, pool)
                b.pop()
        rec(i + 1, pool + [(sl, p)])
    rec(0, [])
    return best


def test_commit_matches_brute_force():
    rng = random.Random(7)
    for caps in ((2, 1, 1, 4), (1, 1, 1, 3), (4, 4, 4, 4)):
        for _ in range(300):
            by = {}
            for t in rng.sample(['Farm', 'Shop', 'Bank', 'Admin'], rng.randint(1, 4)):
                by[t] = [(rng.choice((1, 1, 2, 3)), rng.choice((1, 2, 3, 5, 8))) for _ in range(rng.randint(1, 4))]
            v, arr = blocks.best_commit(by, 'Admin', caps, arrange=True)
            assert v == _brute_commit(by, 'Admin', caps), (caps, by)
            assert v == blocks.best_commit(by, 'Admin', caps)[0]
            assert v <= blocks.best(by, 'Admin', caps)[0]        # committing never beats the free arrangement
            assert sum(len(b) * sum(by[t][k][1] for t, k in b) for b in arr) == v
            assert sorted((t, k) for b in arr for t, k in b) == sorted((t, k) for t, v in by.items() for k in range(len(v)))


def test_commit_order_matters():
    # T1 ★1 then T1 ★5 then T2 ★2 then T1 ★4: the ★4 lands in a second Block (the first has two T1s)
    by = {'Farm': [(1, 1), (1, 5), (2, 2), (1, 4)]}
    assert blocks.best_commit(by, 'Admin', (2, 1, 1, 4))[0] == 3 * 8 + 4
    assert blocks.best(by, 'Admin', (2, 1, 1, 4))[0] == 3 * 11 + 1
