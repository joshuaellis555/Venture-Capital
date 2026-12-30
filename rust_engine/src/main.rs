mod agents;
mod blocks;
mod config;
mod data;
mod engine;
mod mcts;
mod play;
mod pyrand;
mod solo;
mod values;

use config::Config;
use data::*;
use engine::*;
use pyrand::PyRandom;
use std::sync::Arc;

fn load(compiled: &str, cfg_path: &str) -> (Compiled, Config, values::Consts) {
    let comp = Compiled::load(compiled);
    let cfgv: serde_json::Value = serde_json::from_str(&std::fs::read_to_string(cfg_path).expect("config")).unwrap();
    let cfg = Config::from(&cfgv);
    let consts = values::Consts::from(&comp.raw);
    (comp, cfg, consts)
}

pub enum Agent {
    Random(PyRandom),
    Greedy(agents::Greedy),
    Mcts(Box<mcts::Mcts>),
}

impl Agent {
    pub fn act(&mut self, s: &State, options: &[Action]) -> Action {
        match self {
            Agent::Random(r) => r.choice(options),
            Agent::Greedy(g) => g.act(s, options),
            Agent::Mcts(m) => m.act(s, options),
        }
    }
    pub fn observe(&mut self, step: i64, a: &Action) {
        if let Agent::Mcts(m) = self {
            m.observe(step, a);
        }
    }
}

/// agents.make_agent: 'random', 'greedy' or 'mcts:ITERS:HORIZON:REUSE:FLAGS'
pub fn make_agent(name: &str, seed: u64, consts: &Arc<values::Consts>) -> Agent {
    if let Some(inner) = name.strip_prefix("lock-") {
        // lockout test bot (Dec 1): an MCTS bot held to mcts::lock_filter
        return match make_agent(inner, seed, consts) {
            Agent::Mcts(mut m) => {
                m.lock = true;
                Agent::Mcts(m)
            }
            _ => panic!("lock- needs an MCTS agent: {name}"),
        };
    }
    if name.starts_with("mcts") {
        let parts: Vec<&str> = name.split(':').collect();
        let iters = parts.get(1).map_or(200, |x| x.parse().unwrap());
        let horizon = parts.get(2).map_or(1, |x| x.parse().unwrap());
        let reuse = parts.get(3).copied().unwrap_or("none");
        let flags = parts.get(4).copied().unwrap_or("");
        let weights = parts.get(5).copied().unwrap_or("");
        return Agent::Mcts(Box::new(mcts::Mcts::new(seed, iters, horizon, reuse, flags, weights, consts.clone())));
    }
    match name {
        "random" => Agent::Random(PyRandom::new(seed)),
        "greedy" => Agent::Greedy(agents::Greedy::new(seed, false, consts.ref_mult, consts.engine_ready)),
        _ => panic!("the Rust engine has no agent {name} (use random, greedy or mcts:...)"),
    }
}

pub fn make_agents(names: &[&str], seed: u64, consts: &Arc<values::Consts>) -> Vec<Agent> {
    names.iter().enumerate().map(|(i, n)| make_agent(n, seed * 1009 + i as u64, consts)).collect()
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    match args.get(1).map(|s| s.as_str()) {
        Some("trace") => {
            // trace COMPILED CONFIG SEED: a random playout (random.Random(seed).choice), one line per decision
            let (comp, cfg, consts) = load(&args[2], &args[3]);
            let seed: u64 = args[4].parse().unwrap();
            let set = card_set(&comp, &parse_tunings(&cfg.card_tunings), &consts, &cfg.drop_weights);
            let (st, first) = Static::new(cfg, &set);
            let mut s = State::new_game(Arc::new(st), first, &set.event_counts, set.blank, seed, false);
            let mut rng = PyRandom::new(seed);
            while !s.done {
                let opts: Vec<String> = s.options.iter().map(|a| a.text()).collect();
                let a = rng.choice(&s.options);
                println!("{}|{}", opts.join(","), a.text());
                s.apply(&a);
            }
            let res = s.result.clone().unwrap();
            println!("scores {}", res.iter().map(|x| format!("{}", x.total)).collect::<Vec<_>>().join(" "));
        }
        Some("game") => {
            // game COMPILED CONFIG SEED AGENTS: one game with bots (agent specs comma-separated), one line per decision
            let (comp, cfg, consts) = load(&args[2], &args[3]);
            let seed: u64 = args[4].parse().unwrap();
            let names: Vec<&str> = args[5].split(',').collect();
            let set = card_set(&comp, &parse_tunings(&cfg.card_tunings), &consts, &cfg.drop_weights);
            let (st, first) = Static::new(cfg, &set);
            let mut s = State::new_game(Arc::new(st), first, &set.event_counts, set.blank, seed, false);
            let consts = Arc::new(consts);
            let mut agents = make_agents(&names, seed, &consts);
            let mut step: i64 = 0;
            while !s.done {
                let opts = s.options.clone();
                let a = agents[s.actor].act(&s, &opts);
                println!("{}|{}", s.actor, a.text());
                s.apply(&a);
                for ag in agents.iter_mut() {
                    ag.observe(step, &a);
                }
                step += 1;
            }
            let res = s.result.clone().unwrap();
            println!("scores {}", res.iter().map(|x| format!("{}", x.total)).collect::<Vec<_>>().join(" "));
        }
        Some("play") => {
            // play COMPILED CONFIG JOBS THREADS: games in parallel, one JSON line of raw game data per game
            let (comp, cfg, consts) = load(&args[2], &args[3]);
            let threads: usize = args.get(5).map_or(0, |x| x.parse().unwrap());
            play::run(&comp, cfg, consts, &args[4], threads);
        }
        Some("solo") => {
            // solo COMPILED CONFIG JOBS THREADS LEVEL ITERS RESTARTS: the solo ceiling test (solo.rs)
            let (comp, cfg, consts) = load(&args[2], &args[3]);
            let num = |i: usize, d: u32| args.get(i).map_or(d, |x| x.parse().unwrap());
            solo::run(&comp, cfg, consts, &args[4], num(5, 0) as usize, num(6, 2), num(7, 60), num(8, 2));
        }
        _ => {
            eprintln!("usage: vc_engine trace COMPILED CONFIG SEED | game COMPILED CONFIG SEED AGENTS | play COMPILED CONFIG JOBS THREADS | solo COMPILED CONFIG JOBS THREADS LEVEL ITERS RESTARTS");
            std::process::exit(2);
        }
    }
}
