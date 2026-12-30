//! The scripted bots (agents.py): the greedy policy that plays the search's playouts, and helpers.

use crate::data::*;
use crate::engine::*;
use crate::pyrand::PyRandom;

/// agents.bot_points: a card's ★ on the scale the bots' hand-tuned constants assume.
pub fn bot_points(s: &State, d: &Card, ref_mult: f64) -> f64 {
    if d.untyped() || d.tier == -1 {
        return d.points;
    }
    d.points * s.cfg().franchise_points_mult / ref_mult
}

/// The first option with the largest key (Python's max keeps the first).
pub fn first_max<'a, T, F: Fn(&T) -> f64>(xs: impl IntoIterator<Item = &'a T>, key: F) -> Option<&'a T>
where
    T: 'a,
{
    let mut best: Option<(&T, f64)> = None;
    for x in xs {
        let k = key(x);
        match best {
            None => best = Some((x, k)),
            Some((_, bk)) if k > bk => best = Some((x, k)),
            _ => {}
        }
    }
    best.map(|b| b.0)
}

pub fn first_min<'a, T, F: Fn(&T) -> f64>(xs: impl IntoIterator<Item = &'a T>, key: F) -> Option<&'a T>
where
    T: 'a,
{
    let mut best: Option<(&T, f64)> = None;
    for x in xs {
        let k = key(x);
        match best {
            None => best = Some((x, k)),
            Some((_, bk)) if k < bk => best = Some((x, k)),
            _ => {}
        }
    }
    best.map(|b| b.0)
}

/// agents._ready_points: points a Recall now would make from the cards carrying p's token.
fn ready_points(s: &State, p: usize) -> i32 {
    let pl = &s.players[p];
    let mut cards: Vec<Uid> = pl.tableau.iter().copied().filter(|&u| s.tokens[u][p] > 0).collect();
    cards.extend(s.market.iter().copied().filter(|&u| s.tokens[u][p] > 0));
    let mut g = [pl.r, pl.g, pl.w];
    let mut pts = 0;
    for u in cards {
        for (inp, cpts, limit) in &s.card(u).pts_convs {
            let mut n = i32::MAX;
            for &k in &inp.order {
                n = n.min(g[k] / inp.v[k]);
            }
            if *limit > 0 {
                n = n.min(*limit as i32);
            }
            for &k in &inp.order {
                g[k] -= n * inp.v[k];
            }
            pts += n * cpts;
        }
    }
    pts
}

fn space_value(s: &State, p: usize, d: &Card) -> i32 {
    for e in &d.action {
        if let Eff::PtsAll { rates, gains, .. } = e {
            let pl = &s.players[p];
            return rates.order.iter().map(|&k| pl.get(k) / rates.v[k] * gains.v[k]).sum();
        }
    }
    0
}

/// agents._types_of: (type id, [(Block slot, ★)]) of p's franchised cards (and, with tableau, the typed cards p
/// holds), types in order of first appearance.
pub fn types_of(s: &State, p: usize, tableau: bool) -> Vec<(usize, Vec<crate::blocks::Entry>)> {
    let pl = &s.players[p];
    let mut out: Vec<(usize, Vec<crate::blocks::Entry>)> = Vec::new();
    let extra: &[Uid] = if tableau { &pl.tableau } else { &[] };
    for &u in pl.franchised.iter().chain(extra.iter()) {
        let d = s.card(u);
        if d.franchisable() && !d.untyped() {
            let e = (crate::blocks::slot(d.tier), d.points);
            match out.iter().position(|(t, _)| *t == d.type_id) {
                Some(i) => out[i].1.push(e),
                None => out.push((d.type_id, vec![e])),
            }
        }
    }
    out
}

/// The current Blocks total of by_type (0 without Blocks), computed once per decision for block_gain.
pub fn blocks_total(s: &State, by_type: &[(usize, Vec<crate::blocks::Entry>)]) -> f64 {
    match s.st.blocks {
        Some(caps) => crate::blocks::total(by_type, s.st.wild, caps, s.st.commit),
        None => 0.0,
    }
}

/// agents.block_gain: what d adds to the best Block arrangement (before = blocks_total(by_type)), on the
/// bot_points scale.
pub fn block_gain(s: &State, by_type: &[(usize, Vec<crate::blocks::Entry>)], before: f64, d: &Card, ref_mult: f64) -> f64 {
    let caps = match s.st.blocks {
        Some(c) if !(d.untyped() || d.tier == -1) => c,
        _ => return bot_points(s, d, ref_mult),
    };
    let mut after = by_type.to_vec();
    let e = (crate::blocks::slot(d.tier), d.points);
    match after.iter().position(|(t, _)| *t == d.type_id) {
        Some(i) => after[i].1.push(e),
        None => after.push((d.type_id, vec![e])),
    }
    (crate::blocks::total(&after, s.st.wild, caps, s.st.commit) - before) * s.cfg().franchise_points_mult / ref_mult
}

pub const EPS_PLACE: f64 = 0.25;
pub const EPS_PICK: f64 = 0.1;
pub const WIN_SHARE: f64 = 0.25;

pub struct Greedy {
    pub rng: PyRandom,
    pub engine: bool,
    pub ref_mult: f64,
    pub engine_ready: i32,
    pub blocks: bool, // MCTS flag k (Dec 20): Block-aware buys, franchises and placing
}

impl Greedy {
    pub fn new(seed: u64, engine: bool, ref_mult: f64, engine_ready: i32) -> Greedy {
        Greedy { rng: PyRandom::new(seed), engine, ref_mult, engine_ready, blocks: false }
    }

    /// GreedyAgent.act
    pub fn act(&mut self, s: &State, options_in: &[Action]) -> Action {
        let p = s.actor;
        let pl = &s.players[p];
        let f = s.stack.last().unwrap();
        let fk = f.kind();
        let mut kinds: Vec<&'static str> = Vec::with_capacity(8);
        for a in options_in {
            let k = a.kind();
            if !kinds.contains(&k) {
                kinds.push(k);
            }
        }
        // the kinds on offer; "recall" can be removed below, which `has` checks against the list itself
        let has = |opts: &[Action], k: &str| {
            if !kinds.contains(&k) {
                return false;
            }
            k != "recall" || opts.iter().any(|a| a.kind() == k)
        };
        let rm = self.ref_mult;
        let bp = |u: Uid| bot_points(s, s.card(u), rm);
        let mut owned_opts: Vec<Action>;
        let mut options: &[Action] = options_in;
        if self.engine && has(options, "recall") && ready_points(s, p) >= self.engine_ready {
            return Action::Recall;
        }
        if self.engine && has(options, "own") {
            if let Some(a) = options.iter().find(|a| matches!(a, Action::Own(u) if s.card(*u).pts_card)) {
                return a.clone();
            }
        }
        if self.engine && has(options, "fbid") && pl.supply > 1 {
            if let Some(a) = options.iter().find(|a| matches!(a, Action::FBid(u) if s.card(*u).pts_card)) {
                return a.clone();
            }
        }
        if has(options, "evyes") {
            return Action::EvYes;
        }
        if has(options, "ptsall") {
            if s.round >= s.cfg().max_rounds - 1 {
                let all: Vec<&Action> = options.iter().filter(|a| a.kind() == "ptsall").collect();
                let best = first_max(all.iter().copied(), |a| match a {
                    Action::PtsAll(sub) => sub.len() as f64,
                    _ => 0.0,
                });
                return best.unwrap().clone();
            }
            return Action::Skip;
        }
        if has(options, "fran") {
            let fr: Vec<&Action> = options.iter().filter(|a| a.kind() == "fran").collect();
            if self.blocks {
                if self.rng.random() < EPS_PICK {
                    let i = self.rng.choice_idx(fr.len());
                    return fr[i].clone();
                }
                let bt = types_of(s, p, false);
                let b0 = blocks_total(s, &bt);
                return first_max(fr.iter().copied(), |a| match a {
                    Action::Fran(u) => block_gain(s, &bt, b0, s.card(*u), rm),
                    _ => 0.0,
                })
                .unwrap()
                .clone();
            }
            return first_max(fr.iter().copied(), |a| match a {
                Action::Fran(u) => bp(*u),
                _ => 0.0,
            })
            .unwrap()
            .clone();
        }
        if has(options, "recall") && fk != "main" {
            if pl.supply <= 1 && s.tokens_out(p) >= 4 {
                return Action::Recall;
            }
            owned_opts = options.to_vec();
            owned_opts.retain(|a| *a != Action::Recall);
            options = &owned_opts;
        }
        if has(options, "fbid") {
            if pl.supply > 2 {
                let fb: Vec<&Action> = options.iter().filter(|a| a.kind() == "fbid").collect();
                return first_max(fb.iter().copied(), |a| match a {
                    Action::FBid(u) => bp(*u),
                    _ => 0.0,
                })
                .unwrap()
                .clone();
            }
            return Action::Skip;
        }
        if has(options, "claim") {
            if pl.supply > 1 {
                return options.iter().find(|a| a.kind() == "claim").unwrap().clone();
            }
            return Action::NoClaim;
        }
        if has(options, "sdrop") {
            return first_min(options.iter(), |a| match a {
                Action::SDrop(u) => s.card(*u).held + bp(*u),
                _ => 0.0,
            })
            .unwrap()
            .clone();
        }
        if has(options, "pick") {
            return first_max(options.iter(), |a| match a {
                Action::Pick(u) => bp(*u),
                _ => 0.0,
            })
            .unwrap()
            .clone();
        }
        if has(options, "buy") {
            let buys: Vec<&Action> = options.iter().filter(|a| matches!(a, Action::Buy(u) if s.card(*u).tier > 0)).collect();
            if !buys.is_empty() && self.blocks {
                if self.rng.random() < EPS_PICK {
                    let i = self.rng.choice_idx(buys.len());
                    return buys[i].clone();
                }
                let bt = types_of(s, p, true);
                let b0 = blocks_total(s, &bt);
                return first_max(buys.iter().copied(), |a| match a {
                    Action::Buy(u) => block_gain(s, &bt, b0, s.card(*u), rm) * 2.33 - 0.5 * s.price(p, *u) as f64,
                    _ => 0.0,
                })
                .unwrap()
                .clone();
            }
            if !buys.is_empty() {
                return first_max(buys.iter().copied(), |a| match a {
                    Action::Buy(u) => bp(*u) * 2.33 - 0.5 * s.price(p, *u) as f64,
                    _ => 0.0,
                })
                .unwrap()
                .clone();
            }
            if fk == "more_buy" {
                return Action::Done;
            }
        }
        if fk == "main" {
            if s.round >= s.cfg().max_rounds - 1 {
                if let Some(a) = options.iter().find(|a| matches!(a, Action::Place(u) if space_value(s, p, s.card(*u)) >= 2)) {
                    return a.clone();
                }
            }
            let places: Vec<Action> = options.iter().filter(|a| matches!(a, Action::Place(u) if s.card(*u).tier > 0)).cloned().collect();
            if has(options, "recall") && (pl.supply <= 2 || places.is_empty()) {
                return Action::Recall;
            }
            if !places.is_empty() && self.blocks {
                if self.rng.random() < EPS_PLACE {
                    return self.rng.choice(&places);
                }
                let bt = types_of(s, p, true);
                let b0 = blocks_total(s, &bt);
                let me = pl.track;
                return first_max(places.iter(), |a| match a {
                    Action::Place(u) => {
                        let d = s.card(*u);
                        let behind = s.tokens[*u].iter().enumerate().any(|(q, &c)| q != p && c > 0 && s.players[q].track > me);
                        d.held + block_gain(s, &bt, b0, d, rm) * if behind { WIN_SHARE } else { 1.0 }
                    }
                    _ => 0.0,
                })
                .unwrap()
                .clone();
            }
            if !places.is_empty() {
                // `places and (rng.random() < 0.8 or not blinds)`: no blind draws, so place either way
                let _ = self.rng.random() < 0.8;
                return self.rng.choice(&places);
            }
            let fallback = self.rng.choice(options); // Python evaluates next()'s default first
            return options.iter().find(|a| matches!(a.kind(), "buy" | "pass" | "recall")).cloned().unwrap_or(fallback);
        }
        if has(options, "own") {
            return options.iter().find(|a| a.kind() == "own").unwrap().clone();
        }
        if has(options, "n") {
            let useful = match f {
                Frame::Ab { uid, which, i, .. } => {
                    let effs = s.ab_effs(*uid, *which);
                    match &effs[*i] {
                        Eff::Conv { out, .. } | Eff::ConvPer { out, .. } => out.has(G) || out.has(W) || out.has(PTS),
                        _ => false,
                    }
                }
                _ => false,
            };
            if useful {
                return first_max(options.iter(), |a| match a {
                    Action::N(k) => *k as f64,
                    _ => 0.0,
                })
                .unwrap()
                .clone();
            }
            return Action::N(0);
        }
        if has(options, "hdrop") {
            for r in [R, G, W] {
                if options.contains(&Action::HDrop(r)) {
                    return Action::HDrop(r);
                }
            }
        }
        if has(options, "sell") {
            if s.round >= s.cfg().max_rounds - 1 {
                return first_max(options.iter().filter(|a| a.kind() == "sell"), |a| match a {
                    Action::Sell(k) => pl.get(*k) as f64,
                    _ => 0.0,
                })
                .unwrap()
                .clone();
            }
            return Action::Skip;
        }
        if has(options, "pay_tok") {
            let u = match options.iter().find(|a| a.kind() == "pay_tok").unwrap() {
                Action::PayTok(u) => *u,
                _ => unreachable!(),
            };
            let winning = s.market.contains(&u)
                && s.card(u).tier > 0
                && (0..s.cfg().num_players).all(|q| q == p || s.tokens[u][q] == 0 || s.players[q].track <= pl.track);
            let keep = Action::KeepTok(u);
            return if winning && options.contains(&keep) { keep } else { Action::PayTok(u) };
        }
        if has(options, "rtake") {
            // v26 recall_pick: take every token back
            return options.iter().find(|a| a.kind() == "rtake").unwrap().clone();
        }
        if has(options, "track") || has(options, "keep") {
            return first_max(options.iter(), |a| match a {
                Action::Track(t) | Action::Keep(t) => *t as f64,
                _ => 0.0,
            })
            .unwrap()
            .clone();
        }
        self.rng.choice(options)
    }
}
