//! The game settings the Rust engine supports: the v5 final / v6 rule set (config.PRESETS['v6']) and the
//! settings v6 varies. Any other value of a fixed rule is refused, so the engine never silently plays
//! different rules from Python.

use serde_json::Value;

#[derive(Clone, Debug)]
pub struct Config {
    pub num_players: usize,
    pub tokens_per_player: i32,
    pub start_money: i32,
    pub start_red: i32,
    pub start_green: i32,
    pub start_white: i32,
    pub setup_draw: usize,
    pub setup_seed: usize,
    pub tier2_draw: usize,
    pub starter_hand: usize,
    pub tier1_removed_per_missing_player: usize,
    pub tier2_removed_per_missing_player: usize,
    pub track_max: i32,
    pub token_value: i32,
    pub place_track: i32,
    pub event_track: i32,             // Dec 15: track every event card gives each player first
    pub turn_start_track: i32,        // v14/15 (Dec 15): track gained at the start of each of your turns
    pub max_buys_per_action: i32,
    pub buy_from_round: i32,
    pub recall_stops: Vec<i32>,       // v26 (Dec 27): extra track stops at Recall ('5' -> [5]; '' = 0 only)
    pub recall_pick: bool,            // v26 (Dec 27): choose which cards to take your tokens back from at Recall
    pub recall_stay_below: i32,       // v29 (Dec 28): at Recall you may also stay where you are below this (0 = off)
    pub return_pay: bool,             // v29 (Dec 28): $token_value for every token that comes back to your supply
    pub max_rounds: i32,
    pub hold_limit: i32,
    pub franchise_points_mult: f64,
    pub rounding_half_even: bool,
    pub money_per_point: i64,
    pub card_tunings: String,
    pub drop_weights: String,         // v17 (Dec 17): leave-out test, 'Kiln=Refinery:1.23, ...' (cardtext.drop_scales)
    pub franchise_blocks: String,     // v18 (Dec 18): '' = v6 sets, '2,1,1' = Block slot caps (blocks.rs)
    pub wild_type: String,            // v18: the type that joins any Block (Admin)
    pub franchise_commit: bool,
    pub random_starters: f64,         // v20: chance a player keeps a random 2 of the dealt starting cards       // v19: ordinary cards join a Block when franchised; Admins placed at the end
    pub tie_can_buy: bool,
    pub no_use_bought: bool,          // a card can't be used the turn it's bought (v5.3 on)
    pub free_franchise: bool,         // the one franchise a turn is a free action, any time in the turn (Nov 29 test)
    pub court_fee: i32,               // Antitrust Court test (Dec 1): added to a court purchase's price
    pub start_track: i32,             // v12 (Dec 4): where every track marker starts
    pub seed_track: bool,             // seeding a card at setup moves its owner up 1 (false: Actions only)
    pub seat_track: [i32; 4],         // extra starting track / $ / Red / Green by seat
    pub seat_money: [i32; 4],
    pub seat_red: [i32; 4],
    pub seat_green: [i32; 4],
    pub seat_points: [i32; 4],        // starting ★ by seat (v13, Dec 5)
}

/// A seat setting -> per-seat values, missing seats 0 (config.seat_list): '0/1/2' for any player count, or
/// '3:0/1/2' / '2:0/1 3:0/1/2' by player count (a count not listed gets 0).
fn seat_list(v: &Value, k: &str, n: usize) -> [i32; 4] {
    let text = get(v, k).as_str().unwrap_or_else(|| panic!("{k} must be text like 0/1"));
    let num = |x: &str| -> i32 { x.parse().unwrap_or_else(|_| panic!("{k}: {x} is not a number")) };
    let vals: Vec<i32> = if text.contains(':') {
        let mut pick = "";
        for g in text.split(|c: char| c == ';' || c.is_whitespace()).filter(|g| !g.is_empty()) {
            let (cnt, vs) = g.split_once(':').unwrap();
            if num(cnt.trim_end_matches(['p', 'P'])) as usize == n {
                pick = vs;
            }
        }
        pick.split(['/', ',']).filter(|x| !x.is_empty()).map(num).collect()
    } else {
        text.split(|c: char| c == '/' || c == ',' || c == ';' || c.is_whitespace())
            .filter(|x| !x.is_empty())
            .map(num)
            .collect()
    };
    if vals.len() > n {
        panic!("{k} = {text} lists {} seats for a {n}-player game", vals.len());
    }
    let mut out = [0i32; 4];
    for (i, x) in vals.into_iter().enumerate() {
        out[i] = x;
    }
    out
}

/// Every setting this build knows. A config with any other setting comes from newer Python code than this
/// build: refuse it (run build_rust.bat), rather than play without the new rule.
const KNOWN: &[&str] = &[
    "num_players", "tokens_per_player", "start_money", "start_red", "start_green", "start_white", "setup_draw",
    "setup_seed", "tier1_removed_per_missing_player", "tier2_removed_per_missing_player", "franchise_rounding",
    "tie_can_buy", "loser_payout", "allow_stacking", "back_room_variant", "track_max", "max_buys_per_action",
    "refill_on_buy", "blind_max", "market_min", "token_value", "place_track", "starting_buildings",
    "goods_as_money", "start_tier2", "tier0_buyable", "smallholding", "starter_franchise_points",
    "starter_franchise_green", "end_abilities", "franchise_points_mult", "starter_draft", "starter_pairs",
    "refill_choice", "card_cleanup", "tier2_setup", "white_space", "tier3_points_bonus", "assay_variant",
    "goods_mix", "tier2_draw", "starter_set", "starter_mode", "starter_hand", "card_updates", "refill_claim",
    "franchise_space", "buy_from_round", "public_spaces", "space_copies_scale", "fran_returns_tokens",
    "recall_free", "broker_bid", "recall_market", "no_use_bought", "points_space", "event_deck", "down_caps",
    "card_set", "card_tunings", "type_adjust", "card_adjust", "hold_limit", "own_before_only", "claim_forced",
    "franchise_mode", "free_franchise", "max_rounds", "end_on_tier3_empty", "final_recall", "money_per_point",
    "goods_to_money", "court_fee", "start_track", "seed_track", "seat_track", "seat_money", "seat_red",
    "seat_green", "seat_points", "turn_start_track", "event_track", "drop_weights", "franchise_blocks", "wild_type", "franchise_commit", "random_starters",
    "recall_stops", "recall_pick", "recall_stay_below", "return_pay",
];

fn get<'a>(v: &'a Value, k: &str) -> &'a Value {
    v.get(k).unwrap_or_else(|| panic!("config is missing {k}"))
}

fn want(v: &Value, k: &str, expected: Value) {
    let got = get(v, k);
    if *got != expected {
        panic!("the Rust engine supports {k} = {expected} only (got {got}); run this setting in Python");
    }
}

impl Config {
    pub fn from(v: &Value) -> Config {
        use serde_json::json;
        if let Some(o) = v.as_object() {
            for k in o.keys() {
                if !KNOWN.contains(&k.as_str()) {
                    panic!("this build of the Rust engine doesn't know the setting {k}: run build_rust.bat");
                }
            }
        }
        // fixed rules of v5 final / v6
        want(v, "card_set", json!("sheet"));
        want(v, "starter_draft", json!(true));
        want(v, "starter_mode", json!("deal3"));
        want(v, "tier2_setup", json!("each_choose"));
        want(v, "franchise_mode", json!("turn_only"));
        want(v, "blind_max", json!(-1));
        want(v, "market_min", json!(-1));
        want(v, "refill_choice", json!(true));
        want(v, "refill_claim", json!(false));
        want(v, "refill_on_buy", json!(false));
        want(v, "fran_returns_tokens", json!(true));
        want(v, "recall_free", json!(true));
        want(v, "recall_market", json!(true));
        want(v, "allow_stacking", json!(false));
        want(v, "loser_payout", json!(false));
        want(v, "goods_as_money", json!("none"));
        want(v, "end_on_tier3_empty", json!(false));
        want(v, "final_recall", json!(false));
        want(v, "starting_buildings", json!(false));
        want(v, "own_before_only", json!(false));
        want(v, "claim_forced", json!(false));
        want(v, "tier0_buyable", json!(false));
        want(v, "end_abilities", json!("franchised"));
        want(v, "starter_franchise_points", json!(0));
        let i = |k: &str| get(v, k).as_i64().unwrap_or_else(|| panic!("{k} must be a number"));
        let rounding = get(v, "franchise_rounding").as_str().unwrap();
        if rounding != "half_even" && rounding != "none" {
            panic!("unknown franchise_rounding {rounding}");
        }
        Config {
            num_players: i("num_players") as usize,
            tokens_per_player: i("tokens_per_player") as i32,
            start_money: i("start_money") as i32,
            start_red: i("start_red") as i32,
            start_green: i("start_green") as i32,
            start_white: i("start_white") as i32,
            setup_draw: i("setup_draw") as usize,
            setup_seed: i("setup_seed") as usize,
            tier2_draw: i("tier2_draw") as usize,
            starter_hand: i("starter_hand") as usize,
            tier1_removed_per_missing_player: i("tier1_removed_per_missing_player") as usize,
            tier2_removed_per_missing_player: i("tier2_removed_per_missing_player") as usize,
            track_max: i("track_max") as i32,
            token_value: i("token_value") as i32,
            place_track: i("place_track") as i32,
            turn_start_track: i("turn_start_track") as i32,
            event_track: i("event_track") as i32,
            max_buys_per_action: i("max_buys_per_action") as i32,
            buy_from_round: i("buy_from_round") as i32,
            recall_stops: v
                .get("recall_stops")
                .and_then(|x| x.as_str())
                .unwrap_or("")
                .split(',')
                .map(|x| x.trim())
                .filter(|x| !x.is_empty())
                .map(|x| x.parse::<i32>().unwrap())
                .collect(),
            recall_pick: v.get("recall_pick").and_then(|x| x.as_bool()).unwrap_or(false),
            recall_stay_below: v.get("recall_stay_below").and_then(|x| x.as_i64()).unwrap_or(0) as i32,
            return_pay: v.get("return_pay").and_then(|x| x.as_bool()).unwrap_or(false),
            max_rounds: i("max_rounds") as i32,
            hold_limit: i("hold_limit") as i32,
            franchise_points_mult: get(v, "franchise_points_mult").as_f64().unwrap(),
            rounding_half_even: rounding == "half_even",
            money_per_point: i("money_per_point"),
            card_tunings: get(v, "card_tunings").as_str().unwrap_or("").to_string(),
            drop_weights: v.get("drop_weights").and_then(|x| x.as_str()).unwrap_or("").to_string(),
            franchise_blocks: v.get("franchise_blocks").and_then(|x| x.as_str()).unwrap_or("").to_string(),
            wild_type: v.get("wild_type").and_then(|x| x.as_str()).unwrap_or("").to_string(),
            franchise_commit: v.get("franchise_commit").and_then(|x| x.as_bool()).unwrap_or(false),
            random_starters: v.get("random_starters").and_then(|x| x.as_f64()).unwrap_or(0.0),
            tie_can_buy: get(v, "tie_can_buy").as_bool().unwrap(),
            no_use_bought: get(v, "no_use_bought").as_bool().unwrap(),
            free_franchise: get(v, "free_franchise").as_bool().unwrap(),
            court_fee: i("court_fee") as i32,
            start_track: i("start_track") as i32,
            seed_track: get(v, "seed_track").as_bool().unwrap(),
            seat_track: seat_list(v, "seat_track", i("num_players") as usize),
            seat_money: seat_list(v, "seat_money", i("num_players") as usize),
            seat_red: seat_list(v, "seat_red", i("num_players") as usize),
            seat_green: seat_list(v, "seat_green", i("num_players") as usize),
            seat_points: seat_list(v, "seat_points", i("num_players") as usize),
        }
    }

    pub fn market_cap(&self) -> usize {
        self.num_players + 2
    }
}
