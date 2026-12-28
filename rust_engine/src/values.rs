//! Constants and card values (values.py, mcts.ESTIMATE): the effect-based value model, the hand anchors the
//! bots use (values.held_value) and the events' values. Floating-point sums follow Python's order exactly.

use crate::data::*;
use serde_json::Value;
use std::collections::HashMap;

#[derive(Clone, Debug)]
pub struct Estimate {
    pub space_weight: f64,
    pub held_affordable: f64,
    pub held_unaffordable: f64,
    pub use_weight: f64,
    pub rounds_per_use: f64,
    pub base_goods_per_turn: f64,
    pub value: [f64; 3], // value_R, value_G, value_W
    pub rounds_per_recall: f64,
    pub rounds_per_recall_free: f64,
    pub armed_weight: f64,
    pub future_weight: f64,
    pub prod_weight: f64,
    pub engine_weight: f64,
}

#[derive(Clone, Debug)]
pub struct Consts {
    pub price: [f64; 6],
    pub budget: f64,
    pub keyword: HashMap<String, f64>,
    pub passive: HashMap<String, f64>,
    pub count: HashMap<String, f64>,
    pub scale: f64,
    pub surplus: HashMap<String, f64>,
    pub est: Estimate,
    pub space_rounds: i32,
    pub endgame_rounds: i32,
    pub opening_rounds: i32,
    pub opening_mult: usize,
    pub opening_horizon: i32,
    pub mid_round: i32,
    pub ref_mult: f64,
    pub engine_ready: i32,
    pub event_hand: Vec<(EvEff, f64)>,
}

fn f(v: &Value, k: &str) -> f64 {
    v[k].as_f64().unwrap_or_else(|| panic!("missing number {k}"))
}

fn map(v: &Value) -> HashMap<String, f64> {
    v.as_object().unwrap().iter().map(|(k, x)| (k.clone(), x.as_f64().unwrap())).collect()
}

impl Consts {
    pub fn from(raw: &Value) -> Consts {
        let vals = &raw["values"];
        let mut price = [0.0; 6];
        for (k, x) in vals["price"].as_object().unwrap() {
            price[key_idx(k)] = x.as_f64().unwrap();
        }
        let e = &raw["estimate"];
        let m = &raw["mcts"];
        Consts {
            price,
            budget: f(vals, "budget"),
            keyword: map(&vals["keyword"]),
            passive: map(&vals["passive"]),
            count: map(&vals["count"]),
            scale: f(vals, "scale"),
            surplus: map(&raw["surplus"]),
            est: Estimate {
                space_weight: f(e, "space_weight"),
                held_affordable: f(e, "held_affordable"),
                held_unaffordable: f(e, "held_unaffordable"),
                use_weight: f(e, "use_weight"),
                rounds_per_use: f(e, "rounds_per_use"),
                base_goods_per_turn: f(e, "base_goods_per_turn"),
                value: [f(e, "value_R"), f(e, "value_G"), f(e, "value_W")],
                rounds_per_recall: f(e, "rounds_per_recall"),
                rounds_per_recall_free: f(e, "rounds_per_recall_free"),
                armed_weight: f(e, "armed_weight"),
                future_weight: f(e, "future_weight"),
                prod_weight: f(e, "prod_weight"),
                engine_weight: f(e, "engine_weight"),
            },
            space_rounds: m["space_rounds"].as_i64().unwrap() as i32,
            endgame_rounds: m["endgame_rounds"].as_i64().unwrap() as i32,
            opening_rounds: m["opening_rounds"].as_i64().unwrap() as i32,
            opening_mult: m["opening_mult"].as_u64().unwrap() as usize,
            opening_horizon: m["opening_horizon"].as_i64().unwrap() as i32,
            mid_round: m["mid_round"].as_i64().unwrap() as i32,
            ref_mult: f(m, "ref_mult"),
            engine_ready: m["engine_ready"].as_i64().unwrap() as i32,
            event_hand: raw["event_values"]
                .as_array()
                .unwrap()
                .iter()
                .map(|x| (event_eff(&x[0]), x[1].as_f64().unwrap()))
                .collect(),
        }
    }

    /// values.price: sum in the dict's key order.
    pub fn price(&self, a: &Amounts) -> f64 {
        let mut s = 0.0;
        for &k in &a.order {
            s += self.price[k] * a.v[k] as f64;
        }
        s
    }

    fn price_scaled(&self, a: &Amounts, n: f64) -> f64 {
        // price({k: v * n}) with v * n computed first, as Python does for conv_per outputs
        let mut s = 0.0;
        for &k in &a.order {
            s += self.price[k] * (a.v[k] as f64 * n);
        }
        s
    }

    fn kw(&self, k: &str) -> f64 {
        *self.keyword.get(k).unwrap_or(&0.0)
    }

    pub fn default_count(&self, c: &Counter) -> f64 {
        let name = match c {
            Counter::OwnTypeOther(_) => "own_type_other",
            Counter::OwnType(_) => "own_type",
            Counter::OwnCards => "own_cards",
            Counter::MoneyDiv(_) => "money_div",
            Counter::OwnFranType(_) => "own_fran_type",
        };
        *self.count.get(name).unwrap_or(&1.0)
    }

    /// values.ability_value
    pub fn ability_value(&self, effs: &[Eff], count: &dyn Fn(&Counter) -> f64) -> f64 {
        let mut v = 0.0;
        for e in effs {
            match e {
                Eff::Gain(a) => v += self.price(a),
                Eff::GainPer { k, n, counter, cap } => {
                    let mut c = count(counter);
                    if *cap > 0 {
                        c = c.min(*cap as f64);
                    }
                    v += self.price[*k] * (*n as f64) * c;
                }
                Eff::KeepTrack(n) => v += self.kw("keep_track") * (*n as f64),
                Eff::Fee(a) => v -= self.price(a),
                Eff::PlaceAct => v += self.kw("place_act"),
                Eff::SellAll { .. } => v += self.kw("sell_all"),
                Eff::ReturnTok => v += self.kw("return_tok"),
                Eff::Scout => v += self.kw("scout"),
                Eff::Consult => v += self.kw("consult"),
                Eff::Move => v += self.kw("move"),
                Eff::FreeBid => v += self.kw("free_bid"),
                Eff::PtsAll { .. } => v += self.kw("pts_all"),
                Eff::Choose(opts) => {
                    // max() over the pieces, first maximum as Python's max
                    let mut best = f64::NEG_INFINITY;
                    for sub in opts {
                        let x = self.ability_value(sub, count);
                        if x > best {
                            best = x;
                        }
                    }
                    v += best;
                }
                Eff::CourtBuy(_) => v += self.kw("court_buy"),
                Eff::Launch { .. } => v += self.kw("launch"),
                Eff::ConvRet { inp, n } => v += (self.kw("return_tok") * (*n as f64) - self.price(inp)).max(0.0),
                _ => {}
            }
        }
        // conversions: (surplus per run, cost per run, cap), best surplus per cost first (stable sort)
        let mut convs: Vec<(f64, f64, u32)> = Vec::new();
        for e in effs {
            let (inp, got, cap, n) = match e {
                Eff::Conv { inp, out, limit } => (inp, out, *limit, None),
                Eff::ConvPer { inp, out, counter, limit } => (inp, out, *limit, Some(count(counter))),
                _ => continue,
            };
            let pts = match n {
                Some(n) => got.v[PTS] as f64 * n,
                None => got.v[PTS] as f64,
            };
            if got.has(PTS) && pts != 0.0 {
                continue;
            }
            let cost = self.price(inp);
            let gp = match n {
                Some(n) => self.price_scaled(got, n),
                None => self.price(got),
            };
            convs.push((gp - cost, cost, cap));
        }
        let key = |c: &(f64, f64, u32)| -(if c.1 != 0.0 { c.0 / c.1 } else { 0.0 });
        convs.sort_by(|a, b| key(a).partial_cmp(&key(b)).unwrap());
        let mut budget = self.budget;
        for (surplus, cost, cap) in convs {
            if surplus <= 0.0 || budget <= 0.0 {
                continue;
            }
            let mut runs = if cost > 0.0 { budget / cost } else { 1.0 };
            if cap > 0 {
                runs = runs.min(cap as f64);
            }
            v += surplus * runs;
            budget -= runs * cost;
        }
        v
    }

    pub fn passive_value(&self, p: &Passive) -> f64 {
        let g = |k: &str| *self.passive.get(k).unwrap_or(&0.0);
        let mut v = 0.0;
        if p.win_ties {
            v += g("win_ties");
        }
        if p.blind2 {
            v += g("blind2");
        }
        if p.refill2 {
            v += g("refill2");
        }
        if p.refill2_claim {
            v += g("refill2_claim");
        }
        if p.claim_refill {
            v += g("claim_refill");
        }
        if p.pts_bonus {
            v += g("pts_bonus");
        }
        if p.pts_bonus_turn {
            v += g("pts_bonus_turn");
        }
        if p.pts_after_red {
            v += g("pts_after_red");
        }
        if p.pts_after2_red {
            v += g("pts_after2_red");
        }
        if p.pts_after2 {
            v += g("pts_after2");
        }
        if p.fran_up > 0 {
            v += g("fran_up") * p.fran_up as f64;
        }
        if p.keep_track > 0 {
            v += g("keep_track") * p.keep_track as f64;
        }
        for &x in &p.track_stop {
            v += g("track_stop") * x as f64;
        }
        v
    }

    /// values.card_value
    pub fn card_value(&self, d: &Card, count: &dyn Fn(&Counter) -> f64) -> f64 {
        self.scale * (self.ability_value(&d.action, count) + self.ability_value(&d.recall, count) + self.passive_value(&d.passive))
    }

    /// values.event_value_re: the v5 events keep their hand values, others are computed.
    pub fn event_value(&self, e: &EvEff) -> f64 {
        for (h, v) in &self.event_hand {
            if h == e {
                return *v;
            }
        }
        let re = |a: &Amounts| self.price(a) / self.price[R];
        match e {
            EvEff::GainAll(a) => re(a),
            EvEff::May(cost, gain) => (re(gain) - re(cost)).max(0.0),
            _ => 0.0,
        }
    }

    /// Fill a card's derived numbers: goods yield (mcts._goods_yield) and its static held value.
    pub fn fill_card(&self, d: &mut Card, comp: &Compiled, types: &mut TypeNames) {
        let mut y = 0.0;
        for e in d.action.iter().chain(d.recall.iter()) {
            if let Eff::Gain(a) = e {
                for k in [R, G, W] {
                    y += a.v[k] as f64 * self.est.value[k];
                }
            }
        }
        d.goods_yield = y;
        let dflt = |c: &Counter| self.default_count(c);
        if d.sheet && d.per_count {
            d.per_default = default_card(comp, &d.name, types).map(Box::new);
        }
        d.held = match self.surplus.get(&d.name) {
            None => self.card_value(d, &dflt),
            Some(&base) if !d.sheet => base,
            Some(&base) => {
                let default = default_card(comp, &d.name, types);
                let delta = match &default {
                    None => 0.0,
                    Some(a) => self.card_value(d, &dflt) - self.card_value(a, &dflt),
                };
                if delta.abs() < 1e-9 {
                    base
                } else {
                    (base + delta).max(0.0)
                }
            }
        };
    }

    /// values.held_value with this player's counts for "per X" abilities.
    pub fn held_with_counts(&self, d: &Card, count: &dyn Fn(&Counter) -> f64) -> f64 {
        if !(d.sheet && d.per_count) {
            return d.held;
        }
        match (self.surplus.get(&d.name), &d.per_default) {
            (Some(&base), Some(a)) => {
                let delta = self.card_value(d, count) - self.card_value(a, count);
                if delta.abs() < 1e-9 {
                    base
                } else {
                    (base + delta).max(0.0)
                }
            }
            _ => self.card_value(d, count),
        }
    }
}

pub fn default_card(comp: &Compiled, name: &str, types: &mut TypeNames) -> Option<Card> {
    comp.rows
        .iter()
        .find(|r| r.concept == name && r.tuning == "A" && r.card.is_some())
        .map(|r| card(r.card.as_ref().unwrap(), types))
}
