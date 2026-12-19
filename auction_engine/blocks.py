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

Committed Blocks (config.franchise_commit, Dec 18): an ordinary card goes into a Block when it is franchised and
stays there. It joins the Block of its type, with a free slot for it, where it adds the most (the Block's ★ sum
+ its ★ × the new count; ties: the older Block), or starts a new Block; the bots always place it that way
(commit_blocks). Admins are still placed at the end: each into a free slot of any Block, or into Blocks of their
own, whichever arrangement scores best (place_admins). A player's score at any moment is that total.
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


def commit_blocks(cards, caps):
    """Committed Blocks: cards [(slot, ★)] of one type in franchise order -> [[slots used (3), count, ★ sum,
    [indices]]]. Each card joins the Block with a free slot where it adds the most (★ sum + ★ × new count; ties: the
    older Block), or starts a new one. Slot 0 (Farm Co-op's extra count) is skipped."""
    flat = caps[0] == caps[1] == caps[2] == caps[3]
    out = []
    for i, (sl, pts) in enumerate(cards):
        if sl <= 0:
            continue
        k = 0 if flat else sl - 1
        best, gain = None, 0.0
        for b in out:
            if b[0][k] < caps[k] and b[1] < caps[3]:
                g = b[2] + (b[1] + 1) * pts
                if best is None or g > gain:
                    best, gain = b, g
        if best is None:
            c = [0, 0, 0]
            c[k] = 1
            out.append([c, 1, pts, [i]])
        else:
            best[0][k] += 1
            best[1] += 1
            best[2] += pts
            best[3].append(i)
    return out


def place_admins(blks, admins, caps, arrange: bool = False):
    """blks: committed Blocks [[slots used, count, ★ sum, members]] (changed and restored); admins: [(slot, ★)].
    Each Admin goes into a free slot of a Block or into the Admins' own Blocks (best_group). Returns (best total,
    None) or, with arrange, (best total, (target Block index or -1 for the Admins' own, per Admin), own Blocks as
    lists of indices into admins). The search tries Admins highest slot first, then highest ★; Blocks in order,
    then the Admins' own Blocks; identical Admins in target order; Blocks in identical states once."""
    flat = caps[0] == caps[1] == caps[2] == caps[3]
    order = sorted(range(len(admins)), key=lambda i: (-admins[i][0], -admins[i][1], i))
    nb = len(blks)
    tgt = [-1] * len(admins)
    pool = []
    best = [None, None, None]

    def rec(j, lo):
        if j == len(order):
            v = 0.0
            for b in blks:
                v += b[1] * b[2]
            cards = [admins[i] for i in pool]
            if arrange:
                g = best_group(cards, caps)
                v += g[0]
            else:
                v += _group_value(cards, caps) if cards else 0.0
            if best[0] is None or v > best[0]:
                best[0] = v
                if arrange:
                    best[1] = list(tgt)
                    best[2] = [[pool[x] for x in blk] for blk in g[1]]
            return
        i = order[j]
        sl, pts = admins[i]
        k = 0 if flat else sl - 1
        start = lo if j > 0 and admins[order[j - 1]] == admins[i] else 0
        seen = []
        for bi in range(start, nb):
            b = blks[bi]
            if b[0][k] >= caps[k] or b[1] >= caps[3]:
                continue
            st = (tuple(b[0]), b[1], b[2])
            if st in seen:
                continue
            seen.append(st)
            b[0][k] += 1
            b[1] += 1
            b[2] += pts
            tgt[i] = bi
            rec(j + 1, bi)
            b[0][k] -= 1
            b[1] -= 1
            b[2] -= pts
        tgt[i] = -1
        pool.append(i)
        rec(j + 1, nb)
        pool.pop()

    rec(0, 0)
    if not arrange:
        return best[0], None
    return best[0], (best[1], best[2])


def best_commit(by_type: dict, wild: str, caps, arrange: bool = False):
    """Committed Blocks plus Admins placed at the end. by_type as in best (franchise order matters here). Returns
    (total, None) or, with arrange, (total, [[(type, index in by_type[type]), ...], ...])."""
    blks, owner = [], []
    for t, v in by_type.items():
        if wild and t == wild:
            continue
        for b in commit_blocks(v, caps):
            blks.append(b)
            owner.append([(t, k) for k in b[3]])
    W = [(k, x) for k, x in enumerate(by_type.get(wild, ())) if x[0] > 0] if wild else []
    value, arr = place_admins(blks, [x for _, x in W], caps, arrange)
    if not arrange:
        return value, None
    tgt, own = arr
    for a, bi in enumerate(tgt):
        if bi >= 0:
            owner[bi].append((wild, W[a][0]))
    return value, owner + [[(wild, W[a][0]) for a in blk] for blk in own]


def total(by_type: dict, cfg) -> float:
    """The franchise score before franchise_points_mult: v6 sets, the best Blocks, or committed Blocks."""
    caps = caps_of(cfg)
    if caps is None:
        return sum(len(v) * sum(x[1] for x in v) for v in by_type.values())
    if getattr(cfg, 'franchise_commit', False):
        key = ('commit', caps, cfg.wild_type, tuple(sorted(
            (t == cfg.wild_type, tuple(sorted(v)) if t == cfg.wild_type else tuple(v)) for t, v in by_type.items())))
        v = _TOTAL.get(key)
        if v is None:
            if len(_TOTAL) > 200000:
                _TOTAL.clear()
            v = _TOTAL[key] = best_commit(by_type, cfg.wild_type, caps)[0]
        return v
    key = (caps, cfg.wild_type, tuple(sorted((t == cfg.wild_type, tuple(sorted(v))) for t, v in by_type.items())))
    v = _TOTAL.get(key)
    if v is None:
        if len(_TOTAL) > 200000:
            _TOTAL.clear()
        v = _TOTAL[key] = best(by_type, cfg.wild_type, caps)[0]
    return v
