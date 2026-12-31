//! Batch play (overnight.play_one): plays a list of games in parallel and prints one JSON line of raw game
//! data per finished game. Python (overnight --engine rust) turns each line into the usual games.jsonl record.

use crate::config::Config;
use crate::data::*;
use crate::engine::*;
use crate::mcts::estimate;
use crate::values::Consts;
use crate::{make_agents, Agent};
use rayon::prelude::*;
use serde_json::{json, Value};
use std::io::Write;
use std::sync::{Arc, Mutex};
use std::time::Instant;

const MAX_DECISIONS: u64 = 200_000;
/// Bumped whenever the engine changes in a way Python must know about; overnight refuses an older build.
pub const ENGINE_VERSION: u32 = 30; // 30 (Dec 30): per-kind caps on sell_all and pts_all (solo-test caps)

fn snap(s: &State) -> Value {
    let n = s.cfg().num_players;
    Value::Array(
        (0..n)
            .map(|q| {
                let x = s.score_player(q);
                json!([x.franchise + x.starter, x.recall_pts, x.end])
            })
            .collect(),
    )
}

pub fn result_json(s: &State) -> Value {
    let per = s.result.as_ref().unwrap();
    let best = per.iter().map(|x| x.total).fold(f64::NEG_INFINITY, f64::max);
    let scores: Vec<Value> = per.iter().enumerate().map(|(p, x)| s.score_json(p, x)).collect();
    let winners: Vec<usize> = (0..per.len()).filter(|&p| per[p].total == best).collect();
    let tp = s.table_peak;
    json!({
        "scores": scores, "winners": winners, "rounds": s.round, "turns": s.turns, "end_reason": s.end_reason,
        "table_peak": {"R": tp[0], "G": tp[1], "W": tp[2], "$": tp[3]},
        "card_shares": (0..per.len()).flat_map(|p| s.card_shares(p)).collect::<Vec<Value>>(),
    })
}

pub fn play_one(st: &Arc<Static>, set: &CardSet, first: usize, consts: &Arc<Consts>, seed: u64, names: &[String]) -> Value {
    let t0 = Instant::now();
    let mut s = State::new_game(st.clone(), first, &set.event_counts, set.blank, seed, true);
    let refs: Vec<&str> = names.iter().map(|x| x.as_str()).collect();
    let mut agents = make_agents(&refs, seed, consts);
    let n = s.cfg().num_players;
    let mut step: u64 = 0;
    let mut mid: Option<Vec<f64>> = None;
    let mut by_round: Vec<Value> = Vec::new();
    let mut last_round = s.round;
    while !s.done {
        if mid.is_none() && s.round >= consts.mid_round {
            mid = Some((0..n).map(|p| estimate(&s, consts, p, false, false)).collect());
        }
        let opts = s.options.clone();
        let a = agents[s.actor].act(&s, &opts);
        s.apply(&a);
        for ag in agents.iter_mut() {
            ag.observe(step as i64, &a);
        }
        step += 1;
        if s.round != last_round {
            by_round.push(snap(&s));
            last_round = s.round;
        }
        if step > MAX_DECISIONS {
            panic!("game {seed} did not finish");
        }
    }
    by_round.push(snap(&s));
    let mut seats = Vec::new();
    let (mut dec, mut its, mut secs) = (0u64, 0u64, 0.0f64);
    for (q, ag) in agents.iter().enumerate() {
        if let Agent::Mcts(m) = ag {
            seats.push(q);
            dec += m.decisions;
            its += m.iterations;
            secs += m.seconds;
        }
    }
    json!({
        "seed": seed, "names": names, "mcts_seats": seats,
        "seconds": t0.elapsed().as_secs_f64(),
        "mcts_decisions": dec, "mcts_iterations": its, "mcts_seconds": secs,
        "result": result_json(&s), "mid_estimate": mid, "by_round": by_round, "events": s.events,
    })
}

/// play COMPILED CONFIG JOBS THREADS: JOBS has one {"seed": .., "names": [..], "tunings"?: "..", "adjust"?: {name:
/// [cost +, ★ +]}, "seat_money"?: [..]} per line. Prints a header line with the card list, then one line per game as
/// games finish (in any order). A job with its own tunings (a sampled card mix) plays with those in place of the
/// config's, and its line carries its card list; adjust and seat_money (overnight --tune, engine 22) change that game
/// only.
type Job = (u64, Vec<String>, Option<String>, Adjust, Option<Vec<i32>>);

pub fn run(comp: &Compiled, cfg: Config, consts: Consts, jobs_path: &str, threads: usize) {
    let jobs: Vec<Job> = std::fs::read_to_string(jobs_path)
        .expect("jobs file")
        .lines()
        .filter(|l| !l.trim().is_empty())
        .map(|l| {
            let v: Value = serde_json::from_str(l).unwrap();
            let names = v["names"].as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect();
            let mut adj = Adjust::new();
            if let Some(m) = v.get("adjust").and_then(|x| x.as_object()) {
                for (k, x) in m {
                    let a = x.as_array().unwrap();
                    let mut ops = [0i32; 4];
                    for (j, o) in ops.iter_mut().enumerate() {
                        *o = a.get(2 + j).and_then(|x| x.as_i64()).unwrap_or(0) as i32;
                    }
                    adj.insert(k.clone(), (a[0].as_i64().unwrap() as i32, a[1].as_f64().unwrap(), ops));
                }
            }
            let seats = v.get("seat_money").and_then(|x| x.as_array())
                .map(|a| a.iter().map(|x| x.as_i64().unwrap() as i32).collect());
            (v["seed"].as_u64().unwrap(), names, v.get("tunings").and_then(|x| x.as_str()).map(|x| x.to_string()), adj,
             seats)
        })
        .collect();
    let set = card_set(comp, &parse_tunings(&cfg.card_tunings), &consts, &cfg.drop_weights);
    let (st, first) = Static::new(cfg, &set);
    let st = Arc::new(st);
    let consts = Arc::new(consts);
    let base_cfg = cfg_of(&st);
    let cards: Vec<Value> = st.cards.iter().map(|d| json!([d.name, d.tier, d.typ])).collect();
    let out = Mutex::new(std::io::stdout());
    {
        let mut o = out.lock().unwrap();
        writeln!(o, "{}", json!({ "cards": cards, "engine_version": ENGINE_VERSION })).unwrap();
        o.flush().unwrap();
    }
    if threads > 0 {
        rayon::ThreadPoolBuilder::new().num_threads(threads).build_global().ok();
    }
    jobs.par_iter().with_max_len(1).for_each(|(seed, names, tunings, adj, seats)| {
        let own = tunings.is_some() || !adj.is_empty() || seats.is_some();
        let line = match own {
            false => play_one(&st, &set, first, &consts, *seed, names).to_string(),
            true => {
                let mut c = base_cfg.clone();
                let tx = tunings.clone().unwrap_or_else(|| base_cfg.card_tunings.clone());
                c.card_tunings = tx.clone();
                if let Some(sm) = seats {
                    for (p, x) in sm.iter().enumerate().take(4) {
                        c.seat_money[p] = *x;
                    }
                }
                let set_j = card_set_adj(comp, &parse_tunings(&tx), &consts, &base_cfg.drop_weights, adj);
                let (st_j, first_j) = Static::new(c, &set_j);
                let st_j = Arc::new(st_j);
                let mut g = play_one(&st_j, &set_j, first_j, &consts, *seed, names);
                let cards: Vec<Value> = st_j.cards.iter().map(|d| json!([d.name, d.tier, d.typ])).collect();
                g["cards"] = Value::Array(cards);
                g.to_string()
            }
        };
        let mut o = out.lock().unwrap();
        writeln!(o, "{line}").unwrap();
        o.flush().unwrap();
    });
}

fn cfg_of(st: &Static) -> Config {
    st.cfg.clone()
}
