//! Franchise Blocks (v7 test, Dec 18): blocks.py, the same search in the same order, so both engines pick the
//! same arrangement on ties. A Block holds at most caps[0] T1, caps[1] T2 and caps[2] T3 cards of one type
//! (a typed starting card fills a T1 slot); wild-type cards (Admin) may join a Block of any one other type or
//! make Blocks of their own. Each Block scores its count × its ★ sum; the score is the best arrangement's total.
//! Committed Blocks (franchise_commit, v19): ordinary cards are placed in franchise order (commit_blocks), only the
//! Admins at the end (place_admins), as in blocks.py.

use std::cell::RefCell;
use std::collections::HashMap;

/// (Block slot, ★); slot 0 = Farm Co-op F's extra count, which Blocks ignore.
pub type Entry = (u8, f64);

/// blocks.caps_of: [T1, T2, T3, size]; one number N caps the size only ([N, N, N, N]).
pub fn caps_of(text: &str) -> Option<[u8; 4]> {
    if text.is_empty() {
        return None;
    }
    let v: Vec<u8> = text.split(',').map(|x| x.trim().parse().expect("franchise_blocks: caps like 2,1,1 or 4")).collect();
    if v.len() == 1 && v[0] >= 1 {
        return Some([v[0]; 4]);
    }
    assert!(v.len() == 3 && v.iter().all(|&c| c >= 1), "franchise_blocks needs three caps like 2,1,1 or one size: {text}");
    Some([v[0], v[1], v[2], v[0] + v[1] + v[2]])
}

pub fn slot(tier: i32) -> u8 {
    if tier < 0 {
        1
    } else {
        tier as u8
    }
}

struct Search<'a> {
    cards: &'a [Entry],
    caps: [u8; 4],
    order: Vec<usize>,
    blocks: Vec<([u8; 3], u32, f64, Vec<usize>)>, // slots used, count, ★ sum, member indices
    found: bool,
    best: f64,
    best_b: Vec<Vec<usize>>,
}

impl<'a> Search<'a> {
    fn rec(&mut self, j: usize, lo: usize) {
        if j == self.order.len() {
            let mut v = 0.0f64;
            for b in &self.blocks {
                v += b.1 as f64 * b.2;
            }
            if !self.found || v > self.best {
                self.found = true;
                self.best = v;
                self.best_b = self.blocks.iter().map(|b| b.3.clone()).collect();
            }
            return;
        }
        let i = self.order[j];
        let (sl, pts) = self.cards[i];
        let k = (sl - 1) as usize;
        let start = if j > 0 && self.cards[self.order[j - 1]] == self.cards[i] { lo } else { 0 };
        let mut seen: Vec<([u8; 3], f64)> = Vec::new();
        for bi in start..self.blocks.len() {
            let (c, s) = (self.blocks[bi].0, self.blocks[bi].2);
            if c[k] >= self.caps[k] || self.blocks[bi].1 >= self.caps[3] as u32 {
                continue;
            }
            if seen.iter().any(|x| x.0 == c && x.1 == s) {
                continue;
            }
            seen.push((c, s));
            {
                let b = &mut self.blocks[bi];
                b.0[k] += 1;
                b.1 += 1;
                b.2 += pts;
                b.3.push(i);
            }
            self.rec(j + 1, bi);
            let b = &mut self.blocks[bi];
            b.0[k] -= 1;
            b.1 -= 1;
            b.2 -= pts;
            b.3.pop();
        }
        let mut c = [0u8; 3];
        c[k] = 1;
        self.blocks.push((c, 1, pts, vec![i]));
        let n = self.blocks.len() - 1;
        self.rec(j + 1, n);
        self.blocks.pop();
    }
}

/// blocks.best_group: (best total, Blocks as lists of indices into cards).
pub fn best_group(cards: &[Entry], caps: [u8; 4]) -> (f64, Vec<Vec<usize>>) {
    let flat: Vec<Entry>;
    let cards: &[Entry] = if caps[0] == caps[1] && caps[1] == caps[2] && caps[2] == caps[3] {
        flat = cards.iter().map(|&(_, p)| (1u8, p)).collect(); // a size cap only: tiers don't matter
        &flat
    } else {
        cards
    };
    let mut order: Vec<usize> = (0..cards.len()).collect();
    order.sort_by(|&a, &b| {
        cards[b].0.cmp(&cards[a].0).then(cards[b].1.partial_cmp(&cards[a].1).unwrap()).then(a.cmp(&b))
    });
    let mut s = Search { cards, caps, order, blocks: Vec::new(), found: false, best: 0.0, best_b: Vec::new() };
    s.rec(0, 0);
    (s.best, s.best_b)
}

type GroupKey = ([u8; 4], Vec<(u8, u64)>);
type TotalKey = ([u8; 4], Vec<(bool, Vec<(u8, u64)>)>);

thread_local! {
    static GROUP: RefCell<HashMap<GroupKey, f64>> = RefCell::new(HashMap::new());
    static TOTAL: RefCell<HashMap<TotalKey, f64>> = RefCell::new(HashMap::new());
}

fn sorted_key(cards: &[Entry]) -> Vec<(u8, u64)> {
    let mut k: Vec<(u8, u64)> = cards.iter().map(|&(s, p)| (s, p.to_bits())).collect();
    k.sort();
    k
}

fn group_value(cards: &[Entry], caps: [u8; 4]) -> f64 {
    let key = (caps, sorted_key(cards));
    if let Some(v) = GROUP.with(|g| g.borrow().get(&key).copied()) {
        return v;
    }
    let v = best_group(cards, caps).0;
    GROUP.with(|g| {
        let mut g = g.borrow_mut();
        if g.len() > 200_000 {
            g.clear();
        }
        g.insert(key, v);
    });
    v
}

/// blocks.best: by_type in franchise order, wild = the wild type's id (0: none). With arrange, the Blocks as
/// lists of (index into by_type, index into that type's entries).
pub fn best(by_type: &[(usize, Vec<Entry>)], wild: usize, caps: [u8; 4], arrange: bool) -> (f64, Vec<Vec<(usize, usize)>>) {
    let w: Vec<(usize, usize, Entry)> = match by_type.iter().position(|(t, _)| wild != 0 && *t == wild) {
        Some(ti) => by_type[ti].1.iter().enumerate().filter(|(_, x)| x.0 > 0).map(|(k, x)| (ti, k, *x)).collect(),
        None => Vec::new(),
    };
    let mut groups: Vec<(Option<usize>, Vec<(usize, Entry)>)> = Vec::new();
    for (ti, (t, v)) in by_type.iter().enumerate() {
        if wild == 0 || *t != wild {
            groups.push((Some(ti), v.iter().enumerate().filter(|(_, x)| x.0 > 0).map(|(k, x)| (k, *x)).collect()));
        }
    }
    if !w.is_empty() {
        groups.push((None, Vec::new())); // the Admins' own Blocks
    }
    let a = w.len();
    let n = 1usize << a;
    let neg = f64::NEG_INFINITY;
    let mut dp = vec![neg; n];
    dp[0] = 0.0;
    let mut picks: Vec<(Vec<(f64, Vec<Vec<usize>>)>, Vec<usize>)> = Vec::new();
    for (_, base) in &groups {
        let mut f: Vec<(f64, Vec<Vec<usize>>)> = Vec::with_capacity(n);
        for sub in 0..n {
            let mut cards: Vec<Entry> = base.iter().map(|(_, x)| *x).collect();
            for i in 0..a {
                if sub >> i & 1 == 1 {
                    cards.push(w[i].2);
                }
            }
            f.push(if arrange { best_group(&cards, caps) } else { (group_value(&cards, caps), Vec::new()) });
        }
        let mut new = vec![neg; n];
        let mut pick = vec![0usize; n];
        for mask in 0..n {
            let mut sub = mask;
            loop {
                if dp[mask ^ sub] > neg {
                    let v = dp[mask ^ sub] + f[sub].0;
                    if v > new[mask] {
                        new[mask] = v;
                        pick[mask] = sub;
                    }
                }
                if sub == 0 {
                    break;
                }
                sub = (sub - 1) & mask;
            }
        }
        dp = new;
        picks.push((f, pick));
    }
    let value = dp[n - 1];
    let mut out = Vec::new();
    if arrange {
        let mut mask = n - 1;
        for (gi, (f, pick)) in picks.iter().enumerate().rev() {
            let sub = pick[mask];
            let (ti, base) = &groups[gi];
            let mut members: Vec<(usize, usize)> = base.iter().map(|(k, _)| (ti.unwrap(), *k)).collect();
            for i in 0..a {
                if sub >> i & 1 == 1 {
                    members.push((w[i].0, w[i].1));
                }
            }
            for blk in &f[sub].1 {
                out.push(blk.iter().map(|&i| members[i]).collect());
            }
            mask ^= sub;
        }
    }
    (value, out)
}

/// blocks.commit_blocks: one type's cards in franchise order -> Blocks (slots used, count, ★ sum, member indices).
/// Each card joins the Block with a free slot where it adds the most (ties: the older Block), or starts one.
pub fn commit_blocks(cards: &[Entry], caps: [u8; 4]) -> Vec<([u8; 3], u32, f64, Vec<usize>)> {
    let flat = caps[0] == caps[1] && caps[1] == caps[2] && caps[2] == caps[3];
    let mut out: Vec<([u8; 3], u32, f64, Vec<usize>)> = Vec::new();
    for (i, &(sl, pts)) in cards.iter().enumerate() {
        if sl == 0 {
            continue;
        }
        let k = if flat { 0 } else { (sl - 1) as usize };
        let mut best: Option<usize> = None;
        let mut gain = 0.0f64;
        for (bi, b) in out.iter().enumerate() {
            if b.0[k] < caps[k] && b.1 < caps[3] as u32 {
                let g = b.2 + (b.1 + 1) as f64 * pts;
                if best.is_none() || g > gain {
                    best = Some(bi);
                    gain = g;
                }
            }
        }
        match best {
            Some(bi) => {
                let b = &mut out[bi];
                b.0[k] += 1;
                b.1 += 1;
                b.2 += pts;
                b.3.push(i);
            }
            None => {
                let mut c = [0u8; 3];
                c[k] = 1;
                out.push((c, 1, pts, vec![i]));
            }
        }
    }
    out
}

struct Place<'a> {
    blks: Vec<([u8; 3], u32, f64)>,
    admins: &'a [Entry],
    caps: [u8; 4],
    flat: bool,
    arrange: bool,
    order: Vec<usize>,
    tgt: Vec<i64>,
    pool: Vec<usize>,
    found: bool,
    best: f64,
    best_tgt: Vec<i64>,
    best_own: Vec<Vec<usize>>,
}

impl<'a> Place<'a> {
    fn rec(&mut self, j: usize, lo: usize) {
        let nb = self.blks.len();
        if j == self.order.len() {
            let mut v = 0.0f64;
            for b in &self.blks {
                v += b.1 as f64 * b.2;
            }
            let cards: Vec<Entry> = self.pool.iter().map(|&i| self.admins[i]).collect();
            let mut own: Vec<Vec<usize>> = Vec::new();
            if self.arrange {
                let g = best_group(&cards, self.caps);
                v += g.0;
                own = g.1.iter().map(|blk| blk.iter().map(|&x| self.pool[x]).collect()).collect();
            } else if !cards.is_empty() {
                v += group_value(&cards, self.caps);
            }
            if !self.found || v > self.best {
                self.found = true;
                self.best = v;
                if self.arrange {
                    self.best_tgt = self.tgt.clone();
                    self.best_own = own;
                }
            }
            return;
        }
        let i = self.order[j];
        let (sl, pts) = self.admins[i];
        let k = if self.flat { 0 } else { (sl - 1) as usize };
        let start = if j > 0 && self.admins[self.order[j - 1]] == self.admins[i] { lo } else { 0 };
        let mut seen: Vec<([u8; 3], u32, f64)> = Vec::new();
        for bi in start..nb {
            let b = self.blks[bi];
            if b.0[k] >= self.caps[k] || b.1 >= self.caps[3] as u32 {
                continue;
            }
            if seen.iter().any(|x| *x == b) {
                continue;
            }
            seen.push(b);
            self.blks[bi].0[k] += 1;
            self.blks[bi].1 += 1;
            self.blks[bi].2 += pts;
            self.tgt[i] = bi as i64;
            self.rec(j + 1, bi);
            self.blks[bi].0[k] -= 1;
            self.blks[bi].1 -= 1;
            self.blks[bi].2 -= pts;
        }
        self.tgt[i] = -1;
        self.pool.push(i);
        self.rec(j + 1, nb);
        self.pool.pop();
    }
}

/// blocks.place_admins: (best total, target Block per Admin (-1: the Admins' own Blocks), own Blocks as lists of
/// indices into admins).
pub fn place_admins(blks: &[([u8; 3], u32, f64)], admins: &[Entry], caps: [u8; 4], arrange: bool) -> (f64, Vec<i64>, Vec<Vec<usize>>) {
    let flat = caps[0] == caps[1] && caps[1] == caps[2] && caps[2] == caps[3];
    let mut order: Vec<usize> = (0..admins.len()).collect();
    order.sort_by(|&a, &b| {
        admins[b].0.cmp(&admins[a].0).then(admins[b].1.partial_cmp(&admins[a].1).unwrap()).then(a.cmp(&b))
    });
    let mut p = Place {
        blks: blks.to_vec(),
        admins,
        caps,
        flat,
        arrange,
        order,
        tgt: vec![-1; admins.len()],
        pool: Vec::new(),
        found: false,
        best: 0.0,
        best_tgt: Vec::new(),
        best_own: Vec::new(),
    };
    p.rec(0, 0);
    (p.best, p.best_tgt, p.best_own)
}

/// blocks.best_commit: committed Blocks plus the Admins placed at the end; with arrange, the Blocks as lists of
/// (index into by_type, index into that type's entries).
pub fn best_commit(by_type: &[(usize, Vec<Entry>)], wild: usize, caps: [u8; 4], arrange: bool) -> (f64, Vec<Vec<(usize, usize)>>) {
    let mut blks: Vec<([u8; 3], u32, f64)> = Vec::new();
    let mut owner: Vec<Vec<(usize, usize)>> = Vec::new();
    let mut wi: Option<usize> = None;
    for (ti, (t, v)) in by_type.iter().enumerate() {
        if wild != 0 && *t == wild {
            wi = Some(ti);
            continue;
        }
        for b in commit_blocks(v, caps) {
            blks.push((b.0, b.1, b.2));
            owner.push(b.3.iter().map(|&k| (ti, k)).collect());
        }
    }
    let w: Vec<(usize, Entry)> = match wi {
        Some(ti) => by_type[ti].1.iter().enumerate().filter(|(_, x)| x.0 > 0).map(|(k, x)| (k, *x)).collect(),
        None => Vec::new(),
    };
    let admins: Vec<Entry> = w.iter().map(|(_, x)| *x).collect();
    let (value, tgt, own) = place_admins(&blks, &admins, caps, arrange);
    if !arrange {
        return (value, Vec::new());
    }
    let ti = wi.unwrap_or(0);
    for (a, &bi) in tgt.iter().enumerate() {
        if bi >= 0 {
            owner[bi as usize].push((ti, w[a].0));
        }
    }
    for blk in own {
        owner.push(blk.iter().map(|&a| (ti, w[a].0)).collect());
    }
    (value, owner)
}

/// blocks.total for Blocks (v6 sets stay in score_player); commit: committed Blocks.
pub fn total(by_type: &[(usize, Vec<Entry>)], wild: usize, caps: [u8; 4], commit: bool) -> f64 {
    let mut kv: Vec<(bool, Vec<(u8, u64)>)> = by_type
        .iter()
        .map(|(t, v)| {
            let is_wild = wild != 0 && *t == wild;
            if commit && !is_wild {
                (false, v.iter().map(|&(s, p)| (s, p.to_bits())).collect())
            } else {
                (is_wild, sorted_key(v))
            }
        })
        .collect();
    kv.sort();
    if commit {
        kv.push((true, vec![(255, 0)])); // keeps committed totals apart from free ones in the cache
    }
    let key = (caps, kv);
    if let Some(v) = TOTAL.with(|g| g.borrow().get(&key).copied()) {
        return v;
    }
    let v = if commit { best_commit(by_type, wild, caps, false).0 } else { best(by_type, wild, caps, false).0 };
    TOTAL.with(|g| {
        let mut g = g.borrow_mut();
        if g.len() > 200_000 {
            g.clear();
        }
        g.insert(key, v);
    });
    v
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn small_examples() {
        // 2 T1 + T2 + T3 of ★1 in one Block: 4 × 4
        assert_eq!(best_group(&[(1, 1.0), (1, 1.0), (2, 1.0), (3, 1.0)], [2, 1, 1, 4]).0, 16.0);
        assert_eq!(best_group(&[(1, 1.0), (1, 1.0), (2, 1.0), (3, 1.0)], [1, 1, 1, 3]).0, 10.0);
        assert_eq!(best_group(&[(1, 1.0), (1, 1.0), (1, 1.0), (1, 1.0)], [4, 4, 4, 4]).0, 16.0);
        assert_eq!(best_group(&[(1, 1.0), (1, 1.0), (1, 1.0), (1, 1.0)], [3, 3, 3, 3]).0, 10.0);
        // an Admin T2 joins the Farm T1 + T3
        let bt = vec![(3usize, vec![(1u8, 2.0), (3, 5.0)]), (7, vec![(2, 3.0)])];
        assert_eq!(best(&bt, 7, [1, 1, 1, 3], false).0, 30.0);
        assert_eq!(best(&bt, 0, [1, 1, 1, 3], false).0, 17.0);
        // committed: T1 ★1, T1 ★5, T2 ★2, T1 ★4 -> [1, 5, 2] and [4]
        let farm = vec![(3usize, vec![(1u8, 1.0), (1, 5.0), (2, 2.0), (1, 4.0)])];
        assert_eq!(best_commit(&farm, 7, [2, 1, 1, 4], false).0, 28.0);
        assert_eq!(total(&farm, 7, [2, 1, 1, 4], true), 28.0);
        assert_eq!(total(&farm, 7, [2, 1, 1, 4], false), 34.0);
    }
}
