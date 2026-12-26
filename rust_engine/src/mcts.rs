//! The search bot (mcts.py): the position estimate (flags f and r), rewards, determinizing hidden cards,
//! and Monte Carlo tree search with tree reuse. Float arithmetic follows Python's order.

use crate::agents::{bot_points, Greedy};
use crate::data::*;
use crate::engine::*;
use crate::pyrand::PyRandom;
use crate::values::Consts;
use std::borrow::Cow;
use std::sync::Arc;

// ---------------------------------------------------------------- the estimate

fn end_value(d: &Card, by_type: &[(usize, Vec<(u8, f64)>)]) -> f64 {
    let mut v = 0i32;
    for e in &d.end {
        match e {
            End::Types { pts, cap } => {
                let n = by_type.len() as i32;
                v += pts * match cap {
                    Some(c) => n.min(*c),
                    None => n,
                };
            }
            End::Largest { pts } => v += pts * by_type.iter().map(|(_, x)| x.len() as i32).max().unwrap_or(0),
            _ => {}
        }
    }
    v as f64
}

fn marginal(s: &State, d: &Card, by_type: &mut Vec<(usize, Vec<(u8, f64)>)>) -> f64 {
    if d.untyped() {
        return d.points + end_value(d, by_type);
    }
    let e = (crate::blocks::slot(d.tier), d.points);
    if let Some(caps) = s.st.blocks {
        // v7 Blocks: the change in the best arrangement's total
        let before = crate::blocks::total(by_type, s.st.wild, caps, s.st.commit);
        match by_type.iter().position(|(t, _)| *t == d.type_id) {
            Some(i) => by_type[i].1.push(e),
            None => by_type.push((d.type_id, vec![e])),
        }
        return (crate::blocks::total(by_type, s.st.wild, caps, s.st.commit) - before) * s.cfg().franchise_points_mult;
    }
    let v = match by_type.iter().position(|(t, _)| *t == d.type_id) {
        Some(i) => &mut by_type[i].1,
        None => {
            by_type.push((d.type_id, Vec::new()));
            &mut by_type.last_mut().unwrap().1
        }
    };
    let sum = |v: &Vec<(u8, f64)>| {
        let mut x = 0.0;
        for y in v {
            x += y.1;
        }
        x
    };
    let before = v.len() as f64 * sum(v);
    v.push(e);
    if d.double_set() {
        v.push((0, 0.0));
    }
    (v.len() as f64 * sum(v) - before) * s.cfg().franchise_points_mult
}

fn held_value(s: &State, c: &Consts, p: usize, u: Uid) -> f64 {
    let d = s.card(u);
    if !(d.sheet && d.per_count) {
        return d.held;
    }
    c.held_with_counts(d, &|ctr: &Counter| s.count(p, u, ctr) as f64)
}

/// mcts.estimate
pub fn estimate(s: &State, c: &Consts, p: usize, feasible: bool, engine: bool) -> f64 {
    let e = &c.est;
    let cfg = s.cfg();
    let sc = s.score_player(p);
    let pl = &s.players[p];
    let pending = (s.tokens_out(p) * cfg.token_value + pl.track) as f64 / cfg.money_per_point as f64;
    let mut by_type: Vec<(usize, Vec<(u8, f64)>)> = Vec::new(); // (Block slot, ★)
    for &u in &pl.franchised {
        let d = s.card(u);
        if d.franchisable() && !d.untyped() {
            let en = (crate::blocks::slot(d.tier), d.points);
            match by_type.iter_mut().find(|(t, _)| *t == d.type_id) {
                Some((_, v)) => v.push(en),
                None => by_type.push((d.type_id, vec![en])),
            }
            if d.double_set() {
                by_type.iter_mut().find(|(t, _)| *t == d.type_id).unwrap().1.push((0, 0.0));
            }
        }
    }
    let mut goods = [pl.r, pl.g, pl.w];
    if cfg.hold_limit > 0 {
        let mut over = goods[0] + goods[1] + goods[2] - cfg.hold_limit;
        for k in 0..3 {
            if over <= 0 {
                break;
            }
            let cut = goods[k].min(over);
            goods[k] -= cut;
            over -= cut;
        }
    }
    let mut held = 0.0;
    let rounds_left = (cfg.max_rounds - s.round + 1).max(0) as f64;
    let uses_left = rounds_left / e.rounds_per_use;
    let mut cands: Vec<Uid> = Vec::new();
    for &u in &pl.tableau {
        held += e.use_weight * held_value(s, c, p, u) * uses_left;
        if s.card(u).franchisable() {
            cands.push(u);
        }
    }
    if feasible {
        // stable sort by -bot_points
        cands.sort_by(|a, b| {
            let ka = -bot_points(s, s.card(*a), c.ref_mult);
            let kb = -bot_points(s, s.card(*b), c.ref_mult);
            ka.partial_cmp(&kb).unwrap()
        });
    }
    if !feasible {
        let mut g = goods;
        let mut bt = by_type.clone();
        for &u in &cands {
            let d = s.card(u);
            let ok = d.fr.order.iter().all(|&k| k < 3 && g[k] >= d.fr.v[k]);
            if ok {
                for &k in &d.fr.order {
                    g[k] -= d.fr.v[k];
                }
            }
            let w = if ok { e.held_affordable } else { e.held_unaffordable };
            held += w * marginal(s, d, &mut bt);
        }
        return sc.total + pending + held;
    }
    let mut ysum = 0.0;
    for &u in &pl.tableau {
        ysum += s.card(u).goods_yield;
    }
    let rate = e.base_goods_per_turn + ysum / e.rounds_per_use;
    let mut budget0 = rate * rounds_left;
    if !s.event_deck.is_empty() {
        let mut ev = 0.0;
        for &k in &s.event_deck {
            ev += s.st.events[k].value;
        }
        budget0 += ev;
    }
    let goods0 = [goods[0] as f64, goods[1] as f64, goods[2] as f64];
    let space = s.st.space_rates.clone();
    let floor = |g: &[f64; 3]| -> f64 {
        match &space {
            None => 0.0,
            Some((r, gn)) => {
                let mut x = 0.0;
                for k in 0..3 {
                    x += g[k] / r.v[k] as f64 * gn.v[k] as f64;
                }
                let v = pl.money as f64 / r.v[M] as f64 * gn.v[M] as f64 + x;
                e.space_weight * v
            }
        }
    };
    let franchise_route = |cands_used: &[Uid], by_type: &Vec<(usize, Vec<(u8, f64)>)>| -> (f64, [f64; 3], f64) {
        let mut g = goods0;
        let mut budget = budget0;
        let mut val = 0.0;
        let mut bt = by_type.clone();
        let mut slots = rounds_left;
        for &u in cands_used {
            if slots <= 0.0 {
                break;
            }
            let d = s.card(u);
            let fr = &d.fr;
            let w;
            if fr.order.iter().all(|&k| g[k] >= fr.v[k] as f64) {
                for &k in &fr.order {
                    g[k] -= fr.v[k] as f64;
                }
                w = e.held_affordable;
            } else {
                let mut short = 0.0;
                for &k in &fr.order {
                    short += (fr.v[k] as f64 - g[k]).max(0.0) * e.value[k];
                }
                if short > budget {
                    continue;
                }
                budget -= short;
                for &k in &fr.order {
                    g[k] = (g[k] - fr.v[k] as f64).max(0.0);
                }
                w = e.held_unaffordable;
            }
            val += w * marginal(s, d, &mut bt);
            slots -= 1.0;
        }
        (val, g, budget)
    };
    if !engine {
        let (val, g, _) = franchise_route(&cands, &by_type);
        return sc.total + pending + held + val + floor(&g);
    }
    let eng: Vec<Uid> = pl.tableau.iter().copied().filter(|&u| !s.card(u).pts_convs.is_empty()).collect();
    let market: Vec<Uid> =
        s.market.iter().copied().filter(|&u| s.tokens[u][p] > 0 && !s.card(u).pts_convs.is_empty()).collect();
    let n_rc = rounds_left / e.rounds_per_recall_free;
    let ps = s.passives(p);
    // mcts._showroom_bonus: Showroom G and H (Dec 3) pay only for cards making ★2 or more per fire
    let (bonus, bmin) = if ps.pts_bonus {
        (BONUS_PTS, 0.0)
    } else if ps.pts_after_red {
        (BONUS_RED_PTS, 0.0)
    } else if ps.pts_after2_red {
        (BONUS_RED_PTS, 2.0)
    } else if ps.pts_after2 {
        (BONUS_PTS, 2.0)
    } else {
        (0.0, 0.0)
    };
    let (mut val_a, g_a, b_a) = franchise_route(&cands, &by_type);
    val_a += engine_value(s, c, p, &[], &market, &g_a, b_a, n_rc, bonus, bmin).max(floor(&g_a));
    if eng.is_empty() {
        return sc.total + pending + held + val_a;
    }
    let rest: Vec<Uid> = cands.iter().copied().filter(|u| !eng.contains(u)).collect();
    let (mut val_b, g_b, b_b) = franchise_route(&rest, &by_type);
    let mut sub = 0.0;
    for &u in &eng {
        sub += e.use_weight * held_value(s, c, p, u) * uses_left;
    }
    val_b -= sub;
    val_b += engine_value(s, c, p, &eng, &market, &g_b, b_b, n_rc, bonus, bmin).max(floor(&g_b));
    sc.total + pending + held + val_a.max(val_b)
}

/// mcts._engine_value
#[allow(clippy::too_many_arguments)]
/// mcts.BONUS_PTS / BONUS_RED_PTS: Showroom A's ★1, Showroom F's ★1 and 1 Red, per card that made points per Recall.
const BONUS_PTS: f64 = 1.0;
const BONUS_RED_PTS: f64 = 1.5;

fn engine_value(s: &State, c: &Consts, p: usize, owned: &[Uid], market: &[Uid], goods: &[f64; 3], budget: f64, n_rc: f64, bonus: f64, bmin: f64) -> f64 {
    let e = &c.est;
    let all: Vec<Uid> = owned.iter().chain(market.iter()).copied().collect();
    if n_rc <= 0.0 && !all.iter().any(|&u| s.tokens[u][p] > 0) {
        return 0.0;
    }
    struct Cv<'a> {
        ratio: f64,
        inp: &'a Amounts,
        pts: i32,
        slots: f64,
        u: Uid,
        fires: f64,
    }
    let mut convs: Vec<Cv> = Vec::new();
    for &u in &all {
        let armed = s.tokens[u][p] > 0;
        let mut fires = if armed { e.armed_weight } else { 0.0 };
        if owned.contains(&u) {
            fires += e.future_weight * (n_rc - if armed { 1.0 } else { 0.0 }).max(0.0);
        }
        if fires <= 0.0 {
            continue;
        }
        for (inp, pts, limit) in &s.card(u).pts_convs {
            let mut cost = 0.0;
            for &k in &inp.order {
                cost += inp.v[k] as f64 * e.value[k];
            }
            let lim = if *limit > 0 { *limit as f64 } else { 99.0 };
            convs.push(Cv { ratio: *pts as f64 / cost, inp, pts: *pts, slots: fires * lim, u, fires });
        }
    }
    convs.sort_by(|a, b| (-a.ratio).partial_cmp(&(-b.ratio)).unwrap());
    let mut g = *goods;
    let mut b = budget * e.prod_weight;
    let mut val = 0.0;
    let mut used: Vec<(Uid, f64, f64)> = Vec::new(); // (card, fires, ★ over its fires)
    for cv in &convs {
        let mut n = 0.0;
        while n < cv.slots - 1e-9 {
            let step = (cv.slots - n).min(1.0);
            let mut short = 0.0;
            for &k in &cv.inp.order {
                short += (cv.inp.v[k] as f64 - g[k]).max(0.0) * e.value[k];
            }
            if short > b + 1e-9 {
                break;
            }
            b -= short * step;
            for &k in &cv.inp.order {
                g[k] = (g[k] - cv.inp.v[k] as f64 * step).max(0.0);
            }
            n += step;
        }
        if n > 0.0 {
            val += n * cv.pts as f64;
            match used.iter_mut().find(|(u, _, _)| *u == cv.u) {
                Some((_, f, m)) => {
                    *f = f.max(cv.fires);
                    *m += n * cv.pts as f64;
                }
                None => used.push((cv.u, cv.fires, n * cv.pts as f64)),
            }
        }
    }
    if bonus > 0.0 {
        let mut x = 0.0;
        for (_, f, m) in &used {
            if bmin == 0.0 || *m >= bmin * f - 1e-9 {
                x += f;
            }
        }
        val += bonus * x;
    }
    e.engine_weight * val
}

/// Flag 'g' (mcts.CLIMB): weights of winning, beating each rival, own score; the score for the top of the scale.
const CLIMB: (f64, f64, f64, f64) = (0.5, 0.4, 0.1, 100.0);

/// "0.5/0.35/0.15[/100]" -> the climb weights (mcts.parse_climb); empty -> CLIMB.
pub fn parse_climb(text: &str) -> (f64, f64, f64, f64) {
    if text.is_empty() {
        return CLIMB;
    }
    let w: Vec<f64> = text.split('/').map(|x| x.parse().expect("climb weight")).collect();
    match w.len() {
        3 => (w[0], w[1], w[2], CLIMB.3),
        4 => (w[0], w[1], w[2], w[3]),
        _ => panic!("climb weights are WIN/RIVALS/OWN[/SCALE]: {text}"),
    }
}

pub fn rewards(s: &State, c: &Consts, feasible: bool, engine: bool, climb: Option<(f64, f64, f64, f64)>) -> Vec<f64> {
    let n = s.cfg().num_players;
    let vals: Vec<f64> = match &s.result {
        Some(r) if s.done => r.iter().map(|x| x.total).collect(),
        _ => (0..n).map(|p| estimate(s, c, p, feasible, engine)).collect(),
    };
    (0..n)
        .map(|p| {
            let best_other = (0..n).filter(|&q| q != p).map(|q| vals[q]).fold(f64::NEG_INFINITY, |a, b| if b > a { b } else { a });
            let w = 0.5 + 0.5 * ((vals[p] - best_other) / 8.0).tanh();
            let cw = match climb {
                None => return w,
                Some(x) => x,
            };
            let mut pair = 0.0;
            for q in 0..n {
                if q != p {
                    pair += 0.5 + 0.5 * ((vals[p] - vals[q]) / 8.0).tanh();
                }
            }
            let pair = pair / (n - 1) as f64;
            let own = (vals[p] / cw.3).max(0.0).min(1.0);
            cw.0 * w + cw.1 * pair + cw.2 * own
        })
        .collect()
}

// ---------------------------------------------------------------- hidden information

fn resample(rng: &mut PyRandom, vals: &mut Vec<Uid>) {
    rng.shuffle(vals);
}

/// engine.determinize: resample what player `me` cannot see.
pub fn determinize(s: &mut State, me: usize, rng: &mut PyRandom) {
    for t in 1..4i32 {
        // slots: the deck, others' setup hands of this tier (bottom of the stack first), others' face-down removals
        let mut vals: Vec<Uid> = s.decks[t as usize].clone();
        for f in &s.stack {
            if let Frame::Discard { p, hand, tier, .. } = f {
                if *p != me && *tier == t {
                    vals.extend(hand.iter().copied());
                }
            }
        }
        for x in &s.removed {
            if x.0 != me as i64 && x.2 == t {
                vals.push(x.1);
            }
        }
        resample(rng, &mut vals);
        let mut it = vals.into_iter();
        let dl = s.decks[t as usize].len();
        for i in 0..dl {
            s.decks[t as usize][i] = it.next().unwrap();
        }
        for f in s.stack.iter_mut() {
            if let Frame::Discard { p, hand, tier, .. } = f {
                if *p != me && *tier == t {
                    for h in hand.iter_mut() {
                        *h = it.next().unwrap();
                    }
                }
            }
        }
        for x in s.removed.iter_mut() {
            if x.0 != me as i64 && x.2 == t {
                x.1 = it.next().unwrap();
            }
        }
    }
    let mut vals: Vec<Uid> = s.unused_starters.clone();
    for f in &s.stack {
        if let Frame::SKeep { p, hand, .. } = f {
            if *p != me {
                vals.extend(hand.iter().copied());
            }
        }
    }
    for x in &s.removed {
        if x.0 != me as i64 && x.2 == -2 {
            vals.push(x.1);
        }
    }
    resample(rng, &mut vals);
    let mut it = vals.into_iter();
    for i in 0..s.unused_starters.len() {
        s.unused_starters[i] = it.next().unwrap();
    }
    for f in s.stack.iter_mut() {
        if let Frame::SKeep { p, hand, .. } = f {
            if *p != me {
                for h in hand.iter_mut() {
                    *h = it.next().unwrap();
                }
            }
        }
    }
    for x in s.removed.iter_mut() {
        if x.0 != me as i64 && x.2 == -2 {
            x.1 = it.next().unwrap();
        }
    }
    rng.shuffle(&mut s.event_deck);
}

// ---------------------------------------------------------------- the tree

pub struct Node {
    pub player: usize,
    pub children: Vec<(Action, Box<Node>)>,
    pub visits: u32,
    pub avail: u32,
    pub total: f64,
}

impl Node {
    fn new(player: usize) -> Node {
        Node { player, children: Vec::new(), visits: 0, avail: 1, total: 0.0 }
    }
    fn child(&self, a: &Action) -> Option<usize> {
        self.children.iter().position(|(x, _)| x == a)
    }
}

const MAJOR: [&str; 10] = ["main", "pre", "post", "more_buy", "tfran", "fran", "discard", "spick", "skeep", "sswap"];

/// mcts.lock_filter: the lockout test bot never Recalls while anything else is legal; on its main action it bids
/// on typed market cards it hasn't bid on, then places on public spaces, then buys. Free franchises stay open.
pub fn lock_filter(s: &State, options: &[Action]) -> Vec<Action> {
    let mut opts: Vec<Action> = options.iter().filter(|a| a.kind() != "recall").cloned().collect();
    if opts.is_empty() {
        opts = options.to_vec();
    }
    if !matches!(s.stack.last(), Some(Frame::Main { .. })) {
        return opts;
    }
    let fran: Vec<Action> = opts.iter().filter(|a| a.kind() == "fran").cloned().collect();
    for step in 0..3 {
        let mut pick: Vec<Action> = opts
            .iter()
            .filter(|a| match (step, a) {
                (0, Action::Place(u)) => s.card(*u).tier > 0,
                (1, Action::Place(_)) => true,
                (2, Action::Buy(_)) => true,
                _ => false,
            })
            .cloned()
            .collect();
        if !pick.is_empty() {
            pick.extend(fran.iter().cloned());
            return pick;
        }
    }
    opts
}

pub fn prune<'a>(s: &State, c: &Consts, legal: &'a [Action]) -> Cow<'a, [Action]> {
    if s.round > s.cfg().max_rounds - c.space_rounds || !legal.iter().any(|a| a.kind() == "ptsall") {
        return Cow::Borrowed(legal);
    }
    Cow::Owned(legal.iter().filter(|a| a.kind() != "ptsall").cloned().collect())
}

pub struct Mcts {
    pub rng: PyRandom,
    pub policy: Greedy,
    pub iters: usize,
    pub horizon: i32,
    pub c: f64,
    pub sub_frac: f64,
    pub feasible: bool,
    pub endgame: bool,
    pub opening: bool,
    pub lookahead: bool,
    pub engine: bool,
    pub climb: Option<(f64, f64, f64, f64)>,
    pub reuse: bool,
    pub holder: Option<Box<Node>>,
    pub last_step: i64,
    pub decisions: u64,
    pub iterations: u64,
    pub seconds: f64,
    pub consts: Arc<Consts>,
    pub lock: bool, // lockout test bot ('lock-mcts:...'): see lock_filter
}

impl Mcts {
    pub fn new(seed: u64, iters: usize, horizon: i32, reuse: &str, flags: &str, weights: &str, consts: Arc<Consts>) -> Mcts {
        if !weights.is_empty() && !flags.contains('g') {
            panic!("climb weights need flag g");
        }
        for ch in flags.chars() {
            if !"feolrgk".contains(ch) {
                panic!("MCTS flag {ch} is not supported by the Rust engine (use f, e, o, l, r, g, k)");
            }
        }
        if reuse != "none" && reuse != "own" {
            panic!("the Rust engine supports tree reuse none or own (got {reuse})");
        }
        let engine = flags.contains('r');
        if engine && !flags.contains('f') {
            panic!("MCTS flag r (Recall engines) needs flag f");
        }
        Mcts {
            rng: PyRandom::new(seed),
            policy: Greedy { blocks: flags.contains('k'), ..Greedy::new(seed + 7919, engine, consts.ref_mult, consts.engine_ready) },
            iters,
            horizon,
            c: 0.7,
            sub_frac: 0.25,
            feasible: flags.contains('f'),
            endgame: flags.contains('e'),
            opening: flags.contains('o'),
            lookahead: flags.contains('l'),
            engine,
            climb: if flags.contains('g') { Some(parse_climb(weights)) } else { None },
            reuse: reuse == "own",
            holder: None,
            last_step: -1,
            decisions: 0,
            iterations: 0,
            seconds: 0.0,
            consts,
            lock: false,
        }
    }

    pub fn observe(&mut self, step: i64, a: &Action) {
        if !self.reuse || step == self.last_step {
            return;
        }
        self.last_step = step;
        self.holder = match self.holder.take() {
            Some(mut node) => match node.child(a) {
                Some(i) => Some(node.children.swap_remove(i).1),
                None => None,
            },
            None => None,
        };
    }

    /// MCTSAgent.act
    pub fn act(&mut self, state: &State, options_in: &[Action]) -> Action {
        let c = self.consts.clone();
        let locked;
        let options_in = if self.lock {
            locked = lock_filter(state, options_in);
            &locked[..]
        } else {
            options_in
        };
        let options = prune(state, &c, options_in);
        if options.len() == 1 {
            return options[0].clone();
        }
        let t0 = std::time::Instant::now();
        let big = MAJOR.contains(&state.stack.last().unwrap().kind());
        let mut n = if big { self.iters } else { 8.max((self.iters as f64 * self.sub_frac) as usize) };
        let mut root = if self.reuse { self.holder.take().unwrap_or_else(|| Box::new(Node::new(0))) } else { Box::new(Node::new(0)) };
        let mut horizon = self.horizon;
        if !state.started || state.round <= c.opening_rounds {
            if self.opening && big {
                n *= c.opening_mult;
            }
            if self.lookahead {
                horizon = horizon.max(c.opening_horizon);
            }
        }
        let mut stop_round = state.round + horizon;
        if self.endgame && state.round > state.cfg().max_rounds - c.endgame_rounds {
            stop_round = i32::MAX;
        }
        let me = state.actor;
        for _ in 0..n {
            let mut s = state.clone_light();
            determinize(&mut s, me, &mut self.rng);
            // selection / expansion: path of child indices from the root
            let mut path: Vec<usize> = Vec::new();
            {
                let mut node: &mut Node = &mut root;
                while !s.done {
                    let legal = if self.lock && path.is_empty() { options.clone() } else { prune(&s, &c, &s.options) };
                    let untried: Vec<&Action> = legal.iter().filter(|a| node.child(a).is_none()).collect();
                    for a in legal.iter() {
                        if let Some(i) = node.child(a) {
                            node.children[i].1.avail += 1;
                        }
                    }
                    if !untried.is_empty() {
                        let a = (*untried[self.rng.choice_idx(untried.len())]).clone();
                        node.children.push((a.clone(), Box::new(Node::new(s.actor))));
                        path.push(node.children.len() - 1);
                        s.apply(&a);
                        break;
                    }
                    let logs = self.c;
                    let mut best: Option<usize> = None;
                    let mut best_v = -1.0f64;
                    for a in legal.iter() {
                        let i = node.child(a).unwrap();
                        let ch = &node.children[i].1;
                        let v = ch.total / ch.visits as f64 + logs * ((ch.avail as f64).ln() / ch.visits as f64).sqrt();
                        if v > best_v {
                            best = Some(i);
                            best_v = v;
                        }
                    }
                    let i = best.unwrap();
                    let a = node.children[i].0.clone();
                    s.apply(&a);
                    path.push(i);
                    node = &mut node.children[i].1;
                }
            }
            // rollout
            while !s.done && s.round < stop_round {
                let a = self.policy.act(&s, &s.options);
                s.apply(&a);
            }
            let r = rewards(&s, &c, self.feasible, self.engine, self.climb);
            let mut node: &mut Node = &mut root;
            for &i in &path {
                node = &mut node.children[i].1;
                node.visits += 1;
                node.total += r[node.player];
            }
        }
        self.decisions += 1;
        self.iterations += n as u64;
        self.seconds += t0.elapsed().as_secs_f64();
        let mut best: Option<(usize, u32)> = None;
        for a in options.iter() {
            if let Some(i) = root.child(a) {
                let v = root.children[i].1.visits;
                if best.map_or(true, |(_, bv)| v > bv) {
                    best = Some((i, v));
                }
            }
        }
        let action = root.children[best.unwrap().0].0.clone();
        if self.reuse {
            self.holder = Some(root);
        }
        action
    }
}
