"""Franchise Blocks (v7 test, Dec 18).

With config.franchise_blocks set (slot caps 'T1,T2,T3', e.g. '2,1,1' or '1,1,1'), a player's franchised cards
don't score as one set per type. They are arranged into Blocks, each holding at most that many T1, T2 and T3
cards (a typed starting card fills a T1 slot), and each Block scores its count × the sum of its ★, like a v6
set. A single number ('3' or '4') caps a Block's size only, with no tier limits. A Block holds cards of one type, except that cards of config.wild_type (Admin) can join a Block of any one
other type, or make Blocks of their own; there is no limit on how many. Blocks are only built at the end of the
game, so a player's franchise score at any moment is the best total any arrangement of their cards gives.
Farm Co-op F's "counts as two" has no meaning here and is ignored. The Rust engine has the same search, in the
same order, so both pick the same arrangement on ties.

The search: a type's cards (plus any Admins sent to it) are placed one at a time, highest slot first and then
highest ★, into each Block that has room or into a new Block; identical Blocks and identical cards are tried
once. Admins are shared out between the types (and an Admin-only group) by a subset DP over the Admins.
"""

_GROUP: dict = {}
_TOTAL: dict = {}


def caps_of(cfg):
    """config.franchise_blocks as (T1, T2, T3, size) caps, or None for v6 sets. 'T1,T2,T3' limits each tier (the
    size is their sum); a single number N limits the size only: (N, N, N, N)."""
    if not cfg.franchise_blocks:
        return None
    caps = tuple(int(x) for x in cfg.franchise_blocks.split(','))
    if len(caps) == 1 and caps[0] >= 1:
        return (caps[0],) * 4
    if len(caps) != 3 or min(caps) < 1:
        raise ValueError(f'franchise_blocks needs three caps like 2,1,1 or one size like 4: {cfg.franchise_blocks!r}')
    return caps + (sum(caps),)


def slot(d) -> int:
    """The Block slot a franchised card fills: its tier; a typed starting card fills a T1 slot."""
    return 1 if d.tier < 0 else d.tier


def best_group(cards, caps):
    """cards: [(slot, ★)] of one type (and the Admins sent to it). (best total, Blocks as lists of indices)."""
    if caps[0] == caps[1] == caps[2] == caps[3]:     # a size cap only: tiers don't matter
        cards = [(1, x[1]) for x in cards]
    order = sorted(range(len(cards)), key=lambda i: (-cards[i][0], -cards[i][1], i))
    blocks = []                                   # [T1s, T2s, T3s, count, sum of ★, member indices]
    best = [0.0, []]
    found = [False]

    def rec(j, lo):
        if j == len(order):
            v = 0.0
            for b in blocks:
                v += b[3] * b[4]
            if not found[0] or v > best[0]:
                found[0] = True
                best[0] = v
                best[1] = [list(b[5]) for b in blocks]
            return
        i = order[j]
        sl, pts = cards[i]
        start = lo if j > 0 and cards[order[j - 1]] == cards[i] else 0   # identical cards: in Block order
        seen = []
        for bi in range(start, len(blocks)):
            b = blocks[bi]
            if b[sl - 1] >= caps[sl - 1] or b[3] >= caps[3]:
                continue
            key = (b[0], b[1], b[2], b[4])
            if key in seen:                       # an identical Block was already tried
                continue
            seen.append(key)
            b[sl - 1] += 1
            b[3] += 1
            b[4] += pts
            b[5].append(i)
            rec(j + 1, bi)
            b[sl - 1] -= 1
            b[3] -= 1
            b[4] -= pts
            b[5].pop()
        nb = [0, 0, 0, 1, pts, [i]]
        nb[sl - 1] = 1
        blocks.append(nb)
        rec(j + 1, len(blocks) - 1)
        blocks.pop()

    rec(0, 0)
    return best[0], best[1]


def _group_value(cards, caps):
    key = (caps, tuple(sorted(cards)))
    v = _GROUP.get(key)
    if v is None:
        if len(_GROUP) > 200000:
            _GROUP.clear()
        v = _GROUP[key] = best_group(cards, caps)[0]
    return v


def best(by_type: dict, wild: str, caps, arrange: bool = False):
    """by_type: {type: [(slot, ★), ...]} in franchise order (slot 0 = Farm Co-op's extra count, ignored).
    Returns (best total, None) or, with arrange, (best total, [[(type, index in by_type[type]), ...], ...])."""
    W = [(k, x) for k, x in enumerate(by_type.get(wild, ())) if x[0] > 0] if wild else []
    groups = [(t, [(k, x) for k, x in enumerate(v) if x[0] > 0]) for t, v in by_type.items() if not wild or t != wild]
    if W:
        groups.append((wild, []))                 # the Admins' own Blocks
    A = len(W)
    n = 1 << A
    neg = float('-inf')
    dp = [neg] * n
    dp[0] = 0.0
    picks = []
    for t, base in groups:
        f = []
        for sub in range(n):
            cards = [x for _, x in base] + [W[i][1] for i in range(A) if sub >> i & 1]
            f.append(_group_value(cards, caps) if not arrange else best_group(cards, caps))
        new = [neg] * n
        pick = [0] * n
        for mask in range(n):
            sub = mask
            while True:
                if dp[mask ^ sub] > neg:
                    fv = f[sub] if not arrange else f[sub][0]
                    v = dp[mask ^ sub] + fv
                    if v > new[mask]:
                        new[mask] = v
                        pick[mask] = sub
                if sub == 0:
                    break
                sub = (sub - 1) & mask
        dp = new
        picks.append((t, base, f, pick))
    value = dp[n - 1]
    if not arrange:
        return value, None
    out = []
    mask = n - 1
    for t, base, f, pick in reversed(picks):
        sub = pick[mask]
        members = [(t, k) for k, _ in base] + [(wild, W[i][0]) for i in range(A) if sub >> i & 1]
        for blk in f[sub][1]:
            out.append([members[i] for i in blk])
        mask ^= sub
    return value, out


def total(by_type: dict, cfg) -> float:
    """The franchise score before franchise_points_mult: v6 sets, or the best Blocks."""
    caps = caps_of(cfg)
    if caps is None:
        return sum(len(v) * sum(x[1] for x in v) for v in by_type.values())
    key = (caps, cfg.wild_type, tuple(sorted((t == cfg.wild_type, tuple(sorted(v))) for t, v in by_type.items())))
    v = _TOTAL.get(key)
    if v is None:
        if len(_TOTAL) > 200000:
            _TOTAL.clear()
        v = _TOTAL[key] = best(by_type, cfg.wild_type, caps)[0]
    return v
