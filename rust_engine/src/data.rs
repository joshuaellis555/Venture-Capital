//! Cards, events and constants, read from the JSON that `python -m auction_engine.export` writes.
//! Effects mirror the Python tuples (cards.py / cardtext.py); see those for their meaning.

use serde_json::Value;
use std::collections::HashMap;

pub const R: usize = 0;
pub const G: usize = 1;
pub const W: usize = 2;
pub const M: usize = 3; // money ($)
pub const UP: usize = 4; // bid track
pub const PTS: usize = 5;
pub const KEYS: [&str; 6] = ["R", "G", "W", "$", "up", "pts"];

pub type Res = [i32; 6];

pub fn key_idx(k: &str) -> usize {
    match k {
        "R" => R,
        "G" => G,
        "W" => W,
        "$" => M,
        "up" => UP,
        "pts" => PTS,
        _ => panic!("unknown resource {k}"),
    }
}

/// A resource map that keeps the key order of the Python dict (matters where options are listed by key).
#[derive(Clone, Debug, PartialEq)]
pub struct Amounts {
    pub v: Res,
    pub order: Vec<usize>,
}

impl Amounts {
    pub fn from_value(x: &Value) -> Amounts {
        let mut v = [0i32; 6];
        let mut order = Vec::new();
        if let Some(m) = x.as_object() {
            for (k, n) in m {
                let i = key_idx(k);
                v[i] += n.as_i64().expect("amount") as i32;
                if !order.contains(&i) {
                    order.push(i);
                }
            }
        }
        Amounts { v, order }
    }
    pub fn has(&self, i: usize) -> bool {
        self.order.contains(&i)
    }
}

#[derive(Clone, Debug, PartialEq)]
pub enum Counter {
    OwnTypeOther(usize),
    OwnType(usize),
    OwnCards,
    MoneyDiv(i32),
    OwnFranType(usize), // Farm Co-op E/F: owned plus franchised cards of the type
}

#[derive(Clone, Debug, PartialEq)]
pub enum Eff {
    Gain(Amounts),
    Conv { inp: Amounts, out: Amounts, limit: u32 },
    ConvPer { inp: Amounts, out: Amounts, counter: Counter, limit: u32 },
    GainPer { k: usize, n: i32, counter: Counter, cap: u32 },
    FreeBid,
    PlaceAct,         // v27 (Dec 28) Business Meeting: a second token on a market card, with its Action
    Fee(Amounts),     // v27 (Dec 28): a space's entry fee, paid on placing (placing there needs it)
    SellAll { rates: Amounts, max: i32, caps: Amounts }, // caps (Dec 30): per kind, 0 = use max
    PtsAll { rates: Amounts, gains: Amounts, caps: Amounts }, // caps (Dec 30): conversions per kind per visit, 0 = any
    Scout,
    Move,
    ReturnTok,
    Consult,
    KeepTrack(i32),
    Choose(Vec<Vec<Eff>>),           // Messenger C: one of the pieces
    ConvRet { inp: Amounts, n: i32 }, // Middleman C: pay, then return up to n tokens from other cards (1x)
    CourtBuy(Amounts),                // Antitrust Court: buy a card you bid on without the winning bid (D: its cost first)
    Launch { cost: [i32; 3], claim: bool, act: bool }, // Business Registry (Dec 15): pay $ by tier for a new market card
}

impl Eff {
    pub fn kind(&self) -> &'static str {
        match self {
            Eff::Gain(_) => "gain",
            Eff::Conv { .. } => "conv",
            Eff::ConvPer { .. } => "conv_per",
            Eff::GainPer { .. } => "gain_per",
            Eff::FreeBid => "free_bid",
            Eff::PlaceAct => "place_act",
            Eff::Fee(_) => "fee",
            Eff::SellAll { .. } => "sell_all",
            Eff::PtsAll { .. } => "pts_all",
            Eff::Scout => "scout",
            Eff::Move => "move",
            Eff::ReturnTok => "return_tok",
            Eff::Consult => "consult",
            Eff::KeepTrack(_) => "keep_track",
            Eff::Choose(_) => "choose",
            Eff::ConvRet { .. } => "conv_ret",
            Eff::CourtBuy(_) => "court_buy",
            Eff::Launch { .. } => "launch",
        }
    }
    pub fn is_meta(&self) -> bool {
        matches!(self, Eff::Move | Eff::Consult)
    }
}

#[derive(Clone, Debug, PartialEq)]
pub enum End {
    Per { k: usize, per: i32, pts: i32, cap: Option<i32> },
    Types { pts: i32, cap: Option<i32> },
    Largest { pts: i32 },
    DoubleSet, // Farm Co-op F: counts twice for its set's size when franchised
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Passive {
    pub win_ties: bool,
    pub blind2: bool,
    pub refill2: bool,
    pub refill2_claim: bool,
    pub claim_refill: bool,
    pub pts_bonus: bool,
    pub pts_bonus_turn: bool,
    pub pts_after_red: bool,
    pub pts_after2_red: bool, // Showroom G (Dec 3): F, only after an ability that made ★2 or more
    pub pts_after2: bool,     // Showroom H (Dec 3): G without the Red
    pub fran_up: i32,
    pub court: bool, // Antitrust Court B: placing frees others' tokens; yours stays until someone else places
    pub court_recall: bool, // Antitrust Court C: your token comes back only at your Recall
    pub free_court: bool,   // v7 Shadow Broker (Dec 18): the Court's cost is waived
    pub keep_track: i32,    // Stock Exchange static (Dec 20): keep up to n track at every Recall
    pub track_stop: Vec<i32>, // v26 (Dec 27) Stock Exchange O: "Recall stop at n"
}

impl Passive {
    pub fn union(&mut self, o: &Passive) {
        self.win_ties |= o.win_ties;
        self.blind2 |= o.blind2;
        self.refill2 |= o.refill2;
        self.refill2_claim |= o.refill2_claim;
        self.claim_refill |= o.claim_refill;
        self.pts_bonus |= o.pts_bonus;
        self.pts_bonus_turn |= o.pts_bonus_turn;
        self.pts_after_red |= o.pts_after_red;
        self.pts_after2_red |= o.pts_after2_red;
        self.pts_after2 |= o.pts_after2;
        self.fran_up = self.fran_up.max(o.fran_up);
        self.court |= o.court;
        self.court_recall |= o.court_recall;
        self.free_court |= o.free_court;
        self.keep_track = self.keep_track.max(o.keep_track);
        for &x in &o.track_stop {
            if !self.track_stop.contains(&x) {
                self.track_stop.push(x);
            }
        }
    }
}

#[derive(Clone, Debug)]
pub struct Card {
    pub name: String,
    pub tier: i32,
    pub typ: String,
    pub type_id: usize, // 0 = untyped ('—')
    pub cost: i32,
    pub points: f64,
    pub fr: Amounts,
    pub action: Vec<Eff>,
    pub recall: Vec<Eff>,
    pub recall_nokeep: Vec<Eff>,
    pub passive: Passive,
    pub end: Vec<End>,
    pub copies: i32,
    pub sheet: bool,
    // derived
    pub pts_convs: Vec<(Amounts, i32, u32)>, // Recall conversions into ★ from goods: (inputs, pts, limit)
    pub pts_card: bool,                      // agents._pts_card
    pub goods_yield: f64,                    // mcts._goods_yield
    pub held: f64,                           // values.held_value without per-counts
    pub per_count: bool,                     // has gain_per / conv_per
    pub per_default: Option<Box<Card>>,      // tuning A of this concept, for per-count held values
}

impl Card {
    pub fn franchisable(&self) -> bool {
        self.tier > 0 || self.tier == -2
    }
    pub fn untyped(&self) -> bool {
        self.type_id == 0
    }
    pub fn double_set(&self) -> bool {
        self.end.contains(&End::DoubleSet)
    }
}

#[derive(Clone, Debug, PartialEq)]
pub enum EvEff {
    GainAll(Amounts),
    May(Amounts, Amounts),
    TrackDown(i32),
    Blank,
}

#[derive(Clone, Debug)]
pub struct EventDef {
    pub key: String,
    pub eff: EvEff,
    pub value: f64, // Red-equivalents for the estimate
}

pub struct TypeNames {
    pub names: Vec<String>,
}

impl TypeNames {
    pub fn id(&mut self, t: &str) -> usize {
        if t == "—" {
            return 0;
        }
        if let Some(i) = self.names.iter().position(|x| x == t) {
            return i + 1;
        }
        self.names.push(t.to_string());
        self.names.len()
    }
}

fn amounts(v: &Value) -> Amounts {
    Amounts::from_value(v)
}

fn counter(c: &Value, arg: &Value, types: &mut TypeNames) -> Counter {
    match c.as_str().unwrap() {
        "own_type_other" => Counter::OwnTypeOther(types.id(arg.as_str().unwrap())),
        "own_type" => Counter::OwnType(types.id(arg.as_str().unwrap())),
        "own_cards" => Counter::OwnCards,
        "money_div" => Counter::MoneyDiv(arg.as_i64().unwrap() as i32),
        "own_fran_type" => Counter::OwnFranType(types.id(arg.as_str().unwrap())),
        x => panic!("unknown counter {x}"),
    }
}

fn lim(v: &Value) -> u32 {
    v.as_u64().unwrap_or(0) as u32
}

pub fn effect(e: &Value, types: &mut TypeNames) -> Eff {
    let a = e.as_array().unwrap();
    match a[0].as_str().unwrap() {
        "gain" => Eff::Gain(amounts(&a[1])),
        "conv" => Eff::Conv { inp: amounts(&a[1]), out: amounts(&a[2]), limit: lim(&a[3]) },
        "conv_per" => Eff::ConvPer {
            inp: amounts(&a[1]),
            out: amounts(&a[2]),
            counter: counter(&a[3], &a[4], types),
            limit: lim(&a[5]),
        },
        "gain_per" => Eff::GainPer {
            k: key_idx(a[1].as_str().unwrap()),
            n: a[2].as_i64().unwrap() as i32,
            counter: counter(&a[3], &a[4], types),
            cap: lim(&a[5]),
        },
        "free_bid" => Eff::FreeBid,
        "place_act" => Eff::PlaceAct,
        "fee" => Eff::Fee(amounts(&a[1])),
        "sell_all" => Eff::SellAll {
            rates: amounts(&a[1]),
            max: if a.len() > 2 { a[2].as_i64().unwrap_or(0) as i32 } else { 0 },
            caps: if a.len() > 2 && a[2].is_object() { amounts(&a[2]) } else { Amounts { v: [0; 6], order: Vec::new() } },
        },
        "pts_all" => {
            // costs, then ★ per conversion (★1 each when the export gives none)
            let rates = amounts(&a[1]);
            let gains = if a.len() > 2 && !a[2].is_null() {
                amounts(&a[2])
            } else {
                let mut g = Amounts { v: [0; 6], order: rates.order.clone() };
                for &k in &rates.order {
                    g.v[k] = 1;
                }
                g
            };
            let caps = if a.len() > 3 && a[3].is_object() { amounts(&a[3]) } else { Amounts { v: [0; 6], order: Vec::new() } };
            Eff::PtsAll { rates, gains, caps }
        }
        "scout" => Eff::Scout,
        "move" => Eff::Move,
        "return_tok" => Eff::ReturnTok,
        "consult" => Eff::Consult,
        "keep_track" => Eff::KeepTrack(a[1].as_i64().unwrap() as i32),
        "choose" => Eff::Choose(
            a[1].as_array()
                .unwrap()
                .iter()
                .map(|sub| sub.as_array().unwrap().iter().map(|x| effect(x, types)).collect())
                .collect(),
        ),
        "court_buy" => Eff::CourtBuy(if a.len() > 1 { amounts(&a[1]) } else { Amounts { v: [0; 6], order: Vec::new() } }),
        "launch" => {
            let c = a[1].as_array().unwrap();
            let t = |i: usize| c[i].as_i64().unwrap() as i32;
            // claim: false, true (a token, no Action) or "act" (v27 Referral B: a placement, with the card's Action)
            let act = a[2].as_str() == Some("act");
            Eff::Launch { cost: [t(0), t(1), t(2)], claim: act || a[2].as_bool().unwrap_or(false), act }
        }
        "conv_ret" => Eff::ConvRet { inp: amounts(&a[1]), n: a[2].as_i64().unwrap() as i32 },
        x => panic!("effect not supported by the Rust engine: {x}"),
    }
}

fn passive(list: &Value) -> Passive {
    let mut p = Passive::default();
    for x in list.as_array().unwrap() {
        let s = x.as_str().unwrap();
        let (name, n) = match s.split_once(':') {
            Some((a, b)) => (a, b.parse::<i32>().unwrap()),
            None => (s, 1),
        };
        match name {
            "win_ties" => p.win_ties = true,
            "blind2" => p.blind2 = true,
            "refill2" => p.refill2 = true,
            "refill2_claim" => p.refill2_claim = true,
            "claim_refill" => p.claim_refill = true,
            "pts_bonus" => p.pts_bonus = true,
            "pts_bonus_turn" => p.pts_bonus_turn = true,
            "pts_after_red" => p.pts_after_red = true,
            "pts_after2_red" => p.pts_after2_red = true,
            "pts_after2" => p.pts_after2 = true,
            "fran_up" => p.fran_up = p.fran_up.max(n),
            "court" => p.court = true,
            "court_recall" => p.court_recall = true,
            "free_court" => p.free_court = true,
            "keep_track" => p.keep_track = p.keep_track.max(n),
            "track_stop" => {
                if !p.track_stop.contains(&n) {
                    p.track_stop.push(n)
                }
            }
            x => panic!("passive not supported by the Rust engine: {x}"),
        }
    }
    p
}

fn end(e: &Value) -> End {
    let a = e.as_array().unwrap();
    match a[0].as_str().unwrap() {
        "end_per" => End::Per {
            k: key_idx(a[1].as_str().unwrap()),
            per: a[2].as_i64().unwrap() as i32,
            pts: a[3].as_i64().unwrap() as i32,
            cap: if a.len() > 4 { Some(a[4].as_i64().unwrap() as i32) } else { None },
        },
        "end_types" => End::Types {
            pts: a[1].as_i64().unwrap() as i32,
            cap: if a.len() > 2 { Some(a[2].as_i64().unwrap() as i32) } else { None },
        },
        "end_largest" => End::Largest { pts: a[1].as_i64().unwrap() as i32 },
        "double_set" => End::DoubleSet,
        x => panic!("end ability not supported: {x}"),
    }
}

pub fn card(v: &Value, types: &mut TypeNames) -> Card {
    let typ = v["type"].as_str().unwrap().to_string();
    let action: Vec<Eff> = v["action"].as_array().unwrap().iter().map(|e| effect(e, types)).collect();
    let recall: Vec<Eff> = v["recall"].as_array().unwrap().iter().map(|e| effect(e, types)).collect();
    let recall_nokeep: Vec<Eff> = recall.iter().filter(|e| !matches!(e, Eff::KeepTrack(_))).cloned().collect();
    let pts_convs: Vec<(Amounts, i32, u32)> = recall
        .iter()
        .filter_map(|e| match e {
            Eff::Conv { inp, out, limit }
                if out.v[PTS] > 0 && inp.order.iter().all(|&k| k == R || k == G || k == W) =>
            {
                Some((inp.clone(), out.v[PTS], *limit))
            }
            _ => None,
        })
        .collect();
    let pts_card = recall.iter().any(|e| matches!(e, Eff::Conv { out, .. } if out.v[PTS] > 0));
    let per_count = action.iter().chain(recall.iter()).any(|e| matches!(e, Eff::GainPer { .. } | Eff::ConvPer { .. }));
    let type_id = types.id(&typ);
    Card {
        name: v["name"].as_str().unwrap().to_string(),
        tier: v["tier"].as_i64().unwrap() as i32,
        typ,
        type_id,
        cost: v["cost"].as_i64().unwrap_or(0) as i32,
        points: v["points"].as_f64().unwrap_or(0.0),
        fr: amounts(&v["fr"]),
        action,
        recall,
        recall_nokeep,
        passive: passive(&v["passive"]),
        end: v["end"].as_array().unwrap().iter().map(end).collect(),
        copies: v["copies"].as_i64().unwrap_or(1) as i32,
        sheet: v["source"].as_str() == Some("sheet"),
        pts_convs,
        pts_card,
        goods_yield: 0.0,
        held: 0.0,
        per_count,
        per_default: None,
    }
}

pub fn event_eff(v: &Value) -> EvEff {
    let a = v.as_array().unwrap();
    match a[0].as_str().unwrap() {
        "gain_all" => EvEff::GainAll(amounts(&a[1])),
        "may" => EvEff::May(amounts(&a[1]), amounts(&a[2])),
        "track_down" => EvEff::TrackDown(a[1].as_i64().unwrap() as i32),
        "blank" => EvEff::Blank,
        x => panic!("event not supported: {x}"),
    }
}

/// One row of the sheet, parsed.
pub struct Row {
    pub pool: String,
    pub concept: String,
    pub tuning: String,
    pub card: Option<Value>,
    pub event: Option<(Value, i32)>,
}

pub struct Compiled {
    pub rows: Vec<Row>,
    pub raw: Value,
}

impl Compiled {
    pub fn load(path: &str) -> Compiled {
        let text = std::fs::read_to_string(path).unwrap_or_else(|e| panic!("cannot read {path}: {e}"));
        let raw: Value = serde_json::from_str(&text).expect("compiled.json");
        let rows = raw["rows"]
            .as_array()
            .unwrap()
            .iter()
            .map(|r| Row {
                pool: r["pool"].as_str().unwrap().to_string(),
                concept: r["concept"].as_str().unwrap().to_string(),
                tuning: r["tuning"].as_str().unwrap().to_string(),
                card: r.get("card").cloned(),
                event: r.get("event").map(|e| (e.clone(), r["copies"].as_i64().unwrap_or(0) as i32)),
            })
            .collect();
        Compiled { rows, raw }
    }
}

/// The cards and events of one game (cardtext.card_set + engine._sheet_cards), in the same order as Python.
pub struct CardSet {
    pub defs: Vec<Card>,       // spaces + business cards (copies for spaces), in sheet order
    pub starters: Vec<Card>,   // the starting-card pool
    pub events: Vec<EventDef>, // the event kinds; blank is included under the key "blank"
    pub event_counts: Vec<(usize, i32)>, // non-blank events in sheet order: (index into events, copies)
    pub blank: usize,
    pub type_names: Vec<String>,
}

pub fn parse_tunings(text: &str) -> HashMap<String, String> {
    let mut out = HashMap::new();
    for part in text.split(',').map(|p| p.trim()).filter(|p| !p.is_empty()) {
        let (c, t) = part.split_once('=').unwrap_or_else(|| panic!("card_tunings needs Concept=Tuning: {part}"));
        out.insert(c.trim().to_string(), t.trim().to_string());
    }
    out
}

/// cardtext.parse_drop_weights: 'Kiln=Refinery:1.23, ...' -> (concept, type, weight), sorted by concept name.
pub fn parse_drop_weights(text: &str) -> Vec<(String, String, f64)> {
    let mut out = Vec::new();
    for part in text.split(',').map(|p| p.trim()).filter(|p| !p.is_empty()) {
        let (c, rest) = part.split_once('=').unwrap_or_else(|| panic!("drop_weights needs Concept=Type:weight: {part}"));
        let (t, w) = rest.rsplit_once(':').unwrap_or_else(|| panic!("drop_weights needs Concept=Type:weight: {part}"));
        out.push((c.trim().to_string(), t.trim().to_string(), w.trim().parse::<f64>().expect("drop_weights weight")));
    }
    out.sort_by(|a, b| a.0.cmp(&b.0));
    out
}

/// cardtext.drop_scales: {type: ★ multiplier} for the cards of a type that stay in when `dropped` are left out.
pub fn drop_scales(dropped: &[&str], weights: &[(String, String, f64)]) -> HashMap<String, f64> {
    let mut total: Vec<(String, f64)> = Vec::new();
    let mut gone: HashMap<String, f64> = HashMap::new();
    for (c, t, w) in weights {
        match total.iter_mut().find(|x| &x.0 == t) {
            Some(x) => x.1 += w,
            None => total.push((t.clone(), *w)),
        }
        if dropped.contains(&c.as_str()) {
            *gone.entry(t.clone()).or_insert(0.0) += w;
        }
    }
    let mut out = HashMap::new();
    for (t, tot) in total {
        if let Some(&g) = gone.get(&t) {
            if g > 0.0 && tot - g > 0.0 {
                out.insert(t, tot / (tot - g));
            }
        }
    }
    out
}

/// Per-card cost and ★ offsets for one game (overnight --tune, Dec 20): name -> (cost +, ★ +, effect levers). Applied
/// before the card's derived values, like config.card_adjust; a starting card takes the ★ only. Neither goes below 0.
/// The effect levers (Dec 21, cardtext.LEVERS: rpts, in$, ptsW, sellW) change the card's abilities, any card.
pub type Adjust = HashMap<String, (i32, f64, [i32; 4])>;

fn bump(m: &mut serde_json::Map<String, Value>, k: &str, n: i32, floor: i64) {
    if let Some(x) = m.get_mut(k) {
        let v = x.as_i64().expect("amount");
        *x = Value::from((v + n as i64).max(floor));
    }
}

/// cardtext.apply_levers on a compiled card (the JSON the engine reads), before card() derives anything from it.
pub fn apply_levers(v: &Value, ops: &[i32; 4]) -> Value {
    let mut v = v.clone();
    let [r, i, w, sw] = *ops;
    for which in ["action", "recall"] {
        if let Some(effs) = v.get_mut(which).and_then(|x| x.as_array_mut()) {
            for e in effs.iter_mut() {
                let a = e.as_array_mut().unwrap();
                let k = a[0].as_str().unwrap().to_string();
                if k == "conv" || k == "conv_per" {
                    let makes_goods = a[2].as_object().map_or(false, |o| ["R", "G", "W"].iter().any(|g| o.contains_key(*g)));
                    if r != 0 && a[2].get("pts").and_then(|x| x.as_i64()).unwrap_or(0) != 0 {
                        bump(a[2].as_object_mut().unwrap(), "pts", r, 1);
                    }
                    if i != 0 && makes_goods && a[1].get("$").is_some() {
                        bump(a[1].as_object_mut().unwrap(), "$", i, 0);
                    }
                } else if k == "pts_all" && w != 0 {
                    bump(a[2].as_object_mut().unwrap(), "W", w, 1);
                } else if k == "sell_all" && sw != 0 {
                    bump(a[1].as_object_mut().unwrap(), "W", sw, 1);
                }
            }
        }
    }
    v
}

pub fn card_set(comp: &Compiled, tunings: &HashMap<String, String>, consts: &crate::values::Consts, drop_weights: &str) -> CardSet {
    card_set_adj(comp, tunings, consts, drop_weights, &Adjust::new())
}

pub fn card_set_adj(comp: &Compiled, tunings: &HashMap<String, String>, consts: &crate::values::Consts, drop_weights: &str,
                    adjust: &Adjust) -> CardSet {
    let mut concepts: Vec<&str> = Vec::new();
    for r in &comp.rows {
        if r.tuning == "A" && !concepts.contains(&r.concept.as_str()) {
            concepts.push(&r.concept);
        }
    }
    for (c, t) in tunings {
        if t == "OUT" {
            let pool = comp.rows.iter().find(|r| &r.concept == c).map(|r| r.pool.as_str());
            if matches!(pool, Some(p) if p != "Events" && p != "Public spaces") {
                continue;
            }
        }
        if !comp.rows.iter().any(|r| &r.concept == c && &r.tuning == t) {
            panic!("no tuning {t} of {c} in the sheet");
        }
    }
    let dropped: Vec<&str> = concepts.iter().copied().filter(|c| tunings.get(*c).map(|t| t == "OUT").unwrap_or(false)).collect();
    let scale = if dropped.is_empty() || drop_weights.is_empty() {
        HashMap::new()
    } else {
        drop_scales(&dropped, &parse_drop_weights(drop_weights))
    };
    let mut types = TypeNames { names: Vec::new() };
    let (mut business, mut starting, mut spaces) = (Vec::new(), Vec::new(), Vec::new());
    let mut events: Vec<EventDef> = Vec::new();
    let mut counts: Vec<(usize, i32)> = Vec::new();
    for c in &concepts {
        let t = tunings.get(*c).map(|s| s.as_str()).unwrap_or("A");
        if t == "OUT" {
            continue;
        }
        let r = comp.rows.iter().find(|r| r.concept == *c && r.tuning == t).unwrap();
        if let Some((ev, copies)) = &r.event {
            let eff = event_eff(ev);
            let value = consts.event_value(&eff);
            if eff != EvEff::Blank {
                counts.push((events.len(), *copies));
            }
            events.push(EventDef { key: c.to_string(), eff, value });
            continue;
        }
        let raw = r.card.as_ref().unwrap();
        let mut d = match adjust.get(raw["name"].as_str().unwrap_or("")) {
            Some((_, _, ops)) if ops.iter().any(|&x| x != 0) => card(&apply_levers(raw, ops), &mut types),
            _ => card(raw, &mut types),
        };
        if let Some((dc, dp, _)) = adjust.get(&d.name) {
            if d.tier == -2 {
                d.points = (d.points + dp).max(0.0);
            } else if d.tier > 0 {
                d.cost = (d.cost + dc).max(0);
                d.points = (d.points + dp).max(0.0);
            }
        }
        if d.tier != 0 {
            if let Some(m) = scale.get(&d.typ) {
                d.points *= m;
            }
        }
        consts.fill_card(&mut d, comp, &mut types);
        match d.tier {
            -2 => starting.push(d),
            0 => spaces.push(d),
            _ => business.push(d),
        }
    }
    // the blank event pads the deck: Python keys it 'blank' and names it after the sheet's blank event
    let blank = match events.iter().position(|e| e.eff == EvEff::Blank) {
        Some(i) => {
            events.push(EventDef { key: "blank".into(), eff: EvEff::Blank, value: 0.0 });
            let _ = i;
            events.len() - 1
        }
        None => {
            events.push(EventDef { key: "blank".into(), eff: EvEff::Blank, value: 0.0 });
            events.len() - 1
        }
    };
    let mut defs = Vec::new();
    for d in spaces.into_iter().chain(business.into_iter()) {
        let n = if d.tier == 0 { d.copies } else { 1 };
        for _ in 0..n {
            defs.push(d.clone());
        }
    }
    CardSet { defs, starters: starting, events, event_counts: counts, blank, type_names: types.names }
}
