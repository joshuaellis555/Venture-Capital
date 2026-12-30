//! The rules (engine.py), v5 final / v6 subset. Every frame and action mirrors the Python one, in the same
//! order, so the same choices give the same game; comments name the Python function each part follows.

use crate::config::Config;
use crate::data::*;
use crate::pyrand::PyRandom;
use serde_json::{json, Value};
use std::borrow::Cow;
use std::sync::Arc;

pub type Uid = usize;

#[derive(Clone, Debug, Default)]
pub struct Player {
    pub money: i32,
    pub r: i32,
    pub g: i32,
    pub w: i32,
    pub track: i32,
    pub supply: i32,
    pub pts: i32,
    pub max_track: i32,
    pub max_goods: i32,
    pub max_r: i32,
    pub max_g: i32,
    pub max_w: i32,
    pub made_w: i32,
    pub spent_w: i32,
    pub space_pts: i32,
    pub max_money: i32,
    pub max_end_goods: i32,
    pub dropped: i32,
    pub tableau: Vec<Uid>,
    pub franchised: Vec<Uid>,
}

impl Player {
    pub fn get(&self, k: usize) -> i32 {
        match k {
            R => self.r,
            G => self.g,
            W => self.w,
            M => self.money,
            UP => self.track,
            _ => self.pts,
        }
    }
    pub fn add(&mut self, k: usize, v: i32) {
        match k {
            R => self.r += v,
            G => self.g += v,
            W => self.w += v,
            M => self.money += v,
            UP => self.track += v,
            _ => self.pts += v,
        }
    }
    fn note_goods(&mut self) {
        let total = self.r + self.g + self.w;
        self.max_goods = self.max_goods.max(total);
        self.max_r = self.max_r.max(self.r);
        self.max_g = self.max_g.max(self.g);
        self.max_w = self.max_w.max(self.w);
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Which {
    Action,
    Recall,
    /// Messenger C: the Action (recall=false) or Recall effects with piece `opt` of the Choose at `at` spliced in
    Choice { recall: bool, at: usize, opt: usize },
}

#[derive(Clone, Debug)]
pub enum Frame {
    Discard { p: usize, hand: Vec<Uid>, tier: i32, keep: usize },
    SKeep { p: usize, hand: Vec<Uid>, rand: Vec<usize> },   // rand (v20): a random keep's drop indices
    SetupSeed,
    Hold { p: usize },
    TFran { p: usize, noted: bool },
    Post { p: usize },
    Main { p: usize },
    Pre { p: usize },
    Ab { p: usize, uid: Uid, which: Which, i: usize, meta: bool, made: i32 },
    BPick { p: usize, cards: Vec<Uid>, tier: i32, refill: bool, claim: bool },
    RClaim { p: usize, uid: Uid, act: bool },
    Refill { p: usize },
    MoreBuy { p: usize, left: i32 },
    Pay { p: usize, rem: i32, cands: Vec<Uid>, i: usize, tok_stage: bool },
    EvMay { p: usize, key: usize },
    Keep { p: usize, opts: Vec<i32> },
    RPick { p: usize, cands: Vec<Uid>, i: usize, take: Vec<Uid> }, // v26 recall_pick
    ROrder { p: usize, pending: Vec<Uid> },
    Ret { p: usize, uid: Uid, left: i32 }, // Middleman C: tokens still to return
    Score,
}

impl Frame {
    pub fn p(&self) -> usize {
        match self {
            Frame::Discard { p, .. }
            | Frame::SKeep { p, .. }
            | Frame::Hold { p }
            | Frame::TFran { p, .. }
            | Frame::Post { p }
            | Frame::Main { p }
            | Frame::Pre { p }
            | Frame::Ab { p, .. }
            | Frame::BPick { p, .. }
            | Frame::RClaim { p, .. }
            | Frame::Refill { p }
            | Frame::MoreBuy { p, .. }
            | Frame::Pay { p, .. }
            | Frame::EvMay { p, .. }
            | Frame::Keep { p, .. }
            | Frame::RPick { p, .. }
            | Frame::ROrder { p, .. }
            | Frame::Ret { p, .. } => *p,
            Frame::SetupSeed | Frame::Score => 0,
        }
    }
    pub fn kind(&self) -> &'static str {
        match self {
            Frame::Discard { .. } => "discard",
            Frame::SKeep { .. } => "skeep",
            Frame::SetupSeed => "setup_seed",
            Frame::Hold { .. } => "hold",
            Frame::TFran { .. } => "tfran",
            Frame::Post { .. } => "post",
            Frame::Main { .. } => "main",
            Frame::Pre { .. } => "pre",
            Frame::Ab { .. } => "ab",
            Frame::BPick { .. } => "bpick",
            Frame::RClaim { .. } => "rclaim",
            Frame::Refill { .. } => "refill",
            Frame::MoreBuy { .. } => "more_buy",
            Frame::Pay { .. } => "pay",
            Frame::EvMay { .. } => "evmay",
            Frame::Keep { .. } => "keep",
            Frame::RPick { .. } => "rpick",
            Frame::ROrder { .. } => "rorder",
            Frame::Ret { .. } => "rtn",
            Frame::Score => "score",
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub enum Action {
    Discard(Uid),
    SDrop(Uid),
    Claim(Uid),
    NoClaim,
    Refill(i32),
    Own(Uid),
    Skip,
    End,
    HDrop(usize),
    Place(Uid),
    Buy(Uid),
    Recall,
    Pass,
    N(i32),
    FBid(Uid),
    PAct(Uid),
    PtsAll(Vec<usize>),
    EvYes,
    EvNo,
    Sell(usize),
    Deck(i32),
    Move(Uid, Uid),
    Return(Uid),
    Consult(Uid),
    PayTok(Uid),
    KeepTok(Uid),
    Track(i32),
    Keep(i32),
    RTake(Uid),
    RLeave(Uid),
    Resolve(Uid),
    Fran(Uid),
    Done,
    Pick(Uid),
    Choose(usize),
    CBuy(Uid),
    Launch(i32),
}

impl Action {
    pub fn kind(&self) -> &'static str {
        match self {
            Action::Discard(_) => "discard",
            Action::SDrop(_) => "sdrop",
            Action::Claim(_) => "claim",
            Action::NoClaim => "noclaim",
            Action::Refill(_) => "refill",
            Action::Own(_) => "own",
            Action::Skip => "skip",
            Action::End => "end",
            Action::HDrop(_) => "hdrop",
            Action::Place(_) => "place",
            Action::Buy(_) => "buy",
            Action::Recall => "recall",
            Action::Pass => "pass",
            Action::N(_) => "n",
            Action::FBid(_) => "fbid",
            Action::PAct(_) => "pact",
            Action::PtsAll(_) => "ptsall",
            Action::EvYes => "evyes",
            Action::EvNo => "evno",
            Action::Sell(_) => "sell",
            Action::Deck(_) => "deck",
            Action::Move(..) => "move",
            Action::Return(_) => "return",
            Action::Consult(_) => "consult",
            Action::PayTok(_) => "pay_tok",
            Action::KeepTok(_) => "keep_tok",
            Action::Track(_) => "track",
            Action::Keep(_) => "keep",
            Action::RTake(_) => "rtake",
            Action::RLeave(_) => "rleave",
            Action::Resolve(_) => "resolve",
            Action::Fran(_) => "fran",
            Action::Done => "done",
            Action::Pick(_) => "pick",
            Action::Choose(_) => "choose",
            Action::CBuy(_) => "cbuy",
            Action::Launch(_) => "launch",
        }
    }
    /// The Python tuple as text: ('place', 12) -> "place 12", ('ptsall', ('$', 'G')) -> "ptsall $ G".
    pub fn text(&self) -> String {
        let k = self.kind();
        match self {
            Action::Discard(u) | Action::SDrop(u) | Action::Claim(u) | Action::Own(u) | Action::Place(u)
            | Action::Buy(u) | Action::FBid(u) | Action::Return(u) | Action::Consult(u) | Action::PayTok(u)
            | Action::KeepTok(u) | Action::Resolve(u) | Action::Fran(u) | Action::Pick(u) | Action::CBuy(u)
            | Action::RTake(u) | Action::RLeave(u) | Action::PAct(u) => format!("{k} {u}"),
            Action::Refill(t) | Action::Deck(t) | Action::N(t) | Action::Track(t) | Action::Keep(t) | Action::Launch(t) => format!("{k} {t}"),
            Action::Choose(j) => format!("{k} {j}"),
            Action::HDrop(r) | Action::Sell(r) => format!("{k} {}", KEYS[*r]),
            Action::Move(a, b) => format!("{k} {a} {b}"),
            Action::PtsAll(sub) => {
                let mut s = k.to_string();
                for r in sub {
                    s.push(' ');
                    s.push_str(KEYS[*r]);
                }
                s
            }
            _ => k.to_string(),
        }
    }
    /// The Python tuple as JSON (for events and records).
    pub fn json(&self) -> Value {
        let k = self.kind();
        match self {
            Action::Discard(u) | Action::SDrop(u) | Action::Claim(u) | Action::Own(u) | Action::Place(u)
            | Action::Buy(u) | Action::FBid(u) | Action::Return(u) | Action::Consult(u) | Action::PayTok(u)
            | Action::KeepTok(u) | Action::Resolve(u) | Action::Fran(u) | Action::Pick(u) | Action::CBuy(u)
            | Action::RTake(u) | Action::RLeave(u) | Action::PAct(u) => json!([k, u]),
            Action::Refill(t) | Action::Deck(t) | Action::N(t) | Action::Track(t) | Action::Keep(t) | Action::Launch(t) => json!([k, t]),
            Action::Choose(j) => json!([k, j]),
            Action::HDrop(r) | Action::Sell(r) => json!([k, KEYS[*r]]),
            Action::Move(a, b) => json!([k, a, b]),
            Action::PtsAll(sub) => json!([k, sub.iter().map(|r| KEYS[*r]).collect::<Vec<_>>()]),
            _ => json!([k]),
        }
    }
}

/// The shared, never-changing part of a game: settings, cards, events.
pub struct Static {
    pub cfg: Config,
    pub cards: Vec<Card>,
    pub events: Vec<EventDef>,
    pub space_rates: Option<(Amounts, Amounts)>,
    pub n_types: usize,
    pub court: Option<Uid>, // Antitrust Court's uid
    pub court_recall: bool, // Antitrust Court C: the token comes back at its owner's Recall
    pub blocks: Option<[u8; 4]>, // v7 franchise Blocks: T1/T2/T3/size caps (None: v6 sets)
    pub wild: usize,             // v7: the wild type's id (0: none)
    pub commit: bool,            // v7: committed Blocks (config.franchise_commit)
}

#[derive(Clone, Debug, PartialEq)]
pub struct Score {
    pub total: f64,
    pub franchise: f64,
    pub recall_pts: i32,
    pub end: i32,
    pub space_pts: i32,
    pub money: i64,
    pub starter: f64,
    pub n_franchised: usize,
    pub starters_franchised: usize,
    pub largest_set: usize,
}

#[derive(Clone)]
pub struct State {
    pub st: Arc<Static>,
    pub players: Vec<Player>,
    pub market: Vec<Uid>,
    pub tokens: Vec<[u8; 4]>,     // per card uid: tokens per player (seats beyond num_players stay 0)
    pub token_order: Vec<Uid>,    // insertion order of Python's s.tokens dict
    pub in_tokens: Vec<bool>,
    pub decks: [Vec<Uid>; 4],
    pub current: usize,
    pub round: i32,
    pub turns: i32,
    pub started: bool,
    pub ending: bool,
    pub end_reason: &'static str,
    pub done: bool,
    pub own_used: bool,
    pub bought_now: Vec<Uid>,
    pub recalled: bool,
    pub fran_done: bool,
    pub fran_noted: bool,
    pub stack: Vec<Frame>,
    pub options: Vec<Action>,
    pub actor: usize,
    pub seeded: Vec<Vec<Uid>>,
    pub removed: Vec<(i64, Uid, i32)>, // [owner (-1 nobody), uid, tier]
    pub unused_starters: Vec<Uid>,
    pub bonus: Vec<(i32, Option<Uid>)>,
    pub event_deck: Vec<usize>,
    pub event_now: Option<usize>,
    pub table_peak: [i32; 4],
    pub rng_seed: u64,
    pub pending_refills: i32,
    pub record: bool,
    pub events: Vec<Value>,
    pub log: Vec<(usize, Action)>,
    pub result: Option<Vec<Score>>,
    pub gifts: Vec<(Uid, i32)>, // solo test (engine 30): cards the player gets at the start of a later round
}

macro_rules! ev {
    ($s:expr, $($x:tt)*) => {
        if $s.record {
            $s.events.push(json!([$($x)*]));
        }
    };
}

pub fn round_half_even(x: f64) -> f64 {
    let r = x.round();
    if (x - x.trunc()).abs() == 0.5 {
        2.0 * (x / 2.0).round()
    } else {
        r
    }
}

impl Static {
    pub fn new(cfg: Config, set: &CardSet) -> (Static, usize) {
        let mut cards = set.defs.clone();
        let first_starter = cards.len();
        cards.extend(set.starters.iter().cloned());
        let space_rates = cards.iter().filter(|d| d.tier == 0).find_map(|d| {
            d.action.iter().find_map(|e| match e {
                Eff::PtsAll { rates, gains, .. } => Some((rates.clone(), gains.clone())),
                _ => None,
            })
        });
        let n_types = set.type_names.len();
        let court = cards.iter().position(|d| d.passive.court || d.passive.court_recall);
        let court_recall = court.map_or(false, |u| cards[u].passive.court_recall);
        let blocks = crate::blocks::caps_of(&cfg.franchise_blocks);
        let wild = set.type_names.iter().position(|t| !cfg.wild_type.is_empty() && *t == cfg.wild_type).map_or(0, |i| i + 1);
        let commit = cfg.franchise_commit;
        (Static { cfg, cards, events: set.events.clone(), space_rates, n_types, court, court_recall, blocks, wild, commit }, first_starter)
    }
}

impl State {
    /// State.clone(light=True): a copy for search, without the log and event history.
    pub fn clone_light(&self) -> State {
        State {
            st: self.st.clone(),
            players: self.players.clone(),
            market: self.market.clone(),
            tokens: self.tokens.clone(),
            token_order: self.token_order.clone(),
            in_tokens: self.in_tokens.clone(),
            decks: self.decks.clone(),
            current: self.current,
            round: self.round,
            turns: self.turns,
            started: self.started,
            ending: self.ending,
            end_reason: self.end_reason,
            done: self.done,
            own_used: self.own_used,
            bought_now: self.bought_now.clone(),
            recalled: self.recalled,
            fran_done: self.fran_done,
            fran_noted: self.fran_noted,
            stack: self.stack.clone(),
            options: self.options.clone(),
            actor: self.actor,
            seeded: self.seeded.clone(),
            removed: self.removed.clone(),
            unused_starters: self.unused_starters.clone(),
            bonus: self.bonus.clone(),
            event_deck: self.event_deck.clone(),
            event_now: self.event_now,
            table_peak: self.table_peak,
            rng_seed: self.rng_seed,
            pending_refills: self.pending_refills,
            record: false,
            events: Vec::new(),
            log: Vec::new(),
            result: self.result.clone(),
            gifts: self.gifts.clone(),
        }
    }

    pub fn cfg(&self) -> &Config {
        &self.st.cfg
    }
    pub fn card(&self, u: Uid) -> &Card {
        &self.st.cards[u]
    }
    fn n(&self) -> usize {
        self.st.cfg.num_players
    }

    /// engine.new_game (+ _sheet_cards, _new_game_from)
    pub fn new_game(st: Arc<Static>, first_starter: usize, event_counts: &[(usize, i32)], blank: usize, seed: u64, record: bool) -> State {
        let mut rng = PyRandom::new(seed);
        let cfg = st.cfg.clone();
        let n = cfg.num_players;
        let ncards = st.cards.len();
        let players = (0..n)
            .map(|p| {
                let mut pl = Player {
                    money: cfg.start_money + cfg.seat_money[p],
                    r: cfg.start_red + cfg.seat_red[p],
                    g: cfg.start_green + cfg.seat_green[p],
                    w: cfg.start_white,
                    track: cfg.start_track + cfg.seat_track[p],
                    supply: cfg.tokens_per_player,
                    pts: cfg.seat_points[p],
                    ..Default::default()
                };
                pl.note_goods();
                pl
            })
            .collect();
        let mut s = State {
            st: st.clone(),
            players,
            market: Vec::new(),
            tokens: vec![[0u8; 4]; ncards],
            token_order: Vec::new(),
            in_tokens: vec![false; ncards],
            decks: [Vec::new(), Vec::new(), Vec::new(), Vec::new()],
            current: 0,
            round: 1,
            turns: 0,
            started: false,
            ending: false,
            end_reason: "",
            done: false,
            own_used: false,
            bought_now: Vec::new(),
            recalled: false,
            fran_done: false,
            fran_noted: false,
            stack: Vec::new(),
            options: Vec::new(),
            actor: 0,
            seeded: vec![Vec::new(); n],
            removed: Vec::new(),
            unused_starters: Vec::new(),
            bonus: Vec::new(),
            event_deck: Vec::new(),
            event_now: None,
            table_peak: [0; 4],
            rng_seed: 0,
            pending_refills: 0,
            record,
            events: Vec::new(),
            log: Vec::new(),
            result: None,
            gifts: Vec::new(),
        };
        s.rng_seed = rng.randrange(1 << 30) as u64;
        for uid in 0..first_starter {
            let t = st.cards[uid].tier;
            if t == 0 {
                s.to_market(uid);
            } else if t > 0 {
                s.decks[t as usize].push(uid);
            }
        }
        for t in 1..4 {
            rng.shuffle(&mut s.decks[t]);
        }
        // the event deck has its own RNG
        let mut deck: Vec<usize> = Vec::new();
        for &(k, c) in event_counts {
            for _ in 0..c {
                deck.push(k);
            }
        }
        if deck.len() as i32 > cfg.max_rounds {
            panic!("event deck has more events than rounds");
        }
        while (deck.len() as i32) < cfg.max_rounds {
            deck.push(blank);
        }
        PyRandom::new(seed.wrapping_mul(104729).wrapping_add(17)).shuffle(&mut deck);
        s.event_deck = deck;
        for (t, per) in [(1usize, cfg.tier1_removed_per_missing_player), (2, cfg.tier2_removed_per_missing_player)] {
            for _ in 0..per * 4usize.saturating_sub(n) {
                if let Some(u) = s.decks[t].pop() {
                    s.removed.push((-1, u, t as i32));
                }
            }
        }
        // starting cards: deal 3, keep 2
        let mut starter_uids: Vec<Uid> = (first_starter..ncards).collect();
        rng.shuffle(&mut starter_uids);
        let h = cfg.starter_hand;
        let mut hands: Vec<Vec<Uid>> = (0..n).map(|p| starter_uids[h * p..(h * p + h).min(starter_uids.len())].to_vec()).collect();
        s.unused_starters = starter_uids[(h * n).min(starter_uids.len())..].to_vec();
        if starter_uids.len() < h * n {
            // starting cards left out (v17, Dec 17): random seats get one fewer (engine.py: Random(seed*7919+5))
            let deficit = h * n - starter_uids.len();
            if deficit > n {
                panic!("more starting cards left out than players");
            }
            let mut seats: Vec<usize> = (0..n).collect();
            PyRandom::new(seed.wrapping_mul(7919).wrapping_add(5)).shuffle(&mut seats);
            let short = &seats[..deficit];
            let mut i = 0;
            hands = Vec::new();
            for p in 0..n {
                let k = h - short.contains(&p) as usize;
                hands.push(starter_uids[i..i + k].to_vec());
                i += k;
            }
            s.unused_starters = Vec::new();
        }
        for p in 0..n {
            ev!(s, "sdeal", p, hands[p]);
        }
        // random keeps (v20, Dec 19; engine.py: Random(seed*7927+13)): with chance random_starters a player gives up
        // random cards instead of choosing; the frame offers only the card at the drawn index
        let mut rand: Vec<Vec<usize>> = vec![Vec::new(); n];
        if cfg.random_starters > 0.0 {
            let mut rr = PyRandom::new(seed.wrapping_mul(7927).wrapping_add(13));
            for p in 0..n {
                let x = rr.random();
                if x < cfg.random_starters && hands[p].len() > 2 {
                    let h = hands[p].len();
                    rand[p] = (0..h - 2).map(|i| rr.randrange(h - i)).collect();
                    ev!(s, "srandom", p);
                }
            }
        }
        s.stack.push(Frame::SetupSeed);
        let mut h2 = Vec::new();
        for _p in 0..n {
            let k = cfg.tier2_draw.min(s.decks[2].len());
            let hand: Vec<Uid> = (0..k).map(|_| s.decks[2].pop().unwrap()).collect();
            h2.push(hand);
        }
        for p in (0..n).rev() {
            s.stack.push(Frame::Discard { p, hand: h2[p].clone(), tier: 2, keep: 1 });
        }
        let mut h1 = Vec::new();
        for _p in 0..n {
            let k = cfg.setup_draw.min(s.decks[1].len());
            let hand: Vec<Uid> = (0..k).map(|_| s.decks[1].pop().unwrap()).collect();
            h1.push(hand);
        }
        for p in (0..n).rev() {
            s.stack.push(Frame::Discard { p, hand: h1[p].clone(), tier: 1, keep: cfg.setup_seed });
        }
        for p in (0..n).rev() {
            s.stack.push(Frame::SKeep { p, hand: hands[p].clone(), rand: rand[p].clone() });
        }
        s.advance();
        s
    }

    /// Solo ceiling test (Dec 30, engine 30): one player, only the public spaces on the board, no decks (so no
    /// buying, refills or reveals) and no events (every round flips a blank). The player starts with the normal
    /// money, goods, track and tokens, and owns each card in `cards` from its round (1 = from the start).
    /// Nothing random happens after this, so the same choices always give the same score.
    pub fn new_solo(st: Arc<Static>, first_starter: usize, blank: usize, cards: &[(Uid, i32)], record: bool) -> State {
        let cfg = st.cfg.clone();
        if cfg.num_players != 1 {
            panic!("a solo game needs num_players=1");
        }
        let ncards = st.cards.len();
        let mut pl = Player {
            money: cfg.start_money + cfg.seat_money[0],
            r: cfg.start_red + cfg.seat_red[0],
            g: cfg.start_green + cfg.seat_green[0],
            w: cfg.start_white,
            track: cfg.start_track + cfg.seat_track[0],
            supply: cfg.tokens_per_player,
            pts: cfg.seat_points[0],
            ..Default::default()
        };
        pl.note_goods();
        let mut s = State {
            st: st.clone(),
            players: vec![pl],
            market: Vec::new(),
            tokens: vec![[0u8; 4]; ncards],
            token_order: Vec::new(),
            in_tokens: vec![false; ncards],
            decks: [Vec::new(), Vec::new(), Vec::new(), Vec::new()],
            current: 0,
            round: 1,
            turns: 0,
            started: false,
            ending: false,
            end_reason: "",
            done: false,
            own_used: false,
            bought_now: Vec::new(),
            recalled: false,
            fran_done: false,
            fran_noted: false,
            stack: Vec::new(),
            options: Vec::new(),
            actor: 0,
            seeded: vec![Vec::new()],
            removed: Vec::new(),
            unused_starters: Vec::new(),
            bonus: Vec::new(),
            event_deck: vec![blank; cfg.max_rounds.max(0) as usize],
            event_now: None,
            table_peak: [0; 4],
            rng_seed: 1,
            pending_refills: 0,
            record,
            events: Vec::new(),
            log: Vec::new(),
            result: None,
            gifts: Vec::new(),
        };
        for uid in 0..first_starter {
            if st.cards[uid].tier == 0 {
                s.to_market(uid);
            }
        }
        for &(u, r) in cards {
            if r <= 1 {
                s.own_card(0, u);
            } else {
                s.gifts.push((u, r));
            }
        }
        s.advance();
        s
    }

    fn give_gifts(&mut self) {
        if self.gifts.is_empty() {
            return;
        }
        let now: Vec<Uid> = self.gifts.iter().filter(|g| g.1 == self.round).map(|g| g.0).collect();
        self.gifts.retain(|g| g.1 != self.round);
        for u in now {
            self.own_card(0, u);
        }
    }

    // ------------------------------------------------------------------ helpers

    fn ins_tokens(&mut self, uid: Uid) {
        if !self.in_tokens[uid] {
            self.in_tokens[uid] = true;
            self.token_order.push(uid);
        }
    }

    fn to_market(&mut self, uid: Uid) {
        self.market.push(uid);
        self.ins_tokens(uid);
    }

    fn own_card(&mut self, p: usize, uid: Uid) {
        self.ins_tokens(uid);
        self.tokens[uid] = [0; 4];
        self.players[p].tableau.push(uid);
    }

    pub fn passives(&self, p: usize) -> Passive {
        let mut out = Passive::default();
        for &u in &self.players[p].tableau {
            out.union(&self.st.cards[u].passive);
        }
        out
    }

    pub fn tokens_out(&self, p: usize) -> i32 {
        let out = self.cfg().tokens_per_player - self.players[p].supply;
        match self.st.court {
            Some(c) if !self.st.court_recall => out - self.tokens[c][p] as i32, // court B: not back at Recall
            _ => out,
        }
    }

    /// engine._pay_tokens: tokens p can spend on a purchase (every token out except one on Antitrust Court).
    fn pay_tokens(&self, p: usize) -> i32 {
        let out = self.cfg().tokens_per_player - self.players[p].supply;
        match self.st.court {
            Some(c) => out - self.tokens[c][p] as i32,
            None => out,
        }
    }

    fn is_court(&self, u: Uid) -> bool {
        self.st.court == Some(u)
    }

    /// engine._court_can_buy: can_buy without the winning-bid check.
    fn court_can_buy(&self, p: usize, uid: Uid, pre: &Amounts) -> bool {
        let cfg = self.cfg();
        if self.tokens[uid][p] == 0 || self.round < cfg.buy_from_round || self.card(uid).tier <= 0 {
            return false;
        }
        let pl = &self.players[p];
        if pre.order.iter().any(|&k| pl.get(k) < pre.v[k]) {
            return false;
        }
        self.price(p, uid) + cfg.court_fee
            <= self.pay_tokens(p) * cfg.token_value + pl.track + pl.money - pre.v[M]
    }

    fn bidders(&self, uid: Uid, exclude: usize) -> Vec<usize> {
        (0..self.n()).filter(|&q| self.tokens[uid][q] > 0 && q != exclude).collect()
    }

    pub fn price(&self, p: usize, uid: Uid) -> i32 {
        let top = self.bidders(uid, p).iter().map(|&q| self.players[q].track).max();
        self.card(uid).cost + top.unwrap_or(0)
    }

    pub fn can_buy(&self, p: usize, uid: Uid) -> bool {
        let cfg = self.cfg();
        if self.tokens[uid][p] == 0 || self.round < cfg.buy_from_round {
            return false;
        }
        if self.card(uid).tier == 0 {
            return false;
        }
        let rivals = self.bidders(uid, p);
        let mine = self.players[p].track;
        if !rivals.is_empty() {
            let top = rivals.iter().map(|&q| self.players[q].track).max().unwrap();
            if mine < top {
                return false;
            }
            if mine == top {
                let mine_wins = self.passives(p).win_ties;
                let tied_wins = rivals.iter().any(|&q| self.players[q].track == mine && self.passives(q).win_ties);
                if tied_wins && !mine_wins {
                    return false;
                }
                if !(mine_wins || cfg.tie_can_buy) {
                    return false;
                }
            }
        }
        let pl = &self.players[p];
        self.price(p, uid) <= self.pay_tokens(p) * cfg.token_value + pl.track + pl.money
    }

    /// engine._gain
    fn gain(&mut self, p: usize, a: &Amounts, sign: i32) {
        let tm = self.cfg().track_max;
        let pl = &mut self.players[p];
        for &k in &a.order {
            let v = a.v[k];
            pl.add(k, sign * v);
            if k == W && v != 0 {
                if sign * v > 0 {
                    pl.made_w += v;
                } else {
                    pl.spent_w += v;
                }
            }
        }
        pl.track = pl.track.min(tm);
        pl.max_track = pl.max_track.max(pl.track);
        pl.note_goods();
    }

    fn gain_one(&mut self, p: usize, k: usize, v: i32) {
        let mut a = Amounts { v: [0; 6], order: vec![k] };
        a.v[k] = v;
        self.gain(p, &a, 1);
    }

    fn max_runs(&self, p: usize, inp: &Amounts, out: &Amounts, limit: u32) -> i32 {
        let pl = &self.players[p];
        let mut vals = [0i32; 6];
        for k in 0..6 {
            vals[k] = pl.get(k);
        }
        let cap = if limit > 0 { limit as i32 } else { 99 };
        let tm = self.cfg().track_max;
        let mut n = 0;
        while n < cap && inp.order.iter().all(|&k| vals[k] >= inp.v[k]) {
            if out.v[UP] != 0 && vals[UP] - inp.v[UP] + out.v[UP] > tm {
                break;
            }
            for &k in &inp.order {
                vals[k] -= inp.v[k];
            }
            for &k in &out.order {
                vals[k] += out.v[k];
            }
            n += 1;
        }
        n
    }

    pub fn count(&self, p: usize, uid: Uid, c: &Counter) -> i32 {
        let pl = &self.players[p];
        match c {
            Counter::OwnTypeOther(t) => pl.tableau.iter().filter(|&&u| u != uid && self.card(u).type_id == *t).count() as i32,
            Counter::OwnType(t) => pl.tableau.iter().filter(|&&u| self.card(u).type_id == *t).count() as i32,
            Counter::OwnCards => pl.tableau.len() as i32,
            Counter::MoneyDiv(n) => pl.money.div_euclid(*n),
            Counter::OwnFranType(t) => {
                (pl.tableau.iter().filter(|&&u| self.card(u).type_id == *t).count()
                    + pl.franchised.iter().filter(|&&u| self.card(u).type_id == *t).count()) as i32
            }
        }
    }

    fn conv_io(&self, p: usize, uid: Uid, e: &Eff) -> (Amounts, Amounts, u32) {
        match e {
            Eff::Conv { inp, out, limit } => (inp.clone(), out.clone(), *limit),
            Eff::ConvPer { inp, out, counter, limit } => {
                let n = self.count(p, uid, counter);
                let mut o = out.clone();
                for &k in &out.order {
                    o.v[k] = out.v[k] * n;
                }
                (inp.clone(), o, *limit)
            }
            _ => unreachable!(),
        }
    }

    fn own_eligible(&self, p: usize) -> Vec<Uid> {
        if self.players[p].supply == 0 {
            return Vec::new();
        }
        self.players[p]
            .tableau
            .iter()
            .copied()
            .filter(|&u| {
                let d = self.card(u);
                self.tokens[u][p] == 0 && (!d.action.is_empty() || !d.recall.is_empty())
                    && !(self.cfg().no_use_bought && self.bought_now.contains(&u))
            })
            .collect()
    }

    fn push_action(&mut self, p: usize, uid: Uid, meta: bool) {
        if !self.card(uid).action.is_empty() {
            self.stack.push(Frame::Ab { p, uid, which: Which::Action, i: 0, meta, made: 0 });
        }
    }

    /// v27 (Dec 28): a space whose Action starts with an entry fee takes a token only from a player who can pay it.
    fn fee_ok(&self, p: usize, uid: Uid) -> bool {
        match self.card(uid).action.first() {
            Some(Eff::Fee(a)) => a.order.iter().all(|&k| self.players[p].get(k) >= a.v[k]),
            _ => true,
        }
    }

    fn place(&mut self, p: usize, uid: Uid) {
        let (pt, tm) = (self.cfg().place_track, self.cfg().track_max);
        let had = self.tokens[uid][p];
        let pl = &mut self.players[p];
        pl.supply -= 1;
        pl.track = (pl.track + pt).min(tm);
        pl.max_track = pl.max_track.max(pl.track);
        self.tokens[uid][p] += 1;
        if self.is_court(uid) && !self.st.court_recall {
            for q in 0..self.n() {
                if q != p && self.tokens[uid][q] > 0 {
                    self.players[q].supply += self.tokens[uid][q] as i32;
                    if self.cfg().return_pay {
                        let tv = self.cfg().token_value;
                        self.players[q].money += self.tokens[uid][q] as i32 * tv;
                    }
                    self.tokens[uid][q] = 0;
                }
            }
        }
        if had == 0 {
            self.push_action(p, uid, true);
        }
    }

    /// engine._made_pts: the ability on top of the stack just gave ★n (logged for its card).
    fn made_pts(&mut self, p: usize, uid: Uid, n: i32) {
        ev!(self, "pts", p, uid, n);
        if let Some(Frame::Ab { made, .. }) = self.stack.last_mut() {
            *made += n;
        }
        self.pts_bonus(p, uid);
    }

    /// engine._passive_card: the first card p owns with one of these Static abilities.
    fn passive_card(&self, p: usize, f: fn(&Passive) -> bool) -> Uid {
        *self.players[p].tableau.iter().find(|&&u| f(&self.card(u).passive)).unwrap()
    }

    /// engine._after_ability: Showroom F, after resolving an ability that produced any ★: ★1 and 1 Red.
    /// Showroom G (Dec 3): only if it produced ★2 or more. Showroom H: the same, ★1 without the Red.
    fn after_ability(&mut self, p: usize, uid: Uid, made: i32) {
        if made <= 0 {
            return;
        }
        let ps = self.passives(p);
        let (need, red, f): (i32, bool, fn(&Passive) -> bool) = if ps.pts_after_red {
            (1, true, |x| x.pts_after_red)
        } else if ps.pts_after2_red {
            (2, true, |x| x.pts_after2_red)
        } else if ps.pts_after2 {
            (2, false, |x| x.pts_after2)
        } else {
            return;
        };
        if made >= need {
            self.players[p].pts += 1;
            if red {
                self.gain_one(p, R, 1);
            }
            if self.record {
                let sr = self.passive_card(p, f);
                ev!(self, "pts", p, sr, 1);
            }
            ev!(self, "bonus", p, uid, self.round);
        }
    }

    fn pts_bonus(&mut self, p: usize, uid: Uid) {
        let ps = self.passives(p);
        let key = if ps.pts_bonus {
            Some((self.turns, Some(uid)))
        } else if ps.pts_bonus_turn {
            Some((self.turns, None))
        } else {
            None
        };
        if let Some(k) = key {
            if !self.bonus.contains(&k) {
                self.bonus.push(k);
                self.players[p].pts += 1;
                if self.record {
                    let sr = self.passive_card(p, |x| x.pts_bonus || x.pts_bonus_turn);
                    ev!(self, "pts", p, sr, 1);
                }
                ev!(self, "bonus", p, uid, self.round);
            }
        }
    }

    fn after_fran(&mut self, p: usize) {
        let up = self.passives(p).fran_up;
        if up > 0 {
            let tm = self.cfg().track_max;
            let pl = &mut self.players[p];
            pl.track = (pl.track + up).min(tm);
            pl.max_track = pl.max_track.max(pl.track);
        }
    }

    pub fn fran_ok(&self, p: usize, uid: Uid) -> bool {
        let d = self.card(uid);
        d.franchisable() && d.fr.order.iter().all(|&k| self.players[p].get(k) >= d.fr.v[k])
    }

    /// free_franchise: this turn's franchise, while not yet taken, offered at every free-action step.
    fn free_fran(&mut self, p: usize) -> Vec<Action> {
        if !self.cfg().free_franchise || self.fran_done {
            return Vec::new();
        }
        let opts: Vec<Action> =
            self.players[p].tableau.iter().copied().filter(|&u| self.fran_ok(p, u)).map(Action::Fran).collect();
        if !opts.is_empty() && !self.fran_noted {
            self.fran_noted = true;
            let ma = self.max_affordable(p);
            ev!(self, "tfran_opts", p, self.round, ma);
        }
        opts
    }

    fn max_affordable(&self, p: usize) -> i32 {
        let pl = &self.players[p];
        let mut goods = [pl.r, pl.g, pl.w, 0, 0, 0];
        let mut costs: Vec<&Amounts> = pl.tableau.iter().filter(|&&u| self.fran_ok(p, u)).map(|&u| &self.card(u).fr).collect();
        costs.sort_by_key(|c| c.order.iter().map(|&k| c.v[k]).sum::<i32>());
        let mut n = 0;
        for c in costs {
            if c.order.iter().all(|&k| goods[k] >= c.v[k]) {
                for &k in &c.order {
                    goods[k] -= c.v[k];
                }
                n += 1;
            }
        }
        n
    }

    fn return_to_deck(&mut self, tier: usize, uid: Uid) {
        self.decks[tier].push(uid);
        let len = self.decks[tier].len() as u64;
        let seed = self.rng_seed * 7919 + uid as u64 * 31 + len;
        PyRandom::new(seed).shuffle(&mut self.decks[tier]);
    }

    // ------------------------------------------------------------------ turns

    fn start_turn(&mut self) {
        self.own_used = false;
        self.bought_now.clear();
        self.recalled = false;
        self.fran_done = false;
        self.fran_noted = false;
        let p = self.current;
        let (ts, tm) = (self.cfg().turn_start_track, self.cfg().track_max);
        if ts != 0 {
            let pl = &mut self.players[p];
            pl.track = (pl.track + ts).min(tm);
            pl.max_track = pl.max_track.max(pl.track);
        }
        if self.cfg().hold_limit > 0 {
            self.stack.push(Frame::Hold { p });
        }
        if !self.cfg().free_franchise {
            self.stack.push(Frame::TFran { p, noted: false });
        }
        self.stack.push(Frame::Post { p });
        self.stack.push(Frame::Main { p });
        self.stack.push(Frame::Pre { p });
    }

    fn end_turn(&mut self) {
        if !self.started {
            self.started = true;
            self.start_turn();
            self.flip_event();
            return;
        }
        self.turns += 1;
        let cur = self.current;
        self.note_turn_end(cur);
        self.current = (self.current + 1) % self.n();
        if self.current == 0 {
            if self.end_reason.is_empty() && self.round >= self.cfg().max_rounds {
                self.end_reason = "max_rounds";
            }
            if !self.end_reason.is_empty() {
                self.ending = true;
                self.stack.push(Frame::Score);
                return;
            }
            self.round += 1;
            self.give_gifts();
            self.start_turn();
            self.flip_event();
            return;
        }
        self.start_turn();
    }

    fn note_turn_end(&mut self, p: usize) {
        let pl = &mut self.players[p];
        let held = pl.r + pl.g + pl.w;
        pl.max_end_goods = pl.max_end_goods.max(held);
        for q in self.players.iter_mut() {
            q.max_money = q.max_money.max(q.money);
        }
        let tot = [
            self.players.iter().map(|q| q.r).sum::<i32>(),
            self.players.iter().map(|q| q.g).sum::<i32>(),
            self.players.iter().map(|q| q.w).sum::<i32>(),
            self.players.iter().map(|q| q.money).sum::<i32>(),
        ];
        for i in 0..4 {
            self.table_peak[i] = self.table_peak[i].max(tot[i]);
        }
        let pl = &self.players[p];
        ev!(self, "held", p, pl.r, pl.g, pl.w, pl.money, self.round, pl.track); // v28: + track
    }

    fn flip_event(&mut self) {
        let key = match self.event_deck.pop() {
            Some(k) => k,
            None => return,
        };
        self.event_now = Some(key);
        let name = self.st.events[key].key.clone();
        ev!(self, "event", name, self.round);
        let n = self.n();
        let et = self.cfg().event_track;
        if et != 0 {
            for p in 0..n {
                self.gain_one(p, UP, et);
            }
        }
        match self.st.events[key].eff.clone() {
            EvEff::GainAll(a) => {
                for p in 0..n {
                    self.gain(p, &a, 1);
                }
            }
            EvEff::TrackDown(d) => {
                for pl in self.players.iter_mut() {
                    pl.track = (pl.track - d).max(0);
                }
            }
            EvEff::May(..) => {
                for p in (0..n).rev() {
                    self.stack.push(Frame::EvMay { p, key });
                }
            }
            EvEff::Blank => {}
        }
    }

    fn recall(&mut self, p: usize) {
        let keep_court = !self.st.court_recall; // court B: the token stays through Recall
        let marked: Vec<Uid> = self
            .token_order
            .iter()
            .copied()
            .filter(|&u| self.tokens[u][p] > 0 && !(keep_court && self.is_court(u)))
            .collect();
        if self.cfg().recall_pick && marked.len() > 1 {
            // v26 (Dec 27): choose the cards to take your tokens from, one at a time in token order
            self.stack.push(Frame::RPick { p, cands: marked, i: 0, take: Vec::new() });
            return;
        }
        self.recall_go(p, marked);
    }

    fn recall_go(&mut self, p: usize, marked: Vec<Uid>) {
        let tv = self.cfg().token_value;
        let mut n_out = 0;
        for &u in &marked {
            n_out += self.tokens[u][p] as i32;
        }
        let mut fired: Vec<Uid> = self.players[p]
            .tableau
            .iter()
            .copied()
            .filter(|&u| marked.contains(&u) && !self.card(u).recall.is_empty())
            .collect();
        fired.extend(self.market.iter().copied().filter(|&u| marked.contains(&u) && !self.card(u).recall.is_empty()));
        // Dec 21 (engine 25): a public space's Recall that is a plain gain fires on its own, before the
        // ordered Recalls. (Spaces sit in the market, so each copy you hold fires.)
        let auto: Vec<Uid> = fired
            .iter()
            .copied()
            .filter(|&u| self.card(u).tier == 0 && self.card(u).recall.iter().all(|e| matches!(e, Eff::Gain(_))))
            .collect();
        fired.retain(|u| !auto.contains(u));
        for &u in &marked {
            self.tokens[u][p] = 0;
        }
        let pl = &mut self.players[p];
        pl.supply += n_out;
        pl.money += n_out * tv;
        ev!(self, "recall", p, self.round, n_out + self.players[p].track);
        let pending: Vec<Uid> = fired.iter().copied().filter(|&u| !self.card(u).recall_nokeep.is_empty()).collect();
        if !pending.is_empty() {
            self.stack.push(Frame::ROrder { p, pending });
        }
        for &u in auto.iter().rev() {
            // after any keep, before the ordered Recalls
            self.stack.push(Frame::Ab { p, uid: u, which: Which::Recall, i: 0, meta: true, made: 0 });
        }
        let keep = fired
            .iter()
            .flat_map(|&u| self.card(u).recall.iter())
            .filter_map(|e| match e {
                Eff::KeepTrack(n) => Some(*n),
                _ => None,
            })
            .max()
            .unwrap_or(0)
            .max(self.passives(p).keep_track);
        let track = self.players[p].track;
        // the track values the Recall may leave you on: 0..=keep, and the stops at or below your track
        let mut opts: Vec<i32> = (0..=keep.min(track)).collect();
        let card_stops = self.passives(p).track_stop.clone();
        for &x in self.cfg().recall_stops.iter().chain(card_stops.iter()) {
            if x > 0 && x <= track && !opts.contains(&x) {
                opts.push(x);
            }
        }
        // v29 (Dec 28): or stay where you are, below recall_stay_below
        if track > 0 && track < self.cfg().recall_stay_below && !opts.contains(&track) {
            opts.push(track);
        }
        opts.sort();
        if opts.len() > 1 {
            self.stack.push(Frame::Keep { p, opts });
        } else {
            let pl = &mut self.players[p];
            pl.money += pl.track;
            pl.track = 0;
        }
    }

    fn buy(&mut self, p: usize, uid: Uid, extra: i32) {
        let tv = self.cfg().token_value;
        let cost = self.price(p, uid) + extra; // extra: config.court_fee on an Antitrust Court purchase
        let second = cost - self.card(uid).cost;
        let remaining = cost - self.tokens[uid][p] as i32 * tv;
        for q in 0..self.n() {
            let c = self.tokens[uid][q] as i32;
            self.players[q].supply += c;
            if q != p && self.cfg().return_pay {
                self.players[q].money += c * tv; // v29: losers' tokens come home with $1 each
            }
            self.tokens[uid][q] = 0;
        }
        self.market.retain(|&u| u != uid);
        self.players[p].tableau.push(uid);
        self.bought_now.push(uid);
        ev!(self, "buy", p, uid, cost, second, self.round, self.turns, self.players[p].track);
        if self.card(uid).tier > 0 {
            self.pending_refills += 1;
        }
        if remaining > 0 {
            let mut cands: Vec<Uid> =
                self.token_order.iter().copied().filter(|&u| self.tokens[u][p] > 0 && !self.is_court(u)).collect();
            cands.sort();
            self.stack.push(Frame::Pay { p, rem: remaining, cands, i: 0, tok_stage: true });
        }
    }

    // ------------------------------------------------------------------ the decision stack

    pub fn advance(&mut self) {
        while !self.done {
            if self.stack.is_empty() {
                self.end_turn();
                continue;
            }
            let opts = match self.frame_options() {
                None => continue,
                Some(o) => o,
            };
            if opts.len() == 1 {
                let a = opts.into_iter().next().unwrap();
                self.apply_inner(a);
                continue;
            }
            self.options = opts;
            self.actor = self.stack.last().unwrap().p();
            return;
        }
        self.options.clear();
    }

    pub fn apply(&mut self, a: &Action) {
        if !self.options.contains(a) {
            panic!("illegal action {:?}; legal: {:?}", a, self.options);
        }
        if self.record {
            let p = self.stack.last().unwrap().p();
            self.log.push((p, a.clone()));
        }
        self.apply_inner(a.clone());
        self.advance();
    }

    pub fn ab_effs(&self, uid: Uid, which: Which) -> Cow<'_, [Eff]> {
        let c = &self.st.cards[uid];
        match which {
            Which::Action => Cow::Borrowed(&c.action[..]),
            Which::Recall => Cow::Borrowed(&c.recall_nokeep[..]),
            Which::Choice { recall, at, opt } => {
                let base = if recall { &c.recall_nokeep } else { &c.action };
                let opts = match &base[at] {
                    Eff::Choose(o) => o,
                    _ => unreachable!(),
                };
                let mut v: Vec<Eff> = base[..at].to_vec();
                v.extend(opts[opt].iter().cloned());
                v.extend(base[at + 1..].iter().cloned());
                if v.iter().any(|e| matches!(e, Eff::Choose(_))) {
                    panic!("one 'choose one' per ability is supported");
                }
                Cow::Owned(v)
            }
        }
    }

    /// engine._choice_ok: a 'choose one' piece is offered if it can do something (a conversion needs a run).
    fn choice_ok(&self, p: usize, uid: Uid, effs: &[Eff]) -> bool {
        for e in effs {
            if let Eff::Conv { .. } | Eff::ConvPer { .. } = e {
                let (inp, out, limit) = self.conv_io(p, uid, e);
                let any_out = out.order.iter().any(|&k| out.v[k] != 0);
                if !any_out || self.max_runs(p, &inp, &out, limit) == 0 {
                    return false;
                }
            }
        }
        true
    }

    /// engine._ret_cands: cards other than uid holding p's tokens, in token order.
    fn ret_cands(&self, p: usize, uid: Uid) -> Vec<Uid> {
        self.token_order.iter().copied().filter(|&u| self.tokens[u][p] > 0 && u != uid && !self.is_court(u)).collect()
    }

    fn top_ab(&mut self) -> (usize, Uid, Which, usize) {
        match self.stack.last().unwrap() {
            Frame::Ab { p, uid, which, i, .. } => (*p, *uid, *which, *i),
            _ => unreachable!(),
        }
    }

    /// The effect the top Ab frame is at (None when the top frame is something else or the ability is done).
    fn top_eff(&self) -> Option<Eff> {
        match self.stack.last() {
            Some(Frame::Ab { uid, which, i, .. }) => self.ab_effs(*uid, *which).get(*i).cloned(),
            _ => None,
        }
    }

    fn ab_next(&mut self) {
        if let Some(Frame::Ab { i, .. }) = self.stack.last_mut() {
            *i += 1;
        }
    }

    /// engine._options: the options of the top frame, or None after an automatic step.
    fn frame_options(&mut self) -> Option<Vec<Action>> {
        let n = self.n();
        let top = self.stack.last().unwrap().clone();
        match top {
            Frame::Discard { p, hand, keep, .. } => {
                if hand.len() <= keep {
                    self.stack.pop();
                    self.seeded[p].extend(hand);
                    return None;
                }
                Some(hand.iter().map(|&u| Action::Discard(u)).collect())
            }
            Frame::Hold { p } => {
                let pl = &self.players[p];
                if pl.r + pl.g + pl.w <= self.cfg().hold_limit {
                    self.stack.pop();
                    return None;
                }
                Some([R, G, W].into_iter().filter(|&k| pl.get(k) > 0).map(Action::HDrop).collect())
            }
            Frame::SKeep { p, hand, rand } => {
                if hand.len() <= 2 {
                    self.stack.pop();
                    for &u in &hand {
                        self.own_card(p, u);
                    }
                    ev!(self, "spick", p, hand, 0);
                    return None;
                }
                if !rand.is_empty() {
                    let done = rand.len() + 2 - hand.len();
                    return Some(vec![Action::SDrop(hand[rand[done]])]);
                }
                Some(hand.iter().map(|&u| Action::SDrop(u)).collect())
            }
            Frame::RClaim { p, uid, .. } => {
                if self.players[p].supply == 0 || !self.market.contains(&uid) {
                    self.stack.pop();
                    return None;
                }
                Some(vec![Action::Claim(uid), Action::NoClaim])
            }
            Frame::Refill { .. } => {
                let opts: Vec<Action> = (1..4).filter(|&t| !self.decks[t].is_empty()).map(|t| Action::Refill(t as i32)).collect();
                if opts.is_empty() {
                    self.stack.pop();
                    return None;
                }
                Some(opts)
            }
            Frame::SetupSeed => {
                self.stack.pop();
                for q in 0..n {
                    let seeded = self.seeded[q].clone();
                    for u in seeded {
                        self.to_market(u);
                        self.tokens[u][q] += 1;
                        self.players[q].supply -= 1;
                        if self.cfg().seed_track {
                            self.players[q].track += 1;
                        }
                    }
                }
                for q in (0..n).rev() {
                    let seeded = self.seeded[q].clone();
                    for &u in seeded.iter().rev() {
                        self.push_action(q, u, true);
                    }
                }
                None
            }
            Frame::Pre { p } => {
                let own = self.own_eligible(p);
                let free = !self.recalled;
                let fr = self.free_fran(p);
                if own.is_empty() && !free && fr.is_empty() {
                    self.stack.pop();
                    return None;
                }
                let mut o: Vec<Action> = own.into_iter().map(Action::Own).collect();
                o.push(Action::Skip);
                if free {
                    o.push(Action::Recall);
                }
                o.extend(fr);
                Some(o)
            }
            Frame::Post { p } => {
                let own = if self.own_used { Vec::new() } else { self.own_eligible(p) };
                let free = !self.recalled;
                let fr = self.free_fran(p);
                if own.is_empty() && !free && fr.is_empty() {
                    self.stack.pop();
                    return None;
                }
                let mut o: Vec<Action> = own.into_iter().map(Action::Own).collect();
                o.push(Action::End);
                if free {
                    o.push(Action::Recall);
                }
                o.extend(fr);
                Some(o)
            }
            Frame::Main { p } => {
                let mut o = Vec::new();
                if self.players[p].supply > 0 {
                    for &u in &self.market {
                        if self.tokens[u][p] == 0 && self.fee_ok(p, u) {
                            o.push(Action::Place(u));
                        }
                    }
                }
                for &u in &self.market {
                    if self.can_buy(p, u) {
                        o.push(Action::Buy(u));
                    }
                }
                if !self.recalled {
                    o.push(Action::Recall);
                } else if o.is_empty() {
                    o.push(Action::Pass);
                }
                o.extend(self.free_fran(p)); // free_franchise: doesn't use up the main action
                Some(o)
            }
            Frame::Ab { p, uid, which, i, meta, made } => {
                let effs = self.ab_effs(uid, which);
                if i >= effs.len() {
                    self.stack.pop();
                    self.after_ability(p, uid, made);
                    return None;
                }
                let e = effs[i].clone();
                match &e {
                    Eff::Gain(a) => {
                        self.gain(p, a, 1);
                        if a.v[PTS] > 0 {
                            self.made_pts(p, uid, a.v[PTS]);
                        }
                    }
                    Eff::GainPer { k, n: amt, counter, cap } => {
                        let c = self.count(p, uid, counter);
                        let got = amt * if *cap > 0 { c.min(*cap as i32) } else { c };
                        self.gain_one(p, *k, got);
                        if *k == PTS && got > 0 {
                            self.made_pts(p, uid, got);
                        }
                    }
                    Eff::Conv { .. } | Eff::ConvPer { .. } => {
                        let (inp, out, limit) = self.conv_io(p, uid, &e);
                        let any_out = out.order.iter().any(|&k| out.v[k] != 0);
                        let m = if any_out { self.max_runs(p, &inp, &out, limit) } else { 0 };
                        if m > 0 {
                            return Some((0..=m).map(Action::N).collect());
                        }
                    }
                    Eff::Fee(a) => {
                        if a.order.iter().all(|&k| self.players[p].get(k) >= a.v[k]) {
                            self.gain(p, a, -1);
                        } else {
                            // reached another way (a move) without the fee: nothing happens
                            let end = effs.len();
                            if let Some(Frame::Ab { i, .. }) = self.stack.last_mut() {
                                *i = end;
                            }
                            return None;
                        }
                    }
                    Eff::PlaceAct => {
                        if self.players[p].supply > 0 {
                            let mut o: Vec<Action> = self
                                .market
                                .iter()
                                .copied()
                                .filter(|&u| self.card(u).tier > 0 && self.tokens[u][p] == 0)
                                .map(Action::PAct)
                                .collect();
                            if !o.is_empty() {
                                o.push(Action::Skip);
                                return Some(o);
                            }
                        }
                    }
                    Eff::FreeBid => {
                        if self.players[p].supply > 0 {
                            let mut o: Vec<Action> = self
                                .market
                                .iter()
                                .copied()
                                .filter(|&u| self.card(u).tier > 0 && self.tokens[u][p] == 0)
                                .map(Action::FBid)
                                .collect();
                            if !o.is_empty() {
                                o.push(Action::Skip);
                                return Some(o);
                            }
                        }
                    }
                    Eff::SellAll { rates, .. } => {
                        let mut o: Vec<Action> =
                            rates.order.iter().copied().filter(|&k| self.players[p].get(k) > 0).map(Action::Sell).collect();
                        if !o.is_empty() {
                            o.push(Action::Skip);
                            return Some(o);
                        }
                    }
                    Eff::PtsAll { rates, .. } => {
                        let kinds: Vec<usize> =
                            rates.order.iter().copied().filter(|&k| self.players[p].get(k) >= rates.v[k]).collect();
                        if !kinds.is_empty() {
                            let mut o = Vec::new();
                            for m in 1u32..(1u32 << kinds.len()) {
                                let sub: Vec<usize> =
                                    kinds.iter().enumerate().filter(|(i, _)| (m >> i) & 1 == 1).map(|(_, &k)| k).collect();
                                o.push(Action::PtsAll(sub));
                            }
                            o.push(Action::Skip);
                            return Some(o);
                        }
                    }
                    Eff::Launch { cost, .. } => {
                        let money = self.players[p].money;
                        let mut o: Vec<Action> = (1..4)
                            .filter(|&t| !self.decks[t].is_empty() && money >= cost[t - 1])
                            .map(|t| Action::Launch(t as i32))
                            .collect();
                        if !o.is_empty() {
                            o.push(Action::Skip);
                            return Some(o);
                        }
                    }
                    Eff::Scout => {
                        let mut o: Vec<Action> =
                            (1..4).filter(|&t| !self.decks[t].is_empty()).map(|t| Action::Deck(t as i32)).collect();
                        if !o.is_empty() {
                            o.push(Action::Skip);
                            return Some(o);
                        }
                    }
                    Eff::Move if meta => {
                        let src: Vec<Uid> =
                            self.market.iter().copied().filter(|&u| self.tokens[u][p] > 0 && !self.is_court(u)).collect();
                        let dst: Vec<Uid> =
                            self.market.iter().copied().filter(|&u| self.tokens[u][p] == 0 && !self.is_court(u)).collect();
                        let mut o = Vec::new();
                        for &a in &src {
                            for &b in &dst {
                                o.push(Action::Move(a, b));
                            }
                        }
                        if !o.is_empty() {
                            o.push(Action::Skip);
                            return Some(o);
                        }
                    }
                    Eff::ReturnTok => {
                        let mut o: Vec<Action> =
                            self.token_order.iter().copied().filter(|&u| self.tokens[u][p] > 0 && !self.is_court(u)).map(Action::Return).collect();
                        if !o.is_empty() {
                            o.push(Action::Skip);
                            return Some(o);
                        }
                    }
                    Eff::Choose(opts) => {
                        let o: Vec<Action> = (0..opts.len())
                            .filter(|&j| self.choice_ok(p, uid, &opts[j]))
                            .map(Action::Choose)
                            .collect();
                        if !o.is_empty() {
                            return Some(o);
                        }
                    }
                    Eff::CourtBuy(pre) => {
                        let none = Amounts { v: [0; 6], order: Vec::new() };
                        let pre = if self.passives(p).free_court { &none } else { pre }; // Shadow Broker: $0
                        let mut o: Vec<Action> =
                            self.market.iter().copied().filter(|&u| self.court_can_buy(p, u, pre)).map(Action::CBuy).collect();
                        if !o.is_empty() {
                            o.push(Action::Skip);
                            return Some(o);
                        }
                    }
                    Eff::ConvRet { inp, .. } => {
                        let pl = &self.players[p];
                        if inp.order.iter().all(|&k| pl.get(k) >= inp.v[k]) && !self.ret_cands(p, uid).is_empty() {
                            return Some(vec![Action::N(0), Action::N(1)]);
                        }
                    }
                    Eff::Consult if meta => {
                        let mut o: Vec<Action> = self.players[p]
                            .tableau
                            .iter()
                            .copied()
                            .filter(|&u| {
                                let d = self.card(u);
                                self.tokens[u][p] > 0 && !d.action.is_empty() && !d.action.iter().any(|x| x.is_meta())
                            })
                            .map(Action::Consult)
                            .collect();
                        if !o.is_empty() {
                            o.push(Action::Skip);
                            return Some(o);
                        }
                    }
                    _ => {}
                }
                self.ab_next();
                None
            }
            Frame::Ret { p, uid, left } => {
                let cands = if left > 0 { self.ret_cands(p, uid) } else { Vec::new() };
                if cands.is_empty() {
                    self.stack.pop();
                    return None;
                }
                let mut o: Vec<Action> = cands.into_iter().map(Action::Return).collect();
                o.push(Action::Skip);
                Some(o)
            }
            Frame::BPick { cards, .. } => Some(cards.iter().map(|&u| Action::Pick(u)).collect()),
            Frame::EvMay { p, key } => {
                if let EvEff::May(cost, _) = &self.st.events[key].eff {
                    if cost.order.iter().all(|&k| self.players[p].get(k) >= cost.v[k]) {
                        return Some(vec![Action::EvYes, Action::EvNo]);
                    }
                }
                self.stack.pop();
                None
            }
            Frame::Pay { p, rem, cands, i, tok_stage } => {
                if rem <= 0 {
                    self.stack.pop();
                    return None;
                }
                if tok_stage {
                    let mut j = i;
                    while j < cands.len() && self.tokens[cands[j]][p] == 0 {
                        j += 1;
                    }
                    if j >= cands.len() {
                        if let Some(Frame::Pay { i, tok_stage, .. }) = self.stack.last_mut() {
                            *i = j;
                            *tok_stage = false;
                        }
                        return None;
                    }
                    if let Some(Frame::Pay { i, .. }) = self.stack.last_mut() {
                        *i = j;
                    }
                    let u = cands[j];
                    let tv = self.cfg().token_value;
                    let later: i32 = cands[j + 1..].iter().map(|&c| self.tokens[c][p] as i32).sum::<i32>() * tv;
                    let pl = &self.players[p];
                    let mut o = vec![Action::PayTok(u)];
                    if rem <= later + pl.track + pl.money {
                        o.push(Action::KeepTok(u));
                    }
                    return Some(o);
                }
                let pl = &self.players[p];
                let lo = (rem - pl.money).max(0);
                let hi = pl.track.min(rem);
                Some((lo..=hi).map(Action::Track).collect())
            }
            Frame::MoreBuy { p, left } => {
                let opts: Vec<Action> = if left != 0 {
                    self.market.iter().copied().filter(|&u| self.can_buy(p, u)).map(Action::Buy).collect()
                } else {
                    Vec::new()
                };
                if opts.is_empty() {
                    self.stack.pop();
                    let owed = self.pending_refills;
                    self.pending_refills = 0;
                    let typed = self.market.iter().filter(|&&u| self.card(u).tier > 0).count() as i32;
                    let k = owed.min((self.cfg().market_cap() as i32 - typed).max(0));
                    for _ in 0..k {
                        self.stack.push(Frame::Refill { p });
                    }
                    return None;
                }
                let mut o = opts;
                o.push(Action::Done);
                Some(o)
            }
            Frame::TFran { p, noted } => {
                let opts: Vec<Action> =
                    self.players[p].tableau.iter().copied().filter(|&u| self.fran_ok(p, u)).map(Action::Fran).collect();
                if opts.is_empty() {
                    self.stack.pop();
                    return None;
                }
                if !noted {
                    if let Some(Frame::TFran { noted, .. }) = self.stack.last_mut() {
                        *noted = true;
                    }
                    let ma = self.max_affordable(p);
                    ev!(self, "tfran_opts", p, self.round, ma);
                }
                let mut o = opts;
                o.push(Action::Done);
                Some(o)
            }
            Frame::Keep { opts, .. } => Some(opts.iter().map(|&k| Action::Keep(k)).collect()),
            Frame::RPick { cands, i, take, .. } => {
                let u = cands[i];
                if i == cands.len() - 1 && take.is_empty() {
                    Some(vec![Action::RTake(u)]) // at least one token comes back
                } else {
                    Some(vec![Action::RTake(u), Action::RLeave(u)])
                }
            }
            Frame::ROrder { pending, .. } => Some(pending.iter().map(|&u| Action::Resolve(u)).collect()),
            Frame::Score => {
                self.stack.pop();
                self.result = Some((0..n).map(|p| self.score_player(p)).collect());
                self.done = true;
                None
            }
        }
    }

    /// engine._apply
    fn apply_inner(&mut self, a: Action) {
        let fk = self.stack.last().unwrap().kind();
        let p = self.stack.last().unwrap().p();
        match a {
            Action::Discard(u) => {
                let tier = if let Some(Frame::Discard { hand, tier, .. }) = self.stack.last_mut() {
                    hand.retain(|&x| x != u);
                    *tier
                } else {
                    unreachable!()
                };
                if tier == 2 {
                    self.return_to_deck(2, u);
                } else {
                    self.removed.push((p as i64, u, 1));
                }
            }
            Action::SDrop(u) => {
                if let Some(Frame::SKeep { hand, .. }) = self.stack.last_mut() {
                    hand.retain(|&x| x != u);
                }
                self.removed.push((p as i64, u, -2));
            }
            Action::Claim(u) if matches!(self.stack.last(), Some(Frame::RClaim { act: true, .. })) => {
                self.stack.pop(); // v27 Referral B: a placement, with the card's Action
                self.place(p, u);
                ev!(self, "place", p, u, self.round);
            }
            Action::Claim(u) => {
                self.stack.pop();
                self.players[p].supply -= 1;
                self.tokens[u][p] += 1;
                ev!(self, "claim", p, u, self.round, self.turns);
            }
            Action::NoClaim => {
                self.stack.pop();
            }
            Action::Refill(t) => {
                self.stack.pop();
                let t = t as usize;
                let ps = self.passives(p);
                if (ps.refill2 || ps.refill2_claim) && self.decks[t].len() >= 2 {
                    let a1 = self.decks[t].pop().unwrap();
                    let a2 = self.decks[t].pop().unwrap();
                    self.stack.push(Frame::BPick { p, cards: vec![a1, a2], tier: t as i32, refill: true, claim: ps.refill2_claim });
                } else {
                    let u = self.decks[t].pop().unwrap();
                    self.to_market(u);
                    ev!(self, "refill", p, t, self.round, self.turns);
                    if ps.claim_refill {
                        // v6 Talent Agency E / F: claim the new card
                        self.stack.push(Frame::RClaim { p, uid: u, act: false });
                    }
                }
            }
            Action::Own(u) => {
                if fk == "pre" || fk == "post" {
                    self.stack.pop();
                }
                self.own_used = true;
                self.players[p].supply -= 1;
                self.tokens[u][p] += 1;
                ev!(self, "own", p, u, self.round);
                self.push_action(p, u, true);
            }
            Action::Skip | Action::End if fk == "pre" || fk == "post" => {
                self.stack.pop();
            }
            Action::HDrop(k) => {
                self.players[p].add(k, -1);
                self.players[p].dropped += 1;
                ev!(self, "hdrop", p, KEYS[k], self.round);
            }
            Action::Place(u) => {
                self.stack.pop();
                ev!(self, "main", p, self.turns, self.round, "place");
                self.place(p, u);
                ev!(self, "place", p, u, self.round);
            }
            Action::Pick(u) => {
                let (cards, tier, refill, claim) = match self.stack.pop().unwrap() {
                    Frame::BPick { cards, tier, refill, claim, .. } => (cards, tier, refill, claim),
                    _ => unreachable!(),
                };
                let other = *cards.iter().find(|&&x| x != u).unwrap();
                self.decks[tier as usize].insert(0, other);
                self.to_market(u);
                if refill {
                    ev!(self, "refill", p, tier, self.round, self.turns);
                    if claim {
                        self.stack.push(Frame::RClaim { p, uid: u, act: false });
                    }
                } else {
                    self.place(p, u);
                }
            }
            Action::Buy(u) => {
                if fk == "main" {
                    self.stack.pop();
                    ev!(self, "main", p, self.turns, self.round, "buy");
                    let limit = self.cfg().max_buys_per_action;
                    self.stack.push(Frame::MoreBuy { p, left: if limit > 0 { limit - 1 } else { -1 } });
                } else if let Some(Frame::MoreBuy { left, .. }) = self.stack.last_mut() {
                    *left -= 1;
                }
                self.buy(p, u, 0);
            }
            Action::Recall => {
                self.recalled = true;
                let at = if fk == "main" { "mid" } else { fk };
                ev!(self, "frecall", p, self.round, at);
                self.recall(p);
            }
            Action::Pass => {
                self.stack.pop();
                ev!(self, "main", p, self.turns, self.round, "pass");
            }
            Action::N(k) if matches!(self.top_eff(), Some(Eff::ConvRet { .. })) => {
                let (_, uid, which, i) = self.top_ab();
                let (inp, n) = match &self.ab_effs(uid, which)[i] {
                    Eff::ConvRet { inp, n } => (inp.clone(), *n),
                    _ => unreachable!(),
                };
                ev!(self, "eff", p, uid, "conv_ret", k);
                self.ab_next();
                if k > 0 {
                    self.gain(p, &inp, -1);
                    self.stack.push(Frame::Ret { p, uid, left: n });
                }
            }
            Action::CBuy(u) => {
                let (_, uid, which, i) = self.top_ab();
                let pre = match &self.ab_effs(uid, which)[i] {
                    Eff::CourtBuy(pre) => pre.clone(),
                    _ => unreachable!(),
                };
                ev!(self, "eff", p, uid, "court_buy", 1);
                self.ab_next();
                if !pre.order.is_empty() && !self.passives(p).free_court {
                    self.gain(p, &pre, -1); // court D: its cost first (the $10), then the usual purchase (v7 Shadow Broker waives it)
                }
                self.stack.push(Frame::MoreBuy { p, left: 0 });
                let fee = self.cfg().court_fee;
                self.buy(p, u, fee);
            }
            Action::Choose(j) => {
                let (_, uid, which, i) = self.top_ab();
                ev!(self, "eff", p, uid, "choose", j);
                let recall = match which {
                    Which::Action => false,
                    Which::Recall => true,
                    Which::Choice { .. } => panic!("one 'choose one' per ability is supported"),
                };
                if let Some(Frame::Ab { which, .. }) = self.stack.last_mut() {
                    *which = Which::Choice { recall, at: i, opt: j };
                }
            }
            Action::N(k) => {
                let (_, uid, which, i) = self.top_ab();
                let e = self.ab_effs(uid, which)[i].clone();
                let (inp, out, _) = self.conv_io(p, uid, &e);
                for _ in 0..k {
                    self.gain(p, &inp, -1);
                    self.gain(p, &out, 1);
                }
                if k > 0 && out.v[PTS] > 0 {
                    self.made_pts(p, uid, k as i32 * out.v[PTS]);
                }
                ev!(self, "eff", p, uid, "conv", k);
                self.ab_next();
            }
            Action::PAct(u) => {
                self.ab_next();
                self.place(p, u); // pushes the card's Action on top of this ability
                ev!(self, "place", p, u, self.round);
            }
            Action::FBid(u) => {
                self.players[p].supply -= 1;
                self.tokens[u][p] += 1;
                ev!(self, "fbid", p, u, self.round);
                self.ab_next();
            }
            Action::PtsAll(sub) => {
                let (_, uid, which, i) = self.top_ab();
                let (rates, gains, caps) = match &self.ab_effs(uid, which)[i] {
                    Eff::PtsAll { rates, gains, caps } => (rates.clone(), gains.clone(), caps.clone()),
                    _ => unreachable!(),
                };
                for r in sub {
                    let mut n = self.players[p].get(r) / rates.v[r];
                    if caps.v[r] > 0 {
                        n = n.min(caps.v[r]);
                    }
                    if n > 0 {
                        let mut pay = Amounts { v: [0; 6], order: vec![r] };
                        pay.v[r] = n * rates.v[r];
                        self.gain(p, &pay, -1);
                        self.players[p].space_pts += n * gains.v[r];
                        ev!(self, "space", p, KEYS[r], n * gains.v[r], self.round);
                    }
                }
                self.ab_next();
            }
            Action::EvYes | Action::EvNo => {
                if a == Action::EvYes {
                    let key = match self.stack.last().unwrap() {
                        Frame::EvMay { key, .. } => *key,
                        _ => unreachable!(),
                    };
                    if let EvEff::May(cost, gain) = self.st.events[key].eff.clone() {
                        self.gain(p, &cost, -1);
                        self.gain(p, &gain, 1);
                    }
                    let name = self.st.events[key].key.clone();
                    ev!(self, "evmay", p, name, self.round);
                }
                self.stack.pop();
            }
            Action::Sell(r) => {
                let (_, uid, which, i) = self.top_ab();
                let (rates, max) = match &self.ab_effs(uid, which)[i] {
                    Eff::SellAll { rates, max, caps } => (rates.clone(), if caps.v[r] > 0 { caps.v[r] } else { *max }),
                    _ => unreachable!(),
                };
                let have = self.players[p].get(r);
                let n = if max > 0 { have.min(max) } else { have };
                self.players[p].add(r, -n);
                self.players[p].money += n * rates.v[r];
                ev!(self, "eff", p, uid, "sell", n);
                ev!(self, "sold", p, KEYS[r], n, self.round);
                self.ab_next();
            }
            Action::Skip if matches!(self.stack.last(), Some(Frame::Ret { .. })) => {
                self.stack.pop();
            }
            Action::Skip => {
                let (_, uid, which, i) = self.top_ab();
                let kind = self.ab_effs(uid, which)[i].kind();
                ev!(self, "eff", p, uid, kind, 0);
                self.ab_next();
            }
            Action::Deck(t) => {
                let (_, uid, _, _) = self.top_ab();
                ev!(self, "eff", p, uid, "deck", 1);
                let u = self.decks[t as usize].pop().unwrap();
                self.to_market(u);
                self.ab_next();
            }
            Action::Launch(t) => {
                let (_, uid, which, i) = self.top_ab();
                let (cost, claim, act) = match &self.ab_effs(uid, which)[i] {
                    Eff::Launch { cost, claim, act } => (cost[t as usize - 1], *claim, *act),
                    _ => unreachable!(),
                };
                ev!(self, "eff", p, uid, "launch", t);
                self.players[p].money -= cost;
                let u = self.decks[t as usize].pop().unwrap();
                self.to_market(u);
                self.ab_next();
                if claim {
                    self.stack.push(Frame::RClaim { p, uid: u, act });
                }
            }
            Action::Move(x, y) => {
                let (_, uid, _, _) = self.top_ab();
                ev!(self, "eff", p, uid, "move", 1);
                self.tokens[x][p] -= 1;
                self.tokens[y][p] += 1;
                self.ab_next();
                self.push_action(p, y, false);
            }
            Action::Return(u) if matches!(self.stack.last(), Some(Frame::Ret { .. })) => {
                let uid = match self.stack.last().unwrap() {
                    Frame::Ret { uid, .. } => *uid,
                    _ => unreachable!(),
                };
                ev!(self, "eff", p, uid, "return", 1);
                self.tokens[u][p] -= 1;
                self.players[p].supply += 1;
                if self.cfg().return_pay {
                    let tv = self.cfg().token_value;
                    self.players[p].money += tv;
                }
                if let Some(Frame::Ret { left, .. }) = self.stack.last_mut() {
                    *left -= 1;
                }
            }
            Action::Return(u) => {
                let (_, uid, _, _) = self.top_ab();
                ev!(self, "eff", p, uid, "return", 1);
                self.tokens[u][p] -= 1;
                self.players[p].supply += 1;
                if self.cfg().return_pay {
                    let tv = self.cfg().token_value;
                    self.players[p].money += tv;
                }
                self.ab_next();
            }
            Action::Consult(u) => {
                let (_, uid, _, _) = self.top_ab();
                ev!(self, "eff", p, uid, "consult", 1);
                self.ab_next();
                self.push_action(p, u, false);
            }
            Action::PayTok(u) => {
                let tv = self.cfg().token_value;
                self.tokens[u][p] -= 1;
                self.players[p].supply += 1;
                if let Some(Frame::Pay { rem, i, .. }) = self.stack.last_mut() {
                    *rem = (*rem - tv).max(0);
                    *i += 1;
                }
            }
            Action::KeepTok(_) => {
                if let Some(Frame::Pay { i, .. }) = self.stack.last_mut() {
                    *i += 1;
                }
            }
            Action::Track(t) => {
                let rem = match self.stack.last().unwrap() {
                    Frame::Pay { rem, .. } => *rem,
                    _ => unreachable!(),
                };
                let pl = &mut self.players[p];
                pl.track -= t;
                let mut cash = rem - t;
                let from_money = cash.min(pl.money);
                pl.money -= from_money;
                cash -= from_money;
                assert_eq!(cash, 0);
                self.stack.pop();
            }
            Action::RTake(_) | Action::RLeave(_) => {
                let done = if let Some(Frame::RPick { cands, i, take, .. }) = self.stack.last_mut() {
                    if let Action::RTake(u) = &a {
                        take.push(*u);
                    }
                    *i += 1;
                    if *i == cands.len() {
                        Some((cands.clone(), take.clone()))
                    } else {
                        None
                    }
                } else {
                    unreachable!()
                };
                if let Some((cands, take)) = done {
                    self.stack.pop();
                    let left: Vec<Uid> = cands.iter().copied().filter(|u| !take.contains(u)).collect();
                    let left_tok: i32 = left.iter().map(|&u| self.tokens[u][p] as i32).sum();
                    ev!(self, "rpick", p, self.round, take.len(), left.len(), left_tok);
                    self.recall_go(p, take);
                }
            }
            Action::Keep(k) => {
                ev!(self, "rkeep", p, self.round, k, self.players[p].track);
                let pl = &mut self.players[p];
                pl.money += pl.track - k;
                pl.track = k;
                self.stack.pop();
            }
            Action::Resolve(u) => {
                let empty = if let Some(Frame::ROrder { pending, .. }) = self.stack.last_mut() {
                    pending.retain(|&x| x != u);
                    pending.is_empty()
                } else {
                    unreachable!()
                };
                if empty {
                    self.stack.pop();
                }
                self.stack.push(Frame::Ab { p, uid: u, which: Which::Recall, i: 0, meta: true, made: 0 });
            }
            Action::Fran(u) => {
                let fr = self.card(u).fr.clone();
                {
                    let pl = &mut self.players[p];
                    for &k in &fr.order {
                        pl.add(k, -fr.v[k]);
                        if k == W {
                            pl.spent_w += fr.v[k];
                        }
                    }
                    pl.tableau.retain(|&x| x != u);
                    pl.franchised.push(u);
                }
                let t = self.tokens[u][p] as i32;
                if t > 0 {
                    self.players[p].supply += t;
                    if self.cfg().return_pay {
                        let tv = self.cfg().token_value;
                        self.players[p].money += t * tv;
                    }
                    self.tokens[u][p] = 0;
                }
                let how = match fk {
                    "pre" => "pre",
                    "main" => "mid",
                    "post" => "post",
                    _ => "turn",
                };
                if how != "turn" {
                    self.fran_done = true; // free_franchise: the frame stays, like the free Recall
                }
                ev!(self, "fran", p, u, self.round, how, self.turns);
                self.after_fran(p);
                if fk == "tfran" {
                    self.stack.pop();
                }
            }
            Action::Done => {
                if let Some(Frame::MoreBuy { left, .. }) = self.stack.last_mut() {
                    *left = 0;
                } else {
                    self.stack.pop();
                }
            }
            Action::End => unreachable!("end outside pre/post"),
        }
    }

    // ------------------------------------------------------------------ scoring

    /// engine.score_player
    pub fn score_player(&self, p: usize) -> Score {
        let cfg = self.cfg();
        let pl = &self.players[p];
        let mut by_type: Vec<(usize, Vec<(u8, f64)>)> = Vec::new(); // insertion order of Python's dict; (Block slot, ★)
        let mut flat = 0.0f64;
        for &u in &pl.franchised {
            let d = self.card(u);
            if d.untyped() {
                flat += d.points;
            } else {
                let e = (crate::blocks::slot(d.tier), d.points);
                match by_type.iter_mut().find(|(t, _)| *t == d.type_id) {
                    Some((_, v)) => v.push(e),
                    None => by_type.push((d.type_id, vec![e])),
                }
                if d.double_set() {
                    // Farm Co-op F: counts twice for its set's size (Python appends a 0)
                    by_type.iter_mut().find(|(t, _)| *t == d.type_id).unwrap().1.push((0, 0.0));
                }
            }
        }
        let mut franchise = 0.0f64;
        match self.st.blocks {
            Some(caps) => franchise = crate::blocks::total(&by_type, self.st.wild, caps, self.st.commit),
            None => {
                for (_, v) in &by_type {
                    let mut s = 0.0f64;
                    for x in v {
                        s += x.1;
                    }
                    franchise += v.len() as f64 * s;
                }
            }
        }
        franchise *= cfg.franchise_points_mult;
        if cfg.rounding_half_even {
            franchise = round_half_even(franchise);
        }
        let starter_pts = flat; // starter_franchise_points is 0: tier -1 cards never occur
        let mut end = 0i32;
        for &u in &pl.franchised {
            for e in &self.card(u).end {
                match e {
                    End::Per { k, per, pts, cap } => {
                        let v = pl.get(*k).div_euclid(*per) * pts;
                        end += cap.map_or(v, |c| v.min(c));
                    }
                    End::Types { pts, cap } => {
                        let nt = by_type.len() as i32;
                        end += pts * match cap {
                            Some(c) => nt.min(*c),
                            None => nt,
                        };
                    }
                    End::Largest { pts } => end += pts * by_type.iter().map(|(_, v)| v.len() as i32).max().unwrap_or(0),
                    End::DoubleSet => {}
                }
            }
        }
        let money_total = (pl.money + (pl.r + pl.g + pl.w)) as i64;
        let money = money_total.div_euclid(cfg.money_per_point);
        let total = pl.pts as f64 + franchise + end as f64 + money as f64 + starter_pts + pl.space_pts as f64;
        Score {
            total,
            franchise,
            recall_pts: pl.pts,
            end,
            space_pts: pl.space_pts,
            money,
            starter: starter_pts,
            n_franchised: pl.franchised.iter().filter(|&&u| self.card(u).tier > 0).count(),
            starters_franchised: pl.franchised.iter().filter(|&&u| self.card(u).tier < 0).count(),
            largest_set: by_type.iter().map(|(_, v)| v.len()).max().unwrap_or(0),
        }
    }

    /// engine.card_shares: [[uid, franchise points, End points]] for each franchised card of player p (End abilities
    /// count on franchised cards only, the v6 rule).
    pub fn card_shares(&self, p: usize) -> Vec<Value> {
        let cfg = self.cfg();
        let pl = &self.players[p];
        let mut size: Vec<(usize, i32)> = Vec::new();
        for &u in &pl.franchised {
            let d = self.card(u);
            if !d.untyped() {
                let add = if d.double_set() { 2 } else { 1 };
                match size.iter_mut().find(|(t, _)| *t == d.type_id) {
                    Some((_, n)) => *n += add,
                    None => size.push((d.type_id, add)),
                }
            }
        }
        let n_types = size.len() as i32;
        let largest = size.iter().map(|(_, n)| *n).max().unwrap_or(0);
        // v7 Blocks: each card's share is its ★ × its Block's count in the best arrangement
        let mut in_block: Vec<(Uid, usize)> = Vec::new();
        if let Some(caps) = self.st.blocks {
            let mut by_type: Vec<(usize, Vec<(u8, f64)>)> = Vec::new();
            let mut uids: Vec<Vec<Uid>> = Vec::new();
            for &u in &pl.franchised {
                let d = self.card(u);
                if !d.untyped() {
                    let e = (crate::blocks::slot(d.tier), d.points);
                    match by_type.iter().position(|(t, _)| *t == d.type_id) {
                        Some(i) => {
                            by_type[i].1.push(e);
                            uids[i].push(u);
                        }
                        None => {
                            by_type.push((d.type_id, vec![e]));
                            uids.push(vec![u]);
                        }
                    }
                }
            }
            let arr = if self.st.commit {
                crate::blocks::best_commit(&by_type, self.st.wild, caps, true).1
            } else {
                crate::blocks::best(&by_type, self.st.wild, caps, true).1
            };
            for blk in arr {
                for &(ti, k) in &blk {
                    in_block.push((uids[ti][k], blk.len()));
                }
            }
        }
        let mut out = Vec::new();
        for &u in &pl.franchised {
            let d = self.card(u);
            let share = if d.untyped() {
                d.points
            } else if self.st.blocks.is_some() {
                d.points * in_block.iter().find(|(x, _)| *x == u).unwrap().1 as f64 * cfg.franchise_points_mult
            } else {
                d.points * size.iter().find(|(t, _)| *t == d.type_id).unwrap().1 as f64 * cfg.franchise_points_mult
            };
            let mut end = 0i32;
            for e in &d.end {
                match e {
                    End::Per { k, per, pts, cap } => {
                        let v = pl.get(*k).div_euclid(*per) * pts;
                        end += cap.map_or(v, |c| v.min(c));
                    }
                    End::Types { pts, cap } => {
                        end += pts * match cap {
                            Some(c) => n_types.min(*c),
                            None => n_types,
                        }
                    }
                    End::Largest { pts } => end += pts * largest,
                    End::DoubleSet => {}
                }
            }
            out.push(json!([p, u, share, end]));
        }
        out
    }

    pub fn score_json(&self, p: usize, sc: &Score) -> Value {
        let pl = &self.players[p];
        json!({
            "total": sc.total, "franchise": sc.franchise, "recall_pts": sc.recall_pts, "end": sc.end,
            "space_pts": sc.space_pts, "money": sc.money, "starter": sc.starter, "max_track": pl.max_track,
            "max_goods": pl.max_goods, "max_end_goods": pl.max_end_goods, "max_money": pl.max_money,
            "dropped": pl.dropped, "max_R": pl.max_r, "max_G": pl.max_g, "max_W": pl.max_w,
            "end_R": pl.r, "end_G": pl.g, "end_W": pl.w, "made_W": pl.made_w, "spent_W": pl.spent_w,
            "n_franchised": sc.n_franchised, "starters_franchised": sc.starters_franchised,
            "n_owned": pl.tableau.len(), "largest_set": sc.largest_set,
        })
    }
}
